"""Materialize an isolated no-install fixture environment from Phase 4 bytes."""
from pathlib import Path
import csv, hashlib, json, os, shutil, subprocess, sys, time

OUT=Path(__file__).resolve().parents[1]
P=OUT.parent
P4=P/"RESEARCH_ARCHIVE_PHASE4_20261128"
W=Path("C:/QBHLT_PHASE5_20261128_RESTORE")
CYG=W/"cygwin"
WIN=W/"python"
PROJ=W/"project"
HOST=Path(os.environ["SystemRoot"])
HOST_PY="$USER_PROFILE/AppData/Local/Programs/Python/Python312"
OLD_PY="$USER_PROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python"
CYG_ORIG="$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin"
SRC_ORIG=(P/"RESEARCH_TREE").as_posix()
C=CYG/"bin"

def norm(p):return str(p).replace("\\","/").casefold()
def dg(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def rows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write_json(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def failwhy(ok,why):
    if not ok:raise ValueError(why)
def from_vault(path,expected=None):
    row=MAP.get(norm(path))
    obj=P4/row["vault_path"] if row and row["vault_path"] and row["status"].startswith("COPIED") else None
    if expected is None and row:expected=row["current_sha256"]
    if obj is None and expected:
        obj=P4/"VAULT/sha256"/expected[:2]/expected
    failwhy(expected and obj and obj.is_file(),"no verified vault object for "+str(path))
    failwhy(dg(obj)==expected,"vault bytes changed "+str(path))
    return obj,expected

def stage(src,dest,expected=None):
    obj,expected=from_vault(src,expected)
    dest.parent.mkdir(exist_ok=True,parents=True)
    if not dest.exists():
        with obj.open("rb") as f,dest.open("xb") as g:shutil.copyfileobj(f,g)
    failwhy(dg(dest)==expected,"isolated copy differed "+str(dest))
    manifest.append(dict(original=str(src),restored=str(dest),sha256=expected,bytes=dest.stat().st_size,source="Phase4 Vault",vault=str(obj)))
    return dest

def project_path(src):
    q=norm(src)
    failwhy(q.startswith(norm(SRC_ORIG)+"/") and "heldout" not in q,"project mapping outside allowed scope")
    return PROJ/str(src).replace("\\","/")[len(SRC_ORIG)+1:]

def selected_python():
    entries=[]
    for row in MAP.values():
        key=norm(row["original_path"])
        if key.startswith(norm(OLD_PY)+"/") and row["vault_path"]:
            entries.append((row,WIN/row["original_path"][len(OLD_PY)+1:]))
    for row,dest in entries:stage(row["original_path"],dest,row["current_sha256"])
    return len(entries)

def environment():
    for d in (W/"home",W/"tmp"):
        d.mkdir(exist_ok=True,parents=True)
    env={k:os.environ[k] for k in ("SystemRoot","SystemDrive","WINDIR","COMSPEC","NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE") if k in os.environ}
    env.update(PATH=str(C),HOME=str(W/"home"),USERPROFILE=str(W/"home"),TEMP=str(W/"tmp"),TMP=str(W/"tmp"),
               LANG="C.UTF-8",LC_ALL="C.UTF-8",PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1",
               OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CYGWIN="winsymlinks:sys")
    return env

def archives():
    CYG.mkdir(exist_ok=False)
    reports=[]
    tools=HOST/"System32/tar.exe"
    failwhy(tools.is_file(),"host tar.exe")
    for row in rows(P4/"ENVIRONMENT_LOCK/CYGWIN_OFFLINE_PACKAGES.csv"):
        paths=row["archive_cached"].split(" | ")
        failwhy(len(paths)==1 and paths[0],"ambiguous tar match "+row["package"])
        path=paths[0]; archive,sha=from_vault(path)
        pkg=stage(path,W/"packages"/Path(path).name,sha)
        # A directory listing is checked before extraction, no install hooks are run.
        args=[str(tools),"-tf",str(pkg)]
        ls=subprocess.run(args,check=True,capture_output=True,timeout=45,env=environment(),cwd=CYG)
        for line in ls.stdout.decode("utf-8",errors="strict").splitlines():
            p=Path(line.removeprefix("./"))
            failwhy(not p.is_absolute() and ".." not in p.parts and not p.drive,"tar path unsafe "+line)
        ret=subprocess.run([str(tools),"-xf",str(pkg),"-C",str(CYG)],capture_output=True,timeout=60,env=environment(),cwd=CYG)
        reports.append(dict(package=row["package"],archive=pkg.name,sha256=sha,entries=len(ls.stdout.splitlines()),
                            extract_rc=ret.returncode,stderr=ret.stderr.decode("utf8",errors="replace")[:2300]))
    write_json(OUT/"EVIDENCE/PACKAGE_EXTRACTION.json",reports)
    return reports

def main():
    failwhy(not W.exists(),"standalone staging root already exists; preserve the previous attempt")
    W.mkdir()
    start=time.perf_counter()
    p=archives()
    # Bind proven deployed native runtime bytes through vault, including any cache/deployment differences.
    critical=("cygwin1.dll","bash.exe","python3.12.exe","gcc.exe","g++.exe","as.exe","ld.exe")
    bindings=[]
    for k in critical:
        orig=CYG_ORIG+"/bin/"+k
        try:obj,expected=from_vault(orig)
        except ValueError:
            failwhy((C/k).is_file(),"missing archived Cygwin tool "+k)
            bindings.append(dict(tool=k,status="PACKAGE_SOURCE_ONLY",sha256=dg(C/k)));continue
        dest=C/k
        observed=dg(dest) if dest.is_file() else None
        if observed!=expected:
            if dest.exists():
                dest.replace(dest.with_suffix(dest.suffix+".original-package"))
            stage(orig,dest,expected)
        bindings.append(dict(tool=k,status="EXACT_DEPLOYED_VAULT",sha256=dg(dest),package_sha256=observed))
    win_files=selected_python()
    versions={}
    env=environment()
    for name,args in { "cygwin_python":[str(C/"python3.12.exe"),"-I","-S","-c","import sys; print(sys.version); print(sys.executable); print(sys.path)"],
                       "cygwin_gcc":[str(C/"gcc.exe"),"--version"],
                       "windows_python":[str(WIN/"python.exe"),"-I","-c","import sys,numpy; print(sys.version); print(sys.executable); print(numpy.__version__); print(numpy.__file__)"]}.items():
        r=subprocess.run(args,env=env,cwd=W,capture_output=True,timeout=30)
        versions[name]=dict(rc=r.returncode,stdout=r.stdout.decode("utf8",errors="replace"),stderr=r.stderr.decode("utf8",errors="replace"))
    write_json(OUT/"EVIDENCE/RUNTIME_ISOLATION.json",dict(root=str(W),archive_count=len(p),archive_command_errors=sum(x["extract_rc"]!=0 for x in p),
          pinned_native_tools=bindings,installed_windows_python_files=win_files,versions=versions,
          host_providers=[str(HOST/"System32/tar.exe"),str(HOST/"System32"),"Windows NTFS and DLL search infrastructure"],
          seconds=round(time.perf_counter()-start,3),process_path=str(C)))
    write_json(OUT/"EVIDENCE/RESTORED_RUNTIME_FILES.json",manifest)
    print(json.dumps(versions,ensure_ascii=True))

MAP={norm(row["original_path"]):row for row in rows(P4/"PIPELINE_DEPENDENCY_MANIFEST.csv")}
manifest=[]
if __name__=="__main__":main()
