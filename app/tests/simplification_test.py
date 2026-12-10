import time

from sympy import I, Rational, Symbol, cos, cosh, exp, pi, sin

from app.context.symbolic.simplification import frequency, simplify_keeping_large_coefficients

t = Symbol("t")
x = Symbol("x")
e = Symbol("e")


def test_large_exponential_beside_cosine_is_kept():
    expr = Rational(5, 2) * cos(t) - Rational(5, 2) * exp(-6250 * t) + sin(t) ** 2 + cos(t) ** 2
    simplified = simplify_keeping_large_coefficients(expr)
    assert simplified.has(exp(-6250 * t))
    assert simplified - (Rational(5, 2) * cos(t) - Rational(5, 2) * exp(-6250 * t) + 1) == 0


def test_large_power_of_symbol_beside_hyperbolic_function_is_kept():
    expr = cosh(2000 * t) - e ** (-t / Rational(1, 6250))
    assert simplify_keeping_large_coefficients(expr).has(e ** (-6250 * t))


def test_small_exponentials_are_simplified_as_usual():
    expr = sin(t) ** 2 + cos(t) ** 2 + exp(2 * t) * exp(t)
    assert simplify_keeping_large_coefficients(expr) == 1 + exp(3 * t)


def test_exponentials_without_trigonometric_functions_are_simplified_as_usual():
    expr = (exp(500 * t) ** 2 - 1) / (exp(500 * t) - 1)
    assert simplify_keeping_large_coefficients(expr) == expr.simplify()


def test_euler_formula_still_simplifies():
    assert simplify_keeping_large_coefficients(exp(I * x) - cos(x) - I * sin(x)) == 0


def test_shifted_sine_with_large_frequency_is_simplified_quickly():
    expr = sin(2000 * pi * t + Rational(56, 225) * pi) - cos(2000 * pi * t)
    start = time.monotonic()
    simplified = simplify_keeping_large_coefficients(expr)
    assert time.monotonic() - start < 1
    assert simplified == expr


def test_identities_with_large_frequencies_still_simplify():
    assert simplify_keeping_large_coefficients(sin(2000 * pi * t + pi / 2) - cos(2000 * pi * t)) == 0
    assert simplify_keeping_large_coefficients(sin(4000 * t) - 2 * sin(2000 * t) * cos(2000 * t)) == 0


def test_terms_outside_trigonometric_functions_are_not_scaled():
    expr = sin(4000 * t) - 2 * sin(2000 * t) * cos(2000 * t) + t ** 2 + 3 * t
    assert simplify_keeping_large_coefficients(expr) == t * (t + 3)


def test_frequency_is_common_to_all_arguments():
    functions = {sin(2000 * pi * t + 1), cos(3000 * pi * t)}
    assert frequency(functions, t) == 1000 * pi


def test_small_or_nonlinear_frequencies_are_not_scaled():
    assert frequency({sin(20 * t)}, t) is None
    assert frequency({sin(2000 * t ** 2)}, t) is None
    assert frequency({sin(2000 * pi * t), cos(2000 * t)}, t) is None
