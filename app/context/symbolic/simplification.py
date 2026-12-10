from __future__ import annotations

from sympy import Basic, Dummy, Pow, Rational, exp
from sympy.functions.elementary.hyperbolic import HyperbolicFunction
from sympy.functions.elementary.trigonometric import TrigonometricFunction

# Beside a trigonometric or hyperbolic function, simplify factors an exponential such as exp(-6250*t) as a polynomial
# in exp(t) of degree 6250, which takes time that grows quickly with the degree (about 0.7 s at 100, 2.6 s at 300,
# and practically forever in the thousands). Exponentials with larger coefficients than this are left as they are.
LARGEST_EXPONENT_COEFFICIENT = 100


def has_large_coefficient(exponent: Basic) -> bool:
    """Whether a rational number in `exponent` has a numerator or denominator larger than the limit."""
    return any(max(abs(number.p), number.q) > LARGEST_EXPONENT_COEFFICIENT for number in exponent.atoms(Rational))


def large_exponentials(expr: Basic) -> set[Basic]:
    """The powers in `expr` whose symbolic exponents have large coefficients, e.g. exp(-6250*t) or e**(t/0.00016)."""
    return {
        power for power in expr.atoms(exp, Pow)
        if not power.exp.is_number and has_large_coefficient(power.exp)
    }


def simplify_keeping_large_exponentials(expr: Basic) -> Basic:
    """`expr.simplify()`, except that exponentials with large coefficients beside trigonometric or hyperbolic
    functions are kept as they are, so that simplifying them can't run practically forever."""
    if not expr.has(TrigonometricFunction, HyperbolicFunction):
        return expr.simplify()
    placeholders = {power: Dummy() for power in large_exponentials(expr)}
    if len(placeholders) == 0:
        return expr.simplify()
    simplified = expr.xreplace(placeholders).simplify()
    return simplified.xreplace({placeholder: power for power, placeholder in placeholders.items()})
