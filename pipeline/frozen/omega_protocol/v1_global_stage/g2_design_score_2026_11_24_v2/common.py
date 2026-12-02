import csv,hashlib,io,json,os,platform,re,shlex,shutil,subprocess,sys,zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT=Path(__file__).resolve().parent
G=OUT.parent
O=G.parent
DL=Path('$USER_PROFILE/Downloads')
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
HIST=G/'posthoc_stage2_trace_288'
EXP=G/'posthoc_stage2_trace_g2_design_v1_2'
RB=O/'v1_rb1_tuning'
STOPROOT=G/'g2_design_score_2026_11_24_v1'
PK=OUT/'input_packet'
ADD=OUT/'approved_addenda'
E=O.parent/'outputs/result_note02_reproduction/decoder/source'
C=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
TRACE=HIST/'build/qblt_fallback_stage2_trace.exe'
CEIL=O/'v1_diagnostics/instrumentation/ceiling_driver.exe'
FAMILIES=(2,13,23,31,44,57)
ARMS=('G0','G2a','G2b')
DEPTHS=tuple(range(1000,15001,1000))
PKZIP='QBHLT_G2_SCORE_FREEZE_PREP_REVIEW_2026-11-24 (1).zip'
AZIP='QBHLT_G2_DESIGN_SCORE_ADDENDA_02_03_AND_STOP_2026-11-24.zip'
A01='CODEX_G2_DESIGN_SCORE_ADDENDUM_01.md'
A02='CODEX_G2_DESIGN_SCORE_ADDENDUM_02_PROPOSED_2026-11-24.md'
A03='CODEX_G2_DESIGN_SCORE_ADDENDUM_03_APPROVAL_CONTROLS.md'
OLD_STOP='REVIEW_PACKAGE_G2_DESIGN_SCORE_STOP.zip'
OLD_STOP_SHA='dd9c1272c8a0dc640c921120fae5c83c53c96b1da9abba3cb45f6f9fb5bc9093'
TRACE_HASH='cdf248f4dd4e570c7f58e43bd80a6b697d3500f9cd3581d71b29917e4988cbfa'
CEIL_HASH='e832be41e4808c747658eece87086db769b5c597fa82668b3b1a7b0aa47fc6cc'

class Stop(RuntimeError):
    def __init__(self,code,message):
        super().__init__(str(message))
        self.code=code

def need(ok,message,code='STOP_SCORE_EXECUTION_FREEZE_INCOMPLETE'):
    if not ok:
        raise Stop(code,message)

def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def ds(b): return hashlib.sha256(b).hexdigest()
def rd(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def writej(p,data):
    with Path(p).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.write('\n')
def writecsv(p,records,fields=None):
    with Path(p).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fields or list(records[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(records)
def log(p,data):
    with Path(p).open('a',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(data,ensure_ascii=False)+'\n')
def now(): return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
def pos(p):
    p=Path(p).resolve()
    return '/cygdrive/'+p.drive[0].lower()+'/'+p.as_posix()[3:]
def nt(x):
    return Path(x[10]+':/'+x[12:]).resolve() if x.startswith('/cygdrive/') else Path(x).resolve()
def put(p,b):
    with p.open('xb') as f: f.write(b)
def family(r):
    need(r in FAMILIES,f'out-of-scope family {r}')
    return f'r{r:02d}_t01'
def raw(arm,r,repeat=False):
    need(arm in ARMS and (not repeat or (r==2 and arm!='G0')),'out-of-scope output')
    return OUT/('repeat_r02' if repeat else 'raw')/arm/family(r)
def path_guard(p):
    p=Path(p).resolve()
    need(not any(x.casefold().startswith('heldout') or
         re.fullmatch(r'r(?:0?9|26|56)(?:_t\d+)?',x,re.I) for x in p.parts),'out-of-scope path '+str(p))
    return p
def unique(rs,key,wanted=None):
    result={key(x):x for x in rs}
    need(len(result)==len(rs) and (wanted is None or set(result)==wanted),'duplicate/missing/extra row keys',
         'STOP_INCOMPLETE_SCORE_INPUT')
    return result
def unpack(path,dst,expected):
    need(sha(path)==expected,'input ZIP SHA '+str(path))
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        need(len(names)==len(set(names)) and z.testzip() is None and
             all(re.fullmatch(r'[A-Za-z0-9_.-]+',n) and n not in ('.','..') for n in names),'archive membership')
        filemap={n:z.read(n) for n in names}
    listed={}
    for line in filemap['SHA256SUMS.txt'].decode('ascii').splitlines():
        d,n=line.split()
        need(n not in listed,'duplicate archive manifest key')
        listed[n]=d
    need(set(listed)|{'SHA256SUMS.txt'}==set(names) and
         all(ds(filemap[n])==h for n,h in listed.items()),'archive internal hash')
    dst.mkdir()
    for n,b in filemap.items(): put(dst/n,b)
    return listed

def preserve_inputs():
    base=unpack(DL/PKZIP,PK,'293b8b863a549a9ba2ff86a6670551ec0f0d7254e04aa99402a661d52eabc2b9')
    add=unpack(DL/AZIP,ADD,'ceb164fb7ad17a57046bb229356ee1797f69bffe5636d1563523eea4a09d8bd0')
    need(base['CODEX_G2_DESIGN_SCORE_EXECUTION_V1_DRAFT.md']=='5c9b81c231422104ec99c024ebdfc89abbada3d88c6b259b6a16599a36a77d7f'
         and base['G2_RULES_v1_0_IMMUTABLE.md']=='2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'
         and base['CLAUDE_G2_WINDOWS_PREFLIGHT_AUDIT_PASS.md']=='1b488ec9460d9d31d78b1b3b3b244b858a2b46edf19496beea57e21f39e93e99'
         and add[A01]=='94b462b0fa41cb990c1e17a7111292e00b5b02dbd026e02fbfa16faf38fbc8c0'
         and add[A02]=='8f91df222a071c7b123f1c527a6188276e9475fc10eda5e5e8395a2a476a764d'
         and add[A03]=='1f886992c3cb2e22d71b47d639500cf2530b5f3031bd63dbbcad8c56b683309a','document lock')
    r=OUT/'P0_STOP_EVIDENCE'; r.mkdir()
    z=ADD/OLD_STOP
    need(sha(z)==sha(STOPROOT/OLD_STOP)==OLD_STOP_SHA,'original STOP hash')
    shutil.copyfile(z,r/z.name)
    need(sha(r/z.name)==OLD_STOP_SHA,'STOP copy hash')
    with zipfile.ZipFile(r/z.name) as w:
        stop_name='STOP_SCORE_EXECUTION_FREEZE_INCOMPLETE.json'
        oldstop=json.loads(w.read(stop_name))
        flags=('stage1_or_stage2_replay_started','g0_actual_regression_started','g2_score_gate_created',
               'heldout_accessed','reserved_families_accessed')
        need(all(oldstop[k] is False for k in flags),'unexpected archived STOP metadata')
        proofs={n:ds(w.read(n)) for n in (stop_name,'P0_STAGE2_CAPTURE_CAPABILITY.json','SOURCE_OUTPUT_EVIDENCE.txt')}
    writej(r/'ORIGINAL_STOP_BINDING.json',dict(zip_sha256=OLD_STOP_SHA,member_sha256=proofs,
                 statement_scope='archived record assertions; independent process audit not claimed'))
    writej(OUT/'TEAM_PRE_SCORE_OUTPUT_CONTRACT_APPROVAL.json',dict(
         approved=True,approved_at_kst=now(),timestamp_basis='recorded for the explicit approval in this conversation',
         first_G2_score_seen=False,addendum_02_sha256=add[A02],addendum_03_sha256=add[A03],
         scope='G0 regression then G2a/G2b design-only; no reserved or HELDOUT data'))
    return base,add

def read_keys():
    return unique(rows(PK/'DESIGN_UNIT_KEYS_576.csv'),
                  lambda x:(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])))
def plan(): return rd(OUT/'DRIVER_PLAN.json')
def legacy_measure(r):
    return RB/'units/H15000/RB1'/family(r)
def tracefile(arm,r,repeat=False):
    return raw(arm,r,repeat)/f'{family(r)}.csv'
def source_root(arm,r): return OUT/'frozen_inputs'/arm/f'r{r:02d}'

def frozen():
    fr=rd(OUT/'G2_FIRST_SCORE_FREEZE_RECORD.json')
    token=(OUT/'G2_FIRST_SCORE_FREEZE_RECORD.sha256').read_text(encoding='ascii').split()[0]
    need(sha(OUT/'G2_FIRST_SCORE_FREEZE_RECORD.json')==token,'freeze self receipt mismatch')
    for path,h in fr['paths_and_sha256'].items():
        need(sha(path_guard(path))==h,'changed frozen input '+path)
    return fr

def bundle(status):
    # Global Swap, when run, has no input edge back into the gate.
    files=[p for p in OUT.rglob('*') if p.is_file() and p.name not in
           {OLD_STOP,'REVIEW_PACKAGE_G2_DESIGN_SCORE.zip','REVIEW_PACKAGE_SHA256SUMS.csv','REVIEW_PACKAGE_RECEIPT.json'}]
    files.append(OUT/'P0_STOP_EVIDENCE'/OLD_STOP)
    m=OUT/'REVIEW_PACKAGE_SHA256SUMS.csv'
    entries=[]
    for p in sorted(files):
        rel=p.relative_to(OUT).as_posix()
        path_guard(p)
        need(not rel.endswith('.pyc'),'unexpected generated code cache')
        entries.append(dict(path=rel,bytes=p.stat().st_size,sha256=sha(p)))
    writecsv(m,entries)
    target=OUT/'REVIEW_PACKAGE_G2_DESIGN_SCORE.zip'
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
        for row in entries:
            z.write(OUT/row['path'],row['path'])
        z.write(m,m.name)
    with zipfile.ZipFile(target) as z:
        need(len(z.infolist())==len(entries)+1 and z.read(m.name)==m.read_bytes(),'bundle membership')
        for row in entries:
            with z.open(row['path']) as f:
                need(hashlib.file_digest(f,'sha256').hexdigest()==row['sha256'],'bundle hash '+row['path'])
    final=dict(status=status,path=str(target),sha256=sha(target),bytes=target.stat().st_size,
               files=len(entries)+1,manifest_sha256=sha(m),old_stop_sha256=OLD_STOP_SHA)
    writej(OUT/'REVIEW_PACKAGE_RECEIPT.json',final)
    print(json.dumps(final,ensure_ascii=False),flush=True)
