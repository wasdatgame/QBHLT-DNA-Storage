#!/usr/bin/env python3
"""Sample QBLT locals with generalized per-file rectified-Gaussian bias.

Each local 4-nt barcode is treated as one file. For every file, this script:

1. Draws a file-specific experimental-base standard deviation
       base_sigma_f ~ TruncatedNormal(
           0.645, 0.10^2; 0.58 <= base_sigma_f <= 0.90
       )
2. Applies a user-controlled pool-degradation multiplier
       sigma_f = BIAS_MULTIPLIER_K * base_sigma_f
3. Draws every latent oligo abundance independently
       x_fi ~ Normal(1, sigma_f^2)
   and rectifies physically impossible negative abundance
       w_fi = max(0, x_fi)
4. Normalizes nonnegative weights within that file and samples with replacement.

The Gaussian describes the distribution of latent oligo weights. It is not a
bell-shaped curve assigned along oligo-index order. Actual read counts remain
irregular multinomial outcomes. A file's sigma and weights stay fixed across
all trials and cumulative RSN checkpoints of the same simulated pool.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import itertools
import math
import os
import random
import statistics
import time
from contextlib import ExitStack
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

# python3 sampling_file.py --input-file encoded_oligos_48000.txt --sampling-numbers 1000 1100 1200 1300 1400 1500 1600 1700 1800 1900 2000 --trials 100 --workers 8


INPUT_FILE = Path("encoded_oligos_48000.txt")
OUTPUT_ROOT = Path("samples_qblt_96_local")
SAMPLING_NUMBERS = list(range(1000, 5001, 200))
TRIALS = 100
SUBSTITUTION_RATE = 0.00238
DELETION_RATE = 0.00044
INSERTION_RATE = 0.00010
# SUBSTITUTION_RATE = 0.00119
# DELETION_RATE = 0.00022
# INSERTION_RATE = 0.00005
BASE_SEED = 20260808
BIAS_SEED = 20260819
WEIGHT_MEAN = 1.0
FILE_SIGMA_MEAN = 0.645
FILE_SIGMA_SD = 0.10
FILE_SIGMA_MIN = 0.58
FILE_SIGMA_MAX = 0.90

# Pool degradation strength (k): change this value for the desired condition.
#   1.00 = experiment-based abundance bias (normal/empirical pool)
#   1.25 = mild synthetic degradation
#   1.50 = moderate synthetic bad pool
#   2.00 = severe synthetic stress pool
# The multiplier is applied AFTER base sigma is drawn from 0.58..0.90. The
# scaled sigma is intentionally not truncated back to the experimental range.
BIAS_MULTIPLIER_K = 1.00

EXPECTED_TOTAL = 96_000
EXPECTED_LENGTH = 208
EXPECTED_LOCAL_BARCODES = 96
EXPECTED_PER_BARCODE = 692
WORKERS = max(1, min(8, (os.cpu_count() or 2) // 2))
DNA = "ACGT"
LOCAL_SUFFIXES = frozenset("ATC")


@dataclass(frozen=True)
class ErrorCounts:
    substitutions: int = 0
    deletions: int = 0
    insertions: int = 0


@dataclass(frozen=True)
class TrialResult:
    input_name: str
    barcode: str
    source_pool_oligos: int
    sampling_number: int
    trial: int
    seed: int
    base_bias_sigma: float
    bias_multiplier_k: float
    bias_sigma: float
    read_count: int
    unique_source_oligos: int
    dropout_oligos: int
    dropout_rate: float
    source_count_mean: float
    source_count_std: float
    original_base_count: int
    output_base_count: int
    substitutions: int
    deletions: int
    insertions: int
    observed_sub_rate: float
    observed_del_rate: float
    observed_ins_rate: float
    output_file: str
    elapsed_seconds: float


def validate_rates(sub: float, deletion: float, insertion: float) -> None:
    for name, value in (("sub", sub), ("del", deletion), ("ins", insertion)):
        if not 0 <= value <= 1:
            raise ValueError(f"{name} rate must be in [0,1]: {value}")
    if sub + deletion > 1:
        raise ValueError("substitution + deletion rate cannot exceed 1")


def load_and_partition(
    path: Path,
    expected_total: int,
    expected_length: int,
    expected_local_barcodes: int,
    expected_per_barcode: int,
) -> tuple[
    dict[str, list[str]], dict[str, int], list[str], dict[str, list[int]]
]:
    """Validate the entire pool and retain global positions of local oligos."""
    if not path.is_file():
        raise FileNotFoundError(f"input file not found: {path}")
    pools: dict[str, list[str]] = {}
    suffix_counts = {base: 0 for base in DNA}
    all_oligos: list[str] = []
    local_global_indices: dict[str, list[int]] = {}
    total = 0
    with path.open("r", encoding="ascii") as f:
        for line_no, line in enumerate(f, 1):
            sequence = line.strip().upper()
            if not sequence:
                continue
            total += 1
            if len(sequence) != expected_length:
                raise ValueError(
                    f"{path}: line {line_no} length={len(sequence)}, "
                    f"expected={expected_length}"
                )
            invalid = set(sequence) - set(DNA)
            if invalid:
                raise ValueError(f"{path}: line {line_no} invalid symbols={sorted(invalid)}")
            barcode = sequence[:4]
            global_index = len(all_oligos)
            all_oligos.append(sequence)
            suffix_counts[barcode[-1]] += 1
            if barcode[-1] in LOCAL_SUFFIXES:
                pools.setdefault(barcode, []).append(sequence)
                local_global_indices.setdefault(barcode, []).append(global_index)

    if expected_total and total != expected_total:
        raise ValueError(f"{path}: total oligos={total}, expected={expected_total}")
    if len(pools) != expected_local_barcodes:
        raise ValueError(
            f"local barcode count={len(pools)}, expected={expected_local_barcodes}; "
            f"detected={sorted(pools)}"
        )
    for barcode, sequences in sorted(pools.items()):
        if expected_per_barcode and len(sequences) != expected_per_barcode:
            raise ValueError(
                f"barcode {barcode}: {len(sequences)} oligos, "
                f"expected={expected_per_barcode}"
            )
    return (
        dict(sorted(pools.items())), suffix_counts, all_oligos,
        dict(sorted(local_global_indices.items())),
    )


def substitute(base: str, rng: random.Random) -> str:
    return rng.choice(tuple(x for x in DNA if x != base))


def inject_ids(
    sequence: str,
    rng: random.Random,
    sub_rate: float,
    del_rate: float,
    ins_rate: float,
) -> tuple[str, ErrorCounts]:
    """Keep the original categorical deletion/substitution model unchanged."""
    out: list[str] = []
    substitutions = deletions = insertions = 0
    for base in sequence:
        event = rng.random()
        if event < del_rate:
            deletions += 1
        elif event < del_rate + sub_rate:
            out.append(substitute(base, rng)); substitutions += 1
        else:
            out.append(base)
        if rng.random() < ins_rate:
            out.append(rng.choice(DNA)); insertions += 1
    return "".join(out), ErrorCounts(substitutions, deletions, insertions)


def derive_seed(base_seed: int, barcode: str, trial: int) -> int:
    """Independent but reproducible stream for every barcode and trial."""
    material = f"{base_seed}:{barcode}:{trial}".encode("ascii")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def derive_named_seed(base_seed: int, *parts: object) -> int:
    """Derive a stable seed without depending on process execution order."""
    material = ":".join((str(base_seed), *(str(part) for part in parts)))
    return int.from_bytes(
        hashlib.sha256(material.encode("ascii")).digest()[:8], "big"
    )


def draw_truncated_normal(
    rng: random.Random,
    mean: float,
    sd: float,
    lower: float,
    upper: float | None = None,
) -> float:
    """Draw from a normal distribution conditioned to lie within bounds."""
    if sd < 0:
        raise ValueError("normal standard deviation cannot be negative")
    if upper is not None and lower > upper:
        raise ValueError("lower truncation bound cannot exceed upper bound")
    if sd == 0:
        if mean < lower or (upper is not None and mean > upper):
            raise ValueError("zero-SD normal mean lies outside truncation bounds")
        return mean

    for _ in range(1_000_000):
        value = rng.gauss(mean, sd)
        if value >= lower and (upper is None or value <= upper):
            return value
    raise RuntimeError(
        "failed to draw from truncated normal; check mean, SD, and bounds"
    )


def make_file_gaussian_weights(
    pools: dict[str, list[str]],
    bias_seed: int,
    bias_multiplier: float,
    weight_mean: float,
    file_sigma_mean: float,
    file_sigma_sd: float,
    file_sigma_min: float,
    file_sigma_max: float,
) -> tuple[
    dict[str, list[float]],
    dict[str, list[float]],
    dict[str, float],
    dict[str, float],
]:
    """Generate one rectified-Gaussian profile per local-barcode file."""
    if not pools or not any(pools.values()):
        raise ValueError("cannot create Gaussian weights for empty local pools")
    if bias_multiplier <= 0:
        raise ValueError("bias multiplier k must be positive")
    if weight_mean <= 0:
        raise ValueError("weight mean must be positive")
    if file_sigma_mean <= 0:
        raise ValueError("file sigma mean must be positive")
    if file_sigma_sd < 0:
        raise ValueError("between-file sigma SD cannot be negative")
    if file_sigma_min <= 0:
        raise ValueError("minimum file sigma must be positive")
    if file_sigma_min > file_sigma_max:
        raise ValueError("minimum file sigma cannot exceed maximum")

    weights: dict[str, list[float]] = {}
    z_scores: dict[str, list[float]] = {}
    file_sigmas: dict[str, float] = {}
    base_file_sigmas: dict[str, float] = {}

    for barcode in sorted(pools):
        rng = random.Random(
            derive_named_seed(bias_seed, "FILE", barcode, "GAUSSIAN_BIAS")
        )
        base_sigma = draw_truncated_normal(
            rng,
            mean=file_sigma_mean,
            sd=file_sigma_sd,
            lower=file_sigma_min,
            upper=file_sigma_max,
        )
        # Do not truncate again after scaling. k > 1 intentionally creates a
        # synthetic bad-pool condition beyond the experimental range.
        sigma = base_sigma * bias_multiplier
        base_file_sigmas[barcode] = base_sigma
        file_sigmas[barcode] = sigma

        file_weights: list[float] = []
        file_z_scores: list[float] = []
        for _ in pools[barcode]:
            latent_weight = rng.gauss(weight_mean, sigma)
            weight = max(0.0, latent_weight)
            file_weights.append(weight)
            file_z_scores.append((latent_weight - weight_mean) / sigma)

        if not any(weight > 0.0 for weight in file_weights):
            raise RuntimeError(
                f"all rectified abundance weights are zero for barcode "
                f"{barcode}; reduce the Gaussian sigma or change --bias-seed"
            )

        weights[barcode] = file_weights
        z_scores[barcode] = file_z_scores

    return weights, z_scores, file_sigmas, base_file_sigmas


def write_abundance_profile(
    all_oligos: Sequence[str],
    weights: dict[str, list[float]],
    z_scores: dict[str, list[float]],
    file_sigmas: dict[str, float],
    base_file_sigmas: dict[str, float],
    bias_multiplier: float,
    local_global_indices: dict[str, list[int]],
    path: Path,
) -> None:
    """Write fixed local-file weights; unsampled G blocks remain blank."""
    profile_by_global_index: dict[
        int, tuple[float, float, float, float, float, float]
    ] = {}
    for barcode, indices in local_global_indices.items():
        local_total = sum(weights[barcode])
        for local_index, global_index in enumerate(indices):
            profile_by_global_index[global_index] = (
                base_file_sigmas[barcode],
                bias_multiplier,
                file_sigmas[barcode],
                z_scores[barcode][local_index],
                weights[barcode][local_index],
                weights[barcode][local_index] / local_total,
            )

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow((
            "global_oligo_index", "barcode", "block_type", "is_local",
            "sequence", "base_file_sigma", "bias_multiplier_k",
            "file_bias_sigma", "latent_gaussian_z_score",
            "raw_abundance_weight", "within_local_sampling_probability",
        ))
        for index, sequence in enumerate(all_oligos):
            barcode = sequence[:4]
            profile = profile_by_global_index.get(index)
            writer.writerow((
                index + 1,
                barcode,
                barcode[-1],
                int(profile is not None),
                sequence,
                profile[0] if profile is not None else "",
                profile[1] if profile is not None else "",
                profile[2] if profile is not None else "",
                profile[3] if profile is not None else "",
                profile[4] if profile is not None else "",
                profile[5] if profile is not None else "",
            ))


def write_file_bias_summary(
    weights: dict[str, list[float]],
    file_sigmas: dict[str, float],
    base_file_sigmas: dict[str, float],
    bias_multiplier: float,
    path: Path,
) -> None:
    """Write generated sigma and rectified-weight statistics per file."""
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow((
            "barcode",
            "base_experimental_sigma",
            "bias_multiplier_k",
            "applied_gaussian_sigma",
            "oligo_count",
            "realized_rectified_weight_mean",
            "realized_rectified_weight_std",
            "realized_rectified_weight_cv",
            "minimum_weight",
            "maximum_weight",
            "zero_weight_oligos",
            "zero_weight_rate",
        ))
        for barcode in sorted(weights):
            file_weights = weights[barcode]
            realized_mean = statistics.fmean(file_weights)
            realized_std = (
                statistics.stdev(file_weights)
                if len(file_weights) > 1 else 0.0
            )
            writer.writerow((
                barcode,
                base_file_sigmas[barcode],
                bias_multiplier,
                file_sigmas[barcode],
                len(file_weights),
                realized_mean,
                realized_std,
                realized_std / realized_mean if realized_mean else 0.0,
                min(file_weights),
                max(file_weights),
                sum(weight == 0.0 for weight in file_weights),
                sum(weight == 0.0 for weight in file_weights)
                / len(file_weights),
            ))


def generate_trial_series(
    oligos: Sequence[str],
    cumulative_weights: Sequence[float],
    base_bias_sigma: float,
    bias_multiplier: float,
    bias_sigma: float,
    input_name: str,
    barcode: str,
    barcode_root: Path,
    sampling_numbers: Sequence[int],
    trial: int,
    base_seed: int,
    sub_rate: float,
    del_rate: float,
    ins_rate: float,
) -> list[TrialResult]:
    """One cumulative stream: every larger RSN contains the smaller prefix."""
    start = time.perf_counter()
    numbers = sorted(set(sampling_numbers))
    seed = derive_seed(base_seed, barcode, trial)
    sampling_rng = random.Random(derive_named_seed(seed, "SOURCE_SAMPLING"))
    error_rng = random.Random(derive_named_seed(seed, "IDS_ERRORS"))
    diagnostic_indices = hashlib.sha256()
    diagnostic_initial = repr((sampling_rng.getstate(), error_rng.getstate()))
    paths = {
        n: barcode_root / f"sampling_{n}" / f"sample_{trial:03d}.txt"
        for n in numbers
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)

    seen: set[int] = set()
    source_read_counts = [0] * len(oligos)
    sum_squared_source_counts = 0
    original_bases = output_bases = substitutions = deletions = insertions = 0
    results: list[TrialResult] = []
    with ExitStack() as stack:
        outputs = {
            n: stack.enter_context(path.open("w", encoding="ascii", newline="\n"))
            for n, path in paths.items()
        }
        for position in range(1, numbers[-1] + 1):
            # Sampling with replacement from this file's fixed, independently
            # generated rectified-Gaussian abundance profile.
            ticket = sampling_rng.random() * cumulative_weights[-1]
            index = bisect.bisect_right(cumulative_weights, ticket)
            diagnostic_indices.update((str(index)+"\n").encode("ascii"))
            seen.add(index)
            previous_count = source_read_counts[index]
            source_read_counts[index] = previous_count + 1
            sum_squared_source_counts += 2 * previous_count + 1
            source = oligos[index]
            noisy, counts = inject_ids(
                source, error_rng, sub_rate, del_rate, ins_rate
            )
            for n, output in outputs.items():
                if position <= n:
                    output.write(noisy + "\n")
            original_bases += len(source)
            output_bases += len(noisy)
            substitutions += counts.substitutions
            deletions += counts.deletions
            insertions += counts.insertions
            if position in paths:
                oligo_count = len(oligos)
                unique_count = len(seen)
                dropout_oligos = oligo_count - unique_count
                source_count_mean = position / oligo_count
                if oligo_count > 1:
                    source_count_variance = max(
                        0.0,
                        (
                            sum_squared_source_counts
                            - position * position / oligo_count
                        ) / (oligo_count - 1),
                    )
                    source_count_std = math.sqrt(source_count_variance)
                else:
                    source_count_std = 0.0

                denominator = original_bases or 1
                results.append(TrialResult(
                    input_name=input_name, barcode=barcode,
                    source_pool_oligos=len(oligos), sampling_number=position,
                    trial=trial, seed=seed,
                    base_bias_sigma=base_bias_sigma,
                    bias_multiplier_k=bias_multiplier,
                    bias_sigma=bias_sigma,
                    read_count=position,
                    unique_source_oligos=unique_count,
                    dropout_oligos=dropout_oligos,
                    dropout_rate=dropout_oligos / oligo_count,
                    source_count_mean=source_count_mean,
                    source_count_std=source_count_std,
                    original_base_count=original_bases,
                    output_base_count=output_bases,
                    substitutions=substitutions,
                    deletions=deletions,
                    insertions=insertions,
                    observed_sub_rate=substitutions / denominator,
                    observed_del_rate=deletions / denominator,
                    observed_ins_rate=insertions / denominator,
                    output_file=str(paths[position]),
                    elapsed_seconds=time.perf_counter() - start,
                ))
    import json
    diagnostic = dict(trial_seed=seed, indices_sha256=diagnostic_indices.hexdigest(),
        initial_state_sha256=hashlib.sha256(diagnostic_initial.encode()).hexdigest(),
        final_sampling_state_sha256=hashlib.sha256(repr(sampling_rng.getstate()).encode()).hexdigest(),
        final_error_state_sha256=hashlib.sha256(repr(error_rng.getstate()).encode()).hexdigest())
    (barcode_root / f"diagnostic_{trial:03d}.json").write_text(json.dumps(diagnostic,sort_keys=True))
    return results


_POOLS: dict[str, list[str]] | None = None
_CUMULATIVE_WEIGHTS: dict[str, list[float]] | None = None
_FILE_SIGMAS: dict[str, float] | None = None
_BASE_FILE_SIGMAS: dict[str, float] | None = None
_CONFIG: dict | None = None


def init_worker(
    pools: dict[str, list[str]],
    cumulative_weights: dict[str, list[float]],
    file_sigmas: dict[str, float],
    base_file_sigmas: dict[str, float],
    config: dict,
) -> None:
    global _POOLS, _CUMULATIVE_WEIGHTS, _FILE_SIGMAS
    global _BASE_FILE_SIGMAS, _CONFIG
    _POOLS = pools
    _CUMULATIVE_WEIGHTS = cumulative_weights
    _FILE_SIGMAS = file_sigmas
    _BASE_FILE_SIGMAS = base_file_sigmas
    _CONFIG = config


def run_task(task: tuple[str, int]) -> list[TrialResult]:
    if (
        _POOLS is None
        or _CUMULATIVE_WEIGHTS is None
        or _FILE_SIGMAS is None
        or _BASE_FILE_SIGMAS is None
        or _CONFIG is None
    ):
        raise RuntimeError("worker not initialized")
    barcode, trial = task
    return generate_trial_series(
        _POOLS[barcode],
        _CUMULATIVE_WEIGHTS[barcode],
        _BASE_FILE_SIGMAS[barcode],
        _CONFIG["bias_multiplier"],
        _FILE_SIGMAS[barcode],
        _CONFIG["input_name"], barcode,
        Path(_CONFIG["output_root"]) / barcode,
        _CONFIG["sampling_numbers"], trial, _CONFIG["base_seed"],
        _CONFIG["sub_rate"], _CONFIG["del_rate"], _CONFIG["ins_rate"],
    )


def write_manifest(results: Sequence[TrialResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(TrialResult.__annotations__))
        writer.writeheader()
        for result in sorted(results, key=lambda x: (x.barcode, x.sampling_number, x.trial)):
            writer.writerow(asdict(result))


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Partition one QBLT pool by 4-nt barcode and sample A/T/C locals"
    )
    p.add_argument("--input-file", type=Path, default=INPUT_FILE)
    p.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    p.add_argument("--sampling-numbers", nargs="+", type=int,
                   default=SAMPLING_NUMBERS.copy())
    p.add_argument("--trials", type=int, default=TRIALS)
    p.add_argument("--sub-rate", type=float, default=SUBSTITUTION_RATE)
    p.add_argument("--del-rate", type=float, default=DELETION_RATE)
    p.add_argument("--ins-rate", type=float, default=INSERTION_RATE)
    p.add_argument("--seed", type=int, default=BASE_SEED)
    p.add_argument("--bias-seed", type=int, default=BIAS_SEED,
                   help="seed for fixed file sigmas and oligo abundance weights")
    p.add_argument(
        "--bias-multiplier", type=float, default=BIAS_MULTIPLIER_K,
        help=("pool-degradation multiplier k applied to each experimental "
              "base sigma; default comes from BIAS_MULTIPLIER_K near the "
              "top of this file"),
    )
    p.add_argument(
        "--weight-mean", type=float, default=WEIGHT_MEAN,
        help="latent Gaussian oligo-weight mean before rectification; default: 1.0",
    )
    p.add_argument(
        "--file-sigma-mean", type=float, default=FILE_SIGMA_MEAN,
        help="mean of the between-file sigma distribution; default: 0.645",
    )
    p.add_argument(
        "--file-sigma-sd", type=float, default=FILE_SIGMA_SD,
        help="SD of the between-file sigma distribution; default: 0.10",
    )
    p.add_argument(
        "--file-sigma-min", type=float, default=FILE_SIGMA_MIN,
        help="lower truncation bound for file sigma; default: 0.58",
    )
    p.add_argument(
        "--file-sigma-max", type=float, default=FILE_SIGMA_MAX,
        help="upper truncation bound for file sigma; default: 0.90",
    )
    p.add_argument("--expected-total", type=int, default=EXPECTED_TOTAL,
                   help="0 disables total-count validation")
    p.add_argument("--expected-length", type=int, default=EXPECTED_LENGTH)
    p.add_argument("--expected-local-barcodes", type=int,
                   default=EXPECTED_LOCAL_BARCODES)
    p.add_argument("--expected-per-barcode", type=int,
                   default=EXPECTED_PER_BARCODE,
                   help="0 disables per-barcode count validation")
    p.add_argument("--workers", type=int, default=WORKERS)
    return p.parse_args()


def main() -> int:
    a = parse_args()
    validate_rates(a.sub_rate, a.del_rate, a.ins_rate)
    if a.trials < 1 or a.workers < 1:
        raise ValueError("trials/workers must be >= 1")
    if not a.sampling_numbers or any(n < 1 for n in a.sampling_numbers):
        raise ValueError("sampling numbers must be positive")
    if len(set(a.sampling_numbers)) != len(a.sampling_numbers):
        raise ValueError("sampling numbers must not contain duplicates")
    if a.bias_multiplier <= 0:
        raise ValueError("--bias-multiplier must be positive")
    if a.weight_mean <= 0:
        raise ValueError("--weight-mean must be positive")
    if a.file_sigma_mean <= 0:
        raise ValueError("--file-sigma-mean must be positive")
    if a.file_sigma_sd < 0:
        raise ValueError("--file-sigma-sd cannot be negative")
    if a.file_sigma_min <= 0:
        raise ValueError("--file-sigma-min must be positive")
    if a.file_sigma_min > a.file_sigma_max:
        raise ValueError("--file-sigma-min cannot exceed --file-sigma-max")
    a.sampling_numbers.sort()
    if a.output_root.exists():
        raise FileExistsError(f"output root already exists: {a.output_root}")

    pools, suffix_counts, all_oligos, local_global_indices = load_and_partition(
        a.input_file, a.expected_total, a.expected_length,
        a.expected_local_barcodes, a.expected_per_barcode,
    )
    print(
        f"[POOL] total={sum(suffix_counts.values())}, "
        f"local_barcodes={len(pools)}, local_oligos={sum(map(len,pools.values()))}, "
        f"suffix_counts={suffix_counts}"
    )
    print(f"[LOCAL] barcodes={','.join(pools)}")
    a.output_root.mkdir(parents=True)
    (
        weights,
        z_scores,
        file_sigmas,
        base_file_sigmas,
    ) = make_file_gaussian_weights(
        pools=pools,
        bias_seed=a.bias_seed,
        bias_multiplier=a.bias_multiplier,
        weight_mean=a.weight_mean,
        file_sigma_mean=a.file_sigma_mean,
        file_sigma_sd=a.file_sigma_sd,
        file_sigma_min=a.file_sigma_min,
        file_sigma_max=a.file_sigma_max,
    )
    all_generated_weights = [
        weight
        for barcode_weights in weights.values()
        for weight in barcode_weights
    ]
    print(
        f"[BIAS] scope=per_local_file({len(pools)} barcodes), "
        f"weight_distribution=rectified_gaussian, weight_mean={a.weight_mean}, "
        f"base_sigma_distribution=truncated_normal(mean={a.file_sigma_mean},"
        f"sd={a.file_sigma_sd},range=[{a.file_sigma_min},{a.file_sigma_max}]), "
        f"bias_multiplier_k={a.bias_multiplier}, seed={a.bias_seed}, "
        f"applied_sigma_range=[{min(file_sigmas.values()):.6f},"
        f"{max(file_sigmas.values()):.6f}], "
        f"min_weight={min(all_generated_weights):.8f}, "
        f"max_weight={max(all_generated_weights):.8f}"
    )
    write_abundance_profile(
        all_oligos,
        weights,
        z_scores,
        file_sigmas,
        base_file_sigmas,
        a.bias_multiplier,
        local_global_indices,
        a.output_root / "oligo_abundance_profile.csv",
    )
    write_file_bias_summary(
        weights,
        file_sigmas,
        base_file_sigmas,
        a.bias_multiplier,
        a.output_root / "file_bias_summary.csv",
    )
    cumulative_weights = {
        barcode: list(itertools.accumulate(barcode_weights))
        for barcode, barcode_weights in weights.items()
    }
    config = {
        "input_name": a.input_file.name, "output_root": str(a.output_root),
        "sampling_numbers": a.sampling_numbers, "base_seed": a.seed,
        "bias_multiplier": a.bias_multiplier,
        "sub_rate": a.sub_rate, "del_rate": a.del_rate, "ins_rate": a.ins_rate,
    }
    tasks = [(barcode, trial) for barcode in pools for trial in range(1, a.trials+1)]
    results: list[TrialResult] = []
    if a.workers == 1:
        init_worker(
            pools, cumulative_weights, file_sigmas, base_file_sigmas, config
        )
        iterator = map(run_task, tasks)
        for done, task_results in enumerate(iterator, 1):
            results.extend(task_results)
            if done % a.trials == 0 or done == len(tasks):
                print(f"[{done}/{len(tasks)}] completed through {task_results[0].barcode}")
    else:
        with ProcessPoolExecutor(
            max_workers=a.workers, initializer=init_worker,
            initargs=(
                pools,
                cumulative_weights,
                file_sigmas,
                base_file_sigmas,
                config,
            )
        ) as executor:
            for done, task_results in enumerate(
                executor.map(run_task, tasks, chunksize=1), 1
            ):
                results.extend(task_results)
                if done % a.trials == 0 or done == len(tasks):
                    print(f"[{done}/{len(tasks)}] completed tasks")

    write_manifest(results, a.output_root / "manifest_all.csv")
    for barcode in pools:
        write_manifest(
            [r for r in results if r.barcode == barcode],
            a.output_root / barcode / "manifest.csv",
        )
    print(
        f"[DONE] barcodes={len(pools)}, trials={a.trials}, "
        f"sampling_numbers={a.sampling_numbers}, sample_files={len(results)}, "
        f"bias_multiplier_k={a.bias_multiplier}, "
        f"bias_summary={a.output_root / 'file_bias_summary.csv'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
