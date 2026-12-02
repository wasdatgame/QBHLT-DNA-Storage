"""Generate RB1 in a new subdirectory of rb1_freeze. No sampling or encoding."""
import argparse
import csv
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent
K = 288
PMF = "RB1_PMF_BINARY64.csv"
CDF = "RB1_CDF_BINARY64.csv"
EFFECTIVE = "RB1_EFFECTIVE_PMF_FROM_CDF.csv"
LOADER_PMF = "RB1_LOADER_INPUT.pmf"
STATS = "RB1_NOMINAL_STATISTICS.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def raw_array(values):
    return struct.pack(f"<{len(values)}d", *values)


def bits(value):
    return struct.pack(">d", value).hex()


def from_bits(word):
    return struct.unpack(">d", bytes.fromhex(word))[0]


def f64(value):
    return struct.unpack("<d", struct.pack("<d", value))[0]


def ascending(values):
    total = 0.0
    for value in values:
        total = f64(total + value)
    return total


def prefixes(pmf):
    cdf = [0.0]
    for value in pmf[1:]:
        cdf.append(f64(cdf[-1] + value))
    return cdf


def c4_valid(cdf):
    return (all(math.isfinite(v) and 0 <= v <= 1 for v in cdf[:-1])
            and abs(cdf[-1] - 1.0) <= K * sys.float_info.epsilon)


def delta(cdf):
    return [0.0] + [f64(cdf[d] - cdf[d - 1]) for d in range(1, K + 1)]


def nominal(p):
    groups = [(1, 1), (2, 2), (3, 4), (5, 8), (9, 16), (17, 32),
              (33, 64), (65, 128), (129, 288)]
    stats = {f"P_{lo}_{hi}": math.fsum(p[lo:hi+1]) for lo, hi in groups}
    stats.update({f"P_le_{d}": math.fsum(p[1:d+1]) for d in [2, 4, 8]})
    stats.update({f"P_ge_{d}": math.fsum(p[d:]) for d in [17, 33, 65]})
    stats["sum"] = math.fsum(p)
    stats["mean_degree"] = math.fsum(f64(d * v) for d, v in enumerate(p))
    return stats


def write_distribution(path, values, first_index):
    with path.open("x", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["index" if first_index == 0 else "degree", "uint64_bits",
                         "hex_float", "round_trip_decimal"])
        for d in range(first_index, len(values)):
            v = values[d]
            writer.writerow([d, "0x" + bits(v), v.hex(), format(v, ".17g")])


def load_distribution(path, start):
    """Read each binary64 word into a contiguous C double array; verify both text forms."""
    array = (ctypes.c_double * (K + 1))()
    with path.open(encoding="ascii", newline="") as handle:
        reader = csv.DictReader(handle)
        require(reader.fieldnames == ["degree" if start else "index", "uint64_bits",
                                      "hex_float", "round_trip_decimal"], "invalid header")
        entries = list(reader)
    require(len(entries) == K + 1 - start, "invalid dimensions")
    for d, row in enumerate(entries, start):
        key = "degree" if start else "index"
        word = row["uint64_bits"]
        require(row[key] == str(d) and word == "0x" + bits(float(row["round_trip_decimal"]))
                and word == "0x" + bits(float.fromhex(row["hex_float"])), "invalid CSV row")
        array[d] = from_bits(word[2:])
    return array


def main(out):
    require(sys.byteorder == "little" and sys.float_info.mant_dig == 53
            and sys.float_info.rounds == 1 and ctypes.sizeof(ctypes.c_double) == 8,
            "requires little-endian binary64 round-to-nearest")
    require(out.parent == ROOT and out != ROOT and not out.exists(), "need new output directory")
    val_path = SOURCE / "CANDIDATE_PREREQUISITE_VALIDATION_RECORD.json"
    require(digest(val_path.read_bytes()) ==
            "e1d85381ab1fe9eb57e35b68e7a49a9a6e50646a929a0670e90516eb18e50174", "identity")
    validation = json.loads(val_path.read_bytes())

    def checked(name, expected):
        data = (SOURCE / name).read_bytes()
        require(digest(data) == expected, f"STOP_RB1_FREEZE_IDENTITY_MISMATCH {name}")
        return data

    gate = json.loads(checked("GATE1.json", validation["gate_hashes"]["GATE1.json"]))
    manifest = json.loads(checked("IMPLEMENTATION_MANIFEST.json", validation["implementation_manifest_sha256"]))
    checked("probe.exe", manifest["binaries"]["probe.exe"])
    checked("probe.c", manifest["sources"]["probe.c"])
    checked("pmf_loader.h", manifest["sources"]["pmf_loader.h"])
    checked("CANDIDATE_PRERULES_DIAGNOSTIC_RECORD.json", validation["diagnostic_record_sha256"])
    pmf_bytes = checked("native_rsd.pmf", gate["file_sha256"])
    native = [0.0]
    for d, line in enumerate(pmf_bytes.decode("ascii").splitlines(), 1):
        degree, word = line.split()
        require(degree == str(d), "native index")
        native.append(from_bits(word))
    require(len(native) == K + 1 and digest(raw_array(native)) == gate["pmf_sha256"], "native PMF")
    native_blob = checked("native_array_verified/native_cdf.bin", validation["C4"]["sampler_array_sha256"])
    native_cdf = struct.unpack("<289d", native_blob)
    expected_native = prefixes(native)
    require(expected_native[-1].hex() == gate["pmf_binary64_sum"], "native sum")
    expected_native[-1] = 1.0
    require(raw_array(expected_native) == native_blob, "native cumulative")
    audit = checked("GATE1_BINARY64.txt", gate["native_custom_per_element_file_sha256"])
    native_rows = [f"{d} {bits(p)} {bits(c)}" for d, (p, c) in enumerate(zip(native, native_cdf))]
    require(audit.decode("ascii").splitlines() == native_rows, "native per-element mismatch")

    target = float("0.0278")
    require(bits(target) == "3f9c779a6b50b0f2", "STOP_RB1_P1_BINARY64_MISMATCH")
    scale = f64(f64(1.0 - target) / f64(1.0 - native[1]))
    pmf = [0.0, target] + [f64(p * scale) for p in native[2:]]
    cdf = prefixes(pmf)
    raw_total = cdf[-1]
    residual = f64(1.0 - raw_total)
    d2_before = pmf[2]
    used = not c4_valid(cdf)
    if used:
        pmf[2] = f64(pmf[2] + residual)
        cdf = prefixes(pmf)
    require(c4_valid(cdf), "G3 normalization")
    cdf[-1] = 1.0
    require(all(left <= right for left, right in zip(cdf, cdf[1:])), "G6 monotonic")
    require(all(math.isfinite(v) and v >= 0 for v in pmf + cdf), "G2")
    ratios = []
    for d in range(2, K+1):
        expected = f64(native[d] * scale)
        if d == 2 and used:
            expected = f64(expected + residual)
        require(bits(pmf[d]) == bits(expected), "STOP_RB1_SHAPE_PRESERVATION_FAILURE")
        ratios.append(f64(pmf[d] / native[d]))

    out.mkdir()
    write_distribution(out / PMF, pmf, 1)
    write_distribution(out / CDF, cdf, 0)
    loaded = load_distribution(out / CDF, 0)
    require(bytes(loaded) == raw_array(cdf), "STOP_RB1_CDF_ROUNDTRIP_MISMATCH")
    require(bytes(load_distribution(out / PMF, 1)) == raw_array(pmf), "PMF round-trip")
    effective = delta(loaded)
    require(all(math.isfinite(v) and v >= 0 for v in effective), "G2 effective")
    write_distribution(out / EFFECTIVE, effective, 1)
    require(bytes(load_distribution(out / EFFECTIVE, 1)) == raw_array(effective), "effective PMF round-trip")
    with (out / LOADER_PMF).open("x", encoding="ascii", newline="\n") as handle:
        for d in range(1, K + 1):
            handle.write(f"{d} {bits(pmf[d])}\n")
    env = os.environ.copy()
    env["PATH"] = str(Path(manifest["compiler"]).parent) + os.pathsep + env["PATH"]
    probe = subprocess.run([str(SOURCE / "probe.exe"), LOADER_PMF], cwd=out, env=env,
                           capture_output=True, check=True)
    expected_rows = [f"{d} {bits(pmf[d])} {bits(loaded[d])}" for d in range(K+1)]
    require(probe.stdout.decode("ascii").splitlines() == expected_rows, "STOP_RB1_CDF_ROUNDTRIP_MISMATCH")
    require(bits(effective[1]) == bits(target), "G4 effective P1")
    stats = dict(
        native_PMF_p1=native[1], native_PMF_p1_hex=native[1].hex(),
        native_PMF_p1_bits="0x"+bits(native[1]), native_PMF_sum_ascending=ascending(native),
        native_PMF_mean=nominal(native)["mean_degree"], native_effective=nominal(delta(native_cdf)),
        RB1_effective=nominal(effective), RB1_PMF_sum_ascending_before=raw_total,
        RB1_PMF_sum_ascending_after=ascending(pmf), residual_before=residual,
        residual_before_hex=residual.hex(), residual_rule_used=used, residual_applied=residual if used else 0.0,
        d2_before=d2_before.hex(), d2_after=pmf[2].hex(), p1_effective_abs_diff=abs(effective[1]-target),
        p1_effective_ulp_diff=abs(int(bits(effective[1]),16)-int(bits(target),16)),
        scale_hex=scale.hex(), shape_ratio_d2_through_d288_hex=[r.hex() for r in ratios],
        shape_ratio_min=min(ratios), shape_ratio_max=max(ratios),
        shape_max_abs_rounding=max(abs(r-scale) for r in ratios),
        shape_max_abs_rounding_in_scale_ULPs=max(abs(r-scale) for r in ratios)/math.ulp(scale),
        sampler_array_le_sha256=digest(bytes(loaded)), sampler_length=len(loaded),
        gates={"G1": "PASS", "G2": "PASS", "G3": "PASS", "G4": "PASS", "G5": "PRESERVED",
               "G6": "PASS", "G7": "BIT_IDENTICAL"},
        G7_method="CSV bits -> contiguous C double[289]; all bytes matched pre-write array and every word from the frozen C load_local_pmf probe.",
        nominal_method="CDF adjacent differences in binary64; math.fsum for reporting bins, totals and rounded degree products.")
    with (out / STATS).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(stats, indent=2, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path)
    main(parser.parse_args().output_directory.resolve())
