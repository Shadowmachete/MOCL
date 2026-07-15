"""Decoder module for MOCL

Converts MOCL-formatted content to Python dictionary
"""

from __future__ import annotations
import io
import pathlib

type MOCLValue = str | int | float | bool | list[MOCLValue]
type MOCLTable = dict[str, MOCLValue | MOCLTable | MOCLPathExpr | MOCLBinopExpr]


class MOCLDecodeError(ValueError):
    """Raised when the MOCL string parsed is invalid."""

    def __init__(self, msg, src, pos):
        src = "".join(src)
        line = src.count("\n", 0, pos) + 1
        col = pos - src.rfind("\n", 0, pos)
        super().__init__(f"{msg}: line {line} col {col}")


class MOCLResolveError(ValueError):
    """Raised when resolving expressions."""


def _is_valid_number(n: str) -> bool:
    # TODO: add support for float exponentials

    n = n.strip()

    if not n:
        return False

    # underscores
    if n[0] == "_" or n[-1] == "_":
        return False
    if "__" in n or "_." in n or "._" in n:
        return False

    # binary
    if n.startswith("0b"):
        digits = n[2:]
        if not digits:
            return False
        return all(c in "01_" for c in digits)

    # octal
    if n.startswith("0o"):
        digits = n[2:]
        if not digits:
            return False
        return all(c in "01234567_" for c in digits)

    # hexadecimal
    if n.startswith("0x"):
        digits = n[2:]
        if not digits:
            return False
        return all(c in "0123456789abcdefABCDEF_" for c in digits)

    # decimal
    if n.count(".") > 1:
        return False

    if "." in n:
        left, right = n.split(".", 1)

        if left == "" or right == "":
            return False

        if left.startswith("0") and len(left) > 1:
            return False

        return all(c in "0123456789_" for c in left) and all(
            c in "0123456789_" for c in right
        )

    # integer
    if len(n) > 1 and n.startswith("0"):
        return False

    return all(c in "0123456789_" for c in n)


def load(f: str | bytes | pathlib.Path | io.TextIOWrapper) -> MOCLTable:
    """Parses named file as MOCL and returns a dictionary

    Args:
        f: Path or a file descriptor to the file to open to read into single dict

    Returns:
        Parsed MOCL file represented as a dictionary

    Raises:
        TypeError -- When f is invalid type
        MOCLDecodeError: Error while decoding MOCL
        FileNotFoundError -- When a non-existing file path is provided
    """

    if isinstance(f, (str, bytes, pathlib.Path)):
        f = open(f, "r", encoding="utf-8")

    if not hasattr(f, "read"):
        raise TypeError("Can only load a file descriptor or filename.")

    return loads(f.read())


def loads(s: str) -> MOCLTable:
    """Parses string as MOCL

    Args:
        s: String to be parsed

    Returns:
        Parsed MOCL file represented as a dictionary

    Raises:
        TypeError -- When f is invalid type
        MOCLDecodeError: Error while decoding MOCL
    """

    if not isinstance(s, str):
        raise TypeError("Expected a string type.")

    decoder = Decoder(s)
    decoder.parse(decoder.root)

    MOCLPathExpr.resolve(decoder.root)
    MOCLBinopExpr.resolve(decoder.root)

    return decoder.root


class Decoder:
    def __init__(self, src: str) -> None:
        self.src = list(src)
        self.i: int = 0
        self.root: MOCLTable = {}
        self.ocurly_count: int = 0

    def _skip_whitespace(self) -> None:
        while self.i < len(self.src) and self.src[self.i] in " \n\r\t":
            self.i += 1

    def parse(self, parent: MOCLTable) -> None:
        while self.i < len(self.src):
            c = self.src[self.i]
            match c:
                case "#" | ";":
                    # comment
                    while self.i < len(self.src) and self.src[self.i] != "\n":
                        self.i += 1

                    if self.i >= len(self.src):
                        return
                case "/":
                    if self.i < len(self.src) - 1 and self.src[self.i + 1] == "/":
                        self.i += 1

                        # comment
                        while self.i < len(self.src) and self.src[self.i] != "\n":
                            self.i += 1

                        if self.i >= len(self.src):
                            return
                case "}":
                    if self.ocurly_count == 0:
                        raise MOCLDecodeError(
                            "Closing curly bracket has no corresponding open bracket",
                            self.src,
                            self.i,
                        )
                    else:
                        self.ocurly_count -= 1
                    break
                case _ if c.isalpha():
                    ident = self.parse_ident()

                    if self.i >= len(self.src):
                        raise MOCLDecodeError(
                            "Lone identifier has no assignment", self.src, self.i
                        )

                    if ident in parent:
                        raise MOCLDecodeError(
                            f"Field {ident} has already been declared in this table",
                            self.src,
                            self.i,
                        )

                    parent[ident] = self.parse_val_or_obj(ident)

                    self._skip_whitespace()

                    while self.i < len(self.src) and self.src[self.i] in "+-*/":
                        op = self.src[self.i]
                        self.i += 1
                        self._skip_whitespace()
                        if self.src[self.i] == "{":
                            if self.i >= len(self.src):
                                raise MOCLDecodeError(
                                    f"Missing object when trying to parse table {ident}",
                                    self.src,
                                    self.i,
                                )

                            right = self.parse_obj()

                            if self.i >= len(self.src) or self.src[self.i] != "}":
                                raise MOCLDecodeError(
                                    f"Missing close curly bracket at the end of table '{ident}'",
                                    self.src,
                                    self.i,
                                )

                            self.i += 1
                        else:
                            if self.i >= len(self.src):
                                raise MOCLDecodeError(
                                    f"Missing value when trying to parse field {ident}",
                                    self.src,
                                    self.i,
                                )

                            right = self.parse_val()

                        parent[ident] = MOCLBinopExpr(parent[ident], right, op)
                        self._skip_whitespace()

                    if self.i >= len(self.src) or self.src[self.i] != ",":
                        raise MOCLDecodeError(
                            f"Missing comma at the end of field '{ident}'",
                            self.src,
                            self.i,
                        )
                case "\n" | " " | "\t":
                    pass
                case _:
                    raise MOCLDecodeError(
                        f"Unexpected character '{c}'", self.src, self.i
                    )
            self.i += 1

    def parse_val_or_obj(self, ident: str) -> MOCLValue | MOCLTable | MOCLPathExpr:
        self._skip_whitespace()

        if self.src[self.i] == "=":
            self.i += 1
            self._skip_whitespace()

            if self.i >= len(self.src):
                raise MOCLDecodeError(
                    f"Missing value when trying to parse field {ident}",
                    self.src,
                    self.i,
                )

            return self.parse_val()

        if self.src[self.i] == "{":
            self.i += 1
            self._skip_whitespace()

            if self.i >= len(self.src):
                raise MOCLDecodeError(
                    f"Missing object when trying to parse table {ident}",
                    self.src,
                    self.i,
                )

            obj = self.parse_obj()

            if self.i >= len(self.src) or self.src[self.i] != "}":
                raise MOCLDecodeError(
                    f"Missing close curly bracket at the end of table '{ident}'",
                    self.src,
                    self.i,
                )

            self.i += 1

            return obj

        raise MOCLDecodeError(
            f"Missing either '{{' to signify table or '=' to signify field after '{ident}'",
            self.src,
            self.i,
        )

    def parse_val(self) -> MOCLValue | MOCLTable | MOCLPathExpr:
        if self.i >= len(self.src):
            raise MOCLDecodeError(
                "Reached EOF when trying to parse val", self.src, self.i
            )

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
            raise MOCLDecodeError(
                f"Unknown character {self.src[self.i]} encountered when parsing value",
                self.src,
                self.i,
            )

        ident = self.parse_ident()
        if ident == "true":
            return True

        if ident == "false":
            return False

        return MOCLPathExpr(ident)

    def parse_ident(self) -> str:
        ident = ""
        while self.i < len(self.src) and (
            self.src[self.i].isalnum()
            or self.src[self.i] == "_"
            or self.src[self.i] == "."
        ):
            ident += self.src[self.i]
            self.i += 1

        return ident

    def parse_obj(self) -> MOCLTable:
        obj = {}
        self.ocurly_count += 1
        self.parse(obj)
        return obj

    def parse_num(self) -> int | float:
        num = ""
        negative = False
        if self.src[self.i] == "-":
            negative = True
            self.i += 1

        while self.i < len(self.src) and (
            self.src[self.i].isnumeric() or self.src[self.i] in "_.abcdefABCDEFox"
        ):
            num += self.src[self.i]
            self.i += 1

        if not _is_valid_number(num):
            raise MOCLDecodeError(
                f"{'-' if negative else ''}{num} is not a valid number",
                self.src,
                self.i,
            )

        if negative:
            num = "-" + num

        try:
            if "." in num:
                return float(num)
            elif num.startswith("0b"):
                return int(num, base=2)
            elif num.startswith("0o"):
                return int(num, base=8)
            elif num.startswith("0x"):
                return int(num, base=16)
            else:
                return int(num)
        except ValueError:
            raise MOCLDecodeError(f"{num} is not a valid number", self.src, self.i)

    def parse_list(self) -> list:
        res = []
        while self.src[self.i] != "]":
            self._skip_whitespace()

            if self.src[self.i] == "]":
                break
            elif self.src[self.i] == "{":
                self.i += 1
                self._skip_whitespace()

                if self.i >= len(self.src):
                    raise MOCLDecodeError(
                        "Reached EOF when trying to parse anonymous table in list",
                        self.src,
                        self.i,
                    )

                res.append(self.parse_obj())

                if self.i >= len(self.src) or self.src[self.i] != "}":
                    raise MOCLDecodeError(
                        "Missing close curly bracket at the end of anonymous table in list",
                        self.src,
                        self.i,
                    )

                self.i += 1
            else:
                res.append(self.parse_val())

            if self.i >= len(self.src):
                raise MOCLDecodeError("Unterminated list", self.src, self.i)

            self._skip_whitespace()

        self.i += 1
        return res

    def parse_string(self) -> str:
        str_delim_char = self.src[self.i]
        str_delim = str_delim_char
        self.i += 1
        while self.src[self.i] == str_delim_char:
            str_delim += self.src[self.i]
            self.i += 1
        res = ""
        str_delim_len = len(str_delim)
        if str_delim_len % 2 == 0:
            print(
                f"Detected a string that starts with an even number of the same token {str_delim_char}, assuming this is just an empty string."
            )
            return res
        _n_str_delim_met = 0
        _in_quotes = False
        while self.i < len(self.src):
            c = self.src[self.i]

            while c == str_delim_char:
                res += c
                self.i += 1

                if self.i >= len(self.src):
                    raise MOCLDecodeError(
                        f"String starting with {str_delim} never terminated",
                        self.src,
                        self.i - 1,
                    )

                c = self.src[self.i]

                if _in_quotes:
                    _n_str_delim_met -= 1

                    if _n_str_delim_met == 0:
                        _in_quotes = False
                        break
                else:
                    _n_str_delim_met += 1

                    if self.i == len(self.src) or c != str_delim_char:
                        if _n_str_delim_met % 2 == 0:
                            # assuming we have an empty string inside the string
                            _n_str_delim_met = 0
                            break

                        _in_quotes = True
                        break

            if str_delim_len == _n_str_delim_met:
                break

            if c != str_delim_char:
                res += c
                self.i += 1

        if self.i >= len(self.src):
            raise MOCLDecodeError(
                f"String starting with {str_delim} never terminated",
                self.src,
                self.i - 1,
            )

        return res[:-str_delim_len]


class MOCLPathExpr:
    """Unresolved expression"""

    RESOLVE_RECURSE_LIMIT = 50

    def __init__(self, path: str):
        self.path = path
        self.resolve_count = 0

    def __repr__(self) -> str:
        return f"PathExpr({self.path})"

    @staticmethod
    def resolve(global_d: MOCLTable, local_d: MOCLTable | None = None) -> None:
        if local_d is None:
            local_d = global_d
        for k, v in local_d.items():
            if isinstance(v, dict):
                MOCLPathExpr.resolve_dict(global_d, v)
            elif isinstance(v, list):
                MOCLPathExpr.resolve_list(global_d, local_d, k, v)
            elif isinstance(v, MOCLBinopExpr):
                MOCLPathExpr.resolve_binop_expr(global_d, local_d, k, v)
            elif isinstance(v, MOCLPathExpr):
                local_d[k] = MOCLPathExpr.resolve_expr(global_d, local_d, k, v)

    @staticmethod
    def resolve_dict(global_d: MOCLTable, local_d: MOCLTable) -> None:
        MOCLPathExpr.resolve(global_d, local_d)

    @staticmethod
    def resolve_binop_expr(
        global_d: MOCLTable, local_d: MOCLTable, k: str, v: MOCLBinopExpr
    ) -> None:
        def resolve_binop_expr_side(
            s: MOCLValue | MOCLPathExpr | MOCLBinopExpr | MOCLTable,
        ) -> MOCLValue | MOCLBinopExpr | MOCLTable:
            if isinstance(s, MOCLBinopExpr):
                MOCLPathExpr.resolve_binop_expr(global_d, local_d, k, s)
            elif isinstance(s, MOCLPathExpr):
                return MOCLPathExpr.resolve_expr(global_d, local_d, k, s)
            elif isinstance(s, dict):
                MOCLPathExpr.resolve_dict(global_d, s)
            return s

        v.left = resolve_binop_expr_side(v.left)
        v.right = resolve_binop_expr_side(v.right)

    @staticmethod
    def resolve_list(global_d: MOCLTable, local_d: MOCLTable, k: str, v: list) -> None:
        for idx, it in enumerate(v):
            if isinstance(it, dict):
                MOCLPathExpr.resolve_dict(global_d, it)
            elif isinstance(it, list):
                MOCLPathExpr.resolve_list(global_d, local_d, k, it)
            elif isinstance(it, MOCLPathExpr):
                result = MOCLPathExpr.resolve_expr(global_d, local_d, k, it)
                if result is v:
                    raise MOCLResolveError(
                        f"Self referential PathExpr detected at index {idx} within list {k}"
                    )

                v[idx] = result

    @staticmethod
    def resolve_expr(
        global_d: MOCLTable, local_d: MOCLTable, k: str, v: MOCLPathExpr
    ) -> MOCLValue | MOCLBinopExpr:
        v.resolve_count += 1

        if v.resolve_count > MOCLPathExpr.RESOLVE_RECURSE_LIMIT:
            raise MOCLResolveError(
                f"Reached resolution loop limit of {MOCLPathExpr.RESOLVE_RECURSE_LIMIT} resolves. Mutual reference likely in {v}"
            )

        path = v.path.split(".")

        for scope in (local_d, global_d):
            prev = prev_dict = curr = scope
            skip_scope = False
            head_in_scope = path[0] in scope

            for p in path:
                if isinstance(curr, dict):
                    prev = prev_dict = curr
                    if p not in curr:
                        if head_in_scope:
                            raise MOCLResolveError(
                                f"Found head segment {path[0]} in scope but unable to index with {p}"
                            )
                        skip_scope = True
                        break
                    curr = curr[p]
                elif isinstance(curr, list):
                    prev = curr
                    if not p.isdecimal():
                        raise MOCLResolveError(
                            "Attempt to index into list with a non-numeric value"
                        )

                    if int(p) >= len(curr):
                        raise MOCLResolveError(
                            f"Provided index {int(p)} to a list with length {len(curr)}"
                        )

                    curr = curr[int(p)]
                else:
                    if head_in_scope:
                        raise MOCLResolveError(
                            f"Found head segment {path[0]} in scope but unable to index with {p}"
                        )
                    skip_scope = True
                    break

            if skip_scope:
                continue

            if isinstance(curr, MOCLPathExpr):
                if curr is v:
                    raise MOCLResolveError(
                        f"Self referential PathExpr detected when resolving {k}"
                    )

                result = ""
                if isinstance(prev, dict):
                    result = MOCLPathExpr.resolve_expr(global_d, prev, path[-1], curr)
                    prev[path[-1]] = result
                elif isinstance(prev, list):
                    result = MOCLPathExpr.resolve_expr(
                        global_d, prev_dict, path[-1], curr
                    )
                    prev[int(path[-1])] = result
                return result

            if not isinstance(curr, dict):
                return curr

        raise MOCLResolveError(
            f"Cannot find value when resolving {k}: {'.'.join(path)}"
        )


class MOCLBinopExpr:
    """Unresolved binary operand expression"""

    def __init__(
        self,
        left: MOCLValue | MOCLPathExpr | MOCLBinopExpr | MOCLTable,
        right: MOCLValue | MOCLPathExpr | MOCLBinopExpr | MOCLTable,
        op: str,
    ):
        self.left = left
        self.right = right
        self.op = op

    def __repr__(self) -> str:
        return f"BinopExpr({self.left}, {self.op}, {self.right})"

    @staticmethod
    def resolve(d: MOCLTable) -> None:
        for k, v in d.items():
            if isinstance(v, dict):
                MOCLBinopExpr.resolve(v)
            elif isinstance(v, MOCLBinopExpr):
                d[k] = MOCLBinopExpr.resolve_expr(v)

    @staticmethod
    def resolve_expr(binop: MOCLBinopExpr) -> MOCLValue:
        assert isinstance(binop, MOCLBinopExpr)

        left = binop.left
        if isinstance(left, MOCLBinopExpr):
            left = MOCLBinopExpr.resolve_expr(left)

        right = binop.right
        if isinstance(right, MOCLBinopExpr):
            right = MOCLBinopExpr.resolve_expr(right)

        if isinstance(left, MOCLPathExpr) or isinstance(right, MOCLPathExpr):
            raise MOCLResolveError(
                "Something went wrong. Should have resolved all path expressions before handling binop expressions"
            )

        if (
            isinstance(left, dict)
            or isinstance(right, dict)
            or isinstance(left, list)
            or isinstance(right, list)
            or type(left) is bool
            or type(right) is bool
        ):
            raise MOCLResolveError(
                "Binary operations in mocl only support numerals (int, float) and strings, got at least one dict / list / bool"
            )

        if (isinstance(left, str) and not isinstance(right, str)) or (
            not isinstance(left, str) and isinstance(right, str)
        ):
            raise MOCLResolveError(
                "Binary operations in mocl are only valid between 2 strings or between 2 numeric types (int, float)"
            )

        if isinstance(left, str) and isinstance(right, str):
            if binop.op != "+":
                raise MOCLResolveError(
                    f"Strings can only be concatenated with '+', got '{binop.op}'"
                )
            return left + right

        assert not isinstance(left, str) and not isinstance(right, str)

        match binop.op:
            case "+":
                return left + right
            case "-":
                return left - right
            case "*":
                return left * right
            case "/":
                if isinstance(left, int) and isinstance(right, int):
                    try:
                        return left // right
                    except ZeroDivisionError:
                        raise MOCLResolveError("Integer division by 0")

                try:
                    return left / right
                except ZeroDivisionError:
                    raise MOCLResolveError("Float division by 0")
        return ""
