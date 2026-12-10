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
from app.context.symbolic.numerical import compare_numerically, numerically_equal
from app.context.symbolic.simplification import simplify_keeping_large_coefficients
from app.evaluation_parameters import EvaluationParameters
from app.time_budget import comparison_budget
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
        simplified_lhs_expr = simplify_keeping_large_coefficients(lhs_expr.cancel())
        simplified_rhs_expr = simplify_keeping_large_coefficients(rhs_expr.cancel())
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
        simplified = simplify_keeping_large_coefficients(simplify_keeping_large_coefficients(expression.cancel()))
        result = bool(comparison(simplified, 0))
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


def check_equality(
    criterion: ExprNode, parameters: EvaluationParameters, local_substitutions: Substitutions = ()
) -> bool | None:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters, local_substitutions)
    if isinstance(lhs_expr, Equality) and not isinstance(rhs_expr, Equality):
        return False
    elif not isinstance(lhs_expr, Equality) and isinstance(rhs_expr, Equality):
        return False
    elif is_inequality_or_boolean(lhs_expr) or is_inequality_or_boolean(rhs_expr):
        return False

    result: bool | None = None
    with comparison_budget() as budget:
        try:
            either_is_infinite = lhs_expr.is_infinite or rhs_expr.is_infinite
        except (KeyError, TypeError):
            either_is_infinite = False
        if either_is_infinite:
            result = do_comparison_infinite(criterion.content, lhs_expr, rhs_expr)
        else:
            result = do_comparison(criterion.content, lhs_expr - rhs_expr)

        # There are some types of expression, e.g. those containing hyperbolic trigonometric functions, that can behave
        # unpredictably when simplification is applied. For that reason we check several different combinations of
        # simplifications here in order to reduce the likelihood of false negatives.
        # Each side is simplified only once a retry needs it.
        if result is False:
            simplified_rhs_expr = simplify_keeping_large_coefficients(rhs_expr)
            result = do_comparison(criterion.content, lhs_expr - simplified_rhs_expr)
        if result is False:
            simplified_lhs_expr = simplify_keeping_large_coefficients(lhs_expr)
            result = do_comparison(criterion.content, simplified_lhs_expr - rhs_expr)
        if result is False:
            result = do_comparison(criterion.content, simplified_lhs_expr - simplified_rhs_expr)
    if budget.exceeded:
        # Simplifying took too long (e.g. 10^8*log(0.1) builds 10^(10^8)), so compare numbers by value instead
        result = numerically_equal(lhs_expr, rhs_expr) if criterion.content.strip() == "=" else None
    if result is not False:
        return result

    return compare_numerically(lhs_expr, rhs_expr, parameters)


def check_order(criterion: ExprNode, parameters: EvaluationParameters) -> bool | None:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters)
    if cannot_be_subtracted(lhs_expr) or cannot_be_subtracted(rhs_expr):
        # The order of a relation or a boolean can't be determined
        return None
    result = None
    with comparison_budget():
        result = do_comparison(criterion.content, lhs_expr - rhs_expr)
    return result


def check_proportionality(criterion: ExprNode, parameters: EvaluationParameters) -> bool | None:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters)
    result = None
    with comparison_budget():
        if simplify_keeping_large_coefficients(simplify_keeping_large_coefficients(lhs_expr.cancel())) != 0:
            result = simplify_keeping_large_coefficients((rhs_expr / lhs_expr).cancel())
        elif simplify_keeping_large_coefficients(simplify_keeping_large_coefficients(rhs_expr.cancel())) != 0:
            result = simplify_keeping_large_coefficients((lhs_expr / rhs_expr).cancel())
    if result == 0 or result is None:
        result = False
    else:
        result = result.is_constant()
    return result


def check_contains_symbol(criterion: ExprNode, parameters: EvaluationParameters) -> bool:
    lhs_expr, rhs_expr = create_expressions_for_comparison(criterion, parameters)
    result = rhs_expr in lhs_expr.atoms()
    return result
