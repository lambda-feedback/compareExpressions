from sympy import I, Rational, Symbol, cos, cosh, exp, sin

from app.context.symbolic.simplification import simplify_keeping_large_exponentials

t = Symbol("t")
x = Symbol("x")
e = Symbol("e")


def test_large_exponential_beside_cosine_is_kept():
    expr = Rational(5, 2) * cos(t) - Rational(5, 2) * exp(-6250 * t) + sin(t) ** 2 + cos(t) ** 2
    simplified = simplify_keeping_large_exponentials(expr)
    assert simplified.has(exp(-6250 * t))
    assert simplified - (Rational(5, 2) * cos(t) - Rational(5, 2) * exp(-6250 * t) + 1) == 0


def test_large_power_of_symbol_beside_hyperbolic_function_is_kept():
    expr = cosh(2000 * t) - e ** (-t / Rational(1, 6250))
    assert simplify_keeping_large_exponentials(expr).has(e ** (-6250 * t))


def test_small_exponentials_are_simplified_as_usual():
    expr = sin(t) ** 2 + cos(t) ** 2 + exp(2 * t) * exp(t)
    assert simplify_keeping_large_exponentials(expr) == 1 + exp(3 * t)


def test_exponentials_without_trigonometric_functions_are_simplified_as_usual():
    expr = (exp(500 * t) ** 2 - 1) / (exp(500 * t) - 1)
    assert simplify_keeping_large_exponentials(expr) == expr.simplify()


def test_euler_formula_still_simplifies():
    assert simplify_keeping_large_exponentials(exp(I * x) - cos(x) - I * sin(x)) == 0
