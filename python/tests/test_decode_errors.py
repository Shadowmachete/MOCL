"""Error-handling contract for ``mocl.loads`` / ``mocl.load``.

Each test asserts one rule the decoder is expected to follow:

* a malformed document raises ``decode_error`` (``ValueError``);
* a wrong *argument* type raises ``TypeError``;
* a missing file raises ``FileNotFoundError``.

Docstrings describe the intended behaviour only, not the parser's current
state, so they stay accurate as the implementation evolves.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import mocl


# --------------------------------------------------------------------------- #
# Argument-type contract: loads() takes a str, load() takes a path / file obj  #
# --------------------------------------------------------------------------- #
class TestArgumentType:
    @pytest.mark.parametrize(
        "bad",
        [
            pytest.param(123, id="int"),
            pytest.param(12.5, id="float"),
            pytest.param(None, id="none"),
            pytest.param(b"a = 1,", id="bytes"),
            pytest.param(["a = 1,"], id="list"),
            pytest.param({"a": 1}, id="dict"),
        ],
    )
    def test_loads_rejects_non_str(self, bad):
        """loads() accepts only str; any other type raises TypeError."""
        with pytest.raises(TypeError):
            mocl.loads(bad)

    def test_load_rejects_object_without_read(self):
        """load() of a non-path object exposing no usable reader raises TypeError."""

        class NotAFile:
            read = None

        with pytest.raises(TypeError):
            mocl.load(NotAFile())

    @pytest.mark.parametrize(
        "bad",
        [
            pytest.param(123, id="int"),
            pytest.param(object(), id="bare-object"),
        ],
    )
    def test_load_rejects_arbitrary_object(self, bad):
        """load() accepts a path or readable file object; anything else raises TypeError."""
        with pytest.raises(TypeError):
            mocl.load(bad)


# --------------------------------------------------------------------------- #
# Missing-file contract                                                        #
# --------------------------------------------------------------------------- #
class TestMissingFile:
    def test_load_missing_path_str(self, tmp_path: Path):
        """load() of a non-existent path string raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            mocl.load(str(tmp_path / "does_not_exist.mocl"))

    def test_load_missing_path_obj(self, tmp_path: Path):
        """load() of a non-existent pathlib.Path raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            mocl.load(tmp_path / "nope.mocl")


# --------------------------------------------------------------------------- #
# Invalid numeric literals                                                     #
# --------------------------------------------------------------------------- #
class TestInvalidNumbers:
    @pytest.mark.parametrize(
        "literal",
        [
            pytest.param("012", id="leading-zero"),
            pytest.param("12_", id="trailing-underscore"),
            pytest.param("1__2", id="double-underscore"),
            pytest.param("1_.5", id="underscore-before-dot"),
            pytest.param("1._5", id="underscore-after-dot"),
            pytest.param("00", id="double-leading-zero"),
            pytest.param("0_0", id="underscore-after-leading-zero"),
            pytest.param("1.2.3", id="multiple-dots"),
            pytest.param(".5", id="leading-dot"),
            pytest.param("5.", id="trailing-dot"),
            pytest.param("1.", id="trailing-dot-integer"),
            pytest.param("_12", id="leading-underscore"),
            pytest.param("-012", id="negative-leading-zero"),
            pytest.param("-00", id="negative-double-zero"),
        ],
    )
    def test_invalid_number_raises(self, literal, decode_error):
        """A malformed numeric literal raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(f"a = {literal},")

    @pytest.mark.parametrize(
        "literal",
        [
            # empty body after the base prefix
            pytest.param("0x", id="hex-empty"),
            pytest.param("0o", id="octal-empty"),
            pytest.param("0b", id="binary-empty"),
            # digit out of range for the base
            pytest.param("0xg", id="hex-non-hex-digit"),
            pytest.param("0o8", id="octal-digit-8"),
            pytest.param("0o9", id="octal-digit-9"),
            pytest.param("0b2", id="binary-digit-2"),
            # prefix letters reappearing in the body (0x + b, 0xo, 0ox, ...)
            pytest.param("0xx", id="hex-x-in-body"),
            pytest.param("0xo", id="hex-o-in-body"),
            pytest.param("0ox", id="octal-x-in-body"),
            pytest.param("0ob", id="octal-b-in-body"),
            pytest.param("0oo", id="octal-o-in-body"),
            pytest.param("0bx", id="binary-x-in-body"),
            pytest.param("0bo", id="binary-o-in-body"),
            pytest.param("0bb", id="binary-b-in-body"),
        ],
    )
    def test_invalid_based_literal_raises(self, literal, decode_error):
        """A 0x/0o/0b literal with an empty or out-of-range body raises.

        Covers the edge cases where a base-prefix letter (``x``/``o``/``b``)
        shows up again in the body, e.g. ``0xo``/``0ox``/``0bb``.
        """
        with pytest.raises(decode_error):
            mocl.loads(f"a = {literal},")


# --------------------------------------------------------------------------- #
# Unterminated strings                                                         #
# --------------------------------------------------------------------------- #
class TestUnterminatedString:
    @pytest.mark.parametrize(
        "src",
        [
            pytest.param('a = "never closed,', id="double-quote"),
            pytest.param("a = 'never closed,", id="single-quote"),
        ],
    )
    def test_unterminated_string_raises(self, src, decode_error):
        """A string literal with no closing quote raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(src)


# --------------------------------------------------------------------------- #
# Unterminated / truncated structures                                          #
# --------------------------------------------------------------------------- #
class TestUnterminatedStructures:
    @pytest.mark.parametrize(
        "src",
        [
            pytest.param("a {\n  b = 1,\n", id="table-no-close-brace"),
            pytest.param("a = [1 2 3", id="list-no-close-bracket"),
            pytest.param("a", id="key-no-value"),
            pytest.param("a =", id="assign-no-value"),
            pytest.param("a = 1", id="value-no-trailing-comma-eof"),
        ],
    )
    def test_truncated_input_raises(self, src, decode_error):
        """Input that ends before a value or structure is complete raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(src)


# --------------------------------------------------------------------------- #
# Missing delimiters between fields                                            #
# --------------------------------------------------------------------------- #
class TestMissingDelimiters:
    @pytest.mark.parametrize(
        "src",
        [
            pytest.param("a = 1\nb = 2,", id="missing-comma-between-scalars"),
            pytest.param("a {\n  b = 1,\n}\nc = 2,", id="missing-comma-after-table"),
        ],
    )
    def test_missing_comma_raises(self, src, decode_error):
        """Fields must be comma-separated; a missing separator raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(src)


# --------------------------------------------------------------------------- #
# Unexpected / invalid characters and values                                   #
# --------------------------------------------------------------------------- #
class TestUnexpectedTokens:
    @pytest.mark.parametrize(
        "src",
        [
            pytest.param("@ = 1,", id="invalid-key-char"),
            pytest.param("a = ?,", id="invalid-value-char"),
            pytest.param("a = ,", id="empty-value"),
            pytest.param("}", id="stray-closing-brace"),
            pytest.param("5", id="top-level-bare-number"),
            pytest.param('"orphan string"', id="top-level-bare-string"),
        ],
    )
    def test_unexpected_token_raises(self, src, decode_error):
        """A token that is not valid at its position raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(src)


# --------------------------------------------------------------------------- #
# Path-expression resolution                                                   #
# --------------------------------------------------------------------------- #
class TestUnresolvedReferences:
    @pytest.mark.parametrize(
        "src",
        [
            pytest.param("a = b.c.d,", id="missing-path"),
            pytest.param("a = nonexistent,", id="missing-bare-name"),
        ],
    )
    def test_unresolved_reference_raises(self, src, decode_error):
        """A path expression whose target does not exist raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(src)


class TestCircularReferences:
    @pytest.mark.parametrize(
        "src",
        [
            pytest.param("a = a,", id="self-reference"),
            pytest.param("a = b,\nb = a,", id="mutual-reference"),
        ],
    )
    def test_circular_reference_raises(self, src, decode_error):
        """A circular reference (direct or mutual) has no resolvable value and raises a decode error."""
        with pytest.raises(decode_error):
            mocl.loads(src)
