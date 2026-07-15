"""Shared pytest fixtures and the decode-error contract for the MOCL test suite.

The grammar (see ../GRAMMAR.md) covers every datatype except binary operations,
which are not implemented yet and are therefore not exercised here.

The suite describes the intended contract, expressed purely with built-in
Python exceptions:

* a malformed MOCL document raises one of the decoder's ``ValueError``
  subclasses -- ``MOCLDecodeError`` (parse phase) or ``MOCLResolveError``
  (resolution phase); ``ValueError`` is the Pythonic base for "right type,
  wrong value", the same choice ``json`` makes for ``json.JSONDecodeError``;
* a Python object the grammar cannot express raises ``MOCLEncodeError``,
  the encoder's own ``ValueError`` subclass;
* a wrong *argument* type raises ``TypeError``;
* a missing file raises ``FileNotFoundError``.

``DECODE_ERROR`` and ``ENCODE_ERROR`` (below) name those exception families in
one place, so the contract can be retargeted -- e.g. at a shared ``MOCLError``
base if one is added -- without rewriting any tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mocl.decoder import MOCLDecodeError, MOCLResolveError
from mocl.encoder import MOCLEncodeError

# The exception family a malformed document is expected to raise: the decoder's
# own ``ValueError`` subclasses -- ``MOCLDecodeError`` for parse-phase failures
# and ``MOCLResolveError`` for path-expression resolution failures.
DECODE_ERROR = (MOCLDecodeError, MOCLResolveError)

# The exception family an unencodable Python object is expected to raise. A
# tuple of one for now, kept parallel to ``DECODE_ERROR`` so both retarget the
# same way.
ENCODE_ERROR = (MOCLEncodeError,)

# <repo root>/examples/ holds the shared fixture documents.
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


@pytest.fixture
def decode_error():
    """The exception type a malformed MOCL document must raise."""
    return DECODE_ERROR


@pytest.fixture
def encode_error():
    """The exception type an unencodable Python object must raise."""
    return ENCODE_ERROR


@pytest.fixture
def examples_dir() -> Path:
    return EXAMPLES


@pytest.fixture
def write_mocl(tmp_path: Path):
    """Return a helper that writes MOCL text to a temp file and yields its path."""

    def _write(content: str, name: str = "doc.mocl") -> Path:
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path

    return _write
