"""Tests for anonymous tables as list elements (feature under development).

A ``{ ... }`` table is allowed as a *list element* only, e.g.::

    servers = [ { host = "a", } { host = "b", } ]

A brace after ``=`` (``key = { ... }``) stays an error -- a table outside a
list must be named (``config { ... }``).

These tests describe the intended contract (see ``conftest.py``: docstrings
state intended behaviour, not the parser's current state).  Most positive
cases fail today because the parser rejects ``{`` inside a list and because
lists are not yet whitespace-robust; they should pass once the feature lands.
The error cases document boundaries that must hold before *and* after it.
"""

from __future__ import annotations

import pytest

import mocl


# --------------------------------------------------------------------------- #
# Basic parsing                                                                #
# --------------------------------------------------------------------------- #
class TestAnonymousTableParsing:
    def test_single_anon_table(self):
        assert mocl.loads("l = [ { a = 1, } ],") == {"l": [{"a": 1}]}

    def test_two_anon_tables(self):
        assert mocl.loads("l = [ { a = 1, } { b = 2, } ],") == {
            "l": [{"a": 1}, {"b": 2}]
        }

    def test_anon_table_multiple_fields(self):
        assert mocl.loads('l = [ { host = "a", port = 80, } ],') == {
            "l": [{"host": "a", "port": 80}]
        }

    def test_multiline_list_of_anon_tables(self):
        src = (
            "servers = [\n"
            '  { host = "a", port = 80, }\n'
            '  { host = "b", port = 81, }\n'
            "],"
        )
        assert mocl.loads(src) == {
            "servers": [
                {"host": "a", "port": 80},
                {"host": "b", "port": 81},
            ]
        }

    def test_anon_table_all_scalar_types(self):
        src = (
            "l = [ { "
            's = "x", n = 5, f = 1.5, b = true, c = false, '
            "neg = -7, hex = 0xff, lst = [1 2 3], "
            "} ],"
        )
        assert mocl.loads(src) == {
            "l": [
                {
                    "s": "x",
                    "n": 5,
                    "f": 1.5,
                    "b": True,
                    "c": False,
                    "neg": -7,
                    "hex": 255,
                    "lst": [1, 2, 3],
                }
            ]
        }

    def test_anon_table_internal_newlines(self):
        src = "l = [\n  {\n    a = 1,\n    b = 2,\n  }\n],"
        assert mocl.loads(src) == {"l": [{"a": 1, "b": 2}]}

    def test_empty_anon_table(self):
        assert mocl.loads("l = [ {} ],") == {"l": [{}]}

    def test_multiple_empty_anon_tables(self):
        assert mocl.loads("l = [ {} {} ],") == {"l": [{}, {}]}

    def test_anon_tables_adjacent_without_spaces(self):
        assert mocl.loads("l = [{ a = 1, }{ b = 2, }],") == {
            "l": [{"a": 1}, {"b": 2}]
        }

    def test_compact_no_spaces_anywhere(self):
        assert mocl.loads("l=[{a=1,}{b=2,}],") == {"l": [{"a": 1}, {"b": 2}]}


# --------------------------------------------------------------------------- #
# Mixed element lists                                                          #
# --------------------------------------------------------------------------- #
class TestMixedElementLists:
    def test_scalars_around_anon_table(self):
        assert mocl.loads("l = [ 1 { a = 1, } 2 ],") == {"l": [1, {"a": 1}, 2]}

    def test_string_path_and_anon_table(self):
        assert mocl.loads('x = 9,\nl = [ "s" { a = 1, } x ],') == {
            "x": 9,
            "l": ["s", {"a": 1}, 9],
        }

    def test_nested_list_and_anon_table_siblings(self):
        assert mocl.loads("l = [ 1 [2 3] { a = 4, } ],") == {
            "l": [1, [2, 3], {"a": 4}]
        }

    def test_two_anon_tables_then_scalar(self):
        assert mocl.loads("l = [ { a = 1, } { b = 2, } 3 ],") == {
            "l": [{"a": 1}, {"b": 2}, 3]
        }


# --------------------------------------------------------------------------- #
# Nesting                                                                      #
# --------------------------------------------------------------------------- #
class TestNesting:
    def test_anon_table_with_named_subtable(self):
        assert mocl.loads("l = [ { outer = 1, inner { leaf = 2, }, } ],") == {
            "l": [{"outer": 1, "inner": {"leaf": 2}}]
        }

    def test_anon_table_with_list_field(self):
        assert mocl.loads("l = [ { nums = [1 2 3], } ],") == {
            "l": [{"nums": [1, 2, 3]}]
        }

    def test_anon_table_with_empty_list_field(self):
        assert mocl.loads("l = [ { e = [], } ],") == {"l": [{"e": []}]}

    def test_list_of_anon_tables_inside_anon_table(self):
        assert mocl.loads("l = [ { items = [ { x = 1, } ], } ],") == {
            "l": [{"items": [{"x": 1}]}]
        }

    def test_deep_table_list_table_nesting(self):
        src = 'l = [ { meta { tags = [ { k = "a", } ], }, } ],'
        assert mocl.loads(src) == {"l": [{"meta": {"tags": [{"k": "a"}]}}]}

    def test_anon_tables_with_differing_shapes(self):
        src = (
            "l = [\n"
            '  { kind = "a", value = 1, }\n'
            '  { kind = "b", nested { deep = 2, }, }\n'
            "],"
        )
        assert mocl.loads(src) == {
            "l": [
                {"kind": "a", "value": 1},
                {"kind": "b", "nested": {"deep": 2}},
            ]
        }


# --------------------------------------------------------------------------- #
# List whitespace robustness (required by the multi-line syntax)               #
# --------------------------------------------------------------------------- #
class TestListWhitespace:
    def test_space_after_open_bracket(self):
        assert mocl.loads("l = [ 1 2 3 ],") == {"l": [1, 2, 3]}

    def test_multiple_spaces_between_elements(self):
        assert mocl.loads("l = [1   2],") == {"l": [1, 2]}

    def test_tabs_between_elements(self):
        assert mocl.loads("l = [\t1\t2\t],") == {"l": [1, 2]}

    def test_multiline_scalar_list(self):
        assert mocl.loads("l = [\n  1\n  2\n  3\n],") == {"l": [1, 2, 3]}

    def test_trailing_newline_before_close(self):
        assert mocl.loads("l = [ 1 2\n],") == {"l": [1, 2]}

    def test_empty_list_with_spaces(self):
        assert mocl.loads("l = [   ],") == {"l": []}

    def test_empty_list_with_newline(self):
        assert mocl.loads("l = [\n],") == {"l": []}

    @pytest.mark.parametrize(
        "src",
        [
            pytest.param("l = [{a=1,}{b=2,}],", id="compact"),
            pytest.param("l = [ {a=1,} {b=2,} ],", id="spaced"),
            pytest.param("l = [\n  {a=1,}\n  {b=2,}\n],", id="multiline"),
            pytest.param("l = [\t{a=1,}\t{b=2,}\t],", id="tabs"),
            pytest.param("l = [  {a=1,}   {b=2,}  ],", id="extra-spaces"),
        ],
    )
    def test_whitespace_layouts_are_equivalent(self, src):
        assert mocl.loads(src) == {"l": [{"a": 1}, {"b": 2}]}


# --------------------------------------------------------------------------- #
# Path-expression resolution inside anonymous tables                           #
# --------------------------------------------------------------------------- #
class TestResolution:
    def test_local_sibling_inside_anon_table(self):
        assert mocl.loads("l = [ { a = 1, b = a, } ],") == {
            "l": [{"a": 1, "b": 1}]
        }

    def test_transitive_local_resolution(self):
        assert mocl.loads("l = [ { a = 1, b = a, c = b, } ],") == {
            "l": [{"a": 1, "b": 1, "c": 1}]
        }

    def test_global_root_resolution_from_anon_table(self):
        assert mocl.loads("x = 5,\nl = [ { v = x, } ],") == {
            "x": 5,
            "l": [{"v": 5}],
        }

    def test_absolute_path_inside_anon_table(self):
        assert mocl.loads("m {\n y = 7,\n},\nl = [ { v = m.y, } ],") == {
            "m": {"y": 7},
            "l": [{"v": 7}],
        }

    def test_each_anon_table_resolves_independently(self):
        src = "x = 1,\ny = 2,\nl = [ { a = x, } { b = y, } ],"
        assert mocl.loads(src) == {
            "x": 1,
            "y": 2,
            "l": [{"a": 1}, {"b": 2}],
        }

    def test_path_in_anon_table_points_at_scalar_list(self):
        """A path inside an anon table may resolve to a list value."""
        assert mocl.loads("nums = [1 2],\nl = [ { copy = nums, } ],") == {
            "nums": [1, 2],
            "l": [{"copy": [1, 2]}],
        }


# --------------------------------------------------------------------------- #
# Realistic configs                                                            #
# --------------------------------------------------------------------------- #
class TestRealisticConfigs:
    def test_ml_layers_config_with_resolution(self):
        src = (
            "base_filters = 16,\n"
            "model {\n"
            "  layers = [\n"
            '    { kind = "conv", filters = base_filters, }\n'
            '    { kind = "conv", filters = 32, }\n'
            '    { kind = "pool", size = 2, }\n'
            "  ],\n"
            "},"
        )
        assert mocl.loads(src) == {
            "base_filters": 16,
            "model": {
                "layers": [
                    {"kind": "conv", "filters": 16},
                    {"kind": "conv", "filters": 32},
                    {"kind": "pool", "size": 2},
                ]
            },
        }

    def test_points_with_coordinate_lists(self):
        src = (
            "points = [\n"
            '  { coords = [0 0], label = "origin", }\n'
            '  { coords = [1 2], label = "p1", }\n'
            "],"
        )
        assert mocl.loads(src) == {
            "points": [
                {"coords": [0, 0], "label": "origin"},
                {"coords": [1, 2], "label": "p1"},
            ]
        }


# --------------------------------------------------------------------------- #
# Documented errors -- boundaries that must hold before and after the feature  #
# --------------------------------------------------------------------------- #
class TestAnonymousTableErrors:
    def test_brace_after_equals_is_error(self, decode_error):
        """``key = { ... }`` is rejected: a table outside a list must be named."""
        with pytest.raises(decode_error):
            mocl.loads("c = { x = 1, },")

    def test_empty_brace_after_equals_is_error(self, decode_error):
        """``key = {}`` is rejected for the same reason."""
        with pytest.raises(decode_error):
            mocl.loads("c = {},")

    def test_top_level_bare_brace_is_error(self, decode_error):
        """A ``{ ... }`` with neither a key nor an enclosing list is rejected."""
        with pytest.raises(decode_error):
            mocl.loads("{ a = 1, },")

    def test_anon_table_missing_close_brace(self, decode_error):
        """An anonymous table whose ``}`` is missing raises."""
        with pytest.raises(decode_error):
            mocl.loads("l = [ { a = 1, ],")

    def test_unterminated_list_holding_anon_table(self, decode_error):
        """A list holding an anon table but missing its ``]`` raises."""
        with pytest.raises(decode_error):
            mocl.loads("l = [ { a = 1, }")

    def test_anon_table_field_missing_comma(self, decode_error):
        """Anon-table fields obey named-table rules: each field needs a comma."""
        with pytest.raises(decode_error):
            mocl.loads("l = [ { a = 1 } ],")

    def test_extra_close_brace_in_list(self, decode_error):
        """A stray ``}`` after an anon table raises."""
        with pytest.raises(decode_error):
            mocl.loads("l = [ { a = 1, } } ],")

    def test_unclosed_anon_table_at_eof(self, decode_error):
        """An anon table opened but never closed before EOF raises."""
        with pytest.raises(decode_error):
            mocl.loads("l = [ {")
