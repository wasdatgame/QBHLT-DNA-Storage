"""Shared read-only evidence handling for the QBHLT Phase 2 analysis."""
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CAPSTONE = ROOT.parent
PROJECT = CAPSTONE / "RESEARCH_TREE"
OMEGA = PROJECT / "omega_protocol"
GLOBAL = OMEGA / "v1_global_stage"
DOWNLOADS = Path.home() / "Downloads"
TABLES = ROOT / "results"
TABLES.mkdir(exist_ok=True)
S7 = GLOBAL / "g2_s7_production_v2"
S8 = GLOBAL / "g2_s8_preparation_v1"
FACTOR = 1000
SOURCE_READS = {}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def bound(path):
    path = Path(path).resolve(strict=True)
    folded = [part.casefold() for part in path.parts]
    require(not any("heldout" in part for part in folded),
            f"Legacy HELDOUT protected. Cite published documents separately: {path}")
    require(path.is_file(), f"Source is not a file: {path}")
    return path

def register(path, digest, n, role, expected=None):
    require(expected is None or digest == expected, f"Digest mismatch: {path}")
    if path in SOURCE_READS:
        require(SOURCE_READS[path]["sha256"] == digest, f"Source changed: {path}")
        return digest
    SOURCE_READS[path] = dict(path=path.as_posix(), bytes=n, sha256=digest,
                              expected_sha256=expected or "", role=role)
    return digest

def read(path, role, expected=None):
    path = bound(path)
    data = path.read_bytes()
    register(path, hashlib.sha256(data).hexdigest(), len(data), role, expected)
    return data

def record_large(path, role, expected=None):
    path = bound(path)
    n = path.stat().st_size
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return register(path, digest, n, role, expected)

def decoded(data):
    return data.decode("utf-8-sig")

def parse_csv(data):
    reader = csv.DictReader(io.StringIO(decoded(data), newline=""))
    require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)), "Bad CSV header")
    for row in reader:
        require(None not in row and all(v is not None for v in row.values()), "Malformed CSV row")
        yield row

def rows(path, role, expected=None):
    return list(parse_csv(read(path, role, expected)))

def load(path, role, expected=None):
    return json.loads(read(path, role, expected))

def csv_out(name, data):
    data = list(data)
    require(bool(data), f"Empty output: {name}")
    fields = list(dict.fromkeys(k for item in data for k in item))
    with (TABLES / name).open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=fields)
        w.writeheader()
        w.writerows(data)

def json_out(name, data):
    with (TABLES / name).open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")

def finish_sources(tag):
    csv_out("SOURCES_" + tag + ".csv", SOURCE_READS.values())

def by_file(row):
    return row.get("file", row.get("barcode"))

def tau(text):
    t = str(text).strip()
    require(t == "INF" or (t.isdecimal() and 0 <= int(t) <= 20), f"Invalid tau {t}")
    return 16 if t == "INF" else int(t)

def h_masks(blob):
    """Exactly the 864 source columns; H metadata/auxiliary columns are excluded."""
    out = [0] * 1501
    for line in blob.splitlines():
        if not line.strip():
            continue
        r, c = map(int, line.split())
        require(r >= 1 and c >= 1, f"Invalid H index {r}/{c}")
        if c <= 864:
            require(r <= 1500, f"Unexpected source-bearing H row {r}")
            out[r] |= 1 << (c - 1)
    require(all(out[1:]), "Source-empty H row")
    return out
