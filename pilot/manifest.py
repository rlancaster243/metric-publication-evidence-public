"""Run manifest: pin protocol, prompts, prices, formal pins, template table, models, and rulings.

Stdlib only. Uses pilot.canonical for deterministic JSON serialization and SHA-256 hashing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from pilot.canonical import canonical_bytes, sha256_bytes, sha256_file
from pilot.live import ABORT_USD_MAX, GEMINI_CAP_USD_MAX
from pilot.tools.specs import STEP_CAP, TOKEN_CAP

MANIFEST_VERSION = 1
PINNED_REPO_FILES = (
    "docs/grokbot-experiment-protocol-v2.md",
    "pilot/prices.json",
    "pilot/pins/formal-pins.json",
)
PROMPTS_DIR_REL = "pilot/arms/prompts"

DEFAULT_MODELS = {"deepseek": "deepseek-flash", "gemini-decision": "gemini-decision-1"}
MODEL_ROLES = {"reviewer": "deepseek-flash", "ranker": "gemini-decision-1"}
_PROVIDER_ALIASES = {"gemini": "gemini-decision", "reviewer": "deepseek", "ranker": "gemini-decision"}

RULINGS: dict[str, Any] = {
    "step_cap": STEP_CAP,
    "token_cap": TOKEN_CAP,
    "arm_d": "exploratory, always flagged, not part of confirmatory Arm I",
    "c_shuf": "exploratory; consumes the score-grouped permuted System 1 queue",
    "abort_usd": int(ABORT_USD_MAX),
    "gemini_cap_usd": int(GEMINI_CAP_USD_MAX),
    "estimated_usage_charge": "session reservation",
    "clean_template_author": "Professor",
    "saw_predictions": True,
    "deviation": "accepted: Professor authors under the written deviation; every result is labeled with its author",
    "live_requires": "G7 dry run then spend go/no-go",
    "cap_final_turn": "one final answer turn at the binding cap; no tool runs after the budget binds",
    "token_cap_2700": "reviewer evidence-token cap raised 1350 -> 2700 for every arm and role; step cap, prompts and bundles unchanged",
    "step_cap_16": "reviewer step cap raised 8 -> 16 for every arm and role; token cap 2700, prompts, final-turn text and bundles unchanged",
    "final_turn_text_v2": "at-cap final-turn instruction reworded (decide on evidence gathered, mandatory findings weighed as before; unopened or unverifiable items not by themselves grounds for HOLD, HOLD when the evidence read shows the release incorrect or incomplete; a clean read not by itself grounds for PUBLISH, PUBLISH when the evidence read shows the release correct and complete); caps, frozen prompts, budget, prices unchanged",
    "sources": {
        "step_cap": "pilot/tools/specs.py STEP_CAP/TOKEN_CAP; protocol step 5; AMD-2026-12-12-step-cap-16",
        "token_cap": "pilot/tools/specs.py STEP_CAP/TOKEN_CAP; protocol step 4; AMD-2026-12-12-token-cap-2700",
        "arm_d": "plan v3.4 changelog v2->v3 row 3",
        "c_shuf": "pilot/arms/definitions.py docstring",
        "abort_usd": "plan v3.4 section e, card t196s874; pilot/live.py ABORT_USD_MAX",
        "gemini_cap_usd": "plan v3.4 section e (Gemini hard cap $20); pilot/live.py GEMINI_CAP_USD_MAX",
        "estimated_usage_charge": "pilot/swarm.py estimated-usage reservation charge; pilot/models/gemini_decision.py usage comment",
        "clean_template_author": "briefs mpe-v32-L6r1 / L6-deviation",
        "saw_predictions": "briefs mpe-v32-L6r1 / L6-deviation",
        "deviation": "briefs mpe-v32-L6-deviation; accepted under Russell 7:29 PM CT Dec 11, 2026 instruction (Mesh rulings stand in)",
        "live_requires": "plan v3.4 section g item 4",
        "cap_final_turn": "docs/amendments/AMD-2026-12-12-final-answer-at-cap.md; pilot/agent_loop.py run_session",
        "token_cap_2700": "docs/amendments/AMD-2026-12-12-token-cap-2700.md; pilot/tools/specs.py TOKEN_CAP",
        "step_cap_16": "docs/amendments/AMD-2026-12-12-step-cap-16.md; pilot/tools/specs.py STEP_CAP",
        "final_turn_text_v2": "docs/amendments/AMD-2026-12-12-final-turn-text-v2.md; pilot/agent_loop.py FINAL_ANSWER_PROMPT",
    },
}


class ManifestError(Exception):
    """Raised when building, verifying, sealing, or checking a run manifest fails."""


def _refuse_constant(const: str) -> Any:
    raise ValueError(f"non-finite JSON constant refused: {const}")


def _hash_or_raise(path: Path, label: str) -> str:
    if not path.is_file():
        raise ManifestError(f"missing required file: {label} ({path})")
    try:
        return sha256_file(path)
    except OSError as exc:
        raise ManifestError(f"cannot read {label} ({path}): {exc}") from None


def _safe_repo_path(root: Path, rel: Any) -> Path | None:
    if not isinstance(rel, str) or not rel:
        return None
    if "\x00" in rel:
        return None
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        return None
    try:
        root_resolved = root.resolve()
        target = (root / p).resolve()
    except (OSError, ValueError, RuntimeError):
        return None
    if not target.is_relative_to(root_resolved):
        return None
    return root / p


def _prompt_files(repo_root: Path) -> list[Path]:
    prompts_dir = repo_root / PROMPTS_DIR_REL
    if not prompts_dir.is_dir():
        raise ManifestError(f"missing prompts directory: {PROMPTS_DIR_REL} ({prompts_dir})")
    files = [
        p for p in prompts_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.relative_to(prompts_dir).parts
    ]
    files.sort(key=lambda p: p.relative_to(repo_root).as_posix())
    if not files:
        raise ManifestError(f"no prompt files found in {PROMPTS_DIR_REL}")
    return files


def _resolve_git_dir(repo_root: Path) -> Path | None:
    dot_git = repo_root / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        try:
            line = dot_git.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if line.startswith("gitdir:"):
            target = Path(line[len("gitdir:"):].strip())
            return target if target.is_absolute() else (repo_root / target).resolve()
    return None


def _read_git_head(repo_root: Path) -> str | None:
    """Read git HEAD commit sha directly from .git (handles worktrees; no subprocess/network)."""
    git_dir = _resolve_git_dir(repo_root)
    if git_dir is None or not (git_dir / "HEAD").is_file():
        return None
    try:
        head_text = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not head_text:
        return None
    if not head_text.startswith("ref:"):
        return head_text
    ref_name = head_text[len("ref:"):].strip()
    search_dirs = [git_dir]
    commondir_file = git_dir / "commondir"
    if commondir_file.is_file():
        try:
            rel_common = commondir_file.read_text(encoding="utf-8").strip()
            if rel_common:
                common = Path(rel_common)
                search_dirs.append(common if common.is_absolute() else (git_dir / common).resolve())
        except OSError:
            pass
    for base in search_dirs:
        ref_path = base / ref_name
        if ref_path.is_file():
            try:
                val = ref_path.read_text(encoding="utf-8").strip()
                if val:
                    return val
            except OSError:
                continue
        packed = base / "packed-refs"
        if packed.is_file():
            try:
                for line in packed.read_text(encoding="utf-8").splitlines():
                    if not line or line.startswith("#") or line.startswith("^"):
                        continue
                    parts = line.split()
                    if len(parts) >= 2 and parts[1] == ref_name:
                        return parts[0]
            except OSError:
                continue
    return None


def build_manifest(
    repo_root: str | Path,
    *,
    template_table_path: str | Path,
    template_table_sha256: str,
    budget_sha256: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a run manifest pinning protocol, prompts, prices, formal pins, table, models, and rulings."""
    root, table_path = Path(repo_root), Path(template_table_path)
    if not isinstance(template_table_sha256, str) or not template_table_sha256.strip():
        raise ManifestError("template_table_sha256 must be a non-empty hex string")
    expected_table_sha = template_table_sha256.strip().lower()
    actual_table_sha = _hash_or_raise(table_path, "template_table")
    if actual_table_sha != expected_table_sha:
        raise ManifestError(
            f"template_table sha256 mismatch ({table_path.name}): "
            f"expected {expected_table_sha}, got {actual_table_sha}"
        )

    files_sha = {rel: _hash_or_raise(root / rel, rel) for rel in PINNED_REPO_FILES}
    prompts_sha = {
        p.relative_to(root).as_posix(): _hash_or_raise(p, p.relative_to(root).as_posix())
        for p in _prompt_files(root)
    }

    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_VERSION,
        "git_head": _read_git_head(root),
        "files": files_sha,
        "prompts": prompts_sha,
        "template_table": {"filename": table_path.name, "sha256": actual_table_sha},
        "models": dict(DEFAULT_MODELS),
        "model_roles": dict(MODEL_ROLES),
        "rulings": {**RULINGS, "sources": dict(RULINGS["sources"])},
    }
    if budget_sha256 is not None:
        if not isinstance(budget_sha256, str) or not budget_sha256.strip():
            raise ManifestError("budget_sha256 must be a non-empty string when provided")
        manifest["budget_sha256"] = budget_sha256.strip().lower()
    if extra is not None:
        if not isinstance(extra, Mapping):
            raise ManifestError("extra must be a mapping when provided")
        manifest["extra"] = dict(extra)
    return manifest


def write_manifest(manifest: Mapping[str, Any], path: str | Path) -> str:
    """Write canonical JSON manifest to path and return its sha256 hex digest."""
    out_path = Path(path)
    try:
        data = canonical_bytes(dict(manifest))
    except (TypeError, ValueError) as exc:
        raise ManifestError(f"manifest cannot be serialized canonically: {exc}") from None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    return sha256_bytes(data)


def _check_hash(target: Path, expected: Any, label: str, mismatches: list[str]) -> None:
    if not target.is_file():
        mismatches.append(f"{label}: file missing")
        return
    try:
        actual = sha256_file(target)
    except OSError as exc:
        mismatches.append(f"{label}: unreadable ({exc})")
        return
    if actual != expected:
        mismatches.append(f"{label}: sha256 mismatch (expected {expected}, got {actual})")


def verify_manifest(
    path: str | Path,
    repo_root: str | Path,
    *,
    template_table_path: str | Path,
) -> dict[str, Any]:
    """Recompute every pinned hash in manifest at path; raise ManifestError naming each mismatch."""
    manifest_path, root, table_path = Path(path), Path(repo_root), Path(template_table_path)
    try:
        manifest = json.loads(manifest_path.read_bytes().decode("utf-8"), parse_constant=_refuse_constant)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ManifestError(f"cannot load manifest {manifest_path}: {exc}") from None
    if not isinstance(manifest, dict):
        raise ManifestError(f"manifest must be a JSON object: {manifest_path}")

    mismatches: list[str] = []

    if "git_head" not in manifest:
        mismatches.append("git_head: missing from manifest")
    else:
        current_head = _read_git_head(root)
        if manifest["git_head"] != current_head:
            mismatches.append(
                f"git_head: mismatch (expected {manifest['git_head']}, got {current_head})"
            )

    files_map = manifest.get("files")
    if not isinstance(files_map, dict):
        mismatches.append("files: missing or invalid mapping")
    else:
        for rel in PINNED_REPO_FILES:
            if rel not in files_map:
                mismatches.append(f"{rel}: missing from manifest")
        for rel, expected in sorted(files_map.items()):
            target = _safe_repo_path(root, rel)
            if target is None:
                mismatches.append(f"{rel!r}: unsafe or invalid path in manifest")
            else:
                _check_hash(target, expected, rel, mismatches)

    prompts_map = manifest.get("prompts")
    if not isinstance(prompts_map, dict) or not prompts_map:
        mismatches.append("prompts: missing or empty mapping")
    else:
        prompts_dir = root / PROMPTS_DIR_REL
        if not prompts_dir.is_dir():
            mismatches.append(f"{PROMPTS_DIR_REL}: directory missing")
        else:
            current = {
                p.relative_to(root).as_posix(): p
                for p in prompts_dir.rglob("*")
                if p.is_file() and "__pycache__" not in p.relative_to(prompts_dir).parts
            }
            for rel, expected in sorted(prompts_map.items()):
                target = current.get(rel)
                if target is None:
                    mismatches.append(f"{rel}: prompt file missing")
                else:
                    _check_hash(target, expected, rel, mismatches)
            for rel in sorted(set(current) - set(prompts_map)):
                mismatches.append(f"{rel}: unexpected prompt file not in manifest")

    table_info = manifest.get("template_table")
    if (
        not isinstance(table_info, dict)
        or not isinstance(table_info.get("sha256"), str)
        or not isinstance(table_info.get("filename"), str)
    ):
        mismatches.append("template_table: missing or invalid entry")
    else:
        if table_info["filename"] != table_path.name:
            mismatches.append(
                f"template_table: filename mismatch (expected {table_info['filename']}, got {table_path.name})"
            )
        _check_hash(table_path, table_info["sha256"], f"template_table ({table_path.name})", mismatches)

    if mismatches:
        raise ManifestError("manifest verification failed:\n- " + "\n- ".join(mismatches))
    return manifest


def hash_decisions(decisions_path: str | Path) -> str:
    """Return the SHA-256 hex digest of decisions.jsonl."""
    return _hash_or_raise(Path(decisions_path), "decisions")


def seal_decisions(manifest_path: str | Path, decisions_path: str | Path) -> str:
    """Hash decisions.jsonl and write decisions.sha256 next to manifest_path without modifying manifest."""
    mpath, dpath = Path(manifest_path), Path(decisions_path)
    if not mpath.is_file():
        raise ManifestError(f"manifest file does not exist: {mpath}")
    digest = hash_decisions(dpath)
    (mpath.parent / "decisions.sha256").write_text(f"{digest}  {dpath.name}\n", encoding="utf-8")
    return digest


def check_returned_model(manifest: Mapping[str, Any], provider: str, returned_model: str) -> None:
    """Raise ManifestError if returned_model differs from the manifest's expected model for provider."""
    models = manifest.get("models")
    roles = manifest.get("model_roles")
    if not isinstance(models, Mapping):
        raise ManifestError("manifest is missing a valid 'models' mapping")
    key = provider.strip() if isinstance(provider, str) else ""
    if key in models:
        expected = models[key]
    elif key in _PROVIDER_ALIASES and _PROVIDER_ALIASES[key] in models:
        expected = models[_PROVIDER_ALIASES[key]]
    elif isinstance(roles, Mapping) and key in roles:
        expected = roles[key]
    else:
        raise ManifestError(f"unknown provider {provider!r} in manifest")
    if not isinstance(returned_model, str) or returned_model != expected:
        raise ManifestError(
            f"returned model mismatch for provider {provider!r}: "
            f"expected {expected!r}, got {returned_model!r}"
        )
