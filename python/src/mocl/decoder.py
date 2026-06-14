"""Decoder module for MOCL

Converts MOCL-formatted content to Python dictionary
"""

from __future__ import annotations
import io
import pathlib


def _is_valid_number(n: str) -> bool:
    n = n.strip()
    if not n:
        return False
    if n[0] == "_":
        return False
    if n[-1] == "_":
        return False
    if "_." in n:
        return False
    if "._" in n:
        return False
    if len(n) == 1:
        return True
    if n[0] == "0" and n[1] not in ".obx":
        return False
    if "__" in n:
        return False
    return True


def load(f: str | bytes | pathlib.Path | io.TextIOWrapper) -> dict:
    """Parses named file as mocl and returns a dictionary

    Args:
        f: Path to the file to open to read into single dict
           or a file descriptor

    Returns:
        Parsed mocl file represented as a dictionary

    Raises:
        TypeError -- When f is invalid type
        MoclDecodeError: Error while decoding toml
        FileNotFoundError -- When a non-existing file path is provided
    """

    if isinstance(f, (str, bytes, pathlib.Path)):
        f = open(f, "r", encoding="utf-8")

    if not f.read:
        raise TypeError("Can only load a file descriptor or filename")

    return loads(f.read())


def loads(s: str) -> dict:
    """Parses string as mocl

    Args:
        s: String to be parsed

    Returns:
        Parsed mocl file represented as a dictionary

    Raises:
        TypeError -- When f is invalid type
        MoclDecodeError: Error while decoding toml
    """

    if not isinstance(s, str):
        raise TypeError("Expected a string type")

    parser = Parser(s)
    parser.parse(parser.root)

    PathExpr.resolve(parser.root)

    return parser.root


class Parser:
    def __init__(self, src: str) -> None:
        self.src = list(src)
        self.i: int = 0
        self.root: dict = {}

    def _skip_whitespace(self) -> None:
        while self.src[self.i] in " \n\r":
            self.i += 1

    def parse(self, parent: dict) -> None:
        while self.i < len(self.src):
            c = self.src[self.i]
            match c:
                case "#" | ";":
                    # comment
                    while self.src[self.i] != "\n":
                        self.i += 1
                case "/":
                    if self.src[self.i + 1] == "/":
                        self.i += 1
                        # comment
                        while self.src[self.i] != "\n":
                            self.i += 1
                case "}":
                    self.i += 1
                    break
                case _ if c.isalpha():
                    ident = self.parse_ident()

                    self._skip_whitespace()

                    if self.src[self.i] == "=":
                        self.i += 1
                        self._skip_whitespace()
                        parent[ident] = self.parse_val()
                    elif self.src[self.i] == "{":
                        self.i += 1
                        self._skip_whitespace()
                        parent[ident] = self.parse_obj()

                    if self.src[self.i] != ",":
                        print(f"Missing comma at the end of field '{ident}'")
                case _ if c.isnumeric():
                    self.parse_val()
                case "\n" | " " | "\t":
                    pass
                case _:
                    print("Unknown character ", c)
            self.i += 1

    def parse_val(self) -> str | int | float | bool | list | dict | PathExpr:
        if self.src[self.i].isnumeric():
            return self.parse_num()

        if self.src[self.i] == "-" and self.src[self.i + 1].isnumeric():
            return self.parse_num()

        if self.src[self.i] == '"' or self.src[self.i] == "'":
            return self.parse_string()

        if self.src[self.i] == "[":
            self.i += 1
            return self.parse_list()

        if not self.src[self.i].isalpha():
            print("Unknown value ", self.src[self.i])
            return 0

        ident = self.parse_ident()
        if ident == "true":
            return True

        if ident == "false":
            return False

        return PathExpr(ident)

    def parse_ident(self) -> str:
        ident = ""
        while (
            self.src[self.i].isalnum()
            or self.src[self.i] == "_"
            or self.src[self.i] == "."
        ):
            ident += self.src[self.i]
            self.i += 1

        return ident

    def parse_obj(self) -> dict:
        obj = {}
        self.parse(obj)
        return obj

    def parse_num(self) -> int | float:
        if self.src[self.i] == "-":
            num = "-"
            self.i += 1
        else:
            num = ""

        while self.src[self.i].isnumeric() or self.src[self.i] in "_.obx":
            num += self.src[self.i]
            self.i += 1

        if not _is_valid_number(num):
            raise ValueError(f"{num} is not a valid number")

        if "." in num:
            return float(num)

        return int(num)

    def parse_list(self) -> list:
        res = []
        while self.src[self.i] != "]":
            res.append(self.parse_val())
            if self.src[self.i] == " ":
                self.i += 1

        self.i += 1
        return res

    def parse_string(self) -> str:
        str_start_char = self.src[self.i]
        str_start = str_start_char
        self.i += 1
        while self.src[self.i] == str_start_char:
            str_start += self.src[self.i]
            self.i += 1
        res = ""
        str_start_len = len(str_start)
        while (
            self.i < len(self.src)
            and not (str_start_len == 1 and self.src[self.i] == str_start)
            and not (
                str_start_len > 1
                and res[-str_start_len + 1 :] + self.src[self.i] != str_start
            )
        ):
            res += self.src[self.i]
            self.i += 1

        if self.i >= len(self.src):
            raise ValueError(f"String starting with {str_start} never terminated")

        self.i += 1

        return res if str_start_len == 1 else res[: -str_start_len + 1]


class PathExpr:
    """Unresolved expression"""

    def __init__(self, path: str):
        self.path = path

    def __repr__(self) -> str:
        return f"PathExpr({self.path})"

    @staticmethod
    def resolve(global_d: dict, local_d: dict = {}) -> None:
        if local_d == {}:
            local_d = global_d
        for k, v in local_d.items():
            if isinstance(v, dict):
                PathExpr.resolve(global_d, v)
            elif isinstance(v, PathExpr):
                PathExpr.resolve_expr(global_d, local_d, k, v)

    @staticmethod
    def resolve_expr(global_d: dict, local_d: dict, k: str, v: PathExpr) -> None:
        path = v.path.split(".")
        curr = local_d
        for p in path:
            curr = curr.get(p, {})
        if curr:
            local_d[k] = curr
            return

        curr = global_d
        for p in path:
            curr = curr.get(p, {})
        if curr:
            local_d[k] = curr
            return

        local_d[k] = "MISSING"
