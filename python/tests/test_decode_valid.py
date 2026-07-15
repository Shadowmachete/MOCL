"""Happy-path sanity tests.

These exist so the error suite means something: they assert that the parser
accepts well-formed documents and resolves path expressions, rather than
rejecting everything.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import mocl


def test_empty_document_is_empty_dict():
    assert mocl.loads("") == {}


def test_scalar_datatypes_round_trip():
    src = 'name = "x", n = 100, f = 1.5, b = true, c = false, neg = -7, lst = [1 2 3],'
    assert mocl.loads(src) == {
        "name": "x",
        "n": 100,
        "f": 1.5,
        "b": True,
        "c": False,
        "neg": -7,
        "lst": [1, 2, 3],
    }


def test_nested_tables():
    src = "outer {\n  inner {\n    leaf = 1,\n  },\n},"
    assert mocl.loads(src) == {"outer": {"inner": {"leaf": 1}}}


@pytest.mark.parametrize("comment", ["// c", "# c", "; c"])
def test_comment_styles_are_ignored(comment):
    assert mocl.loads(f"{comment}\na = 1,") == {"a": 1}


def test_path_expression_resolves_sibling():
    """`y = x` inside the same table resolves to x's value."""
    result = mocl.loads("t {\n  x = 5,\n  y = x,\n},")
    assert result == {"t": {"x": 5, "y": 5}}


def test_example_config_resolves(examples_dir: Path):
    result = mocl.load(str(examples_dir / "config.mocl"))
    assert result["config"]["y"] == 5  # y = x, x = 5
    assert result["config"]["z"] == 5  # z = x
    assert result["config"]["padding"] == [100, 20, 25, 30]


def test_example_test_config_resolves_paths(examples_dir: Path):
    result = mocl.load(str(examples_dir / "test_config.mocl"))
    model = result["model"]
    # sample_rate = model.sample_rate ; batch_size = model.train_ds.batch_size
    assert model["train_ds"]["sample_rate"] == 16000
    assert model["val_ds"]["batch_size"] == 32
    assert model["val_ds"]["num_workers"] == 16


# --------------------------------------------------------------------------- #
# Well-formed numeric literals                                                 #
# --------------------------------------------------------------------------- #
class TestValidNumbers:
    """Numeric literals the grammar accepts, with their parsed values.

    ``type`` is asserted alongside the value so an ``int`` literal never
    silently satisfies a ``float`` expectation (``1 == 1.0`` is ``True``).
    """

    @pytest.mark.parametrize(
        "literal, expected",
        [
            # decimal integers
            pytest.param("0", 0, id="zero"),
            pytest.param("7", 7, id="single-digit"),
            pytest.param("100", 100, id="multi-digit"),
            pytest.param("-7", -7, id="negative"),
            pytest.param("-100", -100, id="negative-multi-digit"),
            # underscore digit separators
            pytest.param("1_000", 1000, id="underscore-thousands"),
            pytest.param("1_000_000", 1000000, id="underscore-millions"),
            pytest.param("1_2_3", 123, id="underscore-every-digit"),
            pytest.param("-1_000", -1000, id="negative-underscore"),
            # hexadecimal
            pytest.param("0x0", 0, id="hex-zero"),
            pytest.param("0x10", 16, id="hex-digits-only"),
            pytest.param("0xff", 255, id="hex-lowercase"),
            pytest.param("0xFF", 255, id="hex-uppercase"),
            pytest.param("0xa", 10, id="hex-letter-a"),
            pytest.param("0xb", 11, id="hex-letter-b"),
            pytest.param("0xdeadbeef", 3735928559, id="hex-long"),
            pytest.param("0xdead_beef", 3735928559, id="hex-underscore"),
            # octal
            pytest.param("0o0", 0, id="octal-zero"),
            pytest.param("0o17", 15, id="octal"),
            pytest.param("0o777", 511, id="octal-long"),
            # binary
            pytest.param("0b0", 0, id="binary-zero"),
            pytest.param("0b101", 5, id="binary"),
            pytest.param("0b1111", 15, id="binary-long"),
            pytest.param("0b1010_1010", 170, id="binary-underscore"),
        ],
    )
    def test_valid_integer_parses(self, literal, expected):
        result = mocl.loads(f"a = {literal},")["a"]
        assert result == expected
        assert type(result) is int

    @pytest.mark.parametrize(
        "literal, expected",
        [
            pytest.param("1.5", 1.5, id="simple"),
            pytest.param("123.45", 123.45, id="multi-digit"),
            pytest.param("0.1", 0.1, id="leading-zero-fraction"),
            pytest.param("0.0", 0.0, id="zero"),
            pytest.param("47.0", 47.0, id="trailing-zero"),
            pytest.param("-3.14", -3.14, id="negative"),
            pytest.param("-0.5", -0.5, id="negative-sub-one"),
            pytest.param("3.141_592", 3.141592, id="underscore-fraction"),
        ],
    )
    def test_valid_float_parses(self, literal, expected):
        result = mocl.loads(f"a = {literal},")["a"]
        assert result == expected
        assert type(result) is float


# --------------------------------------------------------------------------- #
# Path-expression resolution inside lists                                      #
# --------------------------------------------------------------------------- #
class TestListResolution:
    """Path expressions used as list elements resolve to their target value.

    Only flat lists of scalars/paths are covered here; nested lists and
    anonymous tables inside lists are deliberately out of scope (undecided).
    """

    def test_sibling_path_in_list(self):
        assert mocl.loads("x = 5,\nl = [x x x],") == {"x": 5, "l": [5, 5, 5]}

    def test_absolute_path_in_list(self):
        result = mocl.loads("m {\n x = 7,\n},\nl = [m.x m.x],")
        assert result == {"m": {"x": 7}, "l": [7, 7]}

    def test_mixed_scalars_and_paths_in_list(self):
        assert mocl.loads("x = 5,\nl = [1 x 3],") == {"x": 5, "l": [1, 5, 3]}

    def test_forward_reference_in_list(self):
        """A list element may reference a key defined later in the document."""
        assert mocl.loads("l = [x x],\nx = 9,") == {"l": [9, 9], "x": 9}

    def test_path_in_list_uses_local_scope(self):
        """Bare names inside a list resolve against the enclosing table."""
        result = mocl.loads("t {\n a = 1,\n l = [a a],\n},")
        assert result == {"t": {"a": 1, "l": [1, 1]}}

    def test_list_element_resolves_transitively(self):
        """A list element may point at another path expression."""
        assert mocl.loads("a = 1,\nb = a,\nl = [b b],") == {
            "a": 1,
            "b": 1,
            "l": [1, 1],
        }


# --------------------------------------------------------------------------- #
# Repeated-delimiter strings                                                   #
# --------------------------------------------------------------------------- #
class TestRepeatedDelimiterStrings:
    """Strings opened by an odd run (> 1) of the same quote character.

    An odd number of quotes opens a string whose body runs until that same run
    reappears, so the body may hold lone quotes without escaping. This is the
    form ``dumps`` now emits for a body containing ``"`` -- it lengthens the
    delimiter by two until the run no longer occurs in the body -- so the
    decoder has to read it back. Bodies here deliberately never start or end
    with a quote, to isolate the run-matching logic from the separate question
    of a delimiter sitting flush against a body quote.
    """

    @pytest.mark.parametrize(
        "src, expected",
        [
            pytest.param('s = """hello""",', "hello", id="triple"),
            pytest.param('s = """a "b" c""",', 'a "b" c', id="triple-lone-quotes"),
            pytest.param('s = """a""b""",', 'a""b', id="triple-embedded-pair"),
            pytest.param('s = """""x""""",', "x", id="quintuple"),
        ],
    )
    def test_odd_delimiter_run_decodes_body(self, src, expected):
        assert mocl.loads(src) == {"s": expected}
