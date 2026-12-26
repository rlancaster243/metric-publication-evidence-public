import ast
import sys
import unittest
from pathlib import Path

ORACLE_DIR = Path(__file__).resolve().parents[1] / "oracle"
ALLOWED_PREFIX = "pilot.oracle"


def _allowed_module(name: str) -> bool:
    root = name.split(".")[0]
    return (
        root in sys.stdlib_module_names
        or name == ALLOWED_PREFIX
        or name.startswith(ALLOWED_PREFIX + ".")
    )


def _find_violations(source: str, filename: str = "<string>") -> list[str]:
    violations: list[str] = []
    tree = ast.parse(source, filename=filename)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not _allowed_module(alias.name):
                    violations.append(f"{filename}:{node.lineno}: disallowed import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                if not _allowed_module(node.module or ""):
                    violations.append(
                        f"{filename}:{node.lineno}: disallowed import from {node.module or ''}"
                    )
            elif node.level >= 2:
                target = "." * node.level + (node.module or "")
                violations.append(
                    f"{filename}:{node.lineno}: relative import escapes {ALLOWED_PREFIX}: {target}"
                )
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            lowered = node.value.lower()
            if ".lean" in lowered or "lake" in lowered:
                violations.append(
                    f"{filename}:{node.lineno}: disallowed string literal {node.value[:40]!r}"
                )
    return violations


class NoFormalImportTests(unittest.TestCase):
    def test_oracle_files_exist(self):
        names = {path.name for path in ORACLE_DIR.glob("*.py")}
        self.assertTrue({"c1.py", "timestamps.py", "publication.py"} <= names)

    def test_imports_and_strings(self):
        for path in sorted(ORACLE_DIR.glob("*.py")):
            with self.subTest(file=path.name):
                self.assertEqual(_find_violations(path.read_text(encoding="utf-8"), str(path)), [])

    def test_checker_rejects_escaping_relative_imports_and_allows_level_one(self):
        self.assertEqual(_find_violations("from . import c1\nfrom .timestamps import parse\n"), [])
        self.assertEqual(_find_violations("import json\nfrom pilot.oracle import c1\n"), [])
        for bad in (
            "from .. import x\n",
            "from ..tools import y\n",
            "from ...other import z\n",
            "import pilot.tools\n",
            "from pilot.tools import ranked_queue\n",
            'x = "foo.lean"\n',
        ):
            with self.subTest(source=bad.strip()):
                self.assertTrue(_find_violations(bad), f"expected violation for: {bad!r}")


if __name__ == "__main__":
    unittest.main()
