"""Compile the archived PMF loaders and check two binary64 CDF fixtures."""
import argparse
import csv
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

def run(compiler):
    with tempfile.TemporaryDirectory(prefix="qbhlt-pmf-") as temp:
        work = Path(temp)
        env = os.environ.copy()
        if compiler:
            exe = Path(compiler).resolve(strict=True)
            env["PATH"] = str(exe.parent) + os.pathsep + env.get("PATH", "")
        else:
            exe = shutil.which("gcc")
        if not exe:
            raise RuntimeError("Supply --gcc or configure GCC in this shell")
        for source in [ROOT / "tests/pmf_probe.c", *(ROOT / "src/pmf_loaders").glob("*.h")]:
            shutil.copyfile(source, work / source.name)
        local = ROOT / "distributions/local"
        glob = ROOT / "distributions/global"
        with (local / "RB1_PMF_BINARY64.csv").open(encoding="utf-8-sig") as f:
            (work / "local.pmf").write_bytes("".join(
                f'{int(x["degree"])} {int(x["uint64_bits"],16):016x}\n' for x in csv.DictReader(f)).encode("ascii"))
        shutil.copyfile(glob / "G2a_LOADER_INPUT.pmf", work / "global.pmf")
        name = "probe.exe" if os.name == "nt" else "probe"
        subprocess.run([str(exe), "-std=c99", "-O2", "-o", name, "pmf_probe.c", "-lm"], cwd=work, env=env, check=True, timeout=60)
        with (local / "RB1_CDF_BINARY64.csv").open(encoding="utf-8-sig") as f:
            reference = b"".join(struct.pack("<Q", int(x["uint64_bits"],16)) for x in csv.DictReader(f))
        for mode, expected in [("local", reference), ("global", (glob / "G2a_CDF_WITH_ZERO.f64le").read_bytes())]:
            subprocess.run([str(work / name), mode, mode+".pmf", mode+".bin"], cwd=work, env=env, check=True, timeout=20)
            if (work / (mode+".bin")).read_bytes() != expected:
                raise RuntimeError(f"{mode} CDF mismatch")
            print(f"{mode} binary64 CDF PASS ({len(expected)//8} values)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gcc", type=Path)
    run(parser.parse_args().gcc)
