"""Happy-path contract for ``mocl.dumps`` / ``mocl.dump``.

The encoder's core obligation is that its output is readable by the decoder and
means the same thing::

    mocl.loads(mocl.dumps(d)) == d

So nearly every test here is a round-trip. Formatting -- indent width, spacing,
which quote character -- is deliberately *not* pinned: the encoder may choose
any layout the decoder accepts. Only structure the grammar actually requires is
asserted directly (trailing commas, ``true``/``false`` spelling, decimal
integers).

Round-trip equality alone is a weak check in Python, because ``True == 1`` and
``1 == 1.0``. Where a datatype could silently degrade into another, the tests
also assert the recovered value's *type*.

Docstrings describe the intended behaviour only, not the encoder's current
state, so they stay accurate as the implementation evolves.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest

import mocl


def round_trip(d: dict) -> dict:
    """Encode ``d``, decode the result, and hand back what survived."""
    return mocl.loads(mocl.dumps(d))


# --------------------------------------------------------------------------- #
# Output shape: dumps() returns a str the decoder can read back               #
# --------------------------------------------------------------------------- #
class TestOutputShape:
    def test_dumps_returns_str(self):
        """dumps() produces a string, not bytes and not a file."""
        assert isinstance(mocl.dumps({"a": 1}), str)

    def test_empty_table_encodes_to_blank_document(self):
        """An empty dict has no fields, so it encodes to an empty document."""
        assert mocl.dumps({}).strip() == ""

    def test_empty_table_round_trips(self):
        assert round_trip({}) == {}

    def test_every_field_ends_with_a_comma(self):
        """The grammar requires a comma after every field, the last one included."""
        assert mocl.dumps({"a": 1}).strip().endswith(",")

    def test_table_closes_with_a_comma(self):
        """A table is a field too, so its closing brace also takes a comma."""
        assert mocl.dumps({"t": {"a": 1}}).strip().endswith(",")

    @pytest.mark.parametrize(
        "value, spelling",
        [
            pytest.param(True, "true", id="true"),
            pytest.param(False, "false", id="false"),
        ],
    )
    def test_bools_are_spelled_as_keywords(self, value, spelling):
        """Booleans encode as the bare keywords, never as 1 / 0."""
        out = mocl.dumps({"flag": value})
        assert re.fullmatch(rf"\s*flag\s*=\s*{spelling}\s*,\s*", out)

    def test_ints_are_emitted_in_decimal(self):
        """The decoder reads 0x/0o/0b, but the encoder emits plain decimal."""
        out = mocl.dumps({"n": 255})
        assert "255" in out
        assert "0x" not in out and "0o" not in out and "0b" not in out


# --------------------------------------------------------------------------- #
# Scalars: the four leaf datatypes survive a round-trip with their type        #
# --------------------------------------------------------------------------- #
class TestScalarRoundTrip:
    def test_all_scalar_datatypes(self):
        d = {"name": "x", "n": 100, "f": 1.5, "yes": True, "no": False}
        assert round_trip(d) == d

    def test_bool_does_not_degrade_to_int(self):
        """True must come back as True, not as the equal-but-wrong 1."""
        assert round_trip({"flag": True})["flag"] is True
        assert round_trip({"flag": False})["flag"] is False

    def test_int_does_not_degrade_to_bool(self):
        assert type(round_trip({"n": 1})["n"]) is int

    def test_whole_float_does_not_degrade_to_int(self):
        """1.0 is a float; encoding it as `1` would silently change its type."""
        assert type(round_trip({"f": 1.0})["f"]) is float


# --------------------------------------------------------------------------- #
# Numbers                                                                      #
# --------------------------------------------------------------------------- #
class TestNumbers:
    @pytest.mark.parametrize(
        "n",
        [
            pytest.param(0, id="zero"),
            pytest.param(7, id="positive"),
            pytest.param(-7, id="negative"),
            pytest.param(10**30, id="very-large"),
            pytest.param(-(10**30), id="very-large-negative"),
        ],
    )
    def test_ints_round_trip(self, n):
        assert round_trip({"n": n}) == {"n": n}

    @pytest.mark.parametrize(
        "f",
        [
            pytest.param(0.0, id="zero"),
            pytest.param(1.5, id="positive"),
            pytest.param(-0.5, id="negative"),
            pytest.param(47.0, id="whole"),
            pytest.param(0.1, id="sub-one"),
            pytest.param(123.45, id="grammar-example"),
        ],
    )
    def test_floats_round_trip(self, f):
        assert round_trip({"f": f}) == {"f": f}

    @pytest.mark.xfail(
        reason=(
            "MOCL has no exponent syntax: _is_valid_number carries a 'TODO: add "
            "support for float exponentials'. Until it does, the encoder cannot "
            "emit repr(1e300) == '1e+300' and cannot expand it losslessly either. "
            "Open question: add exponents to the grammar, or reject these floats?"
        ),
        strict=False,
    )
    @pytest.mark.parametrize(
        "f",
        [
            pytest.param(1e300, id="huge"),
            pytest.param(1e-07, id="tiny"),
            pytest.param(1e16, id="past-repr-threshold"),
        ],
    )
    def test_exponent_floats_round_trip(self, f):
        assert round_trip({"f": f}) == {"f": f}


# --------------------------------------------------------------------------- #
# Strings                                                                      #
# --------------------------------------------------------------------------- #
class TestStrings:
    @pytest.mark.parametrize(
        "s",
        [
            pytest.param("hello world", id="simple"),
            pytest.param("", id="empty"),
            pytest.param("runs/", id="slash"),
            pytest.param("a\nb", id="newline"),
            pytest.param("a\tb", id="tab"),
            pytest.param("héllo", id="unicode"),
            pytest.param("100", id="digits-stay-a-string"),
            pytest.param("true", id="keyword-stays-a-string"),
            pytest.param("a.b.c", id="path-shaped-stays-a-string"),
            pytest.param("# not a comment", id="comment-shaped"),
            pytest.param("[1 2]", id="list-shaped"),
        ],
    )
    def test_strings_round_trip(self, s):
        assert round_trip({"s": s}) == {"s": s}

    def test_string_containing_double_quotes(self):
        """A double-quote in the body lengthens the delimiter run; it does not
        switch to the other quote character."""
        s = 'he said "hi" today'
        assert round_trip({"s": s}) == {"s": s}

    def test_string_containing_single_quotes(self):
        """An apostrophe is ordinary body text; the delimiter stays a double-quote."""
        s = "it's fine"
        assert round_trip({"s": s}) == {"s": s}

    def test_string_containing_both_quote_characters(self):
        """Both quote characters coexist in one body: the apostrophe stays
        literal, and the double-quote run just grows past any run inside."""
        s = """he said "hi" and it's fine"""
        assert round_trip({"s": s}) == {"s": s}

    @pytest.mark.parametrize(
        "s",
        [
            pytest.param('he said "hi"', id="trailing-quote"),
            pytest.param('"hi" he said', id="leading-quote"),
        ],
    )
    def test_string_flush_against_delimiter(self, s):
        assert round_trip({"s": s}) == {"s": s}


# --------------------------------------------------------------------------- #
# Lists                                                                        #
# --------------------------------------------------------------------------- #
class TestLists:
    @pytest.mark.parametrize(
        "lst",
        [
            pytest.param([], id="empty"),
            pytest.param([1, 2, 3], id="ints"),
            pytest.param([100, 20, 25, 30], id="grammar-example"),
            pytest.param(["a", "b"], id="strings"),
            pytest.param([True, False], id="bools"),
            pytest.param([1.5, -2.5], id="floats"),
            pytest.param([1, "a", True, 2.5], id="mixed"),
            pytest.param([[1, 2], [3]], id="nested"),
            pytest.param([[]], id="nested-empty"),
        ],
    )
    def test_lists_round_trip(self, lst):
        assert round_trip({"lst": lst}) == {"lst": lst}

    def test_list_of_anonymous_tables(self):
        d = {"lst": [{"a": 1}, {"b": 2}]}
        assert round_trip(d) == d

    def test_list_of_empty_anonymous_tables(self):
        d = {"lst": [{}]}
        assert round_trip(d) == d

    def test_anonymous_table_holding_a_list(self):
        d = {"lst": [{"inner": [1, 2]}]}
        assert round_trip(d) == d

    def test_bools_in_lists_do_not_degrade_to_ints(self):
        assert round_trip({"lst": [True, False]})["lst"] == [True, False]
        assert all(
            isinstance(x, bool) for x in round_trip({"lst": [True, False]})["lst"]
        )


# --------------------------------------------------------------------------- #
# Tables                                                                       #
# --------------------------------------------------------------------------- #
class TestTables:
    def test_nested_table(self):
        d = {"cfg": {"width": 15, "height": 10}}
        assert round_trip(d) == d

    def test_empty_nested_table(self):
        d = {"cfg": {}}
        assert round_trip(d) == d

    def test_deeply_nested_tables(self):
        d = {"a": {"b": {"c": {"d": 1}}}}
        assert round_trip(d) == d

    def test_sibling_tables(self):
        d = {"one": {"a": 1}, "two": {"b": 2}}
        assert round_trip(d) == d

    def test_scalars_and_tables_interleaved(self):
        d = {"name": "x", "cfg": {"w": 1}, "flag": True, "other": {"h": 2}}
        assert round_trip(d) == d

    def test_table_holding_a_list_of_tables(self):
        d = {"outer": {"items": [{"a": 1}, {"b": 2}]}}
        assert round_trip(d) == d

    def test_field_order_is_preserved(self):
        """Encoding walks the dict in insertion order, and the decoder rebuilds it."""
        d = {"z": 1, "a": 2, "m": 3}
        assert list(round_trip(d)) == ["z", "a", "m"]


# --------------------------------------------------------------------------- #
# Keys the grammar accepts                                                     #
# --------------------------------------------------------------------------- #
class TestValidKeys:
    @pytest.mark.parametrize(
        "key",
        [
            pytest.param("a", id="single-letter"),
            pytest.param("name", id="word"),
            pytest.param("a1", id="trailing-digit"),
            pytest.param("snake_case", id="underscore"),
            pytest.param("aB_9", id="mixed"),
            pytest.param("Uppercase", id="leading-capital"),
        ],
    )
    def test_identifier_keys_round_trip(self, key):
        """A key is an identifier: leading letter, then letters/digits/underscores."""
        assert round_trip({key: 1}) == {key: 1}


# --------------------------------------------------------------------------- #
# dump(): the same contract, written to a file                                 #
# --------------------------------------------------------------------------- #
class TestDumpToFile:
    def test_dump_to_path_object(self, tmp_path: Path):
        d = {"a": 1, "t": {"b": 2}}
        path = tmp_path / "out.mocl"
        mocl.dump(d, path)
        assert mocl.load(path) == d

    def test_dump_to_path_str(self, tmp_path: Path):
        d = {"a": 1}
        path = tmp_path / "out.mocl"
        mocl.dump(d, str(path))
        assert mocl.load(path) == d

    def test_dump_to_path_bytes(self, tmp_path: Path):
        d = {"a": 1}
        path = tmp_path / "out.mocl"
        mocl.dump(d, str(path).encode())
        assert mocl.load(path) == d

    def test_dump_to_open_file_object(self, tmp_path: Path):
        d = {"a": 1}
        path = tmp_path / "out.mocl"
        with open(path, "w", encoding="utf-8") as fh:
            mocl.dump(d, fh)
        assert mocl.load(path) == d

    def test_dump_to_string_io(self):
        """Anything with a .write() is a valid target, not just real files."""
        d = {"a": 1}
        buf = io.StringIO()
        mocl.dump(d, buf)
        assert mocl.loads(buf.getvalue()) == d

    def test_dump_closes_the_file_it_opened(self, tmp_path: Path):
        """dump() owns the handle when given a path, so content is flushed on return."""
        d = {"a": 1}
        path = tmp_path / "out.mocl"
        mocl.dump(d, path)
        assert path.read_text(encoding="utf-8").strip() != ""


# --------------------------------------------------------------------------- #
# Integration: the shipped examples survive a decode/encode/decode cycle       #
# --------------------------------------------------------------------------- #
class TestExampleDocuments:
    @pytest.mark.parametrize("name", ["config.mocl", "test_config.mocl"])
    def test_example_round_trips_through_the_encoder(self, examples_dir: Path, name):
        """load() resolves every path expression, so the result must re-encode cleanly."""
        original = mocl.load(examples_dir / name)
        assert round_trip(original) == original

    @pytest.mark.parametrize("name", ["config.mocl", "test_config.mocl"])
    def test_example_round_trips_through_a_file(
        self, examples_dir: Path, tmp_path: Path, name
    ):
        original = mocl.load(examples_dir / name)
        path = tmp_path / name
        mocl.dump(original, path)
        assert mocl.load(path) == original
