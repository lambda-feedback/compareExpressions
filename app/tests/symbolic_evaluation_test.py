import pytest

from sympy import Float, I, Integer, Symbol, cos, oo, parse_expr, sin, zoo

from app.context.tolerance import values_within_tolerance
from app.context.symbolic.comparison import do_comparison_infinite, normalise_complex
from app.context.symbolic.graphs.substitution import _group_values
from app.context.symbolic.variations import (
    one_addition_to_subtraction,
    one_exponent_flip,
    one_swap_addition_and_multiplication,
)
from app.evaluation import TaskConfigurationError, evaluation_function
from lambdafeedback.expression_parsing import substitute
from lambdafeedback.expression_parsing.symbol_tables import ELEMENTARY_FUNCTIONS as elementary_functions_names

# REMARK: If a case is marked with an alternative output, this means that it is difficult in this case to prevent sympy from simplifying for that particular case
elementary_function_test_cases = [
    ("sin", "Bsin(pi)", "0", r"B \cdot \sin{\left(\pi \right)}"),
    ("sinc", "Bsinc(0)", "B", r"B \cdot 1"),  # r"B \sinc{\left(0 \right)}"
    ("csc", "Bcsc(pi/2)", "B", r"B \cdot \csc{\left(\frac{\pi}{2} \right)}"),
    ("cos", "Bcos(pi/2)", "0", r"B \cdot \cos{\left(\frac{\pi}{2} \right)}"),
    ("sec", "Bsec(0)", "B", r"B \cdot \sec{\left(0 \right)}"),
    ("tan", "Btan(pi/4)", "B", r"B \cdot \tan{\left(\frac{\pi}{4} \right)}"),
    ("cot", "Bcot(pi/4)", "B", r"B \cdot \cot{\left(\frac{\pi}{4} \right)}"),
    ("asin", "Basin(1)", "B*pi/2", r"B \cdot \operatorname{asin}{\left(1 \right)}"),
    ("acsc", "Bacsc(1)", "B*pi/2", r"B \cdot \operatorname{acsc}{\left(1 \right)}"),
    ("acos", "Bacos(1)", "0", r"B \cdot \operatorname{acos}{\left(1 \right)}"),
    ("asec", "Basec(1)", "0", r"B \cdot \operatorname{asec}{\left(1 \right)}"),
    ("atan", "Batan(1)", "B*pi/4", r"B \cdot \operatorname{atan}{\left(1 \right)}"),
    ("acot", "Bacot(1)", "B*pi/4", r"B \cdot \operatorname{acot}{\left(1 \right)}"),
    ("atan2", "Batan2(1,1)", "B*pi/4", r"\frac{\pi}{4} \cdot B"),  # r"B \operatorname{atan2}{\left(1,1 \right)}"
    ("sinh", "Bsinh(x)+Bcosh(x)", "B*exp(x)", r"B \cdot \sinh{\left(x \right)} + B \cdot \cosh{\left(x \right)}"),
    ("cosh", "Bcosh(1)", "B*cosh(-1)", r"B \cdot \cosh{\left(1 \right)}"),
    # ("tanh", "2Btanh(x)/(1+tanh(x)^2)", "B*tanh(2*x)", r"\frac{2 \cdot B \cdot \tanh{\left(x \right)}}{\tanh^{2}{\left(x \right)} + 1}"),  # Ideally this case should print tanh(x)^2 instead of tanh^2(x)
    ("csch", "Bcsch(x)", "B/sinh(x)", r"B \cdot \operatorname{csch}{\left(x \right)}"),
    ("sech", "Bsech(x)", "B/cosh(x)", r"B \cdot \operatorname{sech}{\left(x \right)}"),
    ("asinh", "Basinh(sinh(1))", "B", r"B \cdot \operatorname{asinh}{\left(\sinh{\left(1 \right)} \right)}"),
    ("acosh", "Bacosh(cosh(1))", "B", r"B \cdot \operatorname{acosh}{\left(\cosh{\left(1 \right)} \right)}"),
    ("atanh", "Batanh(tanh(1))", "B", r"B \cdot \operatorname{atanh}{\left(\tanh{\left(1 \right)} \right)}"),
    ("asech", "Bsech(asech(1))", "B", r"B \cdot \operatorname{sech}{\left(\operatorname{asech}{\left(1 \right)} \right)}"),
    ("exp", "Bexp(x)exp(x)", "B*exp(2*x)", r"B \cdot e^{x} \cdot e^{x}"),
    ("exp2", "a+b*E^2", "a+b*exp(2)", r"a + b \cdot e^{2}"),
    ("exp3", "a+b*e^2", "a+b*exp(2)", r"a + b \cdot e^{2}"),
    ("ln", "Bexp(ln(10))", "10B", r"B \cdot e^{\ln{\left(10 \right)}}"),
    ("log10", "B*10^(log(10,10))", "10B", r"10^{\log_{10}{\left(10 \right)}} \cdot B"),
    ("logb", "B*b^(log(a,b))", "aB", r"B \cdot b^{\log_{b}{\left(a \right)}}"),
    ("sqrt", "Bsqrt(4)", "2B", r"\sqrt{4} \cdot B"),
    ("sign", "Bsign(1)", "B", r"B \cdot \operatorname{sign}{\left(1 \right)}"),
    ("abs", "BAbs(-2)", "2B", r"B \cdot \left|{-2}\right|"),
    ("Max", "BMax(0,1)", "B", r"B \cdot 1"),  # r"B \max{\left(0,1 \right)}"
    ("Min", "BMin(1,2)", "B", r"B \cdot 1"),  # r"B \min{\left(1,2 \right)}"
    ("arg", "Barg(1)", "0", r"B \cdot \arg{\left(1 \right)}"),
    ("ceiling", "Bceiling(0.6)", "B", r"B \cdot 1"),  # r"B \left\lceil 0.6 \right\rceil"),
    ("floor", "Bfloor(0.6)", "0", r"B \cdot 0"),  # r"B \left\lfloor 0.6 \right\rfloor"),
    ("MECH50001_7.2", "fs/(1-Mcos(theta))", "fs/(1-M*cos(theta))", r"\frac{f \cdot s}{1 - M \cdot \cos{\left(\theta \right)}}"),
]


def generate_input_variations(response=None, answer=None):
    if response is None or answer is None:
        raise Exception("both response and answer must be specified when generating input variations")
    input_variations = [(response, answer)]
    variation_definitions = [
        lambda x: x.replace('**', '^'),
        lambda x: x.replace('**', '^').replace('*', ' '),
        lambda x: x.replace('**', '^').replace('*', '')
    ]
    for variation in variation_definitions:
        response_variation = variation(response)
        answer_variation = variation(answer)
        if (response_variation != response):
            input_variations.append((response_variation, answer))
        if (answer_variation != answer):
            input_variations.append((response, answer_variation))
        if (response_variation != response) and (answer_variation != answer):
            input_variations.append((response_variation, answer_variation))
    return input_variations


def generate_input_variations_from_elementary_function_aliases(response, answer, params):
    input_variations = [(response, answer)]
    alias_substitutions = []
    for (name, alias) in elementary_functions_names:
        if name in answer or name in response:
            alias_substitutions += [(name, alias)]
    alias_substitutions.sort(key=lambda x: -len(x[0]))
    for k, substitution in enumerate(alias_substitutions):
        for alternative in substitution[1]:
            current_substitutions = [(c, a[0]) for (c, a) in alias_substitutions[0:k]]
            current_substitutions.append((substitution[0], alternative))
            current_substitutions += [(c, a[0]) for (c, a) in alias_substitutions[(k + 1):]]
            subs_answer = substitute(answer, current_substitutions)
            subs_response = substitute(response, current_substitutions)
            input_variations += [(subs_response, subs_answer)]
    return input_variations


class TestEvaluationFunction():
    """
    TestCase Class used to test the algorithm.
    ---
    Tests are used here to check that the algorithm written
    is working as it should.

    It's best practise to write these tests first to get a
    kind of 'specification' for how your algorithm should
    work, and you should run these tests before committing
    your code to AWS.

    Read the docs on how to use unittest here:
    https://docs.python.org/3/library/unittest.html

    Use evaluation_function() to check your algorithm works
    as it should.
    """

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="3*x**2 + 3*x +  5",
            answer="2+3+x+2*x + x*x*3"
        )
    )
    def test_simple_polynomial_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="3*longName**2 + 3*longName + 5",
            answer="2+3+longName+2*longName + 3*longName * longName"
        )
    )
    def test_simple_polynomial_with_input_symbols_correct(self, response, answer):
        params = {
            "strict_syntax": False,
            "symbols": {
                "longName": {"aliases": [], "latex": r"\(\mathrm{longName}\)"}
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_simple_polynomial_with_input_symbols_implicit_correct(self):
        response = "abcxyz"
        answer = "abc*xyz"
        params = {
            "strict_syntax": False,
            "symbols": {
                "abc": {"aliases": [], "latex": "\\(abc\\)"},
                "xyz": {"aliases": [], "latex": "\\(xyz\\)"}
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="3*x**2 + 3*x +  5",
            answer="2+3+x+2*x + x*x*3 - x"
        )
    )
    def test_simple_polynomial_incorrect(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="cos(x)**2 + sin(x)**2 + y",
            answer="y + 1"
        )
    )
    def test_simple_trig_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_expression_with_assumption(self):
        answer = "sqrt(a/b)"
        response = "sqrt(a/b)"
        params = {"strict_syntax": False, "symbol_assumptions": "('a','positive') ('b','positive')"}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="1/( ((x+1)**2) * ( sqrt(1-(x/(x+1))**2) ) )",
            answer="1/((x+1)*(sqrt(2x+1)))"
        )
        +
        generate_input_variations(
            response="1/((x+1)*(sqrt(2x+1)))",
            answer="1/( ((x+1)**2) * ( sqrt(1-(x/(x+1))**2) ) )"
        )
    )
    def test_complicated_expression_correct(self, response, answer):
        params = {"strict_syntax": False, "symbol_assumptions": "('x','positive')"}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    input_variations = []
    fractional_powers_res = ["sqrt(v)/sqrt(g)", "v**(1/2)/g**(1/2)", "v**(0.5)/g**(0.5)"]
    fractional_powers_ans = ["sqrt(v/g)", "(v/g)**(1/2)", "(v/g)**(0.5)"]
    for response in fractional_powers_ans:
        for answer in fractional_powers_ans:
            input_variations += generate_input_variations(response, answer)
    fractional_powers_res = ["v**(1/5)/g**(1/5)", "v**(0.2)/g**(0.2)"]
    fractional_powers_ans = ["(v/g)**(1/5)", "(v/g)**(0.2)"]
    for response in fractional_powers_ans:
        for answer in fractional_powers_ans:
            input_variations += generate_input_variations(response, answer)
    response = "v**(1/n)/g**(1/n)"
    answer = "(v/g)**(1/n)"
    input_variations += generate_input_variations(response, answer)

    @pytest.mark.parametrize("response,answer", input_variations)
    @pytest.mark.slow
    def test_simple_fractional_powers_correct(self, response, answer):
        params = {"strict_syntax": False, "symbol_assumptions": "('g','positive') ('v','positive')"}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_invalid_user_expression(self):
        response = "a*(b+c"
        answer = "a*(b+c)"
        result = evaluation_function(response, answer, {}, include_test_data=True)
        assert "PARSE_ERROR_response" in result["tags"]

    def test_invalid_author_expression(self):
        response = "3*x"
        answer = "3x"
        e = None
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, {"strict_syntax": True})
        assert e is not None

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="1+tan(x)**2 + y",
            answer="sec(x)**2 + y"
        )
    )
    def test_recp_trig_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response, answer",
        [
            ("sec(x)^4", "sec(x)**4"),
            ("sec**12(x)", "sec(x)**12"),
            ("sec^3(x)", "sec(x)**3"),
            ("sec**2(x)", "sec(x)^2"),
            ("sec^2(x)", "sec(x)^2"),
            # testing all 24 supported trig functions
            ("sin**235(x)", "sin(x)**235"),
            ("cos**123(x)", "cos(x)**123"),
            ("tan**54(x)", "tan(x)**54"),
            ("sinc**2(x)", "sinc(x)**2"),
            ("csc**3(x)", "csc(x)**3"),
            ("sec**6(x)", "sec(x)**6"),
            ("cot**5(x)", "cot(x)**5"),
            ("asin**75(x)", "asin(x)**75"),
            ("acos**3(x)", "acos(x)**3"),
            ("atan**2(x)", "atan(x)**2"),
            ("acsc**9(x)", "acsc(x)**9"),
            ("asec**7(x)", "asec(x)**7"),
            ("acot**9(x)", "acot(x)**9"),
            ("atan2**2(x,y)", "atan2(x,y)**2"),
            ("sinh**4(x)", "sinh(x)**4"),
            ("cosh**11(x)", "cosh(x)**11"),
            ("tanh**8(x)", "tanh(x)**8"),
            ("csch**5(x)", "csch(x)**5"),
            ("sech**6(x)", "sech(x)**6"),
            ("asinh**13(x)", "asinh(x)**13"),
            ("acosh**4(x)", "acosh(x)**4"),
            ("atanh**9(x)", "atanh(x)**9"),
            ("acsch**7(x)", "acsch(x)**7"),
            ("asech**5(x)", "asech(x)**5"),
        ]
    )
    def test_trig_expt_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response, answer",
        [
            ("2sec**2(x)", "2*sec(x)**2"),
            ("Bsec**2(x)", "B*sec(x)**2"),
        ]
    )
    def test_trig_expt_with_adjacent_implicit_multiplication_correct(self, response, answer):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="x/2",
            answer="0.5*x"
        )
    )
    def test_decimals_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="|x|+y",
            answer="Abs(x)+y"
        )
    )
    def test_absolute_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="a|x|+|y|",
            answer="a*Abs(x)+Abs(y)"
        )
        +
        generate_input_variations(
            response="|x|a+|y|",
            answer="a*Abs(x)+Abs(y)"
        )
    )
    def test_absolute_ambiguity(self, response, answer):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is True
        assert "ABSOLUTE_VALUE_NOTATION_AMBIGUITY" in result["tags"]

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="a*|x+b*|y||",
            answer="a*Abs(x+b*Abs(y))"
        )
    )
    def test_nested_absolute_response(self, response, answer):
        response = "a|x+b|y||"
        answer = "a*Abs(x+b*Abs(y))"
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is True
        assert "ABSOLUTE_VALUE_NOTATION_AMBIGUITY" in result["tags"]

    @pytest.mark.parametrize(
        "response,answer",
        [
            ("|x|+|y|", "Abs(x)+Abs(y)"),
            ("|x|+|y|", "|x|+|y|"),
            ("|x+|y||", "|x+|y||"),
            ("a*|x+b*|y||", "a*|x+b*|y||")
        ]
    )
    def test_many_absolute_response(self, response, answer):
        response = "|x|+|y|"
        answer = "Abs(x)+Abs(y)"
        result = evaluation_function(response, answer, {})
        assert result["is_correct"] is True

    def test_absolute_ambiguity_response(self):
        response = "|a+b|c+d|e+f|"
        answer = "|a+b|*c+d*|e+f|"
        result = evaluation_function(response, answer, {}, include_test_data=True)
        assert "ABSOLUTE_VALUE_NOTATION_AMBIGUITY" in result["tags"]

    def test_absolute_ambiguity_answer(self):
        response = "|a+b|*c+d*|e+f|"
        answer = "|a+b|c+d|e+f|"

        e = None
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, {})
        assert e is not None
        assert e.value.args[1] == "ABSOLUTE_VALUE_NOTATION_AMBIGUITY"

    def test_clashing_symbols(self):
        params = {}
        response = "beta+gamma+zeta+I+N+O+Q+S+E"
        answer = "E+S+Q+O+N+I+zeta+gamma+beta"
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="pi",
            answer="2*asin(1)"
        )
    )
    def test_special_constants(self, response, answer):
        response = "pi"
        answer = "2*asin(1)"
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(response="I", answer="(-1)**(1/2)") +
        generate_input_variations(response="e^(Ix)", answer="cos(x)+I*sin(x)") +
        generate_input_variations(response="e^(Ix)+e^(-Ix)", answer="2cos(x)") +
        generate_input_variations(response="1", answer="re(1+2*I)") +
        generate_input_variations(response="2", answer="im(1+2*I)") +
        generate_input_variations(response="2+I", answer="conjugate(2-I)") +
        generate_input_variations(response="conjugate(2-I)", answer="2+I") +
        generate_input_variations(response="re(2-I)-im(2-I)*I", answer="2+I") +
        generate_input_variations(response="2+I", answer="re(2-I)-im(2-I)*I")
    )
    def test_complex_numbers(self, response, answer):
        params = {"complexNumbers": True, "strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    response = "beta(1,x)"
    answer = "1/x"
    input_variations = generate_input_variations(response, answer)
    response = "gamma(5)"
    answer = "24"
    input_variations += generate_input_variations(response, answer)
    response = "zeta(2)"
    answer = "pi**2/6"
    input_variations += generate_input_variations(response, answer)
    response = "Lambda(x, x**2)"
    answer = "Lambda(x, x**2)"
    input_variations += generate_input_variations(response, answer)
    response = "Lambda((x, y), x + y)"
    answer = "Lambda((x, y), x + y)"
    input_variations += generate_input_variations(response, answer)
    response = "chi(x)"
    answer = "chi(x)"
    input_variations += generate_input_variations(response, answer)

    @pytest.mark.parametrize("response,answer", generate_input_variations(response, answer))
    def test_special_functions(self, response, answer):
        params = {"specialFunctions": True, "strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="-minus_plus x**2 - plus_minus y**2",
            answer="plus_minus x**2 + minus_plus y**2"
        )
    )
    @pytest.mark.slow
    def test_plus_minus_all_correct(self, response, answer):
        params = {
            "strict_syntax": False,
            "elementary_functions": True
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="- -+ x**2 - +- y**2",
            answer="+- x**2 + -+ y**2"
        )
    )
    @pytest.mark.slow
    def test_plus_minus_replace_symbols_all_correct(self, response, answer):
        params = {"plus_minus": "+-", "minus_plus": "-+", "strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="plus_minus x**2 - minus_plus y**2",
            answer="plus_minus x**2 + minus_plus y**2"
        )
    )
    @pytest.mark.slow
    def test_plus_minus_all_incorrect(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="-x**2 + y**2",
            answer="plus_minus x**2 + minus_plus y**2"
        )
    )
    def test_plus_minus_all_responses_correct(self, response, answer):
        params = {"multiple_answers_criteria": "all_responses", "strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="-x**2 - y**2",
            answer="plus_minus x**2 + minus_plus y**2"
        )
    )
    @pytest.mark.slow
    def test_plus_minus_all_responses_incorrect(self, response, answer):
        params = {"multiple_answers_criteria": "all_responses", "strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="-x**2",
            answer="plus_minus minus_plus x**2"
        )
    )
    def test_plus_minus_all_answers_correct(self, response, answer):
        params = {"multiple_answers_criteria": "all_responses", "strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="x**2",
            answer="plus_minus minus_plus x**2"
        )
    )
    def test_plus_minus_all_answers_incorrect(self, response, answer):
        params = {"multiple_answers_criteria": "all_responses", "strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response, answer, simplified",
        [
            (
                "b + a*x",
                "a*x + b",
                "a*x + b"
            ),
            (
                "b + a*x + 8",
                "a*x + b",
                "a*x + b + 8"
            ),
            (
                "b + a*x + y - y",
                "a*x + b",
                "a*x + b"
            ),
        ]
    )
    def test_simplified(self, response, answer, simplified):
        result = evaluation_function(response, answer, {})
        assert result["response_simplified"] == simplified

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="2*x**2 = 10*y**2+14",
            answer="x**2-5*y**2-7=0"
        )
    )
    def test_equality_sign_in_answer_and_response_correct(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="2*x**2 = 10*y**2+20",
            answer="x**2-5*y**2-7=0"
        )
    )
    def test_equality_sign_in_answer_and_response_incorrect(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="2*x**2-10*y**2-14",
            answer="x**2-5*y**2-7=0"
        )
    )
    def test_equality_sign_in_answer_not_response(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "response = answer_EXPRESSION_NOT_EQUALITY" in result["tags"]

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="2*x**2 = 10*y**2+14",
            answer="x**2-5*y**2-7"
        )
    )
    def test_equality_sign_in_response_not_answer(self, response, answer):
        params = {"strict_syntax": False}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "response = answer_EQUALITY_NOT_EXPRESSION" in result["tags"]

    @pytest.mark.parametrize(
        "response,answer,value",
        [
            ("x > 5", "x > 5", True),
            ("5 < x", "x > 5", True),
            ("2*x - 10 > 0", "x > 5", True),
            ("10 - 2*x < 0", "x > 5", True),
            ("x + 1 > 6", "x > 5", True),
            ("x >= 5", "2*x - 10 >= 0", True),
            ("4*x - 20 >= 0", "2*x - 10 >= 0", True),
            ("x < 5", "x > 5", False),
            ("x <= 5", "x >= 5", False),
            ("x > 5", "x >= 5", False),
            ("x >= 5", "x > 5", False),
            ("3*x - 15 > 0", "x < 5", False),
            ("x**2 > 5", "x > 5", False),
        ]
    )
    def test_inequality_in_answer_and_response(self, response, answer, value):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(
            response="2*x - 10 > 0",
            answer="x > 5"
        )
    )
    def test_inequality_in_answer_and_response_notation_variations(self, response, answer):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,answer,value,tag",
        [
            ("x > 5", "x > 5", True, "response = answer_TRUE"),
            ("x < 5", "x > 5", False, "response = answer_WRONG_DIRECTION"),
            ("x >= 5", "x > 5", False, "response = answer_STRICTNESS_MISMATCH"),
            ("x**2 > 5", "x > 5", False, "response = answer_UNKNOWN"),
            ("x + 3", "x > 5", False, "response = answer_RESPONSE_NOT_INEQUALITY"),
            ("x = 5", "x > 5", False, "response = answer_RESPONSE_NOT_INEQUALITY"),
            ("x > 5", "x + 3", False, "response = answer_ANSWER_NOT_INEQUALITY"),
        ]
    )
    def test_inequality_feedback_tags(self, response, answer, value, tag):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is value
        assert tag in result["tags"]

    def test_inequality_set_response_is_not_correct(self):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function("x >= plus_minus 5", "x >= 5", params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer,value",
        [
            ("1 < x < 5", "1 < x < 5", True),
            ("5 > x > 1", "1 < x < 5", True),
            ("0 < x - 1 < 4", "1 < x < 5", True),
            ("2 < 2*x < 10", "1 < x < 5", True),
            ("-5 < -x < -1", "1 < x < 5", True),
            ("1 <= x < 5", "1 < x < 5", False),
            ("1 < x < 6", "1 < x < 5", False),
            ("x > 1", "1 < x < 5", False),
            ("1 < x < 5", "x > 1", False),
            # non-strict (closed interval) chains
            ("1 <= x <= 5", "1 <= x <= 5", True),
            ("5 >= x >= 1", "1 <= x <= 5", True),
            ("0 <= x - 1 <= 4", "1 <= x <= 5", True),
            ("2 <= 2*x <= 10", "1 <= x <= 5", True),
            ("-5 <= -x <= -1", "1 <= x <= 5", True),
            ("1 < x <= 5", "1 <= x <= 5", False),
            ("1 <= x < 5", "1 <= x <= 5", False),
            ("1 < x < 5", "1 <= x <= 5", False),
            ("1 <= x <= 6", "1 <= x <= 5", False),
        ]
    )
    def test_chained_inequality_in_answer_and_response(self, response, answer, value):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "response,answer",
        [
            ("1 <= x < 5", "1 < x < 5"),
            ("1 < x <= 5", "1 <= x <= 5"),
            ("1 <= x < 5", "1 <= x <= 5"),
            ("1 < x < 5", "1 <= x <= 5"),
        ]
    )
    def test_chained_inequality_feedback_tags(self, response, answer):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "response = answer_STRICTNESS_MISMATCH" in result["tags"]

    @pytest.mark.parametrize("response", ["1 < x > 5", "1 <= x <= y <= 5", "a < b > c"])
    def test_chained_inequality_mixed_or_long_is_rejected(self, response):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, "1 < x < 5", params)
        assert result["is_correct"] is False
        assert "could not be parsed" in result["feedback"]

    @pytest.mark.parametrize(
        "response,answer,value",
        [
            ("x != 5", "x != 5", True),
            ("5 != x", "x != 5", True),
            ("x - 5 != 0", "x != 5", True),
            ("2*x != 10", "x != 5", True),
            ("-x != -5", "x != 5", True),
            ("x ≠ 5", "x != 5", True),
            ("x != 3", "x != 5", False),
            ("x = 5", "x != 5", False),
            ("x != 5", "x = 5", False),
            ("x > 5", "x != 5", False),
        ]
    )
    def test_not_equal_in_answer_and_response(self, response, answer, value):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    def test_not_equal_feedback_tag(self):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function("2*x != 10", "x != 5", params, include_test_data=True)
        assert result["is_correct"] is True
        assert "response = answer_TRUE" in result["tags"]

    @pytest.mark.parametrize("response", ["x != y != 5", "1 < x != 5"])
    def test_not_equal_chained_or_mixed_is_rejected(self, response):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, "x != 5", params)
        assert result["is_correct"] is False
        assert "could not be parsed" in result["feedback"]

    @pytest.mark.parametrize(
        "response,answer,value",
        [
            ("x = y = z", "x = y = z", True),
            # A chain asserts that every operand is equal to the others, so the
            # order the operands are written in carries no meaning.
            ("z = y = x", "x = y = z", True),
            ("y = x = z", "x = y = z", True),
            ("x = z = y", "x = y = z", True),
            # Equivalent up to a constant factor or offset, as for a single equality.
            ("2*x = 2*y = 2*z", "x = y = z", True),
            ("x + 1 = y + 1 = z + 1", "x = y = z", True),
            # Longer chains.
            ("x = y = z = w", "x = y = z = w", True),
            ("w = z = y = x", "x = y = z = w", True),
            ("x = y = z = v", "x = y = z = w", False),
            # A different final operand must not be silently discarded.
            ("x = y = w", "x = y = z", False),
            ("x = y = 5", "x = y = 7", False),
            ("x = y = 5", "x = y = 5", True),
            # Degenerate chains that assert no more than a single equality.
            ("x = y = y", "x = y", True),
            ("x = y = x", "x = y", True),
        ]
    )
    def test_chained_equality_in_answer_and_response(self, response, answer, value):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "response,answer,tag",
        [
            ("x = y = z", "x = y", "response = answer_CHAIN_NOT_EQUALITY"),
            ("2 = 2 = 3", "2 = 2", "response = answer_CHAIN_NOT_EQUALITY"),
            ("x = y", "x = y = z", "response = answer_EQUALITY_NOT_CHAIN"),
            ("x + y", "x = y = z", "response = answer_EXPRESSION_NOT_EQUALITY"),
            ("x = y = z", "x + y", "response = answer_EQUALITY_NOT_EXPRESSION"),
        ]
    )
    def test_chained_equality_feedback_tags(self, response, answer, tag):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert tag in result["tags"]

    @pytest.mark.parametrize(
        "response,answer",
        [("x = y = w", "x = y = z"), ("x = y = 5", "x = y = 7")]
    )
    def test_chained_equality_is_not_truncated(self, response, answer):
        # Regression: only the first two operands used to be parsed, so these
        # responses compared equal to the answer.
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    def test_empty_old_format_input_symbols_codes_and_alternatives(self):
        answer = '(1+(gamma-1)/2)((-1)/(gamma-1))'
        response = '(1+(gamma-1)/2)((-1)/(gamma-1))'
        params = {
            'strict_syntax': False,
            'input_symbols': [['gamma', ['']], ['', ['A']], [' ', ['B']], ['C', ['  ']]]
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_empty_input_symbols_codes_and_alternatives(self):
        answer = '(1+(gamma-1)/2)((-1)/(gamma-1))'
        response = '(1+(gamma-1)/2)((-1)/(gamma-1))'
        params = {
            'strict_syntax': False,
            'symbols': {
                'gamma': {'aliases': [''], 'latex': '\\(\\gamma\\)'},
                '': {'aliases': ['A'], 'latex': '\\(A\\)'},
                ' ': {'aliases': ['B'], 'latex': '\\(B\\)'},
                'C': {'aliases': ['  '], 'latex': '\\(C\\)'}
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "description,response,answer,tolerance,tags,outcome",
        [
            (
                "Correct response, symbolic comparison set with atol=0",
                "sqrt(3)+5",
                "sqrt(3)+5",
                {"atol": 0},
                [],
                True
            ),
            (
                "Incorrect response, symbolic comparison set with atol=0",
                "6.73",
                "sqrt(3)+5",
                {"atol": 0},
                [],
                False
            ),
            (
                "Correct response, symbolic comparison set with rtol=0",
                "sqrt(3)+5",
                "sqrt(3)+5",
                {"rtol": 0},
                [],
                True
            ),
            (
                "Incorrect response, symbolic comparison set with rtol=0",
                "sqrt(3)+5",
                "6.73",
                {"rtol": 0},
                [],
                False
            ),
            (
                "Correct response, symbolic comparison set with atol=0 and rtol=0",
                "sqrt(3)+5",
                "sqrt(3)+5",
                {"rtol": 0, "atol": 0},
                [],
                True
            ),
            (
                "Incorrect response, symbolic comparison set with atol=0 and rtol=0",
                "6.73",
                "sqrt(3)+5",
                {"rtol": 0, "atol": 0},
                [],
                False
            ),
            (
                "Correct response, tolerance specified with atol",
                "6.73",
                "sqrt(3)+5",
                {"atol": 0.005},
                ["WITHIN_TOLERANCE"],
                True
            ),
            (
                "Correct response, tolerance specified with atol != 0 and rtol = 0",
                "6.73",
                "sqrt(3)+5",
                {"atol": 0.005, "rtol": 0},
                ["WITHIN_TOLERANCE"],
                True
            ),
            (
                "Incorrect response, tolerance specified with atol",
                "6.7",
                "sqrt(3)+5",
                {"atol": 0.005},
                [],
                False
            ),
            (
                "Correct response, tolerance specified with rtol",
                "6.73",
                "sqrt(3)+5",
                {"rtol": 0.0005},
                ["WITHIN_TOLERANCE"],
                True
            ),
            (
                "Incorrect response, tolerance specified with rtol",
                "6.7",
                "sqrt(3)+5",
                {"rtol": 0.0005},
                [],
                False
            ),
            (
                "Response is not constant, tolerance specified with atol",
                "6.7+x",
                "sqrt(3)+5",
                {"atol": 0.005},
                ["NOT_NUMERICAL"],
                False
            ),
            (
                "Answer is not constant, tolerance specified with atol",
                "6.73",
                "sqrt(3)+x",
                {"atol": 0.005},
                ["NOT_NUMERICAL"],
                False
            ),
            (
                "Response is not constant, tolerance specified with rtol",
                "6.7+x",
                "sqrt(3)+5",
                {"rtol": 0.0005},
                ["NOT_NUMERICAL"],
                False
            ),
            (
                "Answer is not constant, tolerance specified with rtol",
                "6.73",
                "sqrt(3)+x",
                {"rtol": 0.0005},
                ["NOT_NUMERICAL"],
                False
            ),
        ]
    )
    def test_numerical_comparison_problem(self, description, response, answer, tolerance, tags, outcome):
        params = {"elementary_functions": True}
        params.update(tolerance)
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is outcome
        for tag in tags:
            tag in result["tags"]

    @pytest.mark.parametrize(
        "description,response,answer,tolerance,outcome",
        [
            (
                "Example from AERO4007 Q9.3",
                "0.224*(rho*L^3)+2.03*(rho*L^3)",
                "43/192*(rho*L^3)+(83/128)*(pi*rho*L^3)",
                {"rtol": 0.05},
                True
            ),
            (
                "Another example from AERO4007 Q9.3",
                "0.224*(rho*L^3)+0.648*pi*(rhoL^3)",
                "43/192*(rho*L^3)+(83/128)*(pi*rho*L^3)",
                {"rtol": 0.05},
                True
            ),
        ]
    )
    def test_numerical_comparison_AERO4007(self, description, response, answer, tolerance, outcome):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "symbols": {
                "pi": {"aliases": [], "latex": "\\(\\pi\\)"},
                "rho": {"aliases": [], "latex": "\\(\\rho\\)"},
            }
        }
        params.update(tolerance)
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    def test_both_true_and_false_feedback_AERO4700_2_3_a(self):
        response = "1/2*log(2)-j*(pi/4 + 2*n*pi)"
        answer = "1/2*log(2)-I*(pi/4 plus_minus 2*n*pi)"
        params = {
            "rtol": 0,
            "atol": 0,
            "strict_syntax": False,
            "physical_quantity": False,
            "elementary_functions": True,
            "multiple_answers_criteria": "all_responses",
            "complexNumbers": True,
            "symbols": {
                "I": {"aliases": ["i", "j"], "latex": r"$I$"},
                "n": {"aliases": [], "latex": r"$n$"},
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True
        assert result["feedback"] == ""

    def test_warning_inappropriate_symbol(self):
        answer = 'factorial(2**4)'
        response = '2^4!'
        params = {'strict_syntax': True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "NOTATION_WARNING_EXPONENT" in result["tags"]
        assert "NOTATION_WARNING_FACTORIAL" in result["tags"]

    @pytest.mark.parametrize(
        "response, answer, criteria",
        [
            # With strict syntax `^` is XOR, so `x^2` is a boolean expression, which can't be subtracted
            ("x^2", "x**2", None),
            ("x^2", "1", "response > answer"),
            ("x^2", "1", "answer < response"),
        ],
    )
    def test_strict_caret_in_response_is_graded_instead_of_crashing(self, response, answer, criteria):
        params = {"strict_syntax": True}
        if criteria is not None:
            params["criteria"] = criteria
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "NOTATION_WARNING_EXPONENT" in result["tags"]

    def test_strict_caret_in_answer_is_a_task_configuration_error(self):
        with pytest.raises(TaskConfigurationError) as info:
            evaluation_function("x(x)", "x^2", {"strict_syntax": True})
        assert info.value.args[1] == "RESERVED_EXPRESSION_INEQUALITY_answer"

    @pytest.mark.parametrize(
        "response,answer",
        [
            (
                '0,5',
                '0.5'
            ),
            (
                '(0,002*6800*v)/1,2',
                '(0.002*6800*v)/1.2'
            ),
            (
                'x.y',
                'x*y'
            ),
        ]
    )
    def test_error_inappropriate_symbol(self, response, answer):
        params = {'strict_syntax': True}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "PARSE_ERROR_response" in result["tags"]

    @pytest.mark.parametrize(
        "description,response",
        [
            (
                "Empty response",
                "",
            ),
            (
                "Whitespace response",
                "  \t\n",
            ),
        ]
    )
    def test_empty_response(self, description, response):
        answer = "5*x"
        result = evaluation_function(response, answer, {}, include_test_data=True)
        assert "RESERVED_EXPRESSION_MISSING_response" in result["tags"]

    @pytest.mark.parametrize(
        "description,answer",
        [
            (
                'Empty answer',
                ''
            ),
            (
                'Whitespace answer',
                '  \t\n'
            ),
        ]
    )
    def test_empty_answer(self, description, answer):
        response = "5*x"
        e = None
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, {})
        assert e is not None
        assert e.value.args[1] == "RESERVED_EXPRESSION_MISSING_answer"

    @pytest.mark.parametrize(
        "description,response,answer,outcome",
        [
            (
                "With `fx` in response",
                "-A*exp(x/b)*sin(y/b)+fx+C",
                "-A*exp(x/b)*sin(y/b)+fx+C",
                True
            ),
            (
                "Without `-` in response",
                "-A*exp(x/b)*sin(y/b)+fx+C",
                "A*exp(x/b)*sin(y/b)+fx+C",
                False
            ),
            (
                "With `f(x)` in response",
                "A*exp(x/b)*sin(y/b)+f(x)+C",
                "-A*exp(x/b)*sin(y/b)+f(x)+C",
                False
            ),
        ]
    )
    def test_response_takes_too_long(self, description, response, answer, outcome):
        params = {
            "strict_syntax": False,
            "symbols": {
                "fx": {"aliases": ["f", "f_x", "fofx"], "latex": "\\(f(x)\\)"},
                "C": {"aliases": ["c", "k", "K"], "latex": "\\(C\\)"},
                "A": {"aliases": ["a"], "latex": "\\(A\\)"},
                "B": {"aliases": ["b"], "latex": "\\(B\\)"},
                "x": {"aliases": ["X"], "latex": "\\(x\\)"},
                "y": {"aliases": ["Y"], "latex": "\\(y\\)"},
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    @pytest.mark.parametrize(
        "description,response,answer,outcome",
        [
            (
                "With `fx` in response",
                "-A*exp(x/b)*sin(y/b)+fx+C",
                "-A*exp(x/b)*sin(y/b)+fx+C",
                True
            ),
            (
                "Without `-` in response",
                "-A*exp(x/b)*sin(y/b)+fx+C",
                "A*exp(x/b)*sin(y/b)+fx+C",
                False
            ),
            (
                "With `f(x)` in response",
                "A*exp(x/b)*sin(y/b)+f(x)+C",
                "-A*exp(x/b)*sin(y/b)+f(x)+C",
                False
            ),
        ]
    )
    def test_response_takes_too_long_old_format_input_symbols(self, description, response, answer, outcome):
        params = {
            "strict_syntax": False,
            "input_symbols": [
                ["fx", ["f", "f_x", "fofx"]],
                ["C", ["c", "k", "K"]],
                ["A", ["a"]],
                ["B", ["b"]],
                ["x", ["X"]],
                ["y", ["Y"]]
            ]
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    def test_pi_with_rtol(self):
        answer = "pi"
        response = "3.14"
        params = {
            "strict_syntax": False,
            "rtol": 0.05,
            "symbols": {
                "pi": {"aliases": ["Pi", "PI", "π"], "latex": "\\(\\pi\\)"},
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_pi_with_rel_tol(self):
        answer = "pi"
        response = "3.14"
        params = {
            "strict_syntax": False,
            "relative_tolerance": 0.05,
            "symbols": {
                "pi": {"aliases": ["Pi", "PI", "π"], "latex": "\\(\\pi\\)"},
            }
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "response,outcome",
        [
            (
                res,
                False
            ) for res in [
                "-(sin(xy)y+(e^y))/(x(e^y+sin(xy)x))"
                "sin(xy)y",
                "sin(xy)x",
                "x(e^y+sin(xy)x)",
                "e^y+sin(xy)x"
            ]
        ]
    )
    @pytest.mark.slow
    def test_PHYS40002_2_2_b(self, response, outcome):
        params = {"strict_syntax": False}
        answer = "-(y*sin(x*y) + e^(y)) / (x*(e^(y) + sin(x*y)))"
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    @pytest.mark.parametrize(
        "response,outcome",
        [
            (
                res,
                True
            ) for res in [
                "6*cos(5*x+1)-90*x*sin(5*x+1)-225*x**2*cos(5*x+1)+125*x**3*sin(5*x+1)",
                "6cos(5x+1)-90x*sin(5x+1)-225x^2cos(5x+1)+125x^3sin(5x+1)",
            ]
        ] + [
            (
                res,
                False
            ) for res in [
                "-90xsin(5x+1)",
                "6cos(5x+1)-90xsin(5x+1)-225x^2cos(5x+1)+125x^3sin(5x+1)",
                "(125x^3)*(cos(5x+1))-(225x^2)*(cos(5x+1))-(90x)*(sin(5x+1))+6cos(5x+1)",
            ]
        ]
    )
    @pytest.mark.slow
    def test_PHYS40002_2_6_a(self, response, outcome):
        params = {"strict_syntax": False}
        answer = "6*cos(5*x+1)-90*x*sin(5*x+1)-225*x**2*cos(5*x+1)+125*x**3*sin(5*x+1)"
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    @pytest.mark.parametrize(
        "description,response,answer",
        sum(
            [
                [
                    (case[0],) + var
                    for var in generate_input_variations_from_elementary_function_aliases(
                        case[1],
                        case[2],
                        {"strict_syntax": False, "elementary_functions": True}
                    )
                ]
                for case in elementary_function_test_cases
            ],
            []
        )
    )
    @pytest.mark.slow
    def test_elementary_functions(self, description, response, answer):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "res,ans,convention",
        [
            ("1/ab", "1/(ab)", "implicit_higher_precedence"),
            ("1/ab", "1/a*b", "equal_precedence"),
            ("1/ab", "(1/a)*b", "equal_precedence"),
        ]
    )
    def test_implicit_multiplication_convention(self, res, ans, convention):
        params = {"strict_syntax": False, "convention": convention}
        result = evaluation_function(res, ans, params)
        assert result["is_correct"] is True

    def test_no_reserved_keywords_in_input_symbol_codes(self):
        reserved_keywords = ["where", "written as"]
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        symbols = dict()
        for keyword in reserved_keywords:
            symbols.update(
                {
                    keyword: {
                        "aliases": [],
                        "latex": r"\mathrm{" + keyword + r"}"
                    }
                }
            )
        params.update({"symbols": symbols})
        response = "a+b"
        answer = "b+a"
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, params)
        for keyword in reserved_keywords:
            assert "`" + keyword + "`" in str(e.value)

    def test_no_reserved_keywords_in_input_symbol_alternatives(self):
        reserved_keywords = ["response", "answer"]
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        symbols = dict()
        labels = list('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ')
        label_index = 0
        for keyword in reserved_keywords:
            symbols.update(
                {
                    labels[label_index]: {
                        "aliases": [keyword],
                        "latex": r"\mathrm{" + keyword + r"}"
                    }
                }
            )
            label_index += 1
        params.update({"symbols": symbols})
        response = "a+b"
        answer = "b+a"
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, params)
        for keyword in reserved_keywords:
            assert "`" + keyword + "`" in str(e.value)

    def test_no_reserved_keywords_in_old_format_input_symbol_codes(self):
        reserved_keywords = ["where", "written as"]
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        input_symbols = []
        for keyword in reserved_keywords:
            input_symbols.append([keyword, []])
        params.update({"input_symbols": input_symbols})
        response = "a+b"
        answer = "b+a"
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, params)
        for keyword in reserved_keywords:
            assert "`" + keyword + "`" in str(e.value)

    def test_no_reserved_keywords_in_old_format_input_symbol_alternatives(self):
        reserved_keywords = ["response", "answer"]
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        input_symbols = []
        labels = list('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ')
        label_index = 0
        for keyword in reserved_keywords:
            input_symbols.append([labels[label_index], [keyword]])
            label_index += 1
        params.update({"input_symbols": input_symbols})
        response = "a+b"
        answer = "b+a"
        with pytest.raises(Exception) as e:
            evaluation_function(response, answer, params)
        for keyword in reserved_keywords:
            assert "`" + keyword + "`" in str(e.value)

    @pytest.mark.parametrize(
        "response, answer, criteria, value, feedback_tags, additional_params",
        [
            ("a+b", "b+a", "answer=response", True, ["answer=response_TRUE"], {}),
            ("a+b", "b+a", "answer-response=0", True, ["answer-response=0_TRUE"], {}),
            ("a+b", "b+a", "answer/response=1", True, ["answer/response=1_TRUE"], {}),
            ("a+b", "b+a", "answer=response, answer-response=0, answer/response=1", True, ["answer=response_TRUE", "answer-response=0_TRUE", "answer/response=1_TRUE"], {}),
            ("2a", "a", "response/answer=2", True, ["response/answer=2_TRUE"], {}),
            ("2a", "a", "2*answer = response", True, ["2*answer = response_TRUE"], {}),
            ("2a", "a", "answer = response/2", True, ["answer = response/2_TRUE"], {}),
            ("2a", "a", "response/answer=2, 2*answer = response, answer = response/2", True, ["response/answer=2_TRUE", "2*answer = response_TRUE", "answer = response/2_TRUE"], {}),
            ("-a", "a", "answer=-response", True, ["answer=-response_TRUE"], {}),
            ("-a", "a", "answer+response=0", True, ["answer+response=0_TRUE"], {}),
            ("-a", "a", "answer/response=-1", True, ["answer/response=-1_TRUE"], {}),
            ("-a", "a", "answer=-response, answer+response=0, answer/response=-1", True, ["answer=-response_TRUE", "answer+response=0_TRUE", "answer/response=-1_TRUE"], {}),
            ("1", "1", "response^3-6*response^2+11*response-6=0", True, [], {}),
            ("2", "1", "response^3-6*response^2+11*response-6=0", True, [], {}),
            ("3", "1", "response^3-6*response^2+11*response-6=0", True, [], {}),
            ("4", "1", "response^3-6*response^2+11*response-6=0", False, [], {}),
            ("sin(x)+2", "sin(x)", "Derivative(response,x)=cos(x)", True, [], {}),
            ("sin(x)+2", "sin(x)", "diff(response,x)=cos(x)", True, [], {}),
            ("exp(lambda*x)/(1+exp(lambda*x))", "c*exp(lambda*x)/(1+c*exp(lambda*x))", "diff(response,x)=lambda*response*(1-response)", True, [], {}),
            ("5*exp(lambda*x)/(1+5*exp(lambda*x))", "c*exp(lambda*x)/(1+c*exp(lambda*x))", "diff(response,x)=lambda*response*(1-response)", True, [], {}),
            ("6*exp(lambda*x)/(1+7*exp(lambda*x))", "c*exp(lambda*x)/(1+c*exp(lambda*x))", "diff(response,x)=lambda*response*(1-response)", False, [], {}),
            ("c*exp(lambda*x)/(1+c*exp(lambda*x))", "c*exp(lambda*x)/(1+c*exp(lambda*x))", "diff(response,x)=lambda*response*(1-response)", True, [], {}),
            ("-A/r^2*cos(omega*t-k*r)+k*A/r*sin(omega*t-k*r)", "(-A/(r**2))*exp(i*(omega*t-k*r))*(1+i*k*r)", "re(response)=re(answer)", True, [],
                {
                    "complexNumbers": True,
                    "symbol_assumptions": "('k','real') ('r','real') ('omega','real') ('t','real') ('A','real')",
                    'symbols': {
                        'r': {'aliases': ['R'], 'latex': r'\(r\)'},
                        'A': {'aliases': ['a'], 'latex': r'\(A\)'},
                        'omega': {'aliases': ['OMEGA', 'Omega'], 'latex': r'\(\omega\)'},
                        'k': {'aliases': ['K'], 'latex': r'\(k\)'},
                        't': {'aliases': ['T'], 'latex': r'\(t\)'},
                        'I': {'aliases': ['i'], 'latex': r'\(i\)'},
                    }
                }),
            ("-A/r^2*(cos(omega*t-kr)+I*sin(omega*t-kr))*(1+Ikr)", "(-A/(r**2))*exp(I*(omega*t-k*r))*(1+I*k*r)", "re(response)=re(answer)", True, [],
                {
                    "complexNumbers": True,
                    "symbol_assumptions": "('k','real') ('r','real') ('omega','real') ('t','real') ('A','real')",
                    'symbols': {
                        'r': {'aliases': ['R'], 'latex': r'\(r\)'},
                        'A': {'aliases': ['a'], 'latex': r'\(A\)'},
                        'omega': {'aliases': ['OMEGA', 'Omega'], 'latex': r'\(\omega\)'},
                        'k': {'aliases': ['K'], 'latex': r'\(k\)'},
                        't': {'aliases': ['T'], 'latex': r'\(t\)'},
                        'I': {'aliases': ['i'], 'latex': r'\(i\)'},
                    }
                }),
            ("3", "x+1", "response=answer where x=2", True, ["response=answer where x=2_TRUE"], {}),
            ("1", "x+1", "response=answer where x=2", False, ["response=answer where x=2_ONE_ADDITION_TO_SUBTRACTION", "response=answer where x=2_RESPONSE_CANDIDATES_ONE_ADDITION_TO_SUBTRACTION"], {}),
            ("5/3", "x/y+1", "response=answer where x=2; y=3", True, ["response=answer where x=2; y=3_TRUE"], {}),
            ("7", "x/y+1", "response=answer where x=2; y=3", False, ["response=answer where x=2; y=3_ONE_EXPONENT_FLIP"], {}),
            ("-1/3", "x/y+1", "response=answer where x=2; y=3", False, ["response=answer where x=2; y=3_ONE_ADDITION_TO_SUBTRACTION"], {}),
            ("13", "x+y*z-1", "response=answer where x=2; y=3; z=4", True, [], {}),
            ("34", "Ta*(1+(gamma-1)/2*M**2)", "response=answer where Ta=2; gamma=3; M=4", True, ["response=answer where Ta=2; gamma=3; M=4_TRUE"],
                {
                    'symbols': {
                        'Ta': {'aliases': [], 'latex': r'\(T_a\)'},
                        'gamma': {'aliases': [''], 'latex': r'\(\gamma\)'},
                        'M': {'aliases': [], 'latex': r'\(M\)'},
                    }
                }),
            ("162/37", "(T0b-T0d)/(QR/cp-T0b)", "response=answer where T0d = 34; Ta=2; gamma=3; M=4; QR=5; cp=6; T0b=7", True, ["response=answer where T0d = 34; Ta=2; gamma=3; M=4; QR=5; cp=6; T0b=7_TRUE"],
                {
                    'symbols': {
                        'Ta': {'aliases': [], 'latex': r'\(T_a\)'},
                        'gamma': {'aliases': [], 'latex': r'\(\gamma\)'},
                        'T0b': {'aliases': [], 'latex': r'\(T_{0b}\)'},
                        'T0d': {'aliases': [], 'latex': r'\(T_{0d}\)'},
                        'QR': {'aliases': [], 'latex': r'\(Q_R\)'},
                        'cp': {'aliases': [], 'latex': r'\(c_p\)'},
                    }
                }),
            ("162/37", "(T0b-T0d)/(QR/cp-T0b)", "response=answer where T0d=Ta*(1+(gamma-1)/2*M^2); Ta=2; gamma=3; M=4; QR=5; cp=6; T0b=7", True, ["response=answer where T0d=Ta*(1+( gamma-1)/2*M^2); Ta=2; gamma=3; M=4; QR=5; cp=6; T0b=7_TRUE"],
                {
                    'symbols': {
                        'Ta': {'aliases': [], 'latex': r'\(T_a\)'},
                        'gamma': {'aliases': [''], 'latex': r'\(\gamma\)'},
                        'T0b': {'aliases': [], 'latex': r'\(T_{0b}\)'},
                        'T0d': {'aliases': [], 'latex': r'\(T_{0d}\)'},
                        'QR': {'aliases': [], 'latex': r'\(Q_R\)'},
                        'cp': {'aliases': [], 'latex': r'\(c_p\)'},
                    }
                }),
            ("log(2)/2+I*(7*pi/4)", "1-I", "im(exp(response))=im(answer), re(exp(response))=re(answer)", True, [], {'complexNumbers': True}),
            (
                "log(2)/2+I*(7*pi/4 plus_minus 2*n*pi)",
                "1-I",
                "im(exp(response))=im(answer), re(exp(response))=re(answer)",
                True,
                [],
                {
                    'symbols': {
                        'n': {'aliases': [], 'latex': r'\(n\)'},
                        'I': {'aliases': ['i', 'j'], 'latex': r'\(I\)'},
                    },
                    'complexNumbers': True,
                    'symbol_assumptions': "('n','integer')",
                }
            ),
            ("-2525", "-2525", "response = a*50 + d*51*25 where a=77; d=-5", True, [], {}),
            ("-3150", "-3150", "response = a*50 + d*50*25 where a=373/4; d=-25/4", True, [], {}),
            ("4/9", "(2/9*(3*b-2)^(3/2)-b^2/4-b)-(2/9*(3*a-2)^(3/2)-a^2/4-a)", "response = answer where a=2; b=6", True, [], {}),
            ("0", "0", "tan(response) = 0", True, [], {}),
            ("pi", "0", "tan(response) = 0", True, [], {}),
            ("-pi", "0", "tan(response) = 0", True, [], {}),
            ("2*pi", "0", "tan(response) = 0", True, [], {}),
        ]
    )
    @pytest.mark.slow
    def test_criteria_based_comparison(self, response, answer, criteria, value, feedback_tags, additional_params):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "criteria": criteria,
        }
        params.update(additional_params)
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is value
        for feedback_tag in feedback_tags:
            assert feedback_tag in result["tags"]

    @pytest.mark.parametrize(
        "response, answer, criteria, value, disabled_evaluation_nodes, expected_feedback_tags, disabled_feedback_tags, additional_params",
        [
            (
                "8",
                "x+y*z**2-1",
                "response=answer where x=4; y=3; z=2",
                False,
                ["response=answer where x=4; y=3; z=2_GET_CANDIDATES_ONE_SWAP_ADDITION_AND_MULTIPLICATION"],
                ["response=answer where x=4; y=3; z=2_ONE_SWAP_ADDITION_AND_MULTIPLICATION"],
                ["response=answer where x=4; y=3; z=2_RESPONSE_CANDIDATES_ONE_SWAP_ADDITION_AND_MULTIPLICATION"],
                {}
            ),
        ]
    )
    def test_disabled_evaluation_nodes(self, response, answer, criteria, value, disabled_evaluation_nodes, expected_feedback_tags, disabled_feedback_tags, additional_params):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "criteria": criteria,
            "disabled_evaluation_nodes": disabled_evaluation_nodes
        }
        params.update(additional_params)
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is value
        for feedback_tag in expected_feedback_tags:
            assert feedback_tag in result["tags"]
        for feedback_tag in disabled_feedback_tags:
            assert feedback_tag not in result["tags"]

    @pytest.mark.parametrize(
        "response, answer, criteria, value, feedback_tags, additional_params",
        [
            (
                "2",
                "2",
                "response=answer",
                True,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "answer_WRITTEN_AS_NUMBER",
                    "response written as answer_TRUE",
                    "response=answer_TRUE",
                    "response=answer_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "4/2",
                "2",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "answer_WRITTEN_AS_NUMBER",
                    "response written as answer_FALSE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2+x-x",
                "2",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "answer_WRITTEN_AS_NUMBER",
                    "response written as answer_FALSE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_FALSE"
                ],
                {}
            ),
            (
                "2+2*I",
                "2+2*I",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2+2*I",
                "2+2*I",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {"I": {"aliases": ["i", "j"], "latex": r"\(i\)"}}),
            (
                "2.00+2.00*I",
                "2+2*I",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "3+3I",
                "2+2*I",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_TRUE",
                    "answer=response_FALSE",
                ],
                {}
            ),
            (
                "2(1+I)",
                "2+2*I",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_FALSE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2(1+I)",
                "2+2*I",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_FALSE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {"I": {"aliases": ["i", "j"], "latex": r"\(i\)"}}
            ),
            (
                "2I+2",
                "2+2*I",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_FALSE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "4/2+6/3*I",
                "2+2*I",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_CARTESIAN",
                    "response written as answer_FALSE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2*e^(2*I)",
                "2*e^(2*I)",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_EXPONENTIAL",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2*E^(2*I)",
                "2*e^(2*I)",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_EXPONENTIAL",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2*exp(2*I)",
                "2*e^(2*I)",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_EXPONENTIAL",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "2*e**(2*I)",
                "2*e^(2*I)",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_EXPONENTIAL",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "e**(2*I)",
                "1*e^(2*I)",
                "answer=response",
                True,
                [
                    "answer_WRITTEN_AS_EXPONENTIAL",
                    "response written as answer_TRUE",
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                ],
                {}
            ),
            (
                "0.48+0.88*I",
                "1*e^(0.5*I)",
                "answer=response",
                False,
                [
                    "answer_WRITTEN_AS_EXPONENTIAL",
                    "response written as answer_FALSE",
                    "answer=response_FALSE",
                ],
                {}
            ),
            (
                "(x-4)^2-5",
                "(x-4)^2-5",
                "response written as answer",
                True,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x-5)^2-6",
                "(x-4)^2-5",
                "response written as answer",
                True,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x-4)^2-5",
                "(x-4)^2-5",
                "answer=response",
                True,
                [
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x-4)^2 - 5",
                "(x-4)^2-5",
                "answer=response",
                True,
                [
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "x^2-8x+11",
                "(x-4)^2-5",
                "answer=response",
                False,
                [
                    "answer=response_TRUE",
                    "answer=response_SAME_SYMBOLS_TRUE",
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_FALSE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x-3)^2-3",
                "(x-4)^2-5",
                "answer=response",
                False,
                [
                    "answer=response_FALSE",
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x+4)^2-5",
                "(x+(-4))^2-5",
                "response written as answer",
                True,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x-4)^2+5",
                "(x-4)^2+(-5)",
                "response written as answer",
                True,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(x+4)^2+5",
                "(x+(-4))^2+(-5)",
                "response written as answer",
                True,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            # Regression test: "response written as answer" used to raise
            # `re.error: unbalanced parenthesis` whenever the last number in
            # `answer` was not immediately followed by more digits, e.g. a
            # trailing closing bracket, since the tail of the string after the
            # final matched number was not escaped/wrapped before being
            # inserted into the generated regex pattern.
            (
                "(2x-5)(3x+2)",
                "(2x-5)(3x+2)",
                "response = answer, response written as answer",
                True,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response = answer_TRUE",
                    "response = answer_SAME_SYMBOLS_TRUE",
                    "response written as answer_TRUE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "(3x+2)(2x-5)",
                "(2x-5)(3x+2)",
                "response = answer, response written as answer",
                False,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response = answer_TRUE",
                    "response = answer_SAME_SYMBOLS_TRUE",
                    "response written as answer_FALSE"
                ],
                {"detailed_feedback": True}
            ),
            (
                "3x^2-11x-10",
                "(2x-5)(3x+2)",
                "response = answer, response written as answer",
                False,
                [
                    "answer_WRITTEN_AS_UNKNOWN",
                    "response = answer_FALSE",
                    "response written as answer_FALSE"
                ],
                {"detailed_feedback": True}
            ),
        ]
    )
    def test_syntactical_comparison(self, response, answer, criteria, value, feedback_tags, additional_params):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "syntactical_comparison": True,
            "criteria": criteria,
        }
        params.update(additional_params)
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is value
        assert set(feedback_tags) == set(result["tags"])

    @pytest.mark.parametrize(
        "response, answer, criteria, value, feedback_tags, additional_params",
        [
            (
                "14",
                "a+b*c",
                "response=answer where a=2; b=3; c=4",
                True,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a\)'},
                        'b': {'aliases': [''], 'latex': r'\(b)'},
                        'c': {'aliases': [], 'latex': r'\(c)'},
                    },
                    'atol': 1,
                    'rtol': 0,
                }
            ),
            (
                "2/3",
                "a/b",
                "response=answer where a=2; b=3",
                True,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a)'},
                        'b': {'aliases': [], 'latex': r'\(b)'},
                    },
                    'rtol': 0.1,
                    'atol': 0.1,
                }
            ),
            (
                "0.6667",
                "a/b",
                "response=answer where a=2; b=3",
                True,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a)'},
                        'b': {'aliases': [], 'latex': r'\(b)'},
                    },
                    'rtol': 0.1,
                    'atol': 0,
                }
            ),
            (
                "0.1667",
                "a/b",
                "response=answer where a=1; b=6",
                True,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a)'},
                        'b': {'aliases': [], 'latex': r'\(b)'},
                    },
                    'rtol': 0,
                    'atol': 0.1,
                }
            ),
            (
                "1.41",
                "sqrt(a)",
                "response=answer where a=2",
                True,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a)'},
                    },
                    'rtol': 0,
                    'atol': 0.1,
                }
            ),
            (
                "2",
                "(a/b)^c",
                "response=answer where a=7; b=5; c=1.4",
                False,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a)'},
                        'b': {'aliases': [], 'latex': r'\(b)'},
                        'c': {'aliases': [], 'latex': r'\(c)'},
                    },
                    'rtol': 0.01,
                    'atol': 0,
                }
            ),
            (
                "1.6017",
                "(a/b)^c",
                "response=answer where a=7; b=5; c=1.4",
                True,
                [],
                {
                    'symbols': {
                        'a': {'aliases': [], 'latex': r'\(a)'},
                        'b': {'aliases': [], 'latex': r'\(b)'},
                        'c': {'aliases': [], 'latex': r'\(c)'},
                    },
                    'rtol': 0.01,
                    'atol': 0,
                }
            ),
            (  # Exactly the same coefficients
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)=diff(answer,x,2) where x=0, diff(response,x,3)=diff(answer,x,3) where x=0",
                True,
                [],
                {
                    'rtol': 0.005,
                    'atol': 0,
                }
            ),
            (  # One less significant digit in response
                "0.0236x^3-0.285x^2+1.38x-1.12",
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)=diff(answer,x,2) where x=0, diff(response,x,3)=diff(answer,x,3) where x=0",
                True,
                [],
                {
                    'rtol': 0.005,
                    'atol': 0,
                }
            ),
            (  # Near lower bound for all coefficients
                "0.02355x^3-0.2845x^2+1.377x-1.117",
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)=diff(answer,x,2) where x=0, diff(response,x,3)=diff(answer,x,3) where x=0",
                True,
                [],
                {
                    'rtol': 0.005,
                    'atol': 0,
                }
            ),
            (  # Near upper bound for all coefficients
                "0.023649x^3-0.2849x^2+1.3849x-1.1249",
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)=diff(answer,x,2) where x=0, diff(response,x,3)=diff(answer,x,3) where x=0",
                True,
                [],
                {
                    'rtol': 0.005,
                    'atol': 0,
                }
            ),
            (  # Slightly below lower bound for all coefficients
                "0.02352x^3-0.2831x^2+1.376x-1.1163",
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)=diff(answer,x,2) where x=0, diff(response,x,3)=diff(answer,x,3) where x=0",
                False,
                [],
                {
                    'rtol': 0.005,
                    'atol': 0,
                }
            ),
            (  # Slightly above upper bound for all coefficients
                "0.023652x^3-0.2861x^2+1.390x-1.128",
                "0.02364x^3-0.2846x^2+1.383x-1.122",
                "response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)/2=diff(answer,x,2)/2 where x=0, diff(response,x,3)/6=diff(answer,x,3)/6 where x=0",
                False,
                [],
                {
                    'rtol': 0.005,
                    'atol': 0,
                }
            ),
            (
                "-10225",
                "-2525",
                "response = a*50 + d*51*25 where a=77; d=-5",
                False,
                [
                    "response = a*50 + d*51*25 where a=77; d=-5_ONE_ADDITION_TO_SUBTRACTION",
                    'response = a*50 + d*51*25 where a=77; d=-5_RESPONSE_CANDIDATES_ONE_ADDITION_TO_SUBTRACTION',
                    "response = a*50 + d*51*25 where a=77; d=-5_FALSE"
                ],
                {'detailed_feedback': True}
            ),
        ]
    )
    @pytest.mark.slow
    def test_criteria_where_numerical_comparison(self, response, answer, criteria, value, feedback_tags, additional_params):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "criteria": criteria,
        }
        params.update(additional_params)
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is value
        for feedback_tag in feedback_tags:
            assert feedback_tag in result["tags"]

    @pytest.mark.parametrize(
        "response, answer, criteria, value",
        [
            ("1", "2", "response > answer", False),
            ("2", "2", "response > answer", False),
            ("3", "2", "response > answer", True),
            ("1", "2", "response >= answer", False),
            ("2", "2", "response >= answer", True),
            ("3", "2", "response >= answer", True),
            ("1", "2", "response < answer", True),
            ("2", "2", "response < answer", False),
            ("3", "2", "response < answer", False),
            ("1", "2", "response <= answer", True),
            ("2", "2", "response <= answer", True),
            ("3", "2", "response <= answer", False),
            ("5", "9", "response > 3", True),
        ]
    )
    def test_criteria_order_comparison(self, response, answer, criteria, value):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "criteria": criteria,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "criteria, value",
        [
            ("response contains c", False),
            ("response contains a", True),
            ("response contains x", True),
            ("response contains pi", True),
            ("response contains 23", True),
            ("response contains 3", False),
            ("response contains answer", True),
        ]
    )
    def test_contains_symbol(self, criteria, value):
        response = "a+23+pi+sin(x)+y"
        answer = "y"
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "criteria": criteria,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "response, answer, value",
        [
            ("summation(2*k - 1, (k, 1, n))",          "summation(2*k - 1, (k, 1, n))",    True),
            ("sum(2*k - 1, (k, 1, n))",                "summation(2*k - 1, (k, 1, n))",    True),
            ("summation(2*i - 1, (i, 1, n))",          "summation(2*k - 1, (k, 1, n))",    True),
            ("summation(2*k + 1, (k, 1, n))",          "summation(2*k - 1, (k, 1, n))",    False),
            ("1 + summation(2*k + 1, (k, 1, n-1))",    "summation(2*k - 1, (k, 1, n))",    True),
            ("1 + sum(2*k + 1, (k, 1, n-1))",          "summation(2*k - 1, (k, 1, n))",    True),
            ("1 + summation(2*m + 1, (m, 1, n-1))",    "summation(2*k - 1, (k, 1, n))",    True),
            ("1 + summation(2*i + 1, (i, 1, n-1))",    "summation(2*k - 1, (k, 1, n))",    True),
            ("summation(2*(k + 1) - 3, (k, 1, n))",    "summation(2*k - 1, (k, 1, n))",    True),
            ("summation(2*(k + 1) - 1, (k, 0, n-1))",  "summation(2*k - 1, (k, 1, n))",    True),
            ("summation(2*k + 199, (k, -99, n-100))",  "summation(2*k - 1, (k, 1, n))",    True),
            ("1/(1 + summation(2*k + 1, (k, 1, oo)))", "1/summation(2*k - 1, (k, 1, oo))", True),
        ]
    )
    def test_sum_in_answer(self, response, answer, value):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "response, answer, value",
        [
            ("3!", "factorial(3)", True),
            ("(n+1)!", "factorial(n+1)", True),
            ("n!", "factorial(n)", True),
            ("a!=b", "factorial(3)", False),
            ("2*n!", "2*factorial(n)", True),
            ("3!", "3!", True),
            ("3*sin(n)!", "3*factorial(sin(n))", True)
        ]
    )
    def test_exclamation_mark_for_factorial(self, response, answer, value):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    @pytest.mark.parametrize(
        "response, answer, value",
        [
            ("3!!", "factorial2(3)", True),
            ("(n+1)!!", "factorial2(n+1)", True),
            ("n!!", "factorial2(n)", True),
            ("a!=b", "factorial2(3)", False),
            ("2*n!!", "2*factorial2(n)", True),
            ("3!!", "3!!", True),
        ]
    )
    def test_double_exclamation_mark_for_factorial(self, response, answer, value):
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is value

    def test_warning_for_triple_factorial(self):
        answer = '2^4!'
        response = '2^4!!!'
        params = {'strict_syntax': False}
        result = evaluation_function(response, answer, params, include_test_data=True)
        assert result["is_correct"] is False
        assert "NOTATION_WARNING_TRIPLE_FACTORIAL" in result["tags"]

    def test_alternatives_to_input_symbols_takes_priority_over_elementary_function_alternatives(self):
        answer = "Ef*exp(x)"
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "symbols": {
                "Ef": {"aliases": ["E"], "latex": r"$E$"},
            },
        }
        response = "E*e^x"
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True
        response = "e*e^x"
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.slow
    def test_elementary_function_symbol_with_implicit_multiplication_on_both_sides(self):
        response = "momega^3 l^2/2(exp(2omegat)-exp(-2omegat))"
        answer = "m*omega^3*l^2*sinh(2*omega*t)"
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_curly_braces_used_for_grouping_in_response(self):
        response = "2 pi e^{-a |omega|}"  # {} is accepted as another way of writing () for grouping
        answer = "2 pi e^(-a|omega|)"
        params = {
            'atol': 0,
            'rtol': 0,
            'strict_syntax': False,
            'physical_quantity': False,
            'elementary_functions': True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_unexpected_equalities_in_response_that_generates_set(self):
        response = "z= plus_minus 1 + 2*i"  # plus_minus generates a set of two equalities
        answer = "2i plus_minus 1"  # plus_minus generates a set of two expressions
        params = {
            'atol': 0,
            'rtol': 0,
            'strict_syntax': False,
            'physical_quantity': False,
            'elementary_functions': True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    def test_infinity_unicode_symbol(self):
        params = {'strict_syntax': True, 'elementary_functions': True}
        result = evaluation_function('-∞', '-inf', params)
        assert result["is_correct"] is True

    def test_infinity_alias(self):
        response = "2.694"
        answer = "infinity"
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer,is_correct",
        [
            ("1/0", "x", False),
            ("zoo", "1", False),
            ("oo", "oo", True),
        ]
    )
    def test_complex_infinity(self, response, answer, is_correct):
        # Used to raise TypeError: Invalid comparison of non-real zoo (bug 10 in the bug report)
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is is_correct

    @pytest.mark.parametrize(
        "comparison_symbol,lhs,rhs,expected",
        [
            ("=", zoo, Symbol("x"), False),
            ("=", zoo, Integer(1), False),
            ("=", oo, oo, True),
            (">", zoo, Integer(1), None),
        ]
    )
    def test_do_comparison_infinite_only_evaluates_requested_comparison(self, comparison_symbol, lhs, rhs, expected):
        # The end-to-end test above only reaches this function in some runs, so check it directly
        assert do_comparison_infinite(comparison_symbol, lhs, rhs) is expected

    @pytest.mark.parametrize(
        "lhs,rhs,expected_lhs,expected_rhs",
        [
            ((1 + I)**2, Integer(1), 2 * I, Integer(1)),
            # Used to be left as written when only the right-hand side has an imaginary part (bug 3 in the bug report)
            (Integer(1), (1 + I)**2, Integer(1), 2 * I),
            ((1 + Symbol("x", real=True))**2, Integer(1), (1 + Symbol("x", real=True))**2, Integer(1)),
        ]
    )
    def test_normalise_complex(self, lhs, rhs, expected_lhs, expected_rhs):
        assert normalise_complex(lhs, rhs) == (expected_lhs, expected_rhs)

    @pytest.mark.parametrize(
        "criteria",
        [
            # Used to raise TypeError: 'ExprNode' object is not iterable (bug 6 in the bug report)
            "response = answer where x > 1",
            # Used to substitute x = 1
            "response = answer where x > 1; y = 2",
            "response = answer where y = 2; x > 1",
        ]
    )
    def test_where_criteria_with_substitution_that_is_not_an_equality(self, criteria):
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
            'criteria': criteria,
        }
        with pytest.raises(Exception, match="Cannot parse criteria: `x > 1`"):
            evaluation_function("x+y", "x+y", params)

    def test_where_criteria_with_several_substitutions(self):
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
            'criteria': 'response = answer where x = 1; y = 2; z = 3',
        }
        result = evaluation_function("x+y+z", "6", params)
        assert result["is_correct"] is True

    def test_group_values_does_not_blame_variation_with_correct_value(self):
        # A correct response takes the TRUE branch, so `evaluation_function` cannot show this; call it directly
        x, y, z = Symbol("x"), Symbol("y"), Symbol("z")
        expression = sin(x)**2 + cos(x)**2 + y * z
        variation_groups = {
            "ONE_ADDITION_TO_SUBTRACTION": {
                "variations": one_addition_to_subtraction(expression),
                "summary": "",
            }
        }
        _, values_and_variations_group = _group_values(expression, variation_groups, [(z, 0)])
        # sin(x)**2+cos(x)**2-y*z only equals the correct value after simplification,
        # and used to be tagged ONE_ADDITION_TO_SUBTRACTION (bug 11 in the bug report)
        assert values_and_variations_group["1"] == {"UNKNOWN"}
        assert values_and_variations_group["cos(2*x)"] == {"ONE_ADDITION_TO_SUBTRACTION"}
        assert values_and_variations_group["-cos(2*x)"] == {"ONE_ADDITION_TO_SUBTRACTION"}

    @pytest.mark.parametrize(
        "expression,expected",
        [
            # Used to give 2*a*b - a - b twice (bug 4 in the bug report)
            ("a*b", ["a + b"]),
            ("a*b + c", ["a*b*c", "a + b + c"]),
            ("2*a", ["a + 2"]),
        ]
    )
    def test_one_swap_addition_and_multiplication(self, expression, expected):
        variations = one_swap_addition_and_multiplication(parse_expr(expression))
        assert sorted(str(v) for v in variations) == sorted(expected)

    @pytest.mark.parametrize(
        "expression,expected",
        [
            # Used to give every variation twice (found while fixing bug 4 in the bug report)
            ("x**2", ["x**(-2)"]),
            ("x**2 + y**3", ["y**3 + x**(-2)", "x**2 + y**(-3)"]),
        ]
    )
    def test_one_exponent_flip(self, expression, expected):
        variations = one_exponent_flip(parse_expr(expression))
        assert sorted(str(v) for v in variations) == sorted(expected)

    def test_identify_reason_swap_multiplication_to_addition(self):
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
            'criteria': 'response = answer where a = 2; b = 3',
        }
        result = evaluation_function("a+b", "a*b", params)
        assert result["is_correct"] is False
        assert "response = answer where a = 2; b = 3_ONE_SWAP_ADDITION_AND_MULTIPLICATION" in result["tags"]

    @pytest.mark.parametrize(
        "alias,tolerance",
        [
            ("relative_tolerance", 0.1),
            ("absolute_tolerance", 0.1),
        ]
    )
    def test_tolerance_aliases_do_not_change_params(self, alias, tolerance):
        params = {alias: tolerance}
        assert evaluation_function("1.05", "1", params)["is_correct"] is True
        # Used to add rtol/atol to the caller's params (bug 7 in the bug report)
        assert params == {alias: tolerance}
        # so a reused dict still applied the tolerance after the alias was removed
        del params[alias]
        assert evaluation_function("1.05", "1", params)["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer,tolerances,is_correct",
        [
            # Both tolerances used to have to pass separately (bug 9 in the bug report),
            # now they combine as in numpy.isclose: |answer - response| <= atol + rtol*|answer|
            ("1.55", "1", {"rtol": 0.1, "atol": 0.5}, True),
            ("1.65", "1", {"rtol": 0.1, "atol": 0.5}, False),
            # A difference equal to the tolerance used to be rejected
            ("1.5", "1", {"atol": 0.5}, True),
            # Symbols that cancel in (answer - response)/answer are compared with rtol, also when atol is set
            ("1.05*rho*L**3", "rho*L**3", {"rtol": 0.1}, True),
            ("1.05*rho*L**3", "rho*L**3", {"rtol": 0.1, "atol": 0.01}, True),
            ("1.2*rho*L**3", "rho*L**3", {"rtol": 0.1, "atol": 0.01}, False),
        ]
    )
    def test_numerical_tolerances(self, response, answer, tolerances, is_correct):
        params = {'strict_syntax': False, 'elementary_functions': True, **tolerances}
        assert evaluation_function(response, answer, params)["is_correct"] is is_correct

    @pytest.mark.parametrize(
        "res,ans,rtol,atol,expected",
        [
            (Float(1.55), Integer(1), 0.1, 0.5, True),
            (Float(1.65), Integer(1), 0.1, 0.5, False),
            (Integer(0), Integer(0), 0.1, 0, True),
            (Float(0.1), Integer(0), 0.1, 0, False),
            # Values that cannot be converted to float are not within tolerance
            (I, Integer(1), 0.1, 0.5, False),
            (Symbol('x'), Symbol('y'), 0.1, 0.5, False),
        ]
    )
    def test_values_within_tolerance(self, res, ans, rtol, atol, expected):
        assert values_within_tolerance(res, ans, rtol, atol) is expected

    def test_feedback_follows_criteria_order(self):
        # The order used to depend on memory addresses (bug 13 in the bug report), so check several runs
        params = {
            'strict_syntax': False,
            'elementary_functions': True,
            'criteria': 'response < answer, response contains y',
        }
        for _ in range(10):
            result = evaluation_function("x+2", "x+1", params)
            assert result["feedback"] == "response < answer is false.<br>response contains y is false."

    def test_equality_expression_mismatch_with_custom_criteria(self):
        response = "x-0.883x^2=0.251X^3"
        answer = "0.4842x-0.1163x^3"
        params = {
            'atol': 0,
            'rtol': 0.03,
            'criteria': 'response=answer where x=0, diff(response,x)=diff(answer,x) where x=0, diff(response,x,2)=diff(answer,x,2) where x=0, diff(response,x,3)=diff(answer,x,3) where x=0',
            'strict_syntax': False,
            'physical_quantity': False,
            'elementary_functions': True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "criteria",
        [
            "response=answer,",
            "response=answer,, response-answer=0",
        ]
    )
    def test_malformed_criteria_list_cannot_be_parsed(self, criteria):
        params = {
            "criteria": criteria,
            "strict_syntax": False,
            "elementary_functions": True,
        }
        with pytest.raises(Exception) as e:
            evaluation_function("x+1", "1+x", params)
        assert "Cannot parse criteria" in str(e.value)

    def test_input_symbols_takes_priority_when_containing_elementary_function_names_as_substring(self):
        response = "Vmax - Vmaxe^-(t/tau)"
        answer = "Vmax*(1-exp(-t/tau))"
        params = {
            "atol": 0,
            "rtol": 0,
            "strict_syntax": False,
            "elementary_functions": True,
            "physical_quantity": False,
            "symbols": {
                "Vmax": {"aliases": ["V_max"], "latex": r"$V_{max}$"},
                "RS": {"aliases": ["R_S", "rs"], "latex": r"$R_S$"},
                "RF": {"aliases": ["R_F", "rf"], "latex": r"$R_f$"},
                "tau": {"aliases": [], "latex": r"$\tau$"},
            },
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_equality_with_both_sides_equal_in_response(self):
        response = "(1/3)^(1/4)= (1/3)^(1/4)"
        answer = "Vbar=(1/3)^(1/4)"
        params = {
            'atol': 0,
            'rtol': 0,
            'strict_syntax': False,
            'elementary_functions': True,
            'symbols': {
                'LtDmax': {'aliases': [''], 'latex': '$(L/D)_{max}$'},
                'etap': {'aliases': [''], 'latex': '$\\eta_p$'},
                'sigma': {'aliases': [''], 'latex': '$\\sigma$'},
                'Vbar': {'aliases': [''], 'latex': '$\\overline{V}$'},
                'Pbar': {'aliases': [''], 'latex': '$\\overline{P}$'},
            },
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize("response", ["8<9", "x<8", "8>=8", "8<5"])
    def test_inequality_response_is_incorrect(self, response):
        answer = "8"
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
            "relative_tolerance": 0.0005,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    def test_integral(self):
        response = "6y"
        answer = "int(3*x*y, (x, 0, 2))"
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_abstract_integral(self):
        response = "int(f(x)+g(x), (x, a, b))"
        answer = "int(g(x)+f(x), (x, a, b))"
        params = {
            "strict_syntax": False,
            "elementary_functions": True,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize("unicode_char,letter_name", [
        ("Α", "Alpha"), ("α", "alpha"), ("Β", "Beta"), ("β", "beta"),
        ("Γ", "Gamma"), ("γ", "gamma"), ("Δ", "Delta"), ("δ", "delta"),
        ("Ε", "Epsilon"), ("ε", "epsilon"), ("Ζ", "Zeta"), ("ζ", "zeta"),
        ("Η", "Eta"), ("η", "eta"), ("Θ", "Theta"), ("θ", "theta"),
        ("Ι", "Iota"), ("ι", "iota"), ("Κ", "Kappa"), ("κ", "kappa"),
        ("Λ", "Lambda"), ("λ", "lambda"),
        ("Μ", "Mu"), ("μ", "mu"), ("Ν", "Nu"), ("ν", "nu"),
        ("Ξ", "Xi"), ("ξ", "xi"), ("Ο", "Omicron"), ("ο", "omicron"),
        ("Π", "Pi"), ("π", "pi"), ("Ρ", "Rho"), ("ρ", "rho"),
        ("Σ", "Sigma"), ("σ", "sigma"), ("Τ", "Tau"), ("τ", "tau"),
        ("Υ", "Upsilon"), ("υ", "upsilon"), ("Φ", "Phi"), ("φ", "phi"),
        ("Χ", "Chi"), ("χ", "chi"), ("Ψ", "Psi"), ("ψ", "psi"),
        ("Ω", "Omega"), ("ω", "omega")
    ])
    def test_greek_unicode_letters(self, unicode_char, letter_name):
        response = unicode_char
        answer = letter_name
        params = {
            "strict_syntax": False,
            "elementary_functions": False,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize("unicode_expr,letter_expr", [
        # Basic expressions with common variables
        ("α + β", "alpha + beta"),
        ("2μ + 3", "2*mu + 3"),
        ("π*r^2", "pi*r^2"),
        ("θ/2", "theta/2"),
        ("σ^2", "sigma^2"),

        # Chi vs X confusion tests (CRITICAL)
        ("χ + x", "chi + x"),
        ("Χ + X", "Chi + X"),
        ("χ*x", "chi*x"),
        ("x^2 + χ", "x^2 + chi"),
        ("χ^2 + x^2", "chi^2 + x^2"),

        # Xi vs X confusion tests
        ("ξ + x", "xi + x"),
        ("Ξ*X", "Xi*X"),

        # Rho vs P confusion tests
        ("ρ + p", "rho + p"),
        ("Ρ*P", "Rho*P"),

        # Nu vs V confusion tests
        ("ν + v", "nu + v"),
        ("Ν*V", "Nu*V"),

        # Omicron vs O confusion tests
        ("ο + o", "omicron + o"),
        ("Ο*O", "Omicron*O"),

        # Multiple Greek letters with Latin variables
        ("α*x + β*y", "alpha*x + beta*y"),
        ("μ*σ^2 + ν", "mu*sigma^2 + nu"),
        ("γ*t + δ*s", "gamma*t + delta*s"),
        ("Λ*x + μ*y + ν*z", "Lambda*x + mu*y + nu*z"),
        ("λ*x + μ*y + ν*z", "lambda*x + mu*y + nu*z"),

        # Complex expressions
        ("sin(θ) + cos(φ)", "sin(theta) + cos(phi)"),
        ("e^(iπ)", "e^(i*pi)"),

        # Edge cases with similar-looking letters
        ("ω*t + φ", "omega*t + phi"),
        ("Ψ(x) + ψ(y)", "Psi(x) + psi(y)"),
        ("Δx/Δt", "Delta*x/Delta*t"),
        ("ε_0*μ_0", "epsilon_0*mu_0"),
    ])
    def test_greek_letters_in_expressions(self, unicode_expr, letter_expr):
        response = unicode_expr
        answer = letter_expr
        params = {
            "strict_syntax": False,
            "elementary_functions": False,
        }
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    vector_symbols = {
        "i": {"aliases": [], "latex": r"\(\mathbf{i}\)"},
        "j": {"aliases": [], "latex": r"\(\mathbf{j}\)"},
        "k": {"aliases": [], "latex": r"\(\mathbf{k}\)"},
    }

    @pytest.mark.parametrize("symbols", [None, vector_symbols])
    @pytest.mark.parametrize(
        "response,answer",
        generate_input_variations(response="3*i+2*j+6*k", answer="3*i+2*j+6*k")
    )
    def test_number_followed_by_j_is_multiplication(self, response, answer, symbols):
        # Python reads `2j` as a complex literal, it should be read as `2*j` here
        params = {"strict_syntax": False, "elementary_functions": True}
        if symbols is not None:
            params["symbols"] = symbols
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize("symbols", [None, vector_symbols])
    @pytest.mark.parametrize(
        "response,answer",
        [
            ("3i+2j+5k", "3*i+2*j+6*k"),
            ("3i+2j+6k", "3*i+2*I+6*k"),
            ("2j", "2*I"),
            ("x_2j", "x_2*j"),  # `x_2j` is a single symbol
        ]
    )
    def test_number_followed_by_j_is_multiplication_incorrect(self, response, answer, symbols):
        params = {"strict_syntax": False, "elementary_functions": True}
        if symbols is not None:
            params["symbols"] = symbols
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is False

    @pytest.mark.parametrize(
        "response,answer",
        [
            ("2.5j", "2.5*j"),
            ("2J", "2*J"),
            ("2.5J+x", "x+2.5*J"),
            (".5j", "j/2"),
            ("sin(2j)", "sin(2*j)"),
            ("3*i+2*j", "3i+2j"),
            ("x2j", "x2*j"),
            ("abc2j", "abc2*j"),
        ]
    )
    def test_number_followed_by_j_variations(self, response, answer):
        params = {"strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is True

    def test_number_followed_by_j_in_identifier_with_symbols(self):
        # `x2j` is a name, its digits are not a number followed by `j`
        params = {
            "strict_syntax": False,
            "symbols": {"x2j": {"aliases": [], "latex": r"\(x_{2j}\)"}},
        }
        assert evaluation_function("3x2j", "3*x2j", params)["is_correct"] is True
        assert evaluation_function("3x2j", "3*x2*j", params)["is_correct"] is False

    @pytest.mark.parametrize("response", ["2j", "2J", "2*I"])
    def test_number_followed_by_j_with_complex_numbers(self, response):
        # With `complexNumbers` a number followed by `j` is still the imaginary number
        params = {"complexNumbers": True, "strict_syntax": False, "elementary_functions": True}
        result = evaluation_function(response, "2*I", params)
        assert result["is_correct"] is True
        assert evaluation_function(response, "2*j", params)["is_correct"] is False

    @pytest.mark.parametrize("response", ["2j", "2J", "3i+2j+6k"])
    def test_number_followed_by_j_with_strict_syntax(self, response):
        # With strict syntax a number followed by `j` is rejected, like `2i`
        params = {"strict_syntax": True, "elementary_functions": True}
        for answer in ["2*j", "2*J", "3*i+2*j+6*k", "2*I"]:
            assert evaluation_function(response, answer, params)["is_correct"] is False
        assert evaluation_function("2i", "2*i", params)["is_correct"] is False


class TestSigFigs:

    @pytest.mark.parametrize(
        "description,response,answer,sig_figs,outcome",
        [
            ("Correct value and precision", "3.14", "3.14159", 3, True),
            ("Wrong value", "3.15", "3.14159", 3, False),
            ("Numerically equal but too many digits written", "3.14159", "3.14159", 3, False),
            ("Numerically equal but too few digits written", "3.1", "3.10", 3, False),
            ("Negative numbers", "-3.14", "-3.14159", 3, True),
            ("Zero answer bypasses precision check", "0", "0", 3, True),
            ("Trailing decimal zeros are significant", "92.00", "92", 4, True),
            ("Leading zeros are not significant", "0.0032", "0.0032", 2, True),
            ("Whole number trailing zeros are not significant", "540", "540", 2, True),
            ("Whole number, wrong sig fig count", "540", "540", 3, False),
            ("Scientific notation", "5.02e4", "50200", 3, True),
            ("Non-numeric response", "two", "3.14159", 3, False),
            ("Response with a symbol is rejected", "3.14*x", "3.14159", 3, False),
        ]
    )
    def test_sig_figs(self, description, response, answer, sig_figs, outcome):
        params = {"strict_syntax": False, "sig_figs": sig_figs}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    def test_significant_figures_alias(self):
        params = {"strict_syntax": False, "significant_figures": 3}
        result = evaluation_function("3.14", "3.14159", params)
        assert result["is_correct"] is True

    def test_sig_figs_mutually_exclusive_with_atol(self):
        params = {"strict_syntax": False, "sig_figs": 3, "atol": 0.1}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)

    def test_sig_figs_mutually_exclusive_with_rtol(self):
        params = {"strict_syntax": False, "significant_figures": 3, "relative_tolerance": 0.1}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)

    @pytest.mark.parametrize("sig_figs", [0, -1, 3.5, True])
    def test_sig_figs_invalid_value_raises(self, sig_figs):
        params = {"strict_syntax": False, "sig_figs": sig_figs}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)


class TestSigFigsTolerance:

    @pytest.mark.parametrize(
        "description,response,answer,sig_figs_tol,outcome",
        [
            ("Within tolerance", "3.1416", "3.14159", 3, True),
            ("Within tolerance, fewer digits", "3.14", "3.14159", 3, True),
            ("Exact response", "3.14159", "3.14159", 3, True),
            ("Written precision is not checked", "3.14000", "3.14159", 3, True),
            ("Too few digits, outside tolerance", "3.1", "3.14159", 3, False),
            ("Wrong value", "3.2", "3.14159", 3, False),
            ("Tighter tolerance rejects rounded value", "3.14", "3.14159", 5, False),
            ("Negative numbers", "-3.1416", "-3.14159", 3, True),
            ("Non-numeric response", "two", "3.14159", 3, False),
        ]
    )
    def test_sig_figs_tolerance(self, description, response, answer, sig_figs_tol, outcome):
        params = {"strict_syntax": False, "significant_figures_tolerance": sig_figs_tol}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    def test_sig_figs_tol_alias(self):
        params = {"strict_syntax": False, "sig_figs_tol": 3}
        result = evaluation_function("3.14", "3.14159", params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize("conflicting", [{"atol": 0.1}, {"rtol": 0.1}, {"significant_figures": 3}])
    def test_sig_figs_tolerance_mutually_exclusive(self, conflicting):
        params = {"strict_syntax": False, "significant_figures_tolerance": 3, **conflicting}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)

    @pytest.mark.parametrize("sig_figs_tol", [0, -1, 3.5, True])
    def test_sig_figs_tolerance_invalid_value_raises(self, sig_figs_tol):
        params = {"strict_syntax": False, "significant_figures_tolerance": sig_figs_tol}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)


class TestDecimalPlaces:

    @pytest.mark.parametrize(
        "description,response,answer,decimal_places,outcome",
        [
            ("Correct value and precision", "3.14", "3.14159", 2, True),
            ("Wrong value", "3.15", "3.14159", 2, False),
            ("Numerically equal but too many digits written", "3.14159", "3.14159", 2, False),
            ("Numerically equal but too few digits written", "3.1", "3.10", 2, False),
            ("Negative numbers", "-3.14", "-3.14159", 2, True),
            ("Zero value, precision is still checked", "0", "0", 2, False),
            ("Zero value, written to the required precision", "0.00", "0", 2, True),
            ("Trailing decimal zeros count", "92.00", "92", 2, True),
            ("Whole number rejected when decimals required", "3", "3.14159", 2, False),
            ("decimal_places=0 requires a whole number", "3", "3.14159", 0, True),
            ("decimal_places=0 rejects a written decimal", "3.0", "3.14159", 0, False),
            ("Scientific notation", "5.02e4", "50200", 0, True),
            ("Non-numeric response", "two", "3.14159", 2, False),
            ("Response with a symbol is rejected", "3.14*x", "3.14159", 2, False),
        ]
    )
    def test_decimal_places(self, description, response, answer, decimal_places, outcome):
        params = {"strict_syntax": False, "dp": decimal_places}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    def test_decimal_places_alias(self):
        params = {"strict_syntax": False, "decimal_places": 2}
        result = evaluation_function("3.14", "3.14159", params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize(
        "conflicting", [{"atol": 0.1}, {"rtol": 0.1}, {"significant_figures": 3}, {"decimal_places_tolerance": 2}]
    )
    def test_decimal_places_mutually_exclusive(self, conflicting):
        params = {"strict_syntax": False, "decimal_places": 2, **conflicting}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)

    @pytest.mark.parametrize("decimal_places", [-1, 3.5, True])
    def test_decimal_places_invalid_value_raises(self, decimal_places):
        params = {"strict_syntax": False, "dp": decimal_places}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)


class TestDecimalPlacesTolerance:

    @pytest.mark.parametrize(
        "description,response,answer,decimal_places_tol,outcome",
        [
            ("Within tolerance", "3.1416", "3.14159", 2, True),
            ("Within tolerance, fewer digits", "3.14", "3.14159", 2, True),
            ("Exact response", "3.14159", "3.14159", 2, True),
            ("Written precision is not checked", "3.14000", "3.14159", 2, True),
            ("Too few digits, outside tolerance", "3.1", "3.14159", 2, False),
            ("Wrong value", "3.2", "3.14159", 2, False),
            ("Tighter tolerance rejects rounded value", "3.14", "3.14159", 4, False),
            ("Negative numbers", "-3.1416", "-3.14159", 2, True),
            ("Non-numeric response", "two", "3.14159", 2, False),
        ]
    )
    def test_decimal_places_tolerance(self, description, response, answer, decimal_places_tol, outcome):
        params = {"strict_syntax": False, "decimal_places_tolerance": decimal_places_tol}
        result = evaluation_function(response, answer, params)
        assert result["is_correct"] is outcome

    def test_decimal_places_tol_alias(self):
        params = {"strict_syntax": False, "dp_tol": 2}
        result = evaluation_function("3.14", "3.14159", params)
        assert result["is_correct"] is True

    @pytest.mark.parametrize("conflicting", [{"atol": 0.1}, {"rtol": 0.1}, {"significant_figures": 3}, {"decimal_places": 2}])
    def test_decimal_places_tolerance_mutually_exclusive(self, conflicting):
        params = {"strict_syntax": False, "decimal_places_tolerance": 2, **conflicting}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)

    @pytest.mark.parametrize("decimal_places_tol", [-1, 3.5, True])
    def test_decimal_places_tolerance_invalid_value_raises(self, decimal_places_tol):
        params = {"strict_syntax": False, "decimal_places_tolerance": decimal_places_tol}
        with pytest.raises(TaskConfigurationError):
            evaluation_function("3.14", "3.14159", params)
