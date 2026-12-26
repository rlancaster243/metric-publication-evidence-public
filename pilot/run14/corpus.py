"""Pinned local inputs. The invalid v2 copy is evidence only."""
import csv
import hashlib
import json
import os
from pathlib import Path

MANIFEST_SHA256 = "b1e03c3d1ae1c438a474621b51ae0e19ff3e51d76855258ed35b32cf9efa7d88"
RESERVED_ZONES = tuple(range(1, 24)) + (74, 75)
YEARS = {"G8": 2024, "A": 2024, "B": 2025, "train": 2023}


def root():
    return Path(os.getenv("MPE_RUN14_CORPUS_DIR", "/workspace/mpe-run14-design/corpus-probe"))


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def file_sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def reserved_zones_sha256():
    return digest(canonical(RESERVED_ZONES))


def slice_keys_sha256(keys):
    return digest(canonical(sorted(keys, key=canonical)))


def verify_file(name, entry):
    path = root() / name
    if path.stat().st_size != entry["bytes"] or file_sha256(path) != entry["sha256"]:
        raise ValueError(f"Corpus mismatch: {name}")
    return path


def load_manifest(verify=True):
    data = (root() / "corpus_manifest_v3.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Unpinned TLC manifest")
    manifest = json.loads(data)
    if verify:
        for entry in manifest["parquets"]:
            if entry["valid"]:
                verify_file(entry["file"], entry)
        for name, entry in manifest["other_files"].items():
            verify_file(name, entry)
    return manifest


def monthly_reports():
    name = "data_reports_monthly.csv"
    path = verify_file(name, load_manifest(False)["other_files"][name])
    reports = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            month, fleet = row["Month/Year"], row["License Class"]
            if fleet in ("Yellow", "Green") and month[:4] in ("2023", "2024", "2025"):
                reports[month, fleet] = {
                    "credit_percent": int(row["Percent of Trips Paid with Credit Card"].rstrip("%")),
                    "trips_per_day": int(row["Trips Per Day"].replace(",", ""))}
    return reports


def eligible(split, pickup, zone):
    if pickup.year != YEARS[split]:
        return False
    if split == "train":
        return pickup.month >= 4
    if split == "G8":
        return pickup.day <= 3 and zone in RESERVED_ZONES
    return pickup.day > 3 and zone not in RESERVED_ZONES


def split_log(cases):
    from datetime import date
    keys = []
    files = {}
    slices = {}
    for case in cases:
        key = case["slice_key"]
        if key["month"] != case["source_month"] or not key["zones"] or not key["days"]:
            raise ValueError("Invalid slice key")
        for day in key["days"]:
            dt = date.fromisoformat(f"{key['month']}-{day:02}")
            if not all(eligible(case["split"], dt, z) for z in key["zones"]):
                raise ValueError("Split contamination")
        keys.append(key)
        files[case["source_file"]] = case["source_file_sha256"]
        slices[case["case_id"]] = case["slice_sha256"]
    if len(set(map(canonical, keys))) != len(keys) or len(slices) != len(keys):
        raise ValueError("Repeated slice or case")
    return dict(reserved_zones_sha256=reserved_zones_sha256(), slice_keys_sha256=slice_keys_sha256(keys),
                source_hashes=files, slice_hashes=slices)
