# QBHLT DNA Storage

QBHLT studies read-efficient recovery in simulated DNA storage. A quad-block holds three file-local LT blocks and a Global LT block spanning the three files. The simulated channel samples strands with nonuniform abundance and insertion, deletion and substitution errors. Clustering, consensus and CRC feed local peeling. If local recovery fails, the fallback stage adds Global equations.

| Study | Finding |
| --- | --- |
| Local independent confirmation | RB1 reduced expected Read by **8.54%** under its comparison protocol. |
| Global independent confirmation | G2a reduced expected Read by **2.30%** versus G0 under the fixed RB1 Local distribution and policy B. |
| Exploratory TUNING | The accumulated **10.42%** was observed in a common TUNING population. The independent confirmation percentages come from distinct studies and have no additive interpretation. |

Local candidates were compared under a frozen recovery protocol. G1 lost its exploratory comparison through Gate B and motivated analysis of rank, ripple and peeling. Full GF(2) rank can coexist with stalled peeling when the decoder lacks singleton equations. The G2 design tested a lower-degree change in Global checks and confirmed G2a under the preregistered policy. Next work can test the stopping-set hypothesis in separate data and evaluate the effect of abundance or alternative fallback algorithms under fresh rules. Evidence covers the simulator and tested configuration. Wet-lab synthesis and system-wide optimality were outside its scope.

## Start here

1. Read the [combined research archive](docs/research_reports/00_QBHLT_RESEARCH_ARCHIVE_COMPLETE.pdf) and [research handoff](verification/reviews/FREEZES_AND_HANDOFF/FINAL_RESEARCH_HANDOFF_ORIGINAL.md).
2. With Python 3.12, run `python -B tests/verify_checkout.py`. No extra packages are required for this checkout test. It hashes the archive, recalculates the official P(H), H0.90 and expected Read from both full paired tau tables, reproduces 20,000 bootstrap draws, and checks 24 coefficient-only rank and structural peeling fixtures.
3. For a native replay, follow the [environment and setup notes](environment/BUILD_ENVIRONMENT.md) and [local restore instructions](environment/NATIVE_RESTORE.md). Supply authorized native sources, data and pinned Cygwin dependencies locally. Use the public r02/t01 fixture before any broader run.
4. For a new candidate, start with the [configuration template](configs/RESEARCH_CONFIG_TEMPLATE.json) and [prelaunch workflow](docs/pipeline/PRELAUNCH_WORKFLOW.md). Confirm PMF support, lock a new seed namespace and pairing scheme, bind inputs, build pools and commands, and obtain a separate review and run approval. New dimensions, grids, native CRC changes and production approval are not generic configuration switches.

## Archive layout

| Path | Contents |
| --- | --- |
| src | Project PMF loader code. See the native dependency inventory below. |
| pipeline/frozen | Selected historical sources with original bytes and relative topology. Local path bindings still apply. |
| pipeline/reference | Privacy-sanitized historical sources for inspection. The rewritten references are not execution-ready. |
| pipeline/local_archive_helpers | Prepare or audit the local Phase 4/5 archive with its original dependencies. |
| distributions, mathematics, statistics, results | Candidate PMF/CDF, experiment history, tau tables, bootstrap and mathematical outputs. |
| fixtures, tests, verification | Coefficient-only public fixtures, checkout test, audits and review records. |
| docs, environment, archive_manifest | Reports, restoration gaps, file provenance and local-only dependencies. |

The Phase 5 public r02/t01 native test matched original outputs on the restored Windows host with 64 hash-bound supplemental records. Full Cygwin reinstall and production Controller replay remain unverified. The checkout test uses retained tau tables. Whole-cell reconstruction from original result tables requires the local Phase 5 inputs. The rank fixture omits source RHS payload and tests coefficient rank and structural peeling.

See [exclusions and restoration](archive_manifest/EXCLUSIONS.csv), [provenance](archive_manifest/PROVENANCE.csv) and [Korean README](README_KO.md).

For a native loader-only smoke test, run `python -B tests/verify_native_pmf.py --gcc <path-to-gcc>`. It compiles the tracked headers in a temporary directory and checks the archived RB1 and G2a CDF bytes.
