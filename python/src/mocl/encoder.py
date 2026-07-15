"""Encoder module for MOCL

Converts Python dictionary to MOCL-formatted content
"""

from __future__ import annotations
import io
import pathlib
from typing import Any

from mocl.decoder import _is_valid_number

type MOCLValue = str | int | float | bool | list[MOCLValue]
type MOCLTable = dict[str, MOCLValue | MOCLTable]


class MOCLEncodeError(ValueError):
    """Raised when the dictionary to convert into MOCL-string is ill-formatted."""


def dump(d: MOCLTable, f: str | bytes | pathlib.Path | io.TextIOWrapper) -> None:
    """Dumps a dictionary to a MOCL file

    Args:
        d: Dictionary to be dumped into MOCL content
        f: Path or a file descriptor to the file to dump the MOCL content

    Returns:
        None

    Raises:
        TypeError -- When f is invalid type
        MOCLEncodeError: Error while encoding MOCL
        FileNotFoundError -- When a non-existing file path is provided
    """

    if isinstance(f, (str, bytes, pathlib.Path)):
        f = open(f, "w", encoding="utf-8")

    if not hasattr(f, "write"):
        raise TypeError("Can only dump to a file descriptor or filename.")

    f.write(dumps(d))


def dumps(d: MOCLTable) -> str:
    """Dumps a dictionary to a MOCL-formatted string

    Args:
        d: Dictionary to be dumped into MOCL content

    Returns:
        MOCL content as a formatted string

    Raises:
        MOCLEncodeError: Error while encoding MOCL
    """

    if not isinstance(d, dict):
        raise TypeError(f"Expected a dictionary type. Got {type(d)}")

    encoder = Encoder(d)
    encoder.encode()

    return encoder.res


class Encoder:
    RECURSION_LIMIT = 50

    def __init__(self, d: dict) -> None:
        self.d = d
        self.res = ""
        self.depth = -1

    def _assert_type(self, v: Any) -> None:
        if not isinstance(v, (str, int, float, bool)):
            raise MOCLEncodeError(
                f"MOCL only supports strings, ints, floats and booleans. Got {type(v)}"
            )

    def _print_depth(self) -> None:
        self.res += self.depth * "\t"

    def encode(self, v: MOCLValue | MOCLTable | None = None) -> None:
        if v is None:
            self.encode_dict(self.d)
        elif isinstance(v, dict):
            self.res += "{\n"

            self.encode_dict(v)

            self._print_depth()
            self.res += "}"
        elif isinstance(v, list):
            self.res += "[\n"

            self.encode_list(v)

            self._print_depth()
            self.res += "]"
        elif isinstance(v, str):
            # find the longest (odd-length) string of " or ' that is
            # not contained in the string

            if not v:
                self.res += '""'
                return

            if v[0] != '"' and v[-1] != '"':
                str_delim = '"'
                while str_delim in v:
                    str_delim += '""'
            else:
                str_delim = "'"
                while str_delim in v:
                    str_delim += "''"
            self.res += f"{str_delim}{v}{str_delim}"
        elif isinstance(v, bool):
            self.res += "true" if v else "false"
        elif isinstance(v, (int, float)):
            if not _is_valid_number(str(abs(v))):
                raise MOCLEncodeError(
                    f"The number provided {v} is not currently supported by MOCL"
                )
            self.res += f"{v}"
        else:
            self._assert_type(v)

    def encode_dict(self, d: dict) -> None:
        self.depth += 1

        if self.depth > self.RECURSION_LIMIT:
            raise MOCLEncodeError(
                f"Reached encoding recursion limit of {self.RECURSION_LIMIT}. Circular reference likely in {d}"
            )

        for k, v in d.items():
            self._print_depth()
            if not isinstance(k, str):
                raise MOCLEncodeError("MOCL only supports string keys")

            if any(c in k for c in [" ", "\t", "\r", "\n"]):
                raise MOCLEncodeError("MOCL key cannot contain whitespace character")

            if "." in k:
                raise MOCLEncodeError(
                    'MOCL key cannot contain ".", token reserved for PathExpr'
                )

            if k == "true" or k == "false":
                raise MOCLEncodeError(f'MOCL key cannot be builtin "{k}"')

            if not k.replace("_", "").isalnum():
                raise MOCLEncodeError(
                    f'MOCL key only supports alphanumeric characters and underscores, got "{k}"'
                )

            if not k[0].isalpha():
                raise MOCLEncodeError("MOCL key must start with a letter")

            self.res += f"{k} "

            if not isinstance(v, dict):
                self.res += "= "

            self.encode(v)

            self.res += ",\n"
        self.depth -= 1

    def encode_list(self, l: list) -> None:
        self.depth += 1
        if self.depth > self.RECURSION_LIMIT:
            raise MOCLEncodeError(
                f"Reached encoding recursion limit of {self.RECURSION_LIMIT}. Circular reference likely in {l}"
            )

        self._print_depth()
        for idx, i in enumerate(l):
            self.encode(i)

            if idx < len(l) - 1:
                self.res += " "
        self.depth -= 1
