"""Only the previously public RB1/G0/B r02/t01 fixture in a separate Windows root."""
from restore_runtime import *
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as wt
import functools, operator, re

G=Path(SRC_ORIG)/"omega_protocol/v1_global_stage"
O=G.parent
PRE=G/"g2_s7_prelaunch_v1"
N=G/"global_build"
PREF=G/"g2_definition_lock_windows_preflight_2026_11_24_attempt02/lock_packet"
ATTEMPT=W/os.environ.get("QBHLT_PHASE5_FIXTURE_ATTEMPT","fixture01")
JOURNAL=[]
EXTERNAL=[]
FIXTURE_INDEX=OUT/"EVIDENCE/PUBLIC_FIXTURE/SUPPLEMENT_INDEX.json"
ARCHIVE_ONLY=os.environ.get("QBHLT_PHASE5_SOURCE_MODE")=="archive-only"
EXE_O=O/"v1_candidate_prereq/candidate_encoder_B.exe"
JOB_ENV=environment()
class Entry(ct.Structure):
    _fields_=[("size",wt.DWORD),("modid",wt.DWORD),("pid",wt.DWORD),("globalusage",wt.DWORD),
              ("procusage",wt.DWORD),("base",ct.c_void_p),("image_size",wt.DWORD),("hm",ct.c_void_p),
              ("name",wt.WCHAR*256),("path",wt.WCHAR*260)]
K=ct.WinDLL("kernel32",use_last_error=True)
snap=K.CreateToolhelp32Snapshot
snap.argtypes=[wt.DWORD,wt.DWORD];snap.restype=wt.HANDLE
first=K.Module32FirstW; nex=K.Module32NextW
for method in (first,nex):method.argtypes=[wt.HANDLE,ct.POINTER(Entry)];method.restype=wt.BOOL
K.CloseHandle.argtypes=[wt.HANDLE]
def module_paths(pid):
    h=snap(24,pid)
    if h in (None,ct.c_void_p(-1).value):return set()
    paths=set()
    try:
        e=Entry();e.size=ct.sizeof(Entry)
        if first(h,ct.byref(e)):
            paths.add(e.path)
            while nex(h,ct.byref(e)):paths.add(e.path)
    finally:K.CloseHandle(h)
    return paths

def pos(path):
    p=Path(path).as_posix()
    return "/cygdrive/"+p[0].lower()+p[2:]
def nt(val):
    m=re.match(r"/cygdrive/([a-zA-Z])(/.*)$",val)
    return Path(m[1]+":"+m[2] if m else val)
def j(p):return json.loads(Path(p).read_bytes())
def write_ex(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open("xb") as f:f.write(data)
def run(label,args,cwd,settings=None,limit=120):
    args=[str(a) for a in args]
    env=JOB_ENV|dict(settings or {})
    assert str(W) in str(cwd) and Path(args[0]).is_relative_to(W)
    for field in [*args,*env.values()]:
        assert norm(SRC_ORIG) not in norm(field) and norm(pos(SRC_ORIG)) not in norm(field)
    cwd.mkdir(exist_ok=True,parents=True)
    log=ATTEMPT/"logs";log.mkdir(exist_ok=True)
    so,er=log/(label+".stdout"),log/(label+".stderr")
    started=time.perf_counter()
    seen=set()
    with so.open("xb") as a,er.open("xb") as b:
        proc=subprocess.Popen(args,cwd=cwd,env=env,stdout=a,stderr=b,creationflags=subprocess.CREATE_NO_WINDOW)
        while proc.poll() is None:
            seen.update(module_paths(proc.pid))
            if time.perf_counter()-started>limit:
                proc.kill();proc.wait(); raise TimeoutError(label)
            time.sleep(.023)
    outside=[]
    libs=[]
    for mod in sorted(seen):
        p=Path(mod.replace(chr(92),"/").removeprefix("//?/"))
        outside.append(mod) if not (norm(p).startswith(norm(W)+"/") or norm(p).startswith(norm(HOST)+"/")) else None
        if p.is_file() and norm(p).startswith(norm(W)+"/"):
            libs.append(dict(path=str(p),sha256=dg(p)))
    evidence=dict(stage=label,argv=args,cwd=str(cwd),active_modules=libs,loaded_outside_allowed=outside,
                  host_modules=[m for m in sorted(seen) if norm(m).startswith(norm(HOST)+"/")],rc=proc.returncode,
                  seconds=round(time.perf_counter()-started,3),stdout=str(so),stderr=str(er))
    JOURNAL.append(evidence)
    write_json(ATTEMPT/"RUNS.json",JOURNAL)
    assert not outside,(label,outside)
    failwhy(proc.returncode==0,label+" failed "+er.read_text(encoding="utf8",errors="replace")[-1600:])
    return so.read_bytes()

def project(src,sha=None):return stage(src,project_path(src),sha)
def exact_bound(rec,dst=None,allow_external=False):
    path=Path(rec["path"])
    try:
        source,expected=from_vault(path,rec["sha256"])
        return stage(path,dst or project_path(path),expected)
    except ValueError:
        if not allow_external:raise
    if FIXTURE_INDEX.is_file():
        matches=[x for x in j(FIXTURE_INDEX) if norm(x["original"])==norm(path) and x["sha256"]==rec["sha256"]]
        if len(matches)==1:
            entry=matches[0]
            source=FIXTURE_INDEX.parent/entry["package_path"]
            assert source.resolve().is_relative_to(FIXTURE_INDEX.parent.resolve()) and dg(source)==rec["sha256"]
            target=dst or project_path(path)
            write_ex(target,source.read_bytes())
            assert dg(target)==rec["sha256"]
            EXTERNAL.append(entry|dict(staged=str(target),reason="Phase5 preserved public supplement; no source project read"))
            return target
    if ARCHIVE_ONLY:raise ValueError("no allowed archive byte for "+str(path))
    assert path.is_relative_to(O) and not any("heldout" in p.lower() for p in path.parts)
    actual=dg(path)
    failwhy(actual==rec["sha256"],"supplemental public fixture bytes differ "+str(path))
    target=dst or project_path(path)
    write_ex(target,path.read_bytes())
    failwhy(dg(target)==rec["sha256"],"supplemental independent copy")
    EXTERNAL.append(dict(original=str(path),staged=str(target),sha256=actual,bytes=target.stat().st_size,
                         reason="hash-bound public fixture input absent from Vault; explicit supplemental archive"))
    return target
def plan():
    rec=project(PRE/"CELL_COMMANDS_1664.jsonl","7d743c769c5e54d669cdcb2f87a780fd335fd1d413cceb5293652f2db0de1666")
    with rec.open(encoding="utf8") as f:
        cell=next(x for x in map(json.loads,f) if (x["arm"],x["family"],x["trial"])==("G0",2,1))
    pool=j(project(PRE/"POOL_BINDINGS_128.json"))["pool_records"]["G0/2"]
    seed=int.from_bytes(hashlib.sha256(cell["sampling_label"].encode()).digest()[:4],"big")
    failwhy(seed==cell["sampling_seed"],"independent SHA sampling seed derivation")
    return cell,pool
def encode(cell,pool,ar):
    local=project(O/"v1_candidate_prereq/rb1_freeze/RB1_LOADER_INPUT.pmf")
    exe=project(EXE_O,"7322cddd56f4b4385dcbcf595f531eeca54c3b279ef829bb908428ee4e55772c")
    merged=ATTEMPT/"inputs"/"pool.txt"
    q=[]
    for part in pool["encoding_files"]:
        prefix=part["prefix"]
        f0=part["input_receipt"]
        receipt=exact_bound(f0,dst=ATTEMPT/"reference"/prefix/"COMPLETE.json",allow_external=True)
        live=j(receipt)
        e=exact_bound(dict(path=str(Path(f0["path"]).with_name("encoder.json")),sha256=live["hashes"]["encoder.json"]),
                      dst=ATTEMPT/"reference"/prefix/"ENCODER.json",allow_external=True)
        data=j(e); argv=data["argv"]; cfg=data["config"]
        dd=merged.parent/prefix; dd.mkdir(parents=True)
        sources=[]
        for r in part["files"][2:]:
            sources.append(exact_bound(r["source"],dst=dd/Path(r["path"]).name,allow_external=True))
        conf={k:str(v) for k,v in cfg.items() if k.isupper()}
        conf.update({"OMEGA_"+k:str(v) for k,v in cfg.items()})
        conf.update(PREREQ_LOCAL_PMF=pos(local),PREREQ_DIAGNOSTIC=pos(dd/"diagnostic.csv"),
                    OMEGA_pmf_path=str(local),BIAS_SEED=str(cfg["bias_seed"]),SAMPLING_SEED=str(cell["sampling_seed"]))
        for i,src in enumerate(sources,1):
            flag="--input"+str(i)
            argv[argv.index(flag)+1]=pos(src)
        assert cfg["sampling_seed"]==cell["sampling_seed"] and data["exe_sha256"]==dg(exe)
        run("encode_"+prefix,[exe,*argv[1:]],dd,conf,70)
        h=next(dd.glob("H_*.txt")); seq=dd/"encoded_oligos.txt"
        h0,o0=part["files"][:2]
        assert (dg(h),dg(seq))==(h0["sha256"],o0["sha256"]),prefix+" H/oligo byte mismatch"
        symbols=[int(v,2) for s in sources for v in s.read_bytes().splitlines()]
        assert len(symbols)==864
        lines=seq.read_bytes().splitlines()
        edges=[[] for i in range(1501)]
        for line in h.read_bytes().splitlines():
            a,b=map(int,line.split())
            if b<=864:edges[a].append(b-1)
        for i,line in enumerate(lines,1):
            suffix=line[4:]
            gc=suffix.count(b"G")+suffix.count(b"C")
            assert len(suffix)==204 and 45*204<=100*gc<=55*204 and not re.search(rb"(A{4}|C{4}|G{4}|T{4})",suffix)
            assert int(line[20:200].translate(bytes.maketrans(b"ACGT",b"0123")),4)==functools.reduce(operator.xor,(symbols[k] for k in edges[i]),0)
        assert len(lines)==len(set(lines))==1500
        seq.rename(dd/Path(o0["path"]).name)
        q.append(dict(prefix=prefix,H=dg(h),oligo=o0["sha256"],rows=len(lines)))
    with merged.open("xb") as f:
        for prefix in pool["active_prefixes"]:f.write((merged.parent/prefix/f"encoded_oligos_{prefix}.txt").read_bytes())
    assert dg(merged)==pool["pool"]["sha256"] and len(q)==32
    return merged,q

def probe():
    dest=ATTEMPT/"build";dest.mkdir()
    todo=["global_loader_probe.c"]
    done=set()
    while todo:
        nm=todo.pop()
        if nm in done:continue
        done.add(nm)
        obj=stage(N/nm,dest/nm)
        for line in obj.read_text(encoding="utf8",errors="replace").splitlines():
            mt=re.match(r'^\s*#\s*include\s+"([^"]+)"',line)
            if mt and Path(mt[1]).name==mt[1]:todo.append(mt[1])
    g=project(N/"NATIVE_G0_CANONICAL.pmf")
    actual=run("offline_compile",[C/"gcc.exe","-std=c99","-O2","-o","global_loader_probe.exe","global_loader_probe.c","-lm"],dest)
    check=run("compiled_loader",[dest/"global_loader_probe.exe",pos(g)],dest)
    expected="684203aa0410730895db78b8f769394b1b8806a65e3f79b150387efe27cccbc3"  # Public global_loader_roundtrip_attempt02.invocation.json
    v=__import__("hashlib").sha256(check).hexdigest()
    assert v==expected,"compiled loader/CDF expected output"
    return dict(loader_stdout_sha256=v,byte_equal_stdout=True,binary_sha256=dg(dest/"global_loader_probe.exe"),
                existing_binary_sha256=from_vault(N/"global_loader_probe.exe")[1])

def assert_g0_scope(path):
    p=nt(path)
    assert "heldout" not in norm(p)
    return p
def native(cell,po):
    folder=ATTEMPT/"H15";folder.mkdir(exist_ok=True)
    base=PRE/"m/H15/G0/r02_t01"
    inroot=PRE/"p/G0/r02"
    lpmf=O/"v1_candidate_prereq/rb1_freeze/RB1_LOADER_INPUT.pmf"
    def remap(x):
        for src,dest in ((base,folder),(inroot,po.parent),(lpmf,project_path(lpmf))):
            for a,b in ((pos(src),pos(dest)),(str(src),str(dest))):
                if norm(x).startswith(norm(a)) and (len(x)==len(a) or x[len(a)] in "/\\"):return b+x[len(a):]
        if x.startswith("/cygdrive/") and norm(nt(x)).startswith(norm(SRC_ORIG)):
            return pos(project(nt(x)))
        return x
    for nm in ("sample","cluster","local","trace","ceiling"):
        if any(x["stage"]==nm and x["rc"]==0 for x in JOURNAL):continue
        c=cell["calls"][nm]
        argv=c["argv"]
        if argv[0]=="python3":
            cmd=[C/"python3.12.exe","-s",pos(project(assert_g0_scope(argv[1]))),*[remap(x) for x in argv[2:]]]
        else:
            cmd=[project(assert_g0_scope(argv[0])),*[remap(x) for x in argv[1:]]]
        for a in cmd:
            if str(a).startswith("/cygdrive/"):
                mapped=nt(a)
                if "tmp" in mapped.parts:mapped.mkdir(parents=True,exist_ok=True)
        cenv={k:remap(v) for k,v in c["controlled_environment"].items()}
        for k in ("TEMP","TMP"):Path(cenv[k]).mkdir(exist_ok=True,parents=True)
        if nm=="ceiling":
            ab=rows(folder/"samples/oligo_abundance_profile.csv")
            generated={}
            for x in ab:
                if x["is_local"]=="1":
                    generated.setdefault(x["barcode"],[])
                    if float(x["raw_abundance_weight"])>0:generated[x["barcode"]].append(x["sequence"])
            for x,v in generated.items():
                write_ex(folder/"ceiling/local_positive"/(x+".txt"),("".join(s+"\n" for s in v)).encode("ascii"))
        run(nm,cmd,folder,cenv,min(600,c["timeout_seconds"]))
    return folder

def verify_outputs(cell,folder):
    # The public r02/t01 production receipt is the comparison anchor. No original output is read here.
    state=G/"g2_s7_production_v2/live_state"
    anchor_p=state/"anchors/H15/G0_r02_t01.json"
    anchor=j(project(anchor_p))
    refs=[]
    for row in MAP.values():
        p=Path(row["original_path"])
        if p.name=="COMMITTED.json" and p.is_relative_to(state/"tasks/H15/G0/r02_t01") and row["vault_path"]:
            if row["current_sha256"] in json.dumps(anchor):refs.append(row)
    assert len(refs)==1
    baseline=j(project(Path(refs[0]["original_path"])))
    proofs=[]
    for rel,expected in baseline["files"].items():
        if not (rel.startswith(("samples/","clustered/","local/","fallback/","ceiling/")) or rel=="r02_t01.csv"):continue
        q=folder/rel
        if not q.is_file():continue
        dh=dg(q)
        proofs.append(dict(relative=rel,expected=expected,actual=dh,bytes=q.stat().st_size,match=dh==expected))
    locals=rows(folder/"local/decode_results_all.csv")
    raw=rows(folder/"fallback/fallback_per_trial.csv")
    tau={r["barcode"]:0 if r["success"]=="1" else None for r in locals}
    for r in raw:
        b=r["barcode"]; h=int(r["folder_rsn"])//1000
        if r["fallback_success"]=="1":tau[b]=h if tau[b] is None else min(h,tau[b])
    from reproduce_tables import p3,stats
    old={r["file"]:0 if r["tau_G0"]=="0" else None if r["tau_G0"]=="INF" else int(r["tau_G0"])
         for r in rows(p3("ANALYSIS_DATA/UNIT/S7/G2_S7_TAU_G0_G2a_claude.csv")) if r["r"]=="2" and r["t"]=="1"}
    assert tau==old and len(tau)==96
    rawproof=[f for f in proofs if re.fullmatch(r"samples/[^/]+/sampling_5000/sample_001\.txt",f["relative"])]
    consensus=[f for f in proofs if f["relative"].endswith("sample_001_crc_passed_consensus.txt")]
    assert len(rawproof)==len(consensus)==96 and all(x["match"] for x in rawproof+consensus)
    check=[f for f in proofs if f["relative"] in ("fallback/fallback_per_trial.csv","ceiling/ceiling.csv","r02_t01.csv")]
    assert len(check)==3 and all(x["match"] for x in check),check
    imports=rows(folder/"clustered/summary_all.csv")
    require_paths=max(len(x) for x in imports)
    hist=[sum(t==k for t in tau.values()) for k in range(16)]+[sum(t is None for t in tau.values())]
    cover,h090,reads=stats(hist)
    report=dict(unit_matches=len(tau),raw_matches=len(rawproof),consensus_matches=len(consensus),other_byte_matches=sum(x["match"] for x in proofs),
                metadata_or_other_byte_differences=[x["relative"] for x in proofs if not x["match"]],
                H090=h090,read=float(reads) if reads is not None else None,curves=cover,all_comparisons=proofs)
    return report

def main():
    resume=os.environ.get("QBHLT_PHASE5_CONTINUE_SAMPLE")=="1"
    if not resume:ATTEMPT.mkdir()
    try:
        cell,pool=plan()
        if resume:
            previous=j(ATTEMPT/"RUNS.json")
            assert [x["stage"] for x in previous][-1]=="sample" and all(x["rc"]==0 for x in previous)
            for x in previous:
                if x["loaded_outside_allowed"]:
                    assert x["stage"]=="sample" and all(norm(m).removeprefix("//?/").startswith(norm(W)+"/") for m in x["loaded_outside_allowed"])
                    x["normalization_only_false_flags"]=x.pop("loaded_outside_allowed")
                    x["loaded_outside_allowed"]=[]
                    for m in x["normalization_only_false_flags"]:
                        pth=Path(m.replace(chr(92),"/").removeprefix("//?/"))
                        x["active_modules"].append(dict(path=str(pth),sha256=dg(pth)))
            JOURNAL.extend(previous)
            old=j(ATTEMPT/"DEPENDENCIES.json")
            EXTERNAL.extend(old["supplemental"]); manifest.extend(old["vault"])
            po=ATTEMPT/"inputs/pool.txt"
            assert dg(po)==pool["pool"]["sha256"]
            encoded=[]
            for part in pool["encoding_files"]:
                prefix=part["prefix"]
                a,b=part["files"][:2]
                actual=[dg(po.parent/prefix/Path(x["path"]).name) for x in (a,b)]
                assert actual==[a["sha256"],b["sha256"]]
                encoded.append(dict(prefix=prefix,H=actual[0],oligo=actual[1],rows=1500))
            compiled=dict(loader_stdout_sha256=dg(ATTEMPT/"logs/compiled_loader.stdout"),byte_equal_stdout=True,binary_sha256=dg(ATTEMPT/"build/global_loader_probe.exe"),existing_binary_sha256=from_vault(N/"global_loader_probe.exe")[1])
            assert compiled["loader_stdout_sha256"]=="684203aa0410730895db78b8f769394b1b8806a65e3f79b150387efe27cccbc3"
        else:
            compiled=probe()
            po,encoded=encode(cell,pool,"G0")
        folder=native(cell,po)
        results=verify_outputs(cell,folder)
        write_json(ATTEMPT/"SCOPE_AND_PROOF.json",dict(status="PASS",key="RB1/G0/B r02/t01 public",compiled=compiled,
            seed_derivation="SHA-256 sampling label first four big-endian bytes",outputs=results,
            pool_sha256=dg(po),encoded=encoded))
    finally:
        write_json(ATTEMPT/"DEPENDENCIES.json",dict(vault=manifest,supplemental=EXTERNAL,archive_only=len(EXTERNAL)==0))
if __name__=="__main__":main()
