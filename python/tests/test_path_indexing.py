"""Tests for indexing into lists from path expressions (feature in progress).

A list element is reached with a plain numeric path segment, so it composes
with the existing dotted path syntax: ``nums.1``, ``m.vals.2``, ``items.0.a``,
``grid.1.0``.  Splitting a path on ``.`` already yields ``["nums", "1"]``; a
segment that is a (non-negative) integer is a list index, anything else is a
table key.  Table keys can't be numeric, so there is no ambiguity.

Per the suite convention, docstrings describe *intended* behaviour.  The
positive cases are **RED** today (resolution calls ``.get`` on a list and
crashes); they should pass once numeric segments index lists.  The error cases
document the boundaries assumed for the feature (adjust if the design differs).
"""

from __future__ import annotations

import pytest

import mocl


# --------------------------------------------------------------------------- #
# Basic indexing                                                               #
# --------------------------------------------------------------------------- #
class TestBasicIndexing:
    def test_index_first_element(self):
        assert mocl.loads("nums = [10 20 30],\nx = nums.0,") == {
            "nums": [10, 20, 30],
            "x": 10,
        }

    def test_index_middle_element(self):
        assert mocl.loads("nums = [10 20 30],\nx = nums.1,") == {
            "nums": [10, 20, 30],
            "x": 20,
        }

    def test_index_last_element(self):
        assert mocl.loads("nums = [10 20 30],\nx = nums.2,") == {
            "nums": [10, 20, 30],
            "x": 30,
        }

    def test_index_string_element(self):
        assert mocl.loads('words = ["a" "b" "c"],\nx = words.1,') == {
            "words": ["a", "b", "c"],
            "x": "b",
        }

    def test_index_uses_local_scope(self):
        result = mocl.loads("t {\n vals = [4 5 6],\n pick = vals.1,\n},")
        assert result == {"t": {"vals": [4, 5, 6], "pick": 5}}


# --------------------------------------------------------------------------- #
# Indexing combined with longer paths                                          #
# --------------------------------------------------------------------------- #
class TestCompoundPaths:
    def test_absolute_path_then_index(self):
        assert mocl.loads("m {\n vals = [7 8 9],\n},\nx = m.vals.2,") == {
            "m": {"vals": [7, 8, 9]},
            "x": 9,
        }

    def test_index_then_table_field(self):
        src = "items = [ { a = 1, } { a = 2, } ],\nfirst = items.0.a,"
        assert mocl.loads(src) == {
            "items": [{"a": 1}, {"a": 2}],
            "first": 1,
        }

    def test_index_then_field_second_element(self):
        src = "items = [ { a = 1, } { a = 2, } ],\nsecond = items.1.a,"
        assert mocl.loads(src) == {
            "items": [{"a": 1}, {"a": 2}],
            "second": 2,
        }

    def test_nested_list_double_index(self):
        assert mocl.loads("grid = [[1 2] [3 4]],\nx = grid.1.0,") == {
            "grid": [[1, 2], [3, 4]],
            "x": 3,
        }

    def test_index_into_field_of_indexed_table(self):
        src = (
            "rows = [\n"
            "  { cells = [1 2], }\n"
            "  { cells = [3 4], }\n"
            "],\n"
            "x = rows.1.cells.0,"
        )
        assert mocl.loads(src) == {
            "rows": [{"cells": [1, 2]}, {"cells": [3, 4]}],
            "x": 3,
        }


# --------------------------------------------------------------------------- #
# Indexing composed with other resolution                                      #
# --------------------------------------------------------------------------- #
class TestIndexingResolution:
    def test_index_result_is_resolved_transitively(self):
        assert mocl.loads("nums = [1 2],\na = nums.1,\nb = a,") == {
            "nums": [1, 2],
            "a": 2,
            "b": 2,
        }

    def test_index_into_list_of_path_expressions(self):
        """The indexed element is itself resolved before being returned."""
        assert mocl.loads("x = 5,\nnums = [x x],\nv = nums.0,") == {
            "x": 5,
            "nums": [5, 5],
            "v": 5,
        }

    def test_index_inside_a_list_literal(self):
        assert mocl.loads("nums = [1 2 3],\npicks = [nums.0 nums.2],") == {
            "nums": [1, 2, 3],
            "picks": [1, 3],
        }


# --------------------------------------------------------------------------- #
# Error boundaries (assumed semantics -- adjust to match the design)           #
# --------------------------------------------------------------------------- #
class TestIndexingErrors:
    def test_index_out_of_bounds_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("nums = [1 2],\nx = nums.5,")

    def test_index_into_empty_list_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("nums = [],\nx = nums.0,")

    def test_index_into_scalar_raises(self, decode_error):
        """Indexing something that is not a list is an error."""
        with pytest.raises(decode_error):
            mocl.loads("s = 5,\nx = s.0,")

    def test_index_into_table_raises(self, decode_error):
        """A numeric segment against a table finds no such key -> error."""
        with pytest.raises(decode_error):
            mocl.loads("t {\n a = 1,\n},\nx = t.0,")

    def test_index_into_missing_name_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("x = nope.0,")
