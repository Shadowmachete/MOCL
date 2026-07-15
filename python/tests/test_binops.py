"""Arithmetic binary-operation tests (RED: feature not yet implemented).

The grammar's final datatype is ``binop := datatype [+ - * /] datatype``
(see ../../GRAMMAR.md).  Per the suite convention (see ``conftest.py``) these
docstrings describe *intended* behaviour; the valid-value cases here currently
fail because binary operations are the one grammar feature the decoder does not
implement yet -- ``a = 1 + 2,`` stops after ``1`` and raises "Missing comma".
They turn green as the feature lands.  The error cases already raise today (for
the wrong reason) and are contract guards: they must keep raising afterwards.

Design decisions pinned for this feature (chosen 2026-07-15):

* ``+ - *`` keep two ``int`` operands as ``int``; a ``float`` operand anywhere
  promotes the result to ``float`` (Python-like numeric coercion).
* ``/`` is FLOOR division for two ints -- Python ``//`` -- so ``6 / 2 == 3``
  and ``5 / 2 == 2`` (both ``int``).  If either operand is a ``float`` it is
  true division: ``5.0 / 2 == 2.5``.
* Operands may be two numbers, or two strings for ``+`` (concatenation).  Any
  other combination -- a non-``+`` operator on strings, a string mixed with a
  number, or a ``bool``/``list`` operand -- is an error.
* Expressions chain LEFT TO RIGHT with NO operator precedence:
  ``2 + 3 * 4 == 20`` (i.e. ``(2 + 3) * 4``), not ``14``.  Parentheses are not
  supported and are a parse error.
* Operands may be path expressions.  Paths resolve first, then the arithmetic
  evaluates: ``x = 5, y = x + 1`` gives ``y == 6``.

``type`` is asserted alongside every numeric result because ``3 == 3.0`` is
``True`` in Python -- an ``int`` result must never silently satisfy a ``float``
expectation, which is exactly what pins the floor-division contract.
"""

from __future__ import annotations

import pytest

import mocl


def _value(expr: str):
    """Parse ``a = <expr>,`` and return the decoded value of ``a``."""
    return mocl.loads(f"a = {expr},")["a"]


# --------------------------------------------------------------------------- #
# Integer arithmetic: + - * keep int operands int                             #
# --------------------------------------------------------------------------- #
class TestIntArithmetic:
    @pytest.mark.parametrize(
        "expr, expected",
        [
            pytest.param("1 + 2", 3, id="add"),
            pytest.param("5 - 3", 2, id="sub"),
            pytest.param("4 * 3", 12, id="mul"),
            pytest.param("3 - 10", -7, id="sub-into-negative"),
            pytest.param("-2 + 5", 3, id="negative-literal-left"),
            pytest.param("4 * -2", -8, id="negative-literal-right"),
            pytest.param("0xff + 1", 256, id="hex-operand"),
            pytest.param("0b1 + 0b1", 2, id="binary-operands"),
            pytest.param("1_000 + 1", 1001, id="underscore-operand"),
        ],
    )
    def test_int_binop(self, expr, expected):
        result = _value(expr)
        assert result == expected
        assert type(result) is int


# --------------------------------------------------------------------------- #
# Float arithmetic: a float operand anywhere promotes the result to float      #
# --------------------------------------------------------------------------- #
class TestFloatArithmetic:
    @pytest.mark.parametrize(
        "expr, expected",
        [
            pytest.param("1.5 + 2.5", 4.0, id="add-floats"),
            pytest.param("5.5 - 0.5", 5.0, id="sub-floats"),
            pytest.param("1 + 2.0", 3.0, id="int-plus-float"),
            pytest.param("2.0 + 3", 5.0, id="float-plus-int"),
            pytest.param("2.0 * 3", 6.0, id="float-times-int"),
        ],
    )
    def test_float_binop_promotes(self, expr, expected):
        result = _value(expr)
        assert result == expected
        assert type(result) is float


# --------------------------------------------------------------------------- #
# Division: floor for two ints (Python //), true division once a float appears #
# --------------------------------------------------------------------------- #
class TestDivision:
    @pytest.mark.parametrize(
        "expr, expected",
        [
            pytest.param("6 / 2", 3, id="even"),
            pytest.param("5 / 2", 2, id="floor-remainder"),
            pytest.param("9 / 3", 3, id="even-larger"),
            pytest.param("1 / 2", 0, id="floor-to-zero"),
        ],
    )
    def test_int_division_floors_to_int(self, expr, expected):
        result = _value(expr)
        assert result == expected
        assert type(result) is int

    @pytest.mark.parametrize(
        "expr, expected",
        [
            pytest.param("5.0 / 2", 2.5, id="float-numerator"),
            pytest.param("7 / 2.0", 3.5, id="float-denominator"),
            pytest.param("6.0 / 2", 3.0, id="even-but-float-stays-float"),
        ],
    )
    def test_float_division_is_true_division(self, expr, expected):
        result = _value(expr)
        assert result == expected
        assert type(result) is float

    def test_negative_int_division_floors_toward_neg_infinity(self):
        """Python ``//`` floors toward -inf: ``-7 / 2 == -4``, not ``-3``.

        This is the single test to flip if you meant truncation-toward-zero
        instead of true floor division.
        """
        result = _value("-7 / 2")
        assert result == -4
        assert type(result) is int


# --------------------------------------------------------------------------- #
# String concatenation: only via + and only string + string                    #
# --------------------------------------------------------------------------- #
class TestStringConcat:
    @pytest.mark.parametrize(
        "expr, expected",
        [
            pytest.param('"a" + "b"', "ab", id="two-chars"),
            pytest.param('"foo" + "bar"', "foobar", id="words"),
            pytest.param('"a " + "b"', "a b", id="preserves-inner-space"),
        ],
    )
    def test_string_plus_string(self, expr, expected):
        result = _value(expr)
        assert result == expected
        assert type(result) is str


# --------------------------------------------------------------------------- #
# Chaining: left to right, NO operator precedence                              #
# --------------------------------------------------------------------------- #
class TestChainingLeftToRight:
    @pytest.mark.parametrize(
        "expr, expected",
        [
            pytest.param("1 + 2 + 3", 6, id="add-chain"),
            pytest.param("1 - 2 - 3", -4, id="sub-chain-not-right-assoc"),
            pytest.param("20 / 2 / 2", 5, id="div-chain"),
            # The load-bearing no-precedence cases: math precedence would give
            # 14 and 4 respectively; left-to-right gives 20 and 24.
            pytest.param("2 + 3 * 4", 20, id="mul-does-not-bind-tighter"),
            pytest.param("10 - 2 * 3", 24, id="mul-after-sub-left-to-right"),
            pytest.param("1 + 2 * 3 - 4", 5, id="four-operand-chain"),
        ],
    )
    def test_chain_is_left_to_right(self, expr, expected):
        result = _value(expr)
        assert result == expected
        assert type(result) is int

    def test_chain_promotes_to_float_when_a_float_appears(self):
        result = _value("1 + 2 + 0.5")
        assert result == 3.5
        assert type(result) is float


# --------------------------------------------------------------------------- #
# Path expressions as operands: paths resolve first, then arithmetic evaluates #
# --------------------------------------------------------------------------- #
class TestPathOperands:
    def test_path_plus_literal(self):
        assert mocl.loads("x = 5,\ny = x + 1,") == {"x": 5, "y": 6}

    def test_two_path_operands(self):
        assert mocl.loads("a = 2,\nb = 3,\nc = a + b,") == {"a": 2, "b": 3, "c": 5}

    def test_path_used_twice(self):
        assert mocl.loads("x = 5,\nz = x * x,") == {"x": 5, "z": 25}

    def test_absolute_path_operand(self):
        assert mocl.loads("m {\n x = 4,\n},\nr = m.x * 2,") == {
            "m": {"x": 4},
            "r": 8,
        }

    def test_path_operand_in_chain(self):
        assert mocl.loads("x = 10,\ny = x - 2 - 3,") == {"x": 10, "y": 5}

    def test_local_scope_path_operand(self):
        assert mocl.loads("t {\n a = 4,\n b = a * 2,\n},") == {"t": {"a": 4, "b": 8}}

    def test_string_path_concat(self):
        assert mocl.loads('s = "hi",\nt = s + "!",') == {"s": "hi", "t": "hi!"}


# --------------------------------------------------------------------------- #
# Errors: a binop the grammar cannot evaluate raises a MOCL error              #
# --------------------------------------------------------------------------- #
class TestBinopErrors:
    """Every case must raise one of the ``decode_error`` family, never a raw
    Python ``ZeroDivisionError``/``TypeError`` leaking out of the decoder.
    """

    @pytest.mark.parametrize(
        "expr",
        [
            pytest.param('"a" - "b"', id="string-minus"),
            pytest.param('"a" * "b"', id="string-times"),
            pytest.param('"a" / "b"', id="string-divide"),
            pytest.param('"a" * 3', id="string-times-int"),
        ],
    )
    def test_non_plus_operator_on_strings_raises(self, expr, decode_error):
        with pytest.raises(decode_error):
            _value(expr)

    @pytest.mark.parametrize(
        "expr",
        [
            pytest.param('1 + "a"', id="int-plus-string"),
            pytest.param('"a" + 1', id="string-plus-int"),
        ],
    )
    def test_string_mixed_with_number_raises(self, expr, decode_error):
        with pytest.raises(decode_error):
            _value(expr)

    @pytest.mark.parametrize(
        "expr",
        [
            pytest.param("true + 1", id="bool-plus-int"),
            pytest.param("true + false", id="bool-plus-bool"),
            pytest.param("[1] + [2]", id="list-plus-list"),
            pytest.param("[1] + 2", id="list-plus-int"),
        ],
    )
    def test_non_numeric_operand_raises(self, expr, decode_error):
        with pytest.raises(decode_error):
            _value(expr)

    @pytest.mark.parametrize(
        "expr",
        [
            pytest.param("5 / 0", id="int-div-zero"),
            pytest.param("5 / 0.0", id="float-div-zero"),
            pytest.param("1 + 2 / 0", id="div-zero-in-chain"),
        ],
    )
    def test_division_by_zero_raises(self, expr, decode_error):
        with pytest.raises(decode_error):
            _value(expr)

    @pytest.mark.parametrize(
        "expr",
        [
            pytest.param("(2 + 3)", id="parens-whole"),
            pytest.param("2 * (3 + 4)", id="parens-subexpr"),
        ],
    )
    def test_parentheses_are_not_supported(self, expr, decode_error):
        with pytest.raises(decode_error):
            _value(expr)

    @pytest.mark.parametrize(
        "expr",
        [
            pytest.param("1 +", id="trailing-operator-eof"),
            pytest.param("+ 2", id="leading-operator"),
            pytest.param("1 + * 2", id="double-operator"),
            pytest.param("1 * / 2", id="double-operator-mul-div"),
            pytest.param("1 + 2 +", id="trailing-operator-in-chain"),
        ],
    )
    def test_malformed_operator_placement_raises(self, expr, decode_error):
        with pytest.raises(decode_error):
            _value(expr)
