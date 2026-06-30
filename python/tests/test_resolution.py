"""Sophisticated path-expression resolution tests.

Covers resolution chains, scope rules, and resolution-time errors.  Per the
suite convention (see ``conftest.py``) docstrings describe *intended*
behaviour.  Cases marked **RED** currently fail -- they pin down a bug or a
planned feature (relative/ancestor scope, per ``GRAMMAR.md``) and should pass
once that work lands.
"""

from __future__ import annotations

import pytest

import mocl


# --------------------------------------------------------------------------- #
# Resolution chains                                                            #
# --------------------------------------------------------------------------- #
class TestResolutionChains:
    def test_forward_chain(self):
        """`a -> b -> c -> 5` collapses to 5 for every link."""
        assert mocl.loads("a = b,\nb = c,\nc = 5,") == {"a": 5, "b": 5, "c": 5}

    def test_reverse_chain(self):
        assert mocl.loads("c = 5,\nb = c,\na = b,") == {"a": 5, "b": 5, "c": 5}

    def test_three_way_mutual_reference_raises(self, decode_error):
        """A cycle longer than a self-reference (`a->b->c->a`) still raises."""
        with pytest.raises(decode_error):
            mocl.loads("a = b,\nb = c,\nc = a,")


# --------------------------------------------------------------------------- #
# Scope rules                                                                  #
# --------------------------------------------------------------------------- #
class TestScopeRules:
    def test_local_shadows_global(self):
        """A bare name resolves to the enclosing table's field, not the root's."""
        assert mocl.loads("x = 1,\nt {\n x = 2,\n y = x,\n},") == {
            "x": 1,
            "t": {"x": 2, "y": 2},
        }

    def test_multi_segment_absolute_path(self):
        assert mocl.loads("a {\n b {\n  c = 9,\n },\n},\nref = a.b.c,") == {
            "a": {"b": {"c": 9}},
            "ref": 9,
        }

    def test_cross_table_absolute_path(self):
        assert mocl.loads("m {\n x = 7,\n},\nn {\n y = m.x,\n},") == {
            "m": {"x": 7},
            "n": {"y": 7},
        }


# --------------------------------------------------------------------------- #
# Resolving to each value type                                                 #
# --------------------------------------------------------------------------- #
class TestResolveToValueTypes:
    def test_resolve_to_bool(self):
        assert mocl.loads("flag = true,\nx = flag,") == {"flag": True, "x": True}

    def test_resolve_to_string(self):
        assert mocl.loads('s = "hi",\nx = s,') == {"s": "hi", "x": "hi"}

    def test_resolve_to_float(self):
        assert mocl.loads("f = 1.5,\nx = f,") == {"f": 1.5, "x": 1.5}

    def test_resolve_to_list(self):
        assert mocl.loads("nums = [1 2],\ncopy = nums,") == {
            "nums": [1, 2],
            "copy": [1, 2],
        }


# --------------------------------------------------------------------------- #
# Local + global scope (the only two scopes -- no intermediate ancestors)      #
# --------------------------------------------------------------------------- #
class TestLocalGlobalScope:
    """Scoping is limited to two tiers: a bare name resolves against the local
    table, then the global root -- nothing in between.  A field held by an
    *intermediate* ancestor (neither the local table nor the root) is
    intentionally unreachable by bare name; reach it with an absolute path.
    """

    def test_global_root_fallback(self):
        """A name absent in the local table falls back to the root."""
        assert mocl.loads("g = 5,\nt {\n v = g,\n},") == {"g": 5, "t": {"v": 5}}

    def test_root_reachable_from_deep_nesting(self):
        """The global root is reachable by bare name at any nesting depth."""
        src = "top = 9,\na {\n b {\n  c {\n   v = top,\n  },\n },\n},"
        assert mocl.loads(src) == {"top": 9, "a": {"b": {"c": {"v": 9}}}}

    def test_intermediate_ancestor_not_reachable(self, decode_error):
        """A parent table that is not the root cannot be reached by bare name."""
        with pytest.raises(decode_error):
            mocl.loads("outer {\n shared = 10,\n inner {\n  v = shared,\n },\n},")

    def test_grandparent_not_reachable(self, decode_error):
        """Likewise for any intermediate ancestor further up the chain."""
        with pytest.raises(decode_error):
            mocl.loads("a {\n x = 1,\n b {\n  c {\n   v = x,\n  },\n },\n},")


# --------------------------------------------------------------------------- #
# Resolution-time errors and crashes                                           #
# --------------------------------------------------------------------------- #
class TestResolutionErrors:
    def test_missing_path_raises(self, decode_error):
        with pytest.raises(decode_error):
            mocl.loads("a = x.y.z,")

    def test_path_through_unresolved_expr_raises_clean_error(self, decode_error):
        """RED: `a = a.b` walks *into* an unresolved expression and currently
        crashes with AttributeError; it must raise a MOCL resolve error."""
        with pytest.raises(decode_error):
            mocl.loads("a = a.b,")

    def test_reference_to_whole_table(self, decode_error):
        """Design boundary: referencing a whole table by name errors today.
        (Open question: should `r = t` deep-copy the table instead?)"""
        with pytest.raises(decode_error):
            mocl.loads("t {\n a = 1,\n},\nr = t,")

    def test_empty_table_does_not_break_resolution(self):
        """RED: an empty-table sibling sends resolution into infinite recursion
        (`local_d == {}` is misread as "use global scope")."""
        assert mocl.loads("t {},\nx = 5,\ny = x,") == {"t": {}, "x": 5, "y": 5}

    def test_empty_nested_table_among_resolvable_siblings(self):
        """RED: the same empty-table bug, one level down."""
        src = "outer {\n inner {},\n a = 1,\n b = a,\n},"
        assert mocl.loads(src) == {"outer": {"inner": {}, "a": 1, "b": 1}}
