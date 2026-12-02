"""Validate the portable QBHLT archive using Python 3.12 standard library."""
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
import csv
import hashlib
import json
import lzma
import math

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("G0", "G2a")

def checksum():
    entries = (ROOT / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines()
    for line in entries:
        digest, name = line.split("  ", 1)
        path = (ROOT / name).resolve(strict=True)
        if not path.is_relative_to(ROOT):
            raise ValueError("Invalid checksum path")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA mismatch: {name}")
    return len(entries)

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def fraction(value):
    return Fraction(value["numerator"], value["denominator"])

def point(counts):
    n = sum(counts)
    running = 0
    curve = []
    h = None
    for k, x in enumerate(counts[:-1]):
        running += x
        curve.append(running)
        if h is None and running * 10 >= n * 9:
            h = k
    if h is None:
        raise ValueError("H090 not reached in archived input")
    return h * 1000, Fraction(5000 * n + 1000 * sum(min(k, h) * v for k, v in enumerate(counts)), n), curve

def study(name, tau, key):
    d = ROOT / "statistics/bootstrap" / name
    order = json.loads((d / "META.json").read_bytes())["prefix_order"]
    official = json.loads((d / "ANALYSIS.json").read_bytes())
    pos = {p: i for i, p in enumerate(order)}
    counts = {a: [[0] * 17 for _ in pos] for a in ARMS}
    unique = set()
    for row in rows(tau):
        pair = tuple(row[k] for k in key)
        assert pair not in unique and pair[1][:3] == row["prefix"]
        unique.add(pair)
        for arm in ARMS:
            sample = row["tau_" + arm]
            counts[arm][pos[row["prefix"]]][16 if sample == "INF" else int(sample)] += 1
    assert len(unique) == 79_872 and len(pos) == 32
    curve_data = {(r["arm"], int(r["H"])): int(r["recovered"]) for r in rows(d / "RECOVERY_CURVES.csv")}
    for arm in ARMS:
        h, reads, curve = point([sum(c) for c in zip(*counts[arm])])
        assert h == official["arms"][arm]["H090"] and reads == fraction(official["arms"][arm]["E_read"])
        assert all(y == curve_data[(arm, x * 1000)] for x, y in enumerate(curve))
    draws = (d / "INDICES.jsonl").read_text(encoding="utf8").splitlines()
    deltas = []
    assert len(draws) == 10_000
    for i, draw in enumerate(map(json.loads, draws)):
        assert len(draw) == 32 and all(0 <= v < 32 for v in draw)
        multiplicity = Counter(draw)
        c = [point([sum(counts[arm][j][k] * w for j, w in multiplicity.items()) for k in range(17)])[1] for arm in ARMS]
        delta = c[1] - c[0]
        recorded = official["bootstrap"]["replicates"][i]
        assert c == [fraction(recorded["E_G0"]), fraction(recorded["E_G2a"])] and delta == fraction(recorded["delta"])
        deltas.append(delta)
    bounds = sorted(deltas)
    assert bounds[249] == fraction(official["bootstrap"]["nearest_rank_95_lower"])
    assert bounds[9749] == fraction(official["bootstrap"]["nearest_rank_95_upper"])
    return {"paired_rows":len(unique), "bootstrap":len(draws)}

def rank_fixture():
    with lzma.open(ROOT / "fixtures/rank/COEFFICIENTS_ONLY.jsonl.xz", "rt", encoding="utf8") as f:
        examples = list(map(json.loads, f))
    for example in examples:
        masks = [int(x, 16) for x in example["coeff_hex"]]
        pivots = {}
        for mask in masks:
            while mask:
                pivot = mask.bit_length()
                if pivot not in pivots:
                    pivots[pivot] = mask
                    break
                mask ^= pivots[pivot]
        known = 0
        while True:
            step = 0
            for mask in masks:
                remainder = mask & ~known
                if remainder and not remainder & (remainder - 1):
                    step |= remainder
            if not step:
                break
            known |= step
        region = known >> example["target_start"] & ((1 << example["target_length"]) - 1)
        assert len(pivots) == example["expected_rank"]
        assert region.bit_count() == example["expected_peeled_target"]
    assert len(examples) == 24
    return len(examples)

def distribution():
    pmf = defaultdict(list)
    d = ROOT / "mathematics/results"
    for row in rows(d / "DISTRIBUTION_ANALYSIS.csv"):
        if row["P_binary64"]:
            pmf[row["candidate"]].append((int(row["degree"]), float.fromhex(row["P_binary64"])))
    matches = 0
    for row in rows(d / "DISTRIBUTION_SUMMARY.csv"):
        if row["status"] == "NOT_VERIFIED_EXACT_PMF":
            continue
        p = pmf[row["candidate"]]
        assert all(x >= 0 for _, x in p) and math.isclose(math.fsum(x for _, x in p), 1, abs_tol=1e-12)
        mean = math.fsum(k * x for k, x in p)
        assert math.isclose(mean, float(row["mean"]), rel_tol=1e-12)
        assert math.isclose(math.fsum(x * (k-mean)**2 for k,x in p), float(row["variance"]), rel_tol=1e-12)
        matches += 1
    return matches

if __name__ == "__main__":
    print(json.dumps({"sha256_files": checksum(),
        "section7": study("S7", ROOT / "results/units/S7/G2_S7_TAU_G0_G2a_claude.csv", ("r","file","t")),
        "section8": study("S8", ROOT / "statistics/S8_DERIVED_PAIRED_TAU.csv", ("family","barcode","trial")),
        "rank_and_structural_peeling": rank_fixture(), "pmf": distribution()}, indent=2))
