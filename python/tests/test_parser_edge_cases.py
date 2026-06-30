"""Parser edge cases: comments, strings, whitespace, duplicate keys.

Docstrings describe *intended* behaviour.  Cases marked **RED** currently fail
and pin down a bug to fix.
"""

from __future__ import annotations

import pytest

import mocl


# --------------------------------------------------------------------------- #
# Comments                                                                     #
# --------------------------------------------------------------------------- #
class TestComments:
    @pytest.mark.parametrize("comment", ["# c", "; c", "// c"])
    def test_comment_between_fields(self, comment):
        assert mocl.loads(f"a = 1,\n{comment}\nb = 2,") == {"a": 1, "b": 2}

    def test_comment_only_document(self):
        assert mocl.loads("# just a comment\n") == {}

    def test_comment_at_end_of_line_after_value(self):
        assert mocl.loads("a = 1, # inline\nb = 2,") == {"a": 1, "b": 2}

    @pytest.mark.parametrize(
        "comment",
        [
            pytest.param("# trailing", id="hash"),
            pytest.param("; trailing", id="semicolon"),
            pytest.param("// trailing", id="slash"),
        ],
    )
    def test_comment_at_eof_without_newline(self, comment):
        """RED: a comment on the final line with no trailing newline runs off
        the end with IndexError; it should simply be ignored."""
        assert mocl.loads(f"a = 1,\n{comment}") == {"a": 1}


# --------------------------------------------------------------------------- #
# Strings                                                                      #
# --------------------------------------------------------------------------- #
class TestStrings:
    def test_empty_string(self):
        """RED: `""` is misread as the opening of a multi-char delimiter; an
        empty string should parse to ''."""
        assert mocl.loads('a = "",') == {"a": ""}

    def test_single_quotes(self):
        assert mocl.loads("a = 'x',") == {"a": "x"}

    def test_double_quotes(self):
        assert mocl.loads('a = "y",') == {"a": "y"}

    def test_string_with_embedded_newline(self):
        assert mocl.loads('a = "line1\nline2",') == {"a": "line1\nline2"}

    def test_string_with_punctuation_and_spaces(self):
        assert mocl.loads('a = "hello, world! 123",') == {"a": "hello, world! 123"}

    def test_string_containing_brackets_and_braces(self):
        """Structural characters inside a string are literal text."""
        assert mocl.loads('a = "[not a list] {not a table}",') == {
            "a": "[not a list] {not a table}"
        }


# --------------------------------------------------------------------------- #
# Whitespace-only / blank documents                                            #
# --------------------------------------------------------------------------- #
class TestWhitespaceDocuments:
    def test_whitespace_only_is_empty(self):
        assert mocl.loads("   \n  \n") == {}

    def test_leading_blank_lines(self):
        assert mocl.loads("\n\n\na = 1,") == {"a": 1}

    def test_tabs_around_assignment(self):
        """Tabs are whitespace around `=` just like spaces."""
        assert mocl.loads("a\t=\t1,") == {"a": 1}


# --------------------------------------------------------------------------- #
# Duplicate keys                                                               #
# --------------------------------------------------------------------------- #
class TestDuplicateKeys:
    """Duplicate keys within the same table are rejected; the same name in
    separate tables is fine (keys are scoped per table)."""

    def test_duplicate_key_at_top_level_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("a = 1,\na = 2,")

    def test_duplicate_key_in_nested_table_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("t {\n a = 1,\n a = 2,\n},")

    def test_field_then_table_same_name_raises(self, decode_error):
        """A field and a table cannot share a name in one table."""
        with pytest.raises(decode_error):
            mocl.loads("a = 1,\na {\n x = 2,\n},")

    def test_table_then_field_same_name_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("a {\n x = 2,\n},\na = 1,")

    def test_same_name_in_different_tables_is_allowed(self):
        assert mocl.loads("t1 {\n a = 1,\n},\nt2 {\n a = 2,\n},") == {
            "t1": {"a": 1},
            "t2": {"a": 2},
        }
