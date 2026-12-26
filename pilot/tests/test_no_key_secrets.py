"""Static guard: no workflow reads a live provider key from GitHub secrets.

Owner ruling: live provider keys never go into GitHub secrets. The live run is
operator-run locally (scripts/pilot-live-local.sh, docs/G7-DRY-RUN.md) with keys
only in the operator's environment. This test reads workflow text only.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from pilot.models.redact import KEY_ENV_NAMES
from pilot.tests import netguard

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"

# secrets.NAME, secrets['NAME'], secrets["NAME"]. No space after the dot, so prose such
# as "GitHub secrets. Gemini ..." in a comment is not read as a reference.
SECRET_REF_RE = re.compile(r"""\bsecrets\s*(?:\.([A-Za-z_][A-Za-z0-9_-]*)|\[\s*['"]([^'"]+)['"]\s*\])""")
# Provider-key-looking secret names: the CLI's key env names, any provider name, any *API_KEY.
PROVIDER_KEY_RE = re.compile(r"DEEPSEEK|GEMINI|GOOGLE|OPENAI|ANTHROPIC|API_?KEY", re.IGNORECASE)
EXPR_RE = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
# Whole-secrets-context leaks that would hand any provider key to a job.
BULK_SECRETS_RE = re.compile(r"""secrets\s*:\s*inherit\b|toJSON\s*\(\s*secrets\s*\)|\bsecrets\s*\[\s*[^'"\s]""", re.IGNORECASE)


def setUpModule():
    netguard.block()


def secret_violations(text: str) -> list[str]:
    hits = []
    for match in SECRET_REF_RE.finditer(text):
        name = match.group(1) or match.group(2)
        if name in KEY_ENV_NAMES or PROVIDER_KEY_RE.search(name):
            hits.append(f"secrets reference {name}")
    # Any ${{ }} expression naming secrets and a provider key, however it is spaced.
    for match in EXPR_RE.finditer(text):
        expr = match.group(1)
        if re.search(r"\bsecrets\b", expr) and PROVIDER_KEY_RE.search(expr):
            hits.append(f"expression {match.group(0)!r}")
    hits += [f"bulk secrets use {m.group(0)!r}" for m in BULK_SECRETS_RE.finditer(text)]
    # A key env var wired from any expression (secrets, vars, inputs, env) in a workflow.
    for name in KEY_ENV_NAMES:
        if re.search(rf"\b{re.escape(name)}\s*:\s*\S*\$\{{\{{", text):
            hits.append(f"{name} assigned from an expression")
    return hits


def workflow_files() -> list[Path]:
    return sorted(p for p in WORKFLOWS_DIR.iterdir() if p.suffix in (".yml", ".yaml") and p.is_file())


class NoProviderKeySecretsTest(unittest.TestCase):
    def test_workflows_exist(self):
        names = {p.name for p in workflow_files()}
        self.assertIn("pilot-run.yml", names)
        self.assertIn("pilot-replay.yml", names)

    def test_no_workflow_references_a_provider_key_secret(self):
        problems = {}
        for path in workflow_files():
            hits = secret_violations(path.read_text(encoding="utf-8"))
            if hits:
                problems[path.name] = hits
        self.assertEqual(problems, {}, "live provider keys never go into GitHub secrets (owner ruling)")

    def test_pilot_run_uses_no_environment_and_no_secrets(self):
        text = (WORKFLOWS_DIR / "pilot-run.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"\$\{\{[^}]*\bsecrets\b")
        self.assertNotRegex(text, r"(?m)^\s*environment\s*:")
        self.assertNotRegex(text, r"\bpilot\.cli\s+run\b")

    def test_guard_catches_provider_key_secrets(self):
        bad = [
            "        env:\n          DEEPSEEK_API_KEY: ${{ secrets.DEEPSEEK_API_KEY }}\n",
            "          K: ${{ secrets.GEMINI_API_KEY }}\n",
            "          K: ${{ secrets['GEMINI_API_KEY'] }}\n",
            "          K: ${{ secrets.DEEPSEEK_KEY }}\n",
            "          K: ${{ secrets.google_ai_token }}\n",
            "          K: ${{ secrets . DEEPSEEK_KEY }}\n",
            "          K: ${{ secrets.OPENAI_API_KEY }}\n",
            "    secrets: inherit\n",
            "          ALL: ${{ toJSON(secrets) }}\n",
            "          GEMINI_API_KEY: ${{ vars.X }}\n",
        ]
        for text in bad:
            with self.subTest(text=text):
                self.assertTrue(secret_violations(text))

    def test_guard_allows_unrelated_text(self):
        ok = (
            "          token: ${{ secrets.GITHUB_TOKEN }}\n"
            "          BUDGET_SHA256: ${{ inputs.budget_sha256 }}\n"
            "# live provider keys never go into GitHub secrets\n"
            "# keys never go into GitHub secrets. Gemini and DeepSeek keys stay local.\n"
        )
        self.assertEqual(secret_violations(ok), [])


if __name__ == "__main__":
    unittest.main()
