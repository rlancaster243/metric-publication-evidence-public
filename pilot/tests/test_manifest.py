"""Tests for pilot.manifest."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from pilot.canonical import canonical_bytes, sha256_bytes, sha256_file
from pilot.manifest import (
    PINNED_REPO_FILES,
    PROMPTS_DIR_REL,
    ManifestError,
    build_manifest,
    check_returned_model,
    hash_decisions,
    seal_decisions,
    verify_manifest,
    write_manifest,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_TABLE_SRC = REPO_ROOT / "pilot" / "tests" / "data" / "test_templates.json"


def _make_temp_repo(tmp: Path) -> tuple[Path, Path]:
    """Copy pinned files and prompts into a temp repo and copy test_templates.json outside it."""
    repo = tmp / "repo"
    for rel in PINNED_REPO_FILES:
        src = REPO_ROOT / rel
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    shutil.copytree(REPO_ROOT / PROMPTS_DIR_REL, repo / PROMPTS_DIR_REL)

    table_dir = tmp / "sealed_external"
    table_dir.mkdir(parents=True, exist_ok=True)
    table_dst = table_dir / TEST_TABLE_SRC.name
    shutil.copy2(TEST_TABLE_SRC, table_dst)
    return repo, table_dst


class TestManifest(unittest.TestCase):
    def test_build_write_verify_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            table_sha = sha256_file(table_path)
            budget_sha = "a" * 64

            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=table_sha,
                budget_sha256=budget_sha,
                extra={"run_label": "g7-dry-run"},
            )
            self.assertEqual(manifest["template_table"]["sha256"], table_sha)
            self.assertEqual(manifest["budget_sha256"], budget_sha)
            self.assertEqual(manifest["extra"], {"run_label": "g7-dry-run"})
            self.assertIsNone(manifest["git_head"])
            self.assertEqual(manifest["models"]["deepseek"], "deepseek-flash")
            self.assertEqual(manifest["models"]["gemini-decision"], "gemini-decision-1")
            self.assertEqual(manifest["model_roles"]["reviewer"], "deepseek-flash")
            self.assertEqual(manifest["model_roles"]["ranker"], "gemini-decision-1")

            rulings = manifest["rulings"]
            self.assertEqual(rulings["step_cap"], 16)
            self.assertEqual(rulings["token_cap"], 2700)
            self.assertEqual(
                rulings["arm_d"],
                "exploratory, always flagged, not part of confirmatory Arm I",
            )
            self.assertEqual(
                rulings["c_shuf"],
                "exploratory; consumes the score-grouped permuted System 1 queue",
            )
            self.assertEqual(rulings["abort_usd"], 100)
            self.assertEqual(rulings["gemini_cap_usd"], 20)
            self.assertEqual(rulings["estimated_usage_charge"], "session reservation")
            self.assertEqual(rulings["clean_template_author"], "Professor")
            self.assertIs(rulings["saw_predictions"], True)
            self.assertTrue(rulings["deviation"].startswith("accepted:"))
            self.assertEqual(rulings["live_requires"], "G7 dry run then spend go/no-go")
            self.assertEqual(
                rulings["cap_final_turn"],
                "one final answer turn at the binding cap; no tool runs after the budget binds",
            )
            self.assertEqual(set(rulings["sources"]), set(rulings) - {"sources"})
            self.assertIn(
                "docs/amendments/AMD-2026-12-12-final-answer-at-cap.md",
                rulings["sources"]["cap_final_turn"],
            )
            self.assertIn("2700", rulings["token_cap_2700"])
            self.assertEqual(
                rulings["sources"]["token_cap_2700"],
                "docs/amendments/AMD-2026-12-12-token-cap-2700.md; pilot/tools/specs.py TOKEN_CAP",
            )
            self.assertIn("8 -> 16", rulings["step_cap_16"])
            self.assertEqual(
                rulings["sources"]["step_cap_16"],
                "docs/amendments/AMD-2026-12-12-step-cap-16.md; pilot/tools/specs.py STEP_CAP",
            )
            self.assertIn("AMD-2026-12-12-step-cap-16", rulings["sources"]["step_cap"])
            self.assertEqual(
                rulings["final_turn_text_v2"],
                "at-cap final-turn instruction reworded (decide on evidence gathered, "
                "mandatory findings weighed as before; unopened or unverifiable items not "
                "by themselves grounds for HOLD, HOLD when the evidence read shows the "
                "release incorrect or incomplete; a clean read not by itself grounds for "
                "PUBLISH, PUBLISH when the evidence read shows the release correct and "
                "complete); caps, frozen prompts, budget, prices unchanged",
            )
            # Both rules of the text are named in the ruling.
            ruling = rulings["final_turn_text_v2"]
            self.assertIn("not by themselves grounds for HOLD", ruling)
            self.assertIn("HOLD when the evidence read shows", ruling)
            self.assertIn("not by itself grounds for PUBLISH", ruling)
            self.assertIn("PUBLISH when the evidence read shows", ruling)
            self.assertNotIn("supports", ruling)
            self.assertIn("mandatory findings weighed as before", ruling)
            self.assertEqual(
                rulings["sources"]["final_turn_text_v2"],
                "docs/amendments/AMD-2026-12-12-final-turn-text-v2.md; "
                "pilot/agent_loop.py FINAL_ANSWER_PROMPT",
            )
            # Earlier rulings are historical records and stay as written.
            self.assertEqual(
                rulings["cap_final_turn"],
                "one final answer turn at the binding cap; no tool runs after the budget binds",
            )
            self.assertIn("final-turn text", rulings["step_cap_16"])

            out_path = tmp / "run" / "manifest.json"
            written_sha = write_manifest(manifest, out_path)
            self.assertEqual(written_sha, sha256_bytes(canonical_bytes(manifest)))
            self.assertEqual(written_sha, sha256_file(out_path))

            verified = verify_manifest(out_path, repo, template_table_path=table_path)
            self.assertEqual(verified, manifest)

    @unittest.skipUnless((REPO_ROOT / ".git").exists(), "not a git checkout (e.g. an exported tree)")
    def test_real_repo_reads_git_head(self) -> None:
        table_sha = sha256_file(TEST_TABLE_SRC)
        manifest = build_manifest(
            REPO_ROOT,
            template_table_path=TEST_TABLE_SRC,
            template_table_sha256=table_sha,
        )
        self.assertIsInstance(manifest["git_head"], str)
        self.assertEqual(len(manifest["git_head"]), 40)

    def test_git_head_detached_and_packed_refs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            table_sha = sha256_file(table_path)
            git_dir = repo / ".git"
            git_dir.mkdir()
            (git_dir / "HEAD").write_text("deadbeef" * 5 + "\n", encoding="utf-8")
            m1 = build_manifest(repo, template_table_path=table_path, template_table_sha256=table_sha)
            self.assertEqual(m1["git_head"], "deadbeef" * 5)

            (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (git_dir / "packed-refs").write_text("# comment\n" + "1234abcd" * 5 + " refs/heads/main\n", encoding="utf-8")
            m2 = build_manifest(repo, template_table_path=table_path, template_table_sha256=table_sha)
            self.assertEqual(m2["git_head"], "1234abcd" * 5)

    def test_wrong_table_sha_raises(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo, table_path = _make_temp_repo(Path(td))
            with self.assertRaises(ManifestError) as ctx:
                build_manifest(
                    repo,
                    template_table_path=table_path,
                    template_table_sha256="0" * 64,
                )
            self.assertIn("template_table", str(ctx.exception))

    def test_changed_and_added_prompt_fails_verify_naming_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            out_path = tmp / "manifest.json"
            write_manifest(manifest, out_path)

            prompt_rel = sorted(manifest["prompts"])[0]
            prompt_file = repo / prompt_rel
            prompt_file.write_text(prompt_file.read_text(encoding="utf-8") + "\n# edit\n", encoding="utf-8")
            extra_prompt = repo / PROMPTS_DIR_REL / "rogue.txt"
            extra_prompt.write_text("extra\n", encoding="utf-8")

            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            msg = str(ctx.exception)
            self.assertIn(prompt_rel, msg)
            self.assertIn("rogue.txt", msg)

    def test_changed_table_and_protocol_names_each_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            out_path = tmp / "manifest.json"
            write_manifest(manifest, out_path)

            table_path.write_text(table_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            proto = repo / "docs/grokbot-experiment-protocol-v2.md"
            proto.write_text(proto.read_text(encoding="utf-8") + "\n", encoding="utf-8")

            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            msg = str(ctx.exception)
            self.assertIn(table_path.name, msg)
            self.assertIn("docs/grokbot-experiment-protocol-v2.md", msg)

    def test_verify_rejects_unsafe_path_in_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            escape = repo.parent / "escape.txt"
            escape.write_text("outside\n", encoding="utf-8")
            manifest["files"]["../escape.txt"] = sha256_file(escape)
            out_path = tmp / "manifest.json"
            write_manifest(manifest, out_path)
            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            msg = str(ctx.exception)
            self.assertIn("../escape.txt", msg)
            self.assertIn("unsafe", msg)

    def test_verify_rejects_symlink_escape_and_nul(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            outside = tmp / "outside.txt"
            outside.write_text("outside\n", encoding="utf-8")
            link = repo / "link.txt"
            link.symlink_to(outside)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            manifest["files"]["link.txt"] = sha256_file(outside)
            manifest["files"]["bad\x00name"] = "0" * 64
            out_path = tmp / "manifest.json"
            write_manifest(manifest, out_path)
            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            msg = str(ctx.exception)
            self.assertIn("'link.txt': unsafe", msg)
            self.assertIn(repr("bad\x00name") + ": unsafe", msg)

    def test_verify_rejects_git_head_change(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            manifest["git_head"] = "ab" * 20
            out_path = tmp / "manifest.json"
            write_manifest(manifest, out_path)
            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            self.assertIn("git_head: mismatch", str(ctx.exception))
            del manifest["git_head"]
            write_manifest(manifest, out_path)
            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            self.assertIn("git_head: missing", str(ctx.exception))

    def test_verify_rejects_table_filename_change(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            out_path = tmp / "manifest.json"
            write_manifest(manifest, out_path)
            renamed = tmp / "other-table.json"
            renamed.write_bytes(table_path.read_bytes())
            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=renamed)
            self.assertIn("filename mismatch", str(ctx.exception))
            manifest["template_table"].pop("filename")
            write_manifest(manifest, out_path)
            with self.assertRaises(ManifestError) as ctx:
                verify_manifest(out_path, repo, template_table_path=table_path)
            self.assertIn("template_table: missing or invalid", str(ctx.exception))

    def test_prompt_scan_ignores_pycache_only_below_prompts_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "__pycache__"
            base.mkdir()
            repo, table_path = _make_temp_repo(base)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            self.assertTrue(manifest["prompts"])
            out_path = base / "manifest.json"
            write_manifest(manifest, out_path)
            verify_manifest(out_path, repo, template_table_path=table_path)

    def test_check_returned_model(self) -> None:
        table_sha = sha256_file(TEST_TABLE_SRC)
        manifest = build_manifest(
            REPO_ROOT,
            template_table_path=TEST_TABLE_SRC,
            template_table_sha256=table_sha,
        )
        check_returned_model(manifest, "deepseek", "deepseek-flash")
        check_returned_model(manifest, "reviewer", "deepseek-flash")
        check_returned_model(manifest, "gemini-decision", "gemini-decision-1")
        check_returned_model(manifest, "gemini", "gemini-decision-1")
        check_returned_model(manifest, "ranker", "gemini-decision-1")
        with self.assertRaises(ManifestError):
            check_returned_model(manifest, "deepseek", "deepseek-other")
        with self.assertRaises(ManifestError):
            check_returned_model(manifest, "gemini-decision", "gemini-2.5-flash")
        with self.assertRaises(ManifestError):
            check_returned_model(manifest, "unknown-provider", "any")

        manifest["models"]["deepseek"] = "deepseek-v2"
        check_returned_model(manifest, "reviewer", "deepseek-v2")
        with self.assertRaises(ManifestError):
            check_returned_model(manifest, "reviewer", "deepseek-flash")

    def test_hash_and_seal_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo, table_path = _make_temp_repo(tmp)
            manifest = build_manifest(
                repo,
                template_table_path=table_path,
                template_table_sha256=sha256_file(table_path),
            )
            manifest_path = tmp / "run" / "manifest.json"
            write_manifest(manifest, manifest_path)
            before_bytes = manifest_path.read_bytes()

            decisions = tmp / "run" / "decisions.jsonl"
            decisions.write_text('{"id":1,"decision":"approve"}\n', encoding="utf-8")

            d1 = hash_decisions(decisions)
            d2 = hash_decisions(decisions)
            self.assertEqual(d1, d2)
            self.assertEqual(len(d1), 64)

            sealed = seal_decisions(manifest_path, decisions)
            self.assertEqual(sealed, d1)
            self.assertEqual(manifest_path.read_bytes(), before_bytes)
            seal_file = manifest_path.parent / "decisions.sha256"
            self.assertTrue(seal_file.is_file())
            self.assertIn(d1, seal_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
