"""Source-level helpers for the CI axiom gate (.github/workflows/ci.yml).

Usage:
  python3 -I scripts/lean_gate.py strip FILE
      Print FILE twice with every comment (`--` line comments; `/- -/`, `/-- -/`, `/-! -/`
      block comments, nested) and every string or char literal blanked to spaces: first
      with string `{...}` holes kept as code, then with strings blanked whole (see strip()).
      Newlines are kept, so a line N of the source is line N or N + (source lines) here.
  python3 -I scripts/lean_gate.py theorems FILE...
      Print the fully qualified name of every `theorem`/`lemma` declared in the files,
      one per line, resolving `namespace`/`section`/`mutual`/`end` scopes and `_root_`.

Fails closed (exit 2) on an unterminated comment or literal, an unbalanced `end`, or a
theorem/lemma line whose name cannot be read. Stdlib only.
"""

from __future__ import annotations

import re
import sys


class GateError(Exception):
    pass


RAW_OPEN = re.compile(r'r(#*)"')
CHAR_LIT = re.compile(r"'(\\(x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|.)|[^\\'\n])'")


def _ident_char(c: str) -> bool:
    return c.isalnum() or c in "_'!?" or c in "₀₁₂₃₄₅₆₇₈₉"


def strip(text: str, holes: bool = True) -> str:
    """Blank comments and string/char literals; keep newlines.

    holes=True keeps the `{...}` holes of every string literal as code (they are code under
    `s!`, `m!`, `f!`, `throwError`); holes=False blanks every string whole. Neither reading
    alone is safe (a plain "a{" ... "}" pair hides code in the first; an interpolation hides
    code in the second), so the source ban scans both.
    """
    out: list[str] = []
    end = _scan_code(text, 0, out, in_hole=False, holes=holes)
    if end != len(text):
        raise GateError("unbalanced `}`")
    return "".join(out)


def _blank(out: list[str], s: str) -> None:
    out.append("".join("\n" if ch == "\n" else " " for ch in s))


def _scan_string(text: str, i: int, out: list[str], holes: bool) -> int:
    """text[i] is the opening quote of a non-raw string; return the index after the close."""
    n = len(text)
    _blank(out, '"')
    j = i + 1
    start = j
    while True:
        if j >= n:
            raise GateError("unterminated string literal")
        ch = text[j]
        if ch == "\\":
            j += 2
        elif ch == '"':
            _blank(out, text[start : j + 1])
            return j + 1
        elif ch == "{" and holes:
            _blank(out, text[start : j + 1])
            j = _scan_code(text, j + 1, out, in_hole=True, holes=True)
            if j >= n or text[j] != "}":
                raise GateError("unterminated interpolation hole")
            _blank(out, "}")
            j += 1
            start = j
        else:
            j += 1


def _scan_code(text: str, i: int, out: list[str], in_hole: bool, holes: bool) -> int:
    """Copy code from i; in a hole, stop at the `}` that closes it and return its index."""
    n = len(text)
    depth = 0

    def blank(s: str) -> None:
        _blank(out, s)

    while i < n:
        c = text[i]
        two = text[i : i + 2]
        if in_hole and c == "}" and depth == 0:
            return i
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0 and not in_hole:
                raise GateError("unbalanced `}`")
        if c == "«":
            # A `«...»` quoted name is code; a `/-`, `--`, `"` or `'` inside it opens nothing.
            j = text.find("»", i + 1)
            if j < 0:
                raise GateError("unterminated `«` name")
            out.append(text[i : j + 1])
            i = j + 1
            continue
        if two == "--":
            j = text.find("\n", i)
            j = n if j < 0 else j
            blank(text[i:j])
            i = j
        elif two == "/-":
            cdepth, j = 1, i + 2
            while cdepth:
                if j >= n:
                    raise GateError("unterminated block comment")
                if text.startswith("/-", j):
                    cdepth, j = cdepth + 1, j + 2
                elif text.startswith("-/", j):
                    cdepth, j = cdepth - 1, j + 2
                else:
                    j += 1
            blank(text[i:j])
            i = j
        elif c == '"':
            if in_hole:
                # A string inside a hole would hide code from both readings; fail closed.
                raise GateError("string literal inside an interpolation hole")
            i = _scan_string(text, i, out, holes)
        elif c == "r" and (i == 0 or not _ident_char(text[i - 1])) and RAW_OPEN.match(text, i):
            if in_hole:
                raise GateError("string literal inside an interpolation hole")
            hashes = len(RAW_OPEN.match(text, i).group(1))
            close = '"' + "#" * hashes
            j = text.find(close, i + 2 + hashes)
            if j < 0:
                raise GateError("unterminated raw string literal")
            j += len(close)
            blank(text[i:j])
            i = j
        elif c == "'" and (i == 0 or not _ident_char(text[i - 1])):
            m = CHAR_LIT.match(text, i)
            if m:
                blank(m.group(0))
                i += len(m.group(0))
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    if depth > 0 and not in_hole:
        raise GateError("unclosed `{`")
    return i


_MODS = r"(?:(?:private|protected|noncomputable|nonrec|public)\s+)*"
_ATTRS = r"(?:@\[[^\]]*\]\s*)?"
THEOREM_LINE = re.compile(r"^\s*" + _ATTRS + _MODS + r"(?:theorem|lemma)(?:\s|$)")
THEOREM_NAME = re.compile(r"^\s*" + _ATTRS + _MODS + r"(?:theorem|lemma)\s+([^\s(:{\[]+)")
NAMESPACE = re.compile(r"^\s*namespace\s+(\S+)\s*$")
SECTION = re.compile(r"^\s*" + _MODS + r"section(?:\s+(\S+))?\s*$")
MUTUAL = re.compile(r"^\s*mutual\s*$")
END = re.compile(r"^\s*end(?:\s+(\S+))?\s*$")
THEOREM_WORD = re.compile(r"(?<![\w.'])(?:theorem|lemma)(?![\w'])")


def theorems(path: str, text: str) -> list[str]:
    scopes: list[tuple[str, str]] = []  # (kind, one name component or "")
    names: list[str] = []
    for lineno, line in enumerate(strip(text).split("\n"), 1):
        where = f"{path}:{lineno}"
        if m := NAMESPACE.match(line):
            scopes += [("namespace", p) for p in m.group(1).split(".")]
        elif m := SECTION.match(line):
            parts = m.group(1).split(".") if m.group(1) else [""]
            scopes += [("section", p) for p in parts]
        elif MUTUAL.match(line):
            scopes.append(("mutual", ""))
        elif m := END.match(line):
            parts = m.group(1).split(".") if m.group(1) else [""]
            if len(parts) > len(scopes):
                raise GateError(f"{where}: `end` without an open scope")
            closing = scopes[len(scopes) - len(parts) :]
            if [p for _, p in closing] != parts:
                raise GateError(f"{where}: `end` does not match the open scope")
            del scopes[len(scopes) - len(parts) :]
        elif THEOREM_LINE.match(line):
            m = THEOREM_NAME.match(line)
            if not m:
                raise GateError(f"{where}: cannot read the theorem name")
            name = m.group(1)
            if name.startswith("_root_."):
                names.append(name[len("_root_.") :])
            else:
                prefix = [p for k, p in scopes if k == "namespace"]
                names.append(".".join(prefix + [name]))
    if scopes:
        raise GateError(f"{path}: scope left open at end of file")
    # A theorem not at the start of its line (`open X in theorem t`) would escape the scan.
    words = len(THEOREM_WORD.findall(strip(text)))
    if words != len(names):
        raise GateError(f"{path}: {words} theorem/lemma keywords but {len(names)} names read")
    return names


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "strip":
            with open(argv[1], encoding="utf-8") as f:
                text = f.read()
            sys.stdout.write(strip(text, holes=True) + "\n" + strip(text, holes=False))
            return 0
        if len(argv) >= 2 and argv[0] == "theorems":
            for path in argv[1:]:
                with open(path, encoding="utf-8") as f:
                    for name in theorems(path, f.read()):
                        print(name)
            return 0
    except (GateError, OSError, UnicodeDecodeError) as exc:
        print(f"lean_gate: {exc}", file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
