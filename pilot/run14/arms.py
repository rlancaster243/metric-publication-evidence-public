"""One allowlisted file catalog. Blinded truth and certificates are never rendered."""
from pathlib import Path
from .corpus import canonical, digest, file_sha256
from .checks import analytics_receipts

ARMS = ("G0-B", "G0-S1", "GTL-B", "GTL-S1", "AL-B", "GT-", "GL-")
PROMPTS = Path(__file__).with_name("prompts")
CATALOG = ("pipeline/partition_manifest.json", "pipeline/load_log.jsonl", "pipeline/commit_log.jsonl",
           "pipeline/watermark_log.jsonl", "pipeline/transform_plan.json", "pipeline/lineage_counts.json",
           "slice.txt", "metrics.json", "candidate.sql", "result.json", "monthly_report.json",
           "analysis_note.md", "release_history.json", "receipt.json")


def bundle_hash(base, *, allow_missing=False):
    # A malformed checker fixture can be missing files. Bind their absence explicitly.
    return digest(canonical({
        name: None if allow_missing and not (base / name).is_file() else file_sha256(base / name)
        for name in (*CATALOG, "slice.parquet")
    }))


def template(name):
    return (PROMPTS / f"{name}.txt").read_text()


def bundle_text(base):
    return template("common") + "".join(f"\n--- {name} ---\n{(base/name).read_text()}" for name in CATALOG)


def prompts(base):
    text = bundle_text(base)
    receipts = analytics_receipts(base)
    return {"B": template("B")+text, "S1": template("S1")+text,
            "AL-B": template("AL-B")+receipts+"\n"+text}
