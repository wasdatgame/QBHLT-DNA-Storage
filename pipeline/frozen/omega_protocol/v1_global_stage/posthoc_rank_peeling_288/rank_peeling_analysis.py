from __future__ import annotations

import csv
import hashlib
import json
import sys
import zipfile
from collections import Counter, defaultdict, deque
from functools import cache
from pathlib import Path
from statistics import quantiles


OUT = Path(__file__).resolve().parent
GLOBAL = OUT.parent
OMEGA = GLOBAL.parent
ROOT = OMEGA.parent
MAIN = GLOBAL / "g1_tuning/r2/main"
DOWNLOADS = Path("$USER_PROFILE/Downloads")
MANIFEST = DOWNLOADS / "STAGE1_RANK_PEELING_288_UNIT_MANIFEST.csv"
PROMPT = DOWNLOADS / "PROMPT_RANK_PEELING_288_v1_1.md"
DECODER = ROOT / "outputs/result_note02_reproduction/decoder/source/decoding_file.py"
SELECTION = MAIN / "FINAL_MEASUREMENT_SELECTION.json"
MANIFEST_SHA = "ea8c46f4ea3664be5485bff70e068d10d3694e91fbc9eb3cbfa99b99ddf728a7"
DECODER_SHA = "34d0434cb73dbdfbf15b464ffa40c1bd43f9939abe8fa1fa82a1f7e12294b752"
TAU_DIR = GLOBAL / "derived_baseline_2048"
LOCAL_BLOCKS = {"A": 0, "T": 288, "C": 576}
ARMS = {"RSD": (OMEGA / "v1_baseline", "B"), "RB1": (OMEGA / "v1_rb1_tuning", "RB1")}
SIX_EXPECTED = {
    ("RSD_G1_B", "ACAA"): (292, 292, 287, 22, 163, 0),
    ("RSD_G1_B", "ACAT"): (300, 300, 288, 22, 288, 0),
    ("RSD_G1_B", "ACAC"): (301, 301, 288, 2, 288, 0),
    ("RB1_G1_B", "ACAA"): (292, 292, 286, 60, 111, 0),
    ("RB1_G1_B", "ACAT"): (300, 300, 288, 44, 288, 0),
    ("RB1_G1_B", "ACAC"): (301, 301, 288, 22, 288, 0),
}
BIND_FIELDS = ["arm", "r", "prefix", "barcode", "t", "stage1_source_arm", "h",
               "oligos", "source", "consensus", "local_record", "tau", "status"]
COMPARE = {"crc_pass_consensus": "crc_pass_consensus", "equations_used": "equations_used",
           "peel_recovered": "recovered_symbols", "peel_inconsistent": "inconsistent_equations"}


class Stop(Exception):
    def __init__(self, code, detail):
        self.code, self.detail = code, detail
        super().__init__(f"{code} {detail}")


def require(condition, code, detail):
    if not condition:
        raise Stop(code, detail)


def permitted(path):
    resolved = path.resolve()
    require(all("heldout" not in part.casefold() for part in resolved.parts),
            "STOP_PATH_NOT_ALLOWED", str(path))
    require(resolved.is_relative_to(ROOT.resolve()) or
            resolved in {MANIFEST.resolve(), PROMPT.resolve()}, "STOP_PATH_NOT_ALLOWED", str(path))
    return resolved


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(name, rows, fields=None):
    with (OUT / name).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields if fields is not None else list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_json(name, value):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def present(path):
    return permitted(path).is_file()


def text_lines(path):
    return [line.strip() for line in path.read_text(encoding="ascii").splitlines() if line.strip()]


def encoding(root, prefix):
    matches = sorted(permitted(root).glob("H_*.txt"))
    require(len(matches) <= 1, "STOP_STAGE1_EVIDENCE_AMBIGUOUS", str(root))
    return (matches[0] if matches else None, root / f"encoded_oligos_{prefix}.txt",
            *(root / f"source_{prefix}{base}.txt" for base in LOCAL_BLOCKS))


def g1_measurements():
    items = json.loads(SELECTION.read_text(encoding="utf-8-sig"))["entries"]
    selected = {}
    for item in items:
        key = item["role"], int(item["r"]), int(item["t"])
        require(key not in selected, "STOP_STAGE1_EVIDENCE_AMBIGUOUS", key)
        selected[key] = item
    return selected


@cache
def local_records(path):
    index = defaultdict(list)
    for row in read_csv(path):
        key = row["barcode"], row["sampling_number"], row["trial"]
        index[key].append(row)
    return index


def stage1_paths(root, barcode):
    sample = root / "clustered" / barcode / "sampling_5000/sample_001_crc_passed_consensus.txt"
    logs = [root / "local" / leaf for leaf in ("decode_results_all.csv", "local.csv")]
    existing = [path for path in logs if present(path)]
    if len(existing) == 2:
        require(existing[0].read_bytes() == existing[1].read_bytes(),
                "STOP_STAGE1_EVIDENCE_AMBIGUOUS", str(root / "local"))
    return sample, existing[0] if existing else None


@cache
def tau_index(path):
    index = {}
    for row in read_csv(path):
        key = int(row["r"]), row["prefix"], row["file"], int(row["t"])
        require(key not in index, "STOP_TAU_DUPLICATE", key)
        index[key] = row
    return index


def hydrate_manifest():
    require(sha(permitted(MANIFEST)) == MANIFEST_SHA, "STOP_MANIFEST_MISMATCH", str(MANIFEST))
    rows = read_csv(MANIFEST)
    keys = {(int(row["r"]), row["prefix"], row["barcode"], int(row["trial"])) for row in rows}
    prefixes = {key[1] for key in keys}
    expected = {(r, prefix, prefix + base, 1) for r in (2, 23, 44)
                for prefix in prefixes for base in LOCAL_BLOCKS}
    require(len(rows) == len(keys) == 288 and len(prefixes) == 32 and keys == expected,
            "STOP_MANIFEST_MISMATCH", "unit coverage")
    for row in rows:
        require(row["scope"] == "TUNING" and row["compare_arm_1"] == "RSD_G0_B"
                and row["compare_arm_2"] == "RB1_G0_B"
                and row["local_block"] == str(1 + LOCAL_BLOCKS[row["barcode"][-1]] // 288),
                "STOP_MANIFEST_MISMATCH", row)
    return sorted(keys)


class Inventory:
    def __init__(self):
        self.files = {}

    def add(self, path, condition, role):
        if path is None:
            return None
        path = permitted(path)
        if not path.is_file():
            return None
        if path not in self.files:
            if path.is_relative_to(ROOT):
                rel = path.relative_to(ROOT).as_posix()
            else:
                rel = f"provided/{path.name}"
            self.files[path] = dict(path=str(path), archive_path=f"evidence/{rel}",
                                    bytes=path.stat().st_size, sha256=sha(path),
                                    conditions=set(), roles=set())
        self.files[path]["conditions"].add(condition)
        self.files[path]["roles"].add(role)
        return path

    def rows(self):
        return [{**rec, "conditions": "|".join(sorted(rec["conditions"])),
                 "roles": "|".join(sorted(rec["roles"]))}
                for _, rec in sorted(self.files.items())]

    def encoding(self, root, prefix, arm):
        return tuple(self.add(candidate, arm, role) for candidate, role in
                     zip(encoding(root, prefix), ("h", "oligos", "source", "source", "source"),
                         strict=True))

    def stage1(self, root, barcode, arm):
        sample, log = stage1_paths(root, barcode)
        sample = self.add(sample, arm, "crc_consensus")
        log = self.add(log, arm, "stage1_record")
        rows = local_records(log)[barcode, "5000", "1"] if log else []
        require(len(rows) <= 1, "STOP_STAGE1_EVIDENCE_AMBIGUOUS", (arm, barcode, str(log)))
        return sample, log if rows else None

    def selected_g1_root(self, selection, arm, r):
        entry = selection.get((arm, r, 1))
        if entry is None:
            return None
        target = permitted(Path(entry["path"]))
        require(target.is_relative_to(MAIN / "measurement/H15000" / arm),
                "STOP_STAGE1_EVIDENCE_UNVERIFIED", str(target))
        receipt = self.add(target / "COMPLETE.json", arm, "selected_g1_measurement_receipt")
        record = self.files.get(receipt, {})
        require(record.get("sha256") == entry["record_sha256"],
                "STOP_STAGE1_EVIDENCE_UNVERIFIED", str(target))
        return target


def local_h_edges(path):
    return [tuple(map(int, line.split())) for line in text_lines(path)
            if 1 <= int(line.split(maxsplit=1)[0]) <= 1296]


def compare_local(g0_paths, g1_paths, arm, r, prefix):
    comparisons = {}
    for i, (name, g0, g1) in enumerate(zip(
            ("H_rows_1_1296", "oligos_lines_1_1296", "source_A", "source_T", "source_C"),
            g0_paths, g1_paths, strict=True)):
        if g0 is None or g1 is None:
            outcome = "MISSING"
        else:
            if i == 0:
                left, right = local_h_edges(g0), local_h_edges(g1)
                complete = {row for row, _ in left} == set(range(1, 1297))
            else:
                limit = 1296 if i == 1 else 288
                left, right = text_lines(g0)[:limit], text_lines(g1)[:limit]
                complete = len(left) == limit
            outcome = "PASS" if complete and left == right else "MISMATCH"
        comparisons[name] = outcome
    return dict(arm=arm, r=r, prefix=prefix, **comparisons,
                status="PASS" if set(comparisons.values()) == {"PASS"} else "FAIL")


def inventory_stage():
    keys = hydrate_manifest()
    inv = Inventory()
    for path, role in ((MANIFEST, "fixed_unit_manifest"), (PROMPT, "instruction"),
                       (DECODER, "frozen_stage1_decoder"), (SELECTION, "final_g1_measurement_selection")):
        require(inv.add(path, "COMMON", role) is not None, "STOP_REQUIRED_FILE_MISSING", str(path))
    require(inv.files[DECODER.resolve()]["sha256"] == DECODER_SHA,
            "STOP_DECODER_HASH_MISMATCH", str(DECODER))
    g1_selection = g1_measurements()
    binds, identity, missing, tau_rows, six_binds = [], [], [], [], []
    for arm_local, (g0_home, g0_tag) in ARMS.items():
        g0_arm, g1_arm = f"{arm_local}_G0_B", f"{arm_local}_G1_B"
        tau_path = inv.add(TAU_DIR / f"{arm_local}_B_TAU.csv", g0_arm, "derived_tau")
        g0_cache, compare_cache, g1_roots = {}, {}, {}
        for r, prefix, barcode, t in keys:
            offset_index = LOCAL_BLOCKS[barcode[-1]] // 288
            block = r, prefix
            if block not in g0_cache:
                g0_cache[block] = inv.encoding(g0_home / "units/encode" / g0_tag /
                                               f"r{r:02d}" / prefix, prefix, g0_arm)
            h, oligos, *source_paths = g0_cache[block]
            source = source_paths[offset_index]
            g0_measure = g0_home / "units/H15000" / g0_tag / f"r{r:02d}_t01/scratch"
            consensus, record = inv.stage1(g0_measure, barcode, g0_arm)
            data_arm = g0_arm if consensus and record else ""
            missing_reason = ""
            if not (consensus and record and h and oligos and all(source_paths)):
                if r not in g1_roots:
                    g1_roots[r] = inv.selected_g1_root(g1_selection, g1_arm, r)
                candidate = (inv.stage1(g1_roots[r], barcode, g1_arm) if g1_roots[r]
                             else (None, None))
                if block not in compare_cache:
                    candidate_enc = inv.encoding(MAIN / "encoding" / g1_arm /
                                                 f"r{r:02d}" / prefix, prefix, g1_arm)
                    checked = compare_local(g0_cache[block], candidate_enc, g0_arm, r, prefix)
                    checked["stage1_source_arm"] = g1_arm
                    compare_cache[block] = checked
                    identity.append(checked)
                if all(candidate) and compare_cache[block]["status"] == "PASS":
                    if not (consensus and record):
                        consensus, record = candidate
                        data_arm = g1_arm
                elif not (consensus and record):
                    missing_reason = ("G1_LOCAL_IDENTITY_NOT_PASS" if all(candidate)
                                      else "G0_AND_G1_STAGE1_NOT_AVAILABLE")
            tau = tau_index(tau_path).get((r, prefix, barcode, t)) if tau_path else None
            require(not tau or tau["arm"] == "B", "STOP_TAU_BINDING", (g0_arm, r, barcode, t))
            tau_value = tau.get("tau", "") if tau else ""
            if tau:
                tau_rows.append({"requested_arm": g0_arm, **tau})
            ready = all((h, oligos, source, consensus, record, data_arm)) and not missing_reason
            binds.append(dict(arm=g0_arm, r=r, prefix=prefix, barcode=barcode, t=t,
                              stage1_source_arm=data_arm, h=h, oligos=oligos, source=source,
                              consensus=consensus, local_record=record, tau=tau_value,
                              status="READY" if ready else "MISSING"))
            if not ready:
                missing.append(dict(arm=g0_arm, r=r, prefix=prefix, barcode=barcode, t=t,
                                    h_present=bool(h), oligos_present=bool(oligos),
                                    source_present=bool(source), consensus_selected=bool(consensus),
                                    record_selected=bool(record), reason=missing_reason or "ENCODING_INPUT_MISSING"))
        first = inv.selected_g1_root(g1_selection, g1_arm, 1)
        h, oligos, *sources = inv.encoding(MAIN / "encoding" / g1_arm / "r01/ACA", "ACA", g1_arm)
        for base, source in zip(LOCAL_BLOCKS, sources, strict=True):
            barcode = "ACA" + base
            consensus, log = inv.stage1(first, barcode, g1_arm) if first else (None, None)
            six_binds.append(dict(arm=g1_arm, r=1, prefix="ACA", barcode=barcode, t=1,
                                  stage1_source_arm=g1_arm, h=h, oligos=oligos, source=source,
                                  consensus=consensus, local_record=log, tau="", status="READY"))
    write_csv("INPUT_INVENTORY.csv", inv.rows())
    identity_fields = ["arm", "r", "prefix", "H_rows_1_1296", "oligos_lines_1_1296",
                       "source_A", "source_T", "source_C", "status", "stage1_source_arm"]
    write_csv("LOCAL_IDENTITY_CHECK.csv", identity, identity_fields)
    write_csv("OBSERVATION_BINDINGS.csv", binds, BIND_FIELDS)
    write_csv("SIX_CASE_BINDINGS.csv", six_binds, BIND_FIELDS)
    write_csv("MISSING_INPUTS.csv", missing, ["arm", "r", "prefix", "barcode", "t", "h_present",
              "oligos_present", "source_present", "consensus_selected", "record_selected", "reason"])
    tau_fields = list(dict.fromkeys(["requested_arm", "r", "prefix", "file", "t", "tau"]
                                   + [field for row in tau_rows for field in row]))
    write_csv("TAU_SELECTED.csv", tau_rows, tau_fields)
    summary = {
        "stage": "S0",
        "H": len({(b["arm"], b["r"], b["prefix"]) for b in binds if b["h"]}),
        "oligos": len({(b["arm"], b["r"], b["prefix"]) for b in binds if b["oligos"]}),
        **{field: sum(bool(b[field]) for b in binds) for field in ("source", "consensus", "local_record", "tau")},
        "stage1_source": dict(Counter(b["stage1_source_arm"] for b in binds)),
        "g1_substituted_blocks": len({(b["arm"], b["r"], b["prefix"]) for b in binds
                                      if "_G1_" in b["stage1_source_arm"]}),
        "local_identity_pass": sum(row["status"] == "PASS" for row in identity),
        "local_identity_total": len(identity), "missing_observations": len(missing),
        "missing_six_case_inputs": sum(not all(b[field] for field in BIND_FIELDS[6:11])
                                       for b in six_binds),
        "unique_input_files": len(inv.files),
    }
    write_json("S0_INVENTORY_STATUS.json", summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    require(not missing and not summary["missing_six_case_inputs"],
            "STOP_STAGE1_EVIDENCE_MISSING", "See S0_INVENTORY_STATUS.json and MISSING_INPUTS.csv")


@cache
def load_h(path):
    by_row = defaultdict(list)
    for line in text_lines(path):
        row, col = map(int, line.split())
        if 1 <= col <= 864:
            by_row[row].append(col - 1)
    return by_row


@cache
def load_refs(path):
    seqs = text_lines(path)
    require(len(seqs) == 1500, "STOP_ENCODING_SHAPE", str(path))
    counts = Counter(seqs)
    return {seq: row for row, seq in enumerate(seqs, 1) if counts[seq] == 1}


def dna_payload(sequence):
    if len(sequence) != 208 or set(sequence[20:200]) - set("ACGT"):
        raise ValueError("invalid CRC consensus sequence in admitted row")
    bits = sequence[20:200].translate(str.maketrans({"A": "00", "C": "01", "G": "10", "T": "11"}))
    return int(bits[::-1], 2)


def accepted_equations(binding):
    refs = load_refs(permitted(Path(binding["oligos"])))
    h = load_h(permitted(Path(binding["h"])))
    sequences = text_lines(permitted(Path(binding["consensus"])))
    offset = LOCAL_BLOCKS[binding["barcode"][-1]]
    matched = {}
    unmatched = duplicate = 0
    for seq in sequences:
        seq = seq.upper()
        row_id = refs.get(seq)
        if row_id is None:
            unmatched += 1
        elif row_id in matched:
            duplicate += 1
        else:
            matched[row_id] = seq
    equations = []
    for row_id, seq in matched.items():
        cols = h.get(row_id, [])
        if not cols or any(not offset <= col < offset + 288 for col in cols):
            unmatched += 1
            continue
        # The frozen peeling decoder treats neighbors as a set of symbol IDs.
        columns = {col - offset for col in cols}
        equations.append((columns, dna_payload(seq)))
    return equations, len(sequences), unmatched, duplicate


def peel(equations):
    neighbors = [columns.copy() for columns, _ in equations]
    values = [value for _, value in equations]
    adjacency = [[] for _ in range(288)]
    for row, columns in enumerate(neighbors):
        for symbol in columns:
            adjacency[symbol].append(row)
    queue = deque(i for i, columns in enumerate(neighbors) if len(columns) == 1)
    recovered = {}
    inconsistent = 0
    while queue:
        row = queue.popleft()
        if len(neighbors[row]) != 1:
            continue
        symbol = next(iter(neighbors[row]))
        candidate = values[row]
        if symbol in recovered:
            inconsistent += recovered[symbol] != candidate
            neighbors[row].clear()
            continue
        recovered[symbol] = candidate
        for affected in adjacency[symbol]:
            if symbol not in neighbors[affected]:
                continue
            values[affected] ^= candidate
            neighbors[affected].remove(symbol)
            if len(neighbors[affected]) == 1:
                queue.append(affected)
            elif not neighbors[affected] and values[affected]:
                inconsistent += 1
    return len(recovered), inconsistent


def eliminate(equations, source):
    rows = [(sum(1 << col for col in columns), rhs) for columns, rhs in equations]
    rank = 0
    for column in range(288):
        bit = 1 << column
        pivot = next((index for index in range(rank, len(rows)) if rows[index][0] & bit), None)
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        coeff, rhs = rows[rank]
        for index, (other_coeff, other_rhs) in enumerate(rows):
            if index != rank and other_coeff & bit:
                rows[index] = (other_coeff ^ coeff, other_rhs ^ rhs)
        rank += 1
    inconsistent = sum(coeff == 0 and rhs != 0 for coeff, rhs in rows)
    # An inconsistent augmented system has no solution, so no uniquely defined values.
    fixed = [(coeff.bit_length() - 1, rhs) for coeff, rhs in rows
             if coeff and (coeff & (coeff - 1)) == 0] if not inconsistent else []
    return rank, len(fixed), sum(rhs != source[col] for col, rhs in fixed), inconsistent


def analyze_unit(binding):
    equations, crc_count, unmatched, duplicate = accepted_equations(binding)
    src = text_lines(permitted(Path(binding["source"])))
    require(len(src) == 288 and all(len(line) == 360 and not set(line) - {"0", "1"} for line in src),
            "STOP_ENCODING_SHAPE", binding["source"])
    decoded, peel_inconsistent = peel(equations)
    rank, determined, wrong, ge_inconsistent = eliminate(equations, [int(line[::-1], 2) for line in src])
    result = {field: binding[field] for field in BIND_FIELDS[:6]}
    result.update(crc_pass_consensus=crc_count, unmatched=unmatched, duplicate_row=duplicate,
                  equations_used=len(equations), rank=rank, peel_recovered=decoded,
                  peel_inconsistent=peel_inconsistent, ge_determined=determined, ge_wrong=wrong,
                  ge_inconsistent=ge_inconsistent)
    log = local_records(permitted(Path(binding["local_record"])))
    record, = log[binding["barcode"], "5000", "1"]
    difference = []
    for metric, column in COMPARE.items():
        expected = int(record[column])
        result[f"record_{column}"] = expected
        if result[metric] != expected:
            difference.append(metric)
    result.update(record_status="RECORD_MISMATCH" if difference else "PASS",
                  record_diff="|".join(difference), tau=binding["tau"])
    return result


def proportions(rows):
    full = [row for row in rows if row["rank"] == 288]
    incomplete = sum(row["peel_recovered"] < 288 for row in full)
    return {"valid_n": len(rows), "full_rank_n": len(full),
            "full_rank_fraction": len(full) / len(rows) if rows else None,
            "full_rank_peeling_incomplete_n": incomplete,
            "full_rank_peeling_incomplete_of_valid": incomplete / len(rows) if rows else None,
            "full_rank_peeling_incomplete_of_full_rank": incomplete / len(full) if full else None}


def five_numbers(values):
    if not values:
        return None
    qs = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
    return dict(min=min(values), q1=qs[0], median=qs[1], q3=qs[2], max=max(values))


def counts_by_value(values):
    return {str(value): count for value, count in sorted(Counter(values).items())}


def summarize(rows):
    valid = [row for row in rows if row["record_status"] == "PASS"]
    paired = defaultdict(dict)
    for row in valid:
        paired[row["r"], row["prefix"], row["barcode"], row["t"]][row["arm"]] = row
    pair_table = {f"RSD_{a}__RB1_{b}": 0 for a in ("full", "not_full") for b in ("full", "not_full")}
    peel_deltas = []
    for pair in paired.values():
        if len(pair) == 2:
            rsd, rb1 = pair["RSD_G0_B"], pair["RB1_G0_B"]
            a = "full" if rsd["rank"] == 288 else "not_full"
            b = "full" if rb1["rank"] == 288 else "not_full"
            pair_table[f"RSD_{a}__RB1_{b}"] += 1
            peel_deltas.append(rb1["peel_recovered"] - rsd["peel_recovered"])
    groups = {}
    for arm in ("RSD_G0_B", "RB1_G0_B"):
        arm_rows = [row for row in valid if row["arm"] == arm]
        all_arm_rows = [row for row in rows if row["arm"] == arm]
        full = [row for row in arm_rows if row["rank"] == 288]
        partial = [row for row in arm_rows if row["rank"] < 288]
        groups[arm] = {**proportions(arm_rows),
                       "record_mismatch_n": len(all_arm_rows) - len(arm_rows),
                       "tau_missing_all_n": sum(not row["tau"] for row in all_arm_rows),
                       "tau_missing_full_rank_n": sum(not row["tau"] for row in full),
                       "full_rank_peeling_five_numbers": five_numbers([row["peel_recovered"] for row in full]),
                       "full_rank_tau_counts": counts_by_value(row["tau"] or "MISSING" for row in full),
                       "rank_below_288_counts": counts_by_value(row["rank"] for row in partial),
                       "rank_below_288_ge_determined_counts": counts_by_value(row["ge_determined"] for row in partial),
                       "by_prefix": {p: proportions([x for x in arm_rows if x["prefix"] == p])
                                     for p in sorted({x["prefix"] for x in all_arm_rows})},
                       "by_r": {r: proportions([x for x in arm_rows if x["r"] == r])
                                for r in ("2", "23", "44")},
                       "ge_wrong_positive_n": sum(x["ge_wrong"] > 0 for x in arm_rows)}
    exceptions = [{field: row[field] for field in
                   ("arm", "r", "prefix", "barcode", "t", "ge_wrong", "ge_inconsistent", "record_status")}
                  for row in rows if row["ge_wrong"] or row["ge_inconsistent"]]
    return {"analysis_type": "posthoc_TUNING_stage1_only", "observations": len(rows),
            "valid_observations": len(valid), "record_mismatches": len(rows) - len(valid),
            "quartile_method": "inclusive linear sample quantiles (R type 7)",
            "arms": groups, "valid_pair_n": len(peel_deltas), "rank_full_paired_2x2": pair_table,
            "peel_difference_definition": "RB1_G0_B minus RSD_G0_B",
            "peel_difference_counts": counts_by_value(peel_deltas),
            "ge_positive_exceptions_all_observations": exceptions}


def package(inventory):
    payload = [(permitted(Path(row["path"])), row["archive_path"], row["sha256"])
               for row in inventory]
    outputs = ("INPUT_INVENTORY.csv", "LOCAL_IDENTITY_CHECK.csv", "OBSERVATION_BINDINGS.csv",
               "SIX_CASE_BINDINGS.csv", "MISSING_INPUTS.csv", "TAU_SELECTED.csv", "S0_INVENTORY_STATUS.json",
               "SIX_CASE_REPRODUCTION.csv", "ANALYSIS_CODE_FREEZE.json", "UNIT_RESULTS.csv",
               "SUMMARY.json", "INPUT_RECHECK.json", Path(__file__).name)
    for name in outputs:
        path = OUT / name
        payload.append((path, f"analysis/{name}", sha(path)))
    require(len({name for _, name, _ in payload}) == len(payload),
            "STOP_PACKAGE_PATH_COLLISION", "duplicate archive path")
    rows = [dict(archive_path=name, source_path=str(path), bytes=path.stat().st_size, sha256=digest)
            for path, name, digest in payload]
    write_csv("REVIEW_PACKAGE_MANIFEST.csv", rows)
    target = OUT / "REVIEW_PACKAGE.zip"
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as bundle:
        for path, name, _ in payload:
            bundle.write(path, name)
        bundle.write(OUT / "REVIEW_PACKAGE_MANIFEST.csv", "REVIEW_PACKAGE_MANIFEST.csv")
    with zipfile.ZipFile(target) as bundle:
        require(len(bundle.infolist()) == len(rows) + 1,
                "STOP_PACKAGE_VERIFICATION", "entry count")
        for row in rows:
            with bundle.open(row["archive_path"]) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            require(digest == row["sha256"], "STOP_PACKAGE_VERIFICATION", row["archive_path"])
        require(bundle.read("REVIEW_PACKAGE_MANIFEST.csv") ==
                (OUT / "REVIEW_PACKAGE_MANIFEST.csv").read_bytes(),
                "STOP_PACKAGE_VERIFICATION", "archive manifest")


def analysis_stage():
    inventory = read_csv(OUT / "INPUT_INVENTORY.csv")
    s0 = json.loads((OUT / "S0_INVENTORY_STATUS.json").read_text(encoding="utf-8"))
    require(s0["missing_observations"] == s0["missing_six_case_inputs"] == 0,
            "STOP_STAGE1_EVIDENCE_MISSING", "S0 has missing inputs")
    six = [analyze_unit(row) for row in read_csv(OUT / "SIX_CASE_BINDINGS.csv")]
    expectation_fields = ("crc_pass_consensus", "equations_used", "rank", "peel_recovered",
                          "ge_determined", "ge_wrong")
    for row in six:
        expected = SIX_EXPECTED[row["arm"], row["barcode"]]
        row["six_case_status"] = ("PASS" if tuple(row[field] for field in expectation_fields) == expected
                                  and row["record_status"] == "PASS" else "FAIL")
    write_csv("SIX_CASE_REPRODUCTION.csv", six)
    require(len(six) == 6 and all(row["six_case_status"] == "PASS" for row in six),
            "STOP_SIX_CASE_MISMATCH", "See SIX_CASE_REPRODUCTION.csv")
    write_json("ANALYSIS_CODE_FREEZE.json", dict(sha256=sha(Path(__file__)), script=Path(__file__).name,
               six_cases="PASS", six_results_sha256=sha(OUT / "SIX_CASE_REPRODUCTION.csv"),
               input_inventory_sha256=sha(OUT / "INPUT_INVENTORY.csv"),
               bindings_sha256=sha(OUT / "OBSERVATION_BINDINGS.csv"), manifest_sha256=MANIFEST_SHA,
               decoder_sha256=DECODER_SHA))
    print("S1 6/6 PASS; analysis code frozen", flush=True)
    bindings = read_csv(OUT / "OBSERVATION_BINDINGS.csv")
    require(len(bindings) == 576 and all(row["status"] == "READY" for row in bindings)
            and len({(x["arm"], x["r"], x["prefix"], x["barcode"], x["t"]) for x in bindings}) == 576,
            "STOP_STAGE1_EVIDENCE_MISSING", "S2 binding coverage")
    require(not (OUT / "S2_STARTED.json").exists(), "STOP_S2_ALREADY_STARTED", str(OUT))
    write_json("S2_STARTED.json", {"started": True, "expected_observations": len(bindings),
                                   "analysis_freeze_sha256": sha(OUT / "ANALYSIS_CODE_FREEZE.json")})
    rows = [analyze_unit(row) for row in bindings]
    write_csv("UNIT_RESULTS.csv", rows)
    mismatches = sum(row["record_status"] != "PASS" for row in rows)
    require(mismatches <= 6, "STOP_RECORD_MISMATCH", {"mismatches": mismatches})
    changed = []
    for row in inventory:
        path = permitted(Path(row["path"]))
        if not path.is_file() or sha(path) != row["sha256"]:
            changed.append(str(path))
    write_json("INPUT_RECHECK.json", dict(checked=len(inventory), changed=changed,
                                         unchanged=not changed))
    require(not changed, "STOP_INPUT_CHANGED", changed)
    summary = summarize(rows)
    write_json("SUMMARY.json", summary)
    package(inventory)
    hashes = {name: sha(OUT / name) for name in ("UNIT_RESULTS.csv", "SUMMARY.json", "REVIEW_PACKAGE.zip")}
    final = dict(status="READY_FOR_INDEPENDENT_REVIEW", inventory=s0, six_cases="PASS",
                 observations=len(rows), valid_observations=len(rows) - mismatches,
                 record_mismatches=mismatches, hashes=hashes, inputs_unchanged=True,
                 heldout_accessed=False, experiments_rerun=False)
    write_json("COMPLETE.json", final)
    print(json.dumps(final, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["inventory"]:
            inventory_stage()
        elif sys.argv[1:] == ["analyze"]:
            analysis_stage()
        else:
            raise ValueError("Specify inventory or analyze")
    except Stop as exc:
        write_json("STOP.json", dict(status=exc.code, detail=exc.detail))
        print(exc, file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        write_json("STOP.json", dict(status="STOP_UNEXPECTED_INPUT_OR_OPERATIONAL_ERROR",
                                    error=type(exc).__name__, detail=str(exc)))
        raise
