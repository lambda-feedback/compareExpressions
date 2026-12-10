from __future__ import annotations

from collections.abc import Iterable

from sympy import Basic, Equality, im, I
from sympy import re as real_part
from sympy.core.relational import Relational
from sympy.logic.boolalg import BooleanAtom, BooleanFunction

from lambdafeedback.criteria import CriteriaSyntaxError, where_substitutions
from lambdafeedback.expression_parsing import SympyParsingConfig, parse_expression
from lambdafeedback.slr_parsing import ExprNode

from app.context.operators import COMPARISON_OPERATORS
from app.context.symbolic.equalities import EqualityComparison, check_equality_equivalence, is_equality_chain
from app.context.symbolic.inequalities import InequalityComparison, check_inequality_equivalence, inequality_bounds
from app.context.symbolic.numerical import compare_numerically, matches_written_precision
from app.evaluation_parameters import EvaluationParameters
from app.types import SubstitutionList, Substitutions


def unsimplified_with_unsplittable(parsing_params: SympyParsingConfig, symbols: Iterable[str]) -> SympyParsingConfig:
    """`parsing_params` without simplification, with `symbols` also read as single symbols."""
    return parsing_params.replace(
        simplify=False,
        extra_unsplittable_symbols=parsing_params.extra_unsplittable_symbols + tuple(symbols),
    )


def where_substitution_strings(subs_node: ExprNode) -> list[tuple[str, str]]:
    """`[(name, expression), ...]`, unparsed, for each substitution in the substitution part of a WHERE criterion."""
    try:
        return where_substitutions(subs_node)
    except CriteriaSyntaxError as e:
        raise CriteriaSyntaxError("Cannot parse criteria: " + str(e)) from e


def parse_where_substitutions(subs_node: ExprNode, parsing_params: SympyParsingConfig) -> SubstitutionList:
    """`[(name, expression), ...]` for each substitution in the substitution part of a WHERE criterion."""
    return [(name, parse_expression(expr, parsing_params)) for name, expr in where_substitution_strings(subs_node)]


def check_criterion(criterion: ExprNode, parameters: EvaluationParameters) -> bool | None:
    label = criterion.label.strip()
    if label in {"EQUALITY", "WRITTEN_AS"}:
        result = check_equality(criterion, parameters)
    elif label == "ORDER":
        result = check_order(criterion, parameters)
    elif label == "CONTAINS":
        result = check_contains_symbol(criterion, parameters)
    elif label == "PROPORTIONAL_TO":
        result = check_proportionality(criterion, parameters)
    else:
        raise Exception(label)
    return result


def create_expressions_for_comparison(
    criterion: ExprNode, parameters: EvaluationParameters, local_substitutions: Substitutions = ()
) -> tuple[Basic, Basic]:
    reserved_expressions = list(parameters.reserved_expressions.items())
    parsing_params = unsimplified_with_unsplittable(parameters.parsing_parameters, parameters.reserved_expressions.keys())
    lhs = criterion.children[0].content_string()
    rhs = criterion.children[1].content_string()
    lhs_expr = parse_expression(lhs, parsing_params).subs(local_substitutions).subs(reserved_expressions).subs(local_substitutions)
    rhs_expr = parse_expression(rhs, parsing_params).subs(local_substitutions).subs(reserved_expressions).subs(local_substitutions)
    if parsing_params.params.complex_numbers:
        lhs_expr, rhs_expr = normalise_complex(lhs_expr, rhs_expr)
    return lhs_expr, rhs_expr


def normalise_complex(lhs_expr: Basic, rhs_expr: Basic) -> tuple[Basic, Basic]:
    """Both sides written as `re + I*im` when either side has an imaginary part, otherwise unchanged."""
    if (im(lhs_expr) != 0) or (im(rhs_expr) != 0):
        simplified_lhs_expr = lhs_expr.cancel().simplify()
        simplified_rhs_expr = rhs_expr.cancel().simplify()
        lhs_expr = real_part(simplified_lhs_expr) + I * im(simplified_lhs_expr)
        rhs_expr = real_part(simplified_rhs_expr) + I * im(simplified_rhs_expr)
    return lhs_expr, rhs_expr


def do_comparison_infinite(comparison_symbol: str, lhs_expr: Basic, rhs_expr: Basic) -> bool | None:
    # When either side is infinite, subtracting (e.g. oo - oo) yields nan, making
    # the subtraction-based do_comparison unreliable. Compare the sides directly instead.
    # Only the requested comparison is evaluated: ordering complex infinity (zoo) raises TypeError.
    comparison = COMPARISON_OPERATORS[comparison_symbol.strip()]
    try:
        return bool(comparison(lhs_expr, rhs_expr))
    except Exception:
        return None


def do_comparison(comparison_symbol: str, expression: Basic) -> bool | None:
    comparison = COMPARISON_OPERATORS[comparison_symbol.strip()]
    result: bool | None
    try:
        result = bool(comparison(expression.cancel().simplify().simplify(), 0))
    except Exception:
        result = None
    return result


def cannot_be_subtracted(expr: object) -> bool:
    # Relations (e.g. 8 < 9), boolean values (e.g. 5 < 1.43 evaluated to False) and boolean functions
    # (e.g. `x^2` with strict syntax, where `^` is XOR) raise TypeError when subtracted.
    # NOTE: Not checking for Boolean, since Symbol is a subclass of Boolean.
    return isinstance(expr, (Relational, BooleanAtom, BooleanFunction))


def is_inequality_or_boolean(expr: object) -> bool:
    # Inequalities and booleans are not supported, so they cannot be compared like other expressions.
    # Equalities are handled separately by check_equality.
    return cannot_be_subtracted(expr) and not isinstance(expr, Equality)


def uses_written_precision(criterion: ExprNode, parameters: EvaluationParameters) -> bool:
    """Whether `sig_figs`/`dp` is set and `criterion` compares the response and the answer directly."""
    if parameters.sig_figs is None and parameters.dp is None:
        return False
    lhs_string = criterion.children[0].content_string().strip()
    rhs_string = criterion.children[1].content_string().strip()
    return {lhs_string, rhs_string} == {"response", "answer"}


def check_written_precision(criterion: ExprNode, lhs_expr: Basic, rhs_expr: Basic, parameters: EvaluationParameters) -> bool:
    """Whether the response, as written, is the answer to `sig_figs`/`dp`, for a response/answer `criterion`."""
    response_string = parameters.reserved_expressions_strings["learner"]["response"]
    if criterion.children[0].content_string().strip() == "response":
        return matches_written_precision(lhs_expr, rhs_expr, response_string, parameters)
    return matches_written_precision(rhs_expr, lhs_expr, response_string, parameters)


def check_equality(
    criterion: ExprNode, parameters: EvaluationParameters, local_substitutions: Substitutions = ()
) -> bool | None:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters, local_substitutions)

    # sig_figs/dp replace the comparison rather than being a fallback,
    # since a response equal to the answer but written to the wrong precision is incorrect
    if uses_written_precision(criterion, parameters):
        return check_written_precision(criterion, lhs_expr, rhs_expr, parameters)

    # Subtracting relations raises a TypeError, so they must not reach the `lhs_expr - rhs_expr` comparison below
    lhs_is_inequality = inequality_bounds(lhs_expr) is not None
    rhs_is_inequality = inequality_bounds(rhs_expr) is not None
    if lhs_is_inequality and rhs_is_inequality:
        return check_inequality_equivalence(lhs_expr, rhs_expr, parameters) is InequalityComparison.TRUE
    elif lhs_is_inequality or rhs_is_inequality:
        return False

    # Chained equalities are `And` objects, so they must be intercepted for the same reason
    lhs_is_equality_chain = is_equality_chain(lhs_expr)
    rhs_is_equality_chain = is_equality_chain(rhs_expr)
    if lhs_is_equality_chain and rhs_is_equality_chain:
        return check_equality_equivalence(lhs_expr, rhs_expr, parameters) is EqualityComparison.TRUE
    elif lhs_is_equality_chain or rhs_is_equality_chain:
        return False

    if isinstance(lhs_expr, Equality) and not isinstance(rhs_expr, Equality):
        return False
    elif not isinstance(lhs_expr, Equality) and isinstance(rhs_expr, Equality):
        return False
    elif is_inequality_or_boolean(lhs_expr) or is_inequality_or_boolean(rhs_expr):
        return False

    try:
        either_is_infinite = lhs_expr.is_infinite or rhs_expr.is_infinite
    except (KeyError, TypeError):
        either_is_infinite = False
    if either_is_infinite:
        result = do_comparison_infinite(criterion.content, lhs_expr, rhs_expr)
    else:
        result = do_comparison(criterion.content, lhs_expr - rhs_expr)
    if result is not False:
        return result

    # There are some types of expression, e.g. those containing hyperbolic trigonometric functions, that can behave
    # unpredictably when simplification is applied. For that reason we check several different combinations of
    # simplifications here in order to reduce the likelihood of false negatives.
    # Each side is simplified only once a retry needs it.
    simplified_rhs_expr = rhs_expr.simplify()
    result = do_comparison(criterion.content, lhs_expr - simplified_rhs_expr)
    if result is not False:
        return result

    simplified_lhs_expr = lhs_expr.simplify()
    result = do_comparison(criterion.content, simplified_lhs_expr - rhs_expr)
    if result is not False:
        return result

    result = do_comparison(criterion.content, simplified_lhs_expr - simplified_rhs_expr)
    if result is not False:
        return result

    return compare_numerically(lhs_expr, rhs_expr, parameters)


def check_order(criterion: ExprNode, parameters: EvaluationParameters) -> bool | None:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters)
    if cannot_be_subtracted(lhs_expr) or cannot_be_subtracted(rhs_expr):
        # The order of a relation or a boolean can't be determined
        return None
    result = do_comparison(criterion.content, lhs_expr - rhs_expr)
    return result


def check_proportionality(criterion: ExprNode, parameters: EvaluationParameters) -> bool | None:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters)
    result = None
    if lhs_expr.cancel().simplify().simplify() != 0:
        result = (rhs_expr / lhs_expr).cancel().simplify()
    elif rhs_expr.cancel().simplify().simplify() != 0:
        result = (lhs_expr / rhs_expr).cancel().simplify()
    if result == 0 or result is None:
        result = False
    else:
        result = result.is_constant()
    return result


def check_contains_symbol(criterion: ExprNode, parameters: EvaluationParameters) -> bool:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters)
    result = rhs_expr in lhs_expr.atoms()
    return result
