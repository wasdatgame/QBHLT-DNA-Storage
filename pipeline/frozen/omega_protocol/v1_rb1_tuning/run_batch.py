"""Authorized RB1 batch execution. Native scientific binaries are read-only."""
import sys
from pathlib import Path
E = Path(__file__).resolve().parent
sys.path.insert(0, str(E.parent / "v1_candidate_prereq"))
import boundary as call
from common import *
import time
import threading
import msvcrt
from concurrent.futures import ThreadPoolExecutor

FREEZE = Q / "rb1_freeze"
PLAN = obj(B / "MAIN_BATCH_PLAN.json")
PREFIXES = PLAN["prefixes"]
GLOBAL = {(int(x["r"]), x["prefix"]): x for x in rows(Q / "GATE2.csv")}
PAYLOAD = {(int(x["r"]), x["prefix"]): x for x in rows(Q / "C3_GLOBAL_PAYLOAD.csv")}
MANIFEST = obj(Q / "IMPLEMENTATION_MANIFEST.json")
STOP_EVENT = threading.Event()


def verify_identity():
    for p, expected in obj(E / "IDENTITY.json").items():
        require(sha(p) == expected, "STOP_RB1_TUNING_IDENTITY_MISMATCH " + p)
    require(len(call.available) == 2046, "availability count")
    require({(r, g) for r in range(1, 65) for g in PREFIXES} - call.available ==
            {(21, "TCG"), (49, "GAG")}, "availability keys")
    require(obj(B.parent / "v1_pilot/scheduler_spec.json")["concurrent_processes"] == 4,
            "scheduler")
    # Re-run only the frozen, load-only probe; compare its CDF to authoritative CSV words.
    result = subprocess.run([str(Q / "probe.exe"), pos(call.RB1_PMF)],
                            cwd=E, env=env, capture_output=True, check=True)
    expected = [x["uint64_bits"][2:] for x in rows(FREEZE / "RB1_CDF_BINARY64.csv")]
    require([line.split()[2] for line in result.stdout.decode().splitlines()] == expected,
            "STOP_RB1_CDF_ROUNDTRIP_MISMATCH")


def groups(r):
    return [g for g in PREFIXES if (r, g) in call.available]


def encode_root(role, r):
    return E / "units/encode" / role / f"r{r:02}"


def verify_complete(work):
    record = obj(work / "COMPLETE.json")
    for name, expected in record["hashes"].items():
        require(sha(work / name) == expected, "completed artifact changed " + str(work / name))
    return record


def complete(work, **fields):
    hashes = {str(p.relative_to(work)): sha(p) for p in sorted(work.rglob("*"))
              if p.is_file() and p.name != "COMPLETE.json"}
    record = dict(**fields, hashes=hashes)
    put(work / "COMPLETE.json", record)
    return record


def profile(role, r, g, t, h=15000):
    arm = "A" if role == "RSD_A_TUNING_REFERENCE" else "B"
    pmf = call.RB1_PMF if role == "RB1" else "NATIVE_RSD"
    cfg = call.profile(role, arm, r, g, t, pmf)
    cfg["MAX_FOLDER_RSN"] = h
    call.validate(cfg)
    return cfg


def encode_one(role, r, g, destination=None):
    require(not STOP_EVENT.is_set(), "batch cancelled after failure")
    work = destination or encode_root(role, r) / g
    if (work / "COMPLETE.json").exists():
        return verify_complete(work)
    require(not work.exists(), "incomplete encoding requires recorded quarantine " + str(work))
    cfg = profile(role, r, g, 1)
    reference = B / f"units/encode/{cfg['arm']}/r{r:02}/{g}"
    stored = {x["path"]: x["sha256"] for x in obj(reference / "COMPLETE.json")["persistent"]}
    for suffix in "ATC":
        name = f"source_{g}{suffix}.txt"
        require(sha(reference / name) == stored[name], "source identity")
    before = time.perf_counter()
    rc = call.encode(cfg, work)
    elapsed = time.perf_counter() - before
    if rc:
        err = read(work / "encoder.stderr")
        require(rc == 1 and re.search(r"^\[local[123]\]\[FATAL\] all 5 encoding-seed attempts failed\s*$", err, re.M),
                "UNCLASSIFIED_ENCODER_FAILURE " + str(work))
        require(role == "RB1", "STOP_RSD_A_REFERENCE_ENCODING_FAILURE")
        call.record_u5(cfg, work)
        return complete(work, role=role, r=r, prefix=g, status="PREFIX_FAILURE",
                        failure_type="UNCLASSIFIED", encoding_seconds=elapsed)
    hfile, = work.glob("H_*.txt")
    oligo = work / "encoded_oligos.txt"
    for suffix in "ATC":
        shutil.copyfile(reference / f"source_{g}{suffix}.txt", work / f"source_{g}{suffix}.txt")
    oligo.rename(work / f"encoded_oligos_{g}.txt")
    oligo = work / f"encoded_oligos_{g}.txt"
    artifacts = [hfile, work / "droplets.txt", oligo]
    if role == "RSD_A_TUNING_REFERENCE":
        require([sha(p) for p in artifacts] == [stored[p.name] for p in artifacts],
                "STOP_RSD_A_REPLAY_MISMATCH")
    from gates import canonical
    _, glob = canonical(artifacts, g)
    reference_global = GLOBAL[r, g]
    require(glob == [reference_global["native_global_" + x] for x in ("H", "droplet", "oligo")],
            "STOP_CANDIDATE_GLOBAL_DRIFT")
    lines = (work / "droplets.txt").read_bytes().splitlines()
    payload = digest(b"".join(line[40:400] + b"\n" for line in lines[1296:]))
    require(payload == PAYLOAD[r, g]["global_payload_360bit_rows_sha256"],
            "STOP_CANDIDATE_GLOBAL_DRIFT payload")
    return complete(work, role=role, r=r, prefix=g, status="COMPLETE",
                    encoding_seconds=elapsed, global_hashes=glob, global_payload_sha256=payload,
                    baseline_equivalence=role == "RSD_A_TUNING_REFERENCE")


def make_pool(role, r):
    root = encode_root(role, r)
    successful = [g for g in groups(r) if obj(root / g / "COMPLETE.json")["status"] == "COMPLETE"]
    pool = root / "encoded_oligos_all_32_groups.txt"
    data = b"".join((root / g / f"encoded_oligos_{g}.txt").read_bytes() for g in successful)
    if pool.exists():
        require(pool.read_bytes() == data, "pool mutation")
    else:
        with pool.open("xb") as handle:
            handle.write(data)
    return successful


def decode_arguments(stage, r, t, h, encoding, out, active):
    template = obj(B / f"units/H15000/B/r{r:02}_t{t:02}/logs/{stage}.json")
    exe = Path(template["parent_path"])
    require(sha(exe) == template["parent_sha256"], "decoder identity")
    args = template["argv"].copy()
    changes = {
        "sample": {"--input-file": encoding / "encoded_oligos_all_32_groups.txt", "--output-root": out / "samples"},
        "cluster": {"--input-root": out / "samples", "--output-root": out / "clustered"},
        "local": {"--clustered-root": out / "clustered", "--encoded-root": encoding, "--output-dir": out / "local"},
        "fallback": {"--input-file": encoding / "encoded_oligos_all_32_groups.txt",
                     "--file-decode-results": out / "local/decode_results_all.csv",
                     "--file-clustered-root": out / "clustered", "--encoded-root": encoding,
                     "--output-dir": out / "fallback"}
    }
    for flag, value in changes[stage].items():
        call.setarg(args, flag, pos(value))
    if stage == "sample":
        call.setarg(args, "--expected-total", len(active) * 1500)
        if "--expected-local-barcodes" in args:
            call.setarg(args, "--expected-local-barcodes", len(active) * 3)
        else:
            args += ["--expected-local-barcodes", str(len(active) * 3)]
    if stage == "fallback":
        i = args.index("--folder-rsns") + 1
        j = i
        while j < len(args) and not args[j].startswith("--"):
            j += 1
        args[i:j] = [str(x) for x in range(1000, h + 1, 1000)]
    return args, exe


def cleaned_rows(path):
    return [{k: v for k, v in x.items() if k != "input_file"} for x in rows(path)]


def abundance_audit(out, r, t):
    baseline = B / f"units/H15000/B/r{r:02}_t{t:02}/scratch"
    summary = {}
    columns = {
        "samples/oligo_abundance_profile.csv": ["global_oligo_index", "barcode", "file_bias_sigma", "raw_abundance_weight", "within_local_sampling_probability"],
        "fallback/oligo_abundance_profile.csv": ["folder_oligo_index", "barcode", "file_bias_sigma", "raw_abundance_weight", "within_folder_sampling_probability"],
        "samples/manifest_all.csv": ["barcode", "trial", "seed", "source_pool_oligos", "read_count", "unique_source_oligos", "substitutions", "deletions", "insertions"]
    }
    for name, fields in columns.items():
        def fingerprint(path):
            return digest("".join("\t".join(row[k] for k in fields) + "\n" for row in rows(path)).encode())
        actual, expected = fingerprint(out / name), fingerprint(baseline / name)
        require(actual == expected, "STOP_RB1_CRN_MISMATCH " + name + f" r{r} t{t}")
        summary[name] = actual
    return summary


def read_order_audit(work, r, t, h, encoding, out, active):
    if r != 1 or t > 3:
        return {}
    instrument = obj(B / "D2_INSTRUMENTATION_BINDING.json")
    exe = Path(instrument["executable_path"])
    require(sha(exe) == instrument["instrumentation_sha256"], "D2 identity")
    all_local = rows(out / "local/decode_results_all.csv")
    all_fallback = rows(out / "fallback/fallback_per_trial.csv")
    summary = {}
    for g in PREFIXES[:4]:
        if g not in active:
            continue
        audit = work / "audit" / g
        audit.mkdir(parents=True)
        table(audit / "local.csv", [x for x in all_local if x["prefix"] == g])
        args, _ = decode_arguments("fallback", r, t, h, encoding, out, active)
        args[0] = pos(exe)
        for flag, path in [("--input-file", encoding / g / f"encoded_oligos_{g}.txt"),
                           ("--file-decode-results", audit / "local.csv"),
                           ("--output-dir", audit / "sidecar")]:
            call.setarg(args, flag, pos(path))
        cfg = profile("RB1", r, g, t, h)
        rc = call.invoke(cfg, "fallback", args, exe, audit)
        require(rc == 0, "read-order audit executable failure")
        require(rows(audit / "sidecar/fallback_per_trial.csv") ==
                [x for x in all_fallback if x["prefix"] == g], "STOP_AUDIT_NATIVE_MISMATCH")
        reference = {(x["file"], int(x["H"])): x for x in rows(B / f"units/H15000/B/r01_t{t:02}/audit/{g}/index_hashes.csv")}
        checks = []
        for suffix in "ATC":
            bar = g + suffix
            stream = audit / f"sidecar/{bar}_1.indices"
            local_success = next(x["success"] == "1" for x in all_local if x["barcode"] == bar)
            require(stream.exists() != local_success, "read stream presence")
            data = [] if local_success else stream.read_bytes().splitlines(keepends=True)
            require(len(data) in (0, h), "read stream length")
            for depth in range(1000, min(h, 15000) + 1, 1000):
                count = min(len(data), depth)
                hashed = digest(b"".join(data[:depth]))
                old = reference[bar, depth]
                comparable = count == int(old["sampled_count"])
                require(not comparable or hashed == old["index_order_sha256"],
                        "STOP_RB1_CRN_READ_ORDER_MISMATCH")
                checks.append(dict(file=bar, H=depth, sampled_count=count, index_order_sha256=hashed,
                                   baseline_sampled_count=old["sampled_count"], comparable=comparable,
                                   identical=hashed == old["index_order_sha256"]))
        table(audit / "comparison.csv", checks)
        summary[g] = sha(audit / "comparison.csv")
    return summary


def decode_one(r, t, h=15000, destination=None, encoding_override=None):
    require(not STOP_EVENT.is_set(), "batch cancelled after failure")
    work = destination or E / f"units/H{h}/RB1/r{r:02}_t{t:02}"
    if (work / "COMPLETE.json").exists():
        return verify_complete(work)
    require(not work.exists(), "incomplete decoding requires recorded quarantine " + str(work))
    encoding = encoding_override or encode_root("RB1", r)
    active = [g for g in groups(r) if (encoding / g / f"encoded_oligos_{g}.txt").exists()]
    require(active, "empty family pool")
    # U5 prefixes remain scored as failures. Other prefixes retain frozen per-barcode seeds.
    cfg = profile("RB1", r, active[0], t, h)
    work.mkdir(parents=True)
    out = work / "scratch"
    elapsed = {}
    for stage in ("sample", "cluster", "local", "fallback"):
        args, exe = decode_arguments(stage, r, t, h, encoding, out, active)
        start = time.perf_counter()
        rc = call.invoke(cfg, stage, args, exe, work / "logs")
        elapsed[stage] = time.perf_counter() - start
        require(rc == 0, "decoder stage failed " + stage + " " + str(work))
    local = rows(out / "local/decode_results_all.csv")
    fallback = rows(out / "fallback/fallback_per_trial.csv")
    require(len(local) == 3 * len(active) and {x["barcode"] for x in local} ==
            {g + s for g in active for s in "ATC"} and all(x["trial"] == "1" for x in local + fallback),
            "unit keys")
    require({(x["barcode"], int(x["folder_rsn"])) for x in fallback} ==
            {(x["barcode"], d) for x in local if x["success"] == "0" for d in range(1000, h+1, 1000)},
            "checkpoint keys")
    crn = abundance_audit(out, r, t)
    audit = read_order_audit(work, r, t, h, encoding, out, active)
    return complete(work, role="RB1", r=r, t=t, H=h, status="COMPLETE",
                    decoding_seconds=sum(elapsed.values()), stages_seconds=elapsed,
                    abundance_CRN=crn, read_order_CRN=audit)


def deterministic_replay():
    target = E / "deterministic_replay"
    if (target / "PASS.json").exists():
        return
    encoded = target / "encode/r01"
    rec = encode_one("RB1", 1, "ACA", encoded / "ACA")
    original = encode_root("RB1", 1) / "ACA"
    for name in [next(original.glob("H_*.txt")).name, "droplets.txt", "encoded_oligos_ACA.txt"]:
        require(sha(original / name) == sha(encoded / "ACA" / name), "STOP_RB1_NONDETERMINISTIC encoding")
    # Full r1 pool preserves the exact file/folder context for the requested ACAA/t1 replay.
    for g in groups(1)[1:]:
        shutil.copytree(encode_root("RB1", 1) / g, encoded / g)
    shutil.copyfile(encode_root("RB1", 1) / "encoded_oligos_all_32_groups.txt",
                    encoded / "encoded_oligos_all_32_groups.txt")
    replay = target / "decode"
    decode_one(1, 1, destination=replay, encoding_override=encoded)
    old = E / "units/H15000/RB1/r01_t01"
    for name in ("local/decode_results_all.csv", "fallback/fallback_per_trial.csv"):
        a = [x for x in cleaned_rows(replay / "scratch" / name) if x["barcode"] == "ACAA"]
        b = [x for x in cleaned_rows(old / "scratch" / name) if x["barcode"] == "ACAA"]
        require(a == b, "STOP_RB1_NONDETERMINISTIC checkpoints")
    for name in ("samples/ACAA/sampling_5000/sample_001.txt",
                 "clustered/ACAA/sampling_5000/sample_001_crc_passed_consensus.txt"):
        require(sha(replay / "scratch" / name) == sha(old / "scratch" / name),
                "STOP_RB1_NONDETERMINISTIC sampling")
    put(target / "PASS.json", dict(status="PASS", encoding="BYTE_IDENTICAL", sampling="BYTE_IDENTICAL",
                                   tau="IDENTICAL", checkpoints="IDENTICAL", scientific_unit="RB1+B/r1/ACAA/t1",
                                   supporting_replay_scope="r1/t1 full family, excluded from analysis", at=now()))


def scheduled(fn, jobs):
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fn, *job) for job in jobs]
        try:
            results = [f.result() for f in futures]
        except BaseException:
            STOP_EVENT.set()
            for future in futures:
                future.cancel()
            raise
    return time.perf_counter() - start, results


def run_batch(number):
    verify_identity()
    batch = PLAN["batches"][number-1]
    record_path = E / "batches" / (batch["id"] + ".json")
    if record_path.exists():
        require(obj(record_path)["status"] == "COMPLETE", "batch state")
        return
    resume = (E / "units").exists()
    timings = {}
    for role in ("RSD_A_TUNING_REFERENCE", "RB1"):
        elapsed, result = scheduled(encode_one, [(role, r, g) for r in batch["r"] for g in groups(r)])
        timings[role + "_encoding"] = elapsed
    for r in batch["r"]:
        make_pool("RB1", r)
    elapsed, result = scheduled(decode_one, [(r, t) for r in batch["r"] for t in batch["t"]])
    timings["RB1_decoding"] = elapsed
    if number == 1:
        deterministic_replay()
    completions = {}
    failures = 0
    for r in batch["r"]:
        for role in ("RSD_A_TUNING_REFERENCE", "RB1"):
            for g in groups(r):
                p = encode_root(role, r) / g / "COMPLETE.json"
                completions[str(p.relative_to(E))] = sha(p)
                failures += int(role == "RB1" and obj(p)["status"] == "PREFIX_FAILURE")
        for t in batch["t"]:
            p = E / f"units/H15000/RB1/r{r:02}_t{t:02}/COMPLETE.json"
            completions[str(p.relative_to(E))] = sha(p)
    put(record_path, dict(status="COMPLETE", batch=batch["id"], families=batch["r"], trials=batch["t"],
                          elapsed_seconds=timings, failures=failures, resume=resume,
                          completion_hashes=completions, at=now()))
    print(batch["id"], "COMPLETE", timings, "failures", failures, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, required=True, choices=range(1, 17))
    args = parser.parse_args()
    lock = (E / "execution.lock").open("a+b")
    lock.seek(0)
    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    try:
        run_batch(args.batch)
    except BaseException as exc:
        put(E / ("STOP_" + str(time.time_ns()) + ".json"),
            dict(reason=str(exc), batch=args.batch, at=now(), scientific_analysis_started=False))
        raise
    finally:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        lock.close()

