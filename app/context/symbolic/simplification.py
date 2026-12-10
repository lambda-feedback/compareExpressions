from __future__ import annotations

from functools import reduce

from sympy import Basic, Dummy, Pow, Rational, Symbol, exp, gcd
from sympy.functions.elementary.hyperbolic import HyperbolicFunction
from sympy.functions.elementary.trigonometric import TrigonometricFunction

# Beside a trigonometric or hyperbolic function, simplify factors an exponential such as exp(-6250*t) as a polynomial
# in exp(t) of degree 6250, and it rewrites a function such as sin(2000*pi*t) with repeated half-angle formulas until
# its sums have hundreds of terms. Both take time that grows quickly with the coefficient (about 0.7 s for an
# exponential at 100, 2.6 s at 300, and practically forever in the thousands), so larger coefficients than this are
# kept out of simplify.
LARGEST_COEFFICIENT = 100


def has_large_coefficient(exponent: Basic) -> bool:
    """Whether a rational number in `exponent` has a numerator or denominator larger than the limit."""
    return any(max(abs(number.p), number.q) > LARGEST_COEFFICIENT for number in exponent.atoms(Rational))


def large_exponentials(expr: Basic) -> set[Basic]:
    """The powers in `expr` whose symbolic exponents have large coefficients, e.g. exp(-6250*t) or e**(t/0.00016)."""
    return {
        power for power in expr.atoms(exp, Pow)
        if not power.exp.is_number and has_large_coefficient(power.exp)
    }


def frequency(functions: set[Basic], symbol: Symbol) -> Basic | None:
    """The largest number `g` such that every argument of `functions` that contains `symbol` is `symbol` times a
    rational multiple of `g`, plus a part without `symbol`, e.g. 1000*pi for sin(2000*pi*t + 1) and cos(3000*pi*t).
    None if there is no such number, or if it is small."""
    rationals = []
    factors = set()
    for function in functions:
        for argument in function.args:
            if not argument.has(symbol):
                continue
            coefficient = argument.as_independent(symbol, as_Add=True)[1] / symbol
            if coefficient.has(symbol) or not coefficient.is_number:
                return None
            rational, factor = coefficient.as_coeff_Mul()
            rationals.append(rational)
            factors.add(factor)
    if len(factors) != 1:
        return None
    rational = abs(reduce(gcd, rationals))
    if rational.p <= LARGEST_COEFFICIENT:
        return None
    return rational * factors.pop()


def scale_trigonometric_arguments(expr: Basic) -> tuple[Basic, dict[Basic, Basic]]:
    """`expr` with each symbol in the arguments of its trigonometric and hyperbolic functions that has a large
    frequency `g` replaced there by a placeholder `s` divided by `g`, e.g. sin(2000*pi*t + 1) as sin(s + 1), and the
    replacements {s: g*t} that undo it."""
    functions = expr.atoms(TrigonometricFunction, HyperbolicFunction)
    scaled_functions = {function: function for function in functions}
    undo = {}
    for symbol in sorted(set().union(*(function.free_symbols for function in functions)), key=str):
        symbol_frequency = frequency(set(scaled_functions.values()), symbol)
        if symbol_frequency is None:
            continue
        placeholder = Dummy()
        for function, scaled in scaled_functions.items():
            scaled_functions[function] = scaled.xreplace({symbol: placeholder / symbol_frequency})
        undo[placeholder] = symbol_frequency * symbol
    return expr.xreplace(scaled_functions), undo


def simplify_keeping_large_coefficients(expr: Basic) -> Basic:
    """`expr.simplify()`, except that exponentials with large coefficients and large multiples of symbols in the
    arguments of trigonometric or hyperbolic functions are kept out of it beside such functions, so that simplifying
    them can't take practically forever."""
    if not expr.has(TrigonometricFunction, HyperbolicFunction):
        return expr.simplify()
    exponential_placeholders = {power: Dummy() for power in large_exponentials(expr)}
    scaled, undo_scaling = scale_trigonometric_arguments(expr.xreplace(exponential_placeholders))
    simplified = scaled.simplify().xreplace(undo_scaling)
    return simplified.xreplace({placeholder: power for power, placeholder in exponential_placeholders.items()})
