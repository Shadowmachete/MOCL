"""Error-handling contract for ``mocl.dumps`` / ``mocl.dump``.

Each test asserts one rule the encoder is expected to follow:

* a Python object the grammar cannot express raises ``encode_error``
  (``MOCLEncodeError``, a ``ValueError``);
* a wrong *argument* type raises ``TypeError``;
* a missing file raises ``FileNotFoundError``.

The dividing line: ``dumps("not a dict")`` is a caller mistake about the
*argument* -- ``TypeError``. ``dumps({"a": None})`` is a well-typed argument
holding a value MOCL has no syntax for -- ``MOCLEncodeError``. This mirrors the
decoder, where a non-str argument is a ``TypeError`` but a malformed document is
a ``ValueError``.

Docstrings describe the intended behaviour only, not the encoder's current
state, so they stay accurate as the implementation evolves.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import mocl


# --------------------------------------------------------------------------- #
# Argument-type contract: dumps() takes a dict, dump() takes a path / file obj #
# --------------------------------------------------------------------------- #
class TestArgumentType:
    @pytest.mark.parametrize(
        "bad",
        [
            pytest.param(123, id="int"),
            pytest.param(12.5, id="float"),
            pytest.param(None, id="none"),
            pytest.param(True, id="bool"),
            pytest.param("a = 1,", id="str"),
            pytest.param(b"a = 1,", id="bytes"),
            pytest.param([("a", 1)], id="list-of-pairs"),
            pytest.param({"a", "b"}, id="set"),
            pytest.param(object(), id="bare-object"),
        ],
    )
    def test_dumps_rejects_non_dict(self, bad):
        """dumps() encodes a table; any other type raises TypeError."""
        with pytest.raises(TypeError):
            mocl.dumps(bad)

    def test_dump_rejects_object_without_write(self):
        """dump() of a non-path object exposing no usable writer raises TypeError."""

        class NotAFile:
            write = None

        with pytest.raises(TypeError):
            mocl.dump({"a": 1}, NotAFile())

    @pytest.mark.parametrize(
        "bad",
        [
            pytest.param(123, id="int"),
            pytest.param(object(), id="bare-object"),
        ],
    )
    def test_dump_rejects_arbitrary_target(self, bad):
        """dump() accepts a path or writable file object; anything else raises TypeError."""
        with pytest.raises(TypeError):
            mocl.dump({"a": 1}, bad)


# --------------------------------------------------------------------------- #
# Missing-file contract                                                        #
# --------------------------------------------------------------------------- #
class TestMissingFile:
    def test_dump_to_path_in_missing_directory(self, tmp_path: Path):
        """dump() creates a file, but not the directories above it."""
        with pytest.raises(FileNotFoundError):
            mocl.dump({"a": 1}, tmp_path / "no_such_dir" / "out.mocl")

    def test_dump_to_path_str_in_missing_directory(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            mocl.dump({"a": 1}, str(tmp_path / "no_such_dir" / "out.mocl"))


# --------------------------------------------------------------------------- #
# Values the grammar cannot express                                            #
# --------------------------------------------------------------------------- #
class TestUnsupportedValues:
    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(None, id="none"),
            pytest.param(b"bytes", id="bytes"),
            pytest.param({1, 2}, id="set"),
            pytest.param(object(), id="bare-object"),
            pytest.param(1 + 2j, id="complex"),
        ],
    )
    def test_unsupported_scalar_type(self, value, encode_error):
        """MOCL has only strings, ints, floats, bools, lists and tables."""
        with pytest.raises(encode_error):
            mocl.dumps({"a": value})

    def test_unsupported_value_nested_in_a_table(self, encode_error):
        """Rejection reaches all the way down, not just the top level."""
        with pytest.raises(encode_error):
            mocl.dumps({"t": {"a": None}})

    def test_unsupported_value_nested_in_a_list(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"lst": [1, None]})

    def test_unsupported_value_in_an_anonymous_table(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"lst": [{"a": None}]})


class TestNonFiniteFloats:
    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(float("nan"), id="nan"),
            pytest.param(float("inf"), id="inf"),
            pytest.param(float("-inf"), id="-inf"),
        ],
    )
    def test_non_finite_float(self, value, encode_error):
        """nan/inf are valid Python floats with no MOCL spelling: refuse them.

        Emitting `nan` would read back as a path expression, and `inf` likewise --
        a silent corruption rather than an error.
        """
        with pytest.raises(encode_error):
            mocl.dumps({"f": value})

    def test_non_finite_float_in_a_list(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"lst": [1.0, float("inf")]})


# --------------------------------------------------------------------------- #
# Keys the grammar cannot express                                              #
# --------------------------------------------------------------------------- #
class TestInvalidKeys:
    @pytest.mark.parametrize(
        "key",
        [
            pytest.param(1, id="int"),
            pytest.param(True, id="bool"),
            pytest.param(1.5, id="float"),
            pytest.param(None, id="none"),
            pytest.param(b"a", id="bytes"),
            pytest.param((1, 2), id="tuple"),
        ],
    )
    def test_non_str_key(self, key, encode_error):
        """A field name is an identifier, so a non-str key has no spelling."""
        with pytest.raises(encode_error):
            mocl.dumps({key: 1})

    @pytest.mark.parametrize(
        "key",
        [
            pytest.param("", id="empty"),
            pytest.param("1a", id="leading-digit"),
            pytest.param("_a", id="leading-underscore"),
            pytest.param("a b", id="space"),
            pytest.param("a-b", id="hyphen"),
            pytest.param("a\nb", id="newline"),
            pytest.param("a!", id="punctuation"),
            pytest.param(" a", id="leading-space"),
        ],
    )
    def test_non_identifier_key(self, key, encode_error):
        """The decoder starts a field on a letter and continues on alnum/underscore.

        Anything else would not read back as the key that was written.
        """
        with pytest.raises(encode_error):
            mocl.dumps({key: 1})

    @pytest.mark.parametrize(
        "key",
        [
            pytest.param("a.b", id="dotted"),
            pytest.param("parent.child.field", id="path-shaped"),
        ],
    )
    def test_dotted_key(self, key, encode_error):
        """A dot is the path-expression separator; a dotted key is ambiguous."""
        with pytest.raises(encode_error):
            mocl.dumps({key: 1})

    @pytest.mark.parametrize(
        "key",
        [pytest.param("true", id="true"), pytest.param("false", id="false")],
    )
    def test_reserved_keyword_key(self, key, encode_error):
        """`true` / `false` are boolean literals; a field named for one is unreferenceable."""
        with pytest.raises(encode_error):
            mocl.dumps({key: 1})

    def test_invalid_key_nested_in_a_table(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"t": {"a b": 1}})

    def test_invalid_key_in_an_anonymous_table(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"lst": [{"a b": 1}]})


# --------------------------------------------------------------------------- #
# Unresolved path expressions                                                  #
# --------------------------------------------------------------------------- #
class TestPathExpr:
    def test_bare_path_expr_value(self, encode_error):
        """loads() resolves every expression, so a surviving one is a caller-built dict.

        The encoder refuses rather than re-emitting `a.b` and hoping it resolves
        against whatever document it lands in.
        """
        with pytest.raises(encode_error):
            mocl.dumps({"a": mocl.MOCLPathExpr("b")})

    def test_path_expr_nested_in_a_table(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"t": {"a": mocl.MOCLPathExpr("b")}})

    def test_path_expr_in_a_list(self, encode_error):
        with pytest.raises(encode_error):
            mocl.dumps({"lst": [1, mocl.MOCLPathExpr("b")]})


# --------------------------------------------------------------------------- #
# Cycles                                                                       #
# --------------------------------------------------------------------------- #
class TestCircularReferences:
    def test_self_referential_table(self, encode_error):
        """A cycle cannot be written as a tree: fail cleanly, not with RecursionError."""
        d: dict = {}
        d["self"] = d
        with pytest.raises(encode_error):
            mocl.dumps(d)

    def test_self_referential_list(self, encode_error):
        lst: list = []
        lst.append(lst)
        with pytest.raises(encode_error):
            mocl.dumps({"lst": lst})

    def test_mutually_referential_tables(self, encode_error):
        a: dict = {}
        b: dict = {"a": a}
        a["b"] = b
        with pytest.raises(encode_error):
            mocl.dumps({"a": a})

    def test_repeated_table_is_not_a_cycle(self):
        """The same table used twice is a DAG, not a cycle -- it must encode fine."""
        shared = {"x": 1}
        d = {"one": shared, "two": shared}
        assert mocl.loads(mocl.dumps(d)) == {"one": {"x": 1}, "two": {"x": 1}}
