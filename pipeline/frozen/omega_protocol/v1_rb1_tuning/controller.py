"""Sequential authorized batch controller; stop on any recorded gate failure."""
from pathlib import Path
import subprocess
import sys
import json
import time
import os
import hashlib

ROOT=Path(__file__).resolve().parent


def save_status(state, **fields):
    data=dict(state=state,**fields)
    tmp=ROOT/"status.updating"
    tmp.write_text(json.dumps(data,indent=2),"utf8")
    os.replace(tmp,ROOT/"status.json")


def execute(script, args, label):
    save_status("RUNNING",stage=label)
    with (ROOT/(label+".stdout")).open("xb") as stdout,(ROOT/(label+".stderr")).open("xb") as stderr:
        rc=subprocess.run([sys.executable,"-B","-X","utf8",str(ROOT/script),*args],cwd=ROOT,
                          stdout=stdout,stderr=stderr).returncode
    if rc:
        save_status("STOPPED",stage=label,returncode=rc)
        raise SystemExit(rc)


def main():
    # The first batch was launched interactively and holds execution.lock.
    save_status("RUNNING",stage="batch01")
    while not (ROOT/"batches/batch01.json").exists():
        if list(ROOT.glob("STOP_*.json")):
            save_status("STOPPED",stage="batch01",reason="Recorded STOP")
            return
        time.sleep(5)
    for batch in range(2,17):
        if list(ROOT.glob("STOP_*.json")):
            save_status("STOPPED",stage=f"batch{batch:02}",reason="Recorded STOP")
            return
        if not (ROOT/f"batches/batch{batch:02}.json").exists():
            execute("run_batch.py",["--batch",str(batch)],f"batch{batch:02}")
    execute("audit.py",[],"audit")
    execute("diagnostics.py",[],"diagnostics")
    execute("analysis.py",["extension"],"extension")
    decision=json.loads((ROOT/"EXTENSION_DECISION.json").read_bytes())
    if decision["extend_both"]:
        save_status("EXTENSION_REQUIRED",stage="H20000")
        return
    execute("d12_replay.py",[],"d12")
    execute("analysis.py",["final"],"final")
    save_status("COMPLETE",record_sha256=hashlib.sha256((ROOT/"RB1_TUNING_RESULT_RECORD.json").read_bytes()).hexdigest())


if __name__=="__main__":
    main()

