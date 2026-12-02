"""Run-root write boundary and metadata census. No scientific computation."""
from pathlib import Path
import os,json,hashlib,datetime,stat,sys
R=Path(__file__).resolve().parent;P=R.parent;PROJECT=P.parents[2]
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def need(x,c):
    if not x:raise RuntimeError(c)
def now():return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()
def write(p,d):
    p=Path(p);safe(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
def safe(p):
    original=os.fspath(p);p=Path(os.path.abspath(p));resolved=p.resolve()
    # CPython 3.12 may retain the extended local-drive prefix when a parent
    # appears between ERROR_PATH_NOT_FOUND and ERROR_FILE_NOT_FOUND probes.
    # Strip only that representation prefix; root/equality and reparse checks stay.
    normalized=resolved
    value=str(resolved)
    if value.startswith('\\\\?\\') and len(value)>6 and value[5:7]==':\\':
        normalized=Path(value[4:])
    if not (p.is_relative_to(R) and normalized.is_relative_to(R) and normalized==p):
        exc=RuntimeError('STOP_PROTECTED_WRITE_PATH')
        exc.add_note(json.dumps({'q':original,'R':str(R),'absolute':str(p),'resolved':str(resolved),'normalized_resolved':str(normalized),'is_relative_to_R':p.is_relative_to(R),'resolved_equal':resolved==p,'normalized_equal':normalized==p},ensure_ascii=False))
        raise exc
    need(len(str(p).encode('utf-16-le'))//2<=240,'STOP_OUTPUT_PATH_LENGTH')
    for q in (p,*p.parents):
        if q.exists():
            st=q.stat(follow_symlinks=False);need(not getattr(st,'st_file_attributes',0)&0x400,'STOP_OUTPUT_REPARSE_POINT')
            if q.is_file():need(st.st_nlink==1,'STOP_OUTPUT_HARDLINK')
    return p
WRITE_DENY_ROOTS=()

def block_writes(paths):
    global WRITE_DENY_ROOTS
    WRITE_DENY_ROOTS=tuple(safe(p) for p in paths)

def audit(event,args):
    paths=[]
    if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
        mode=args[1];flags=args[2]
        if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)):paths=[args[0]]
    elif event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.utime'):paths=[args[0]]
    elif event in ('os.rename','os.link','os.symlink'):paths=list(args[:2])
    for q in paths:
        if os.fspath(q).casefold()==os.devnull.casefold():continue
        target=safe(q)
        need(not any(target.is_relative_to(p) for p in WRITE_DENY_ROOTS),'STOP_PRESERVED_PARTIAL_WRITE')
def install():sys.dont_write_bytecode=True;sys.addaudithook(audit)
def readonly(root):
    for p in Path(root).rglob('*'):
        if p.is_file():safe(p);p.chmod(stat.S_IREAD)
def census():
    result={}
    extended="\\\\?\\"+str(PROJECT)
    for rawbase,dirs,files in os.walk(extended,followlinks=False):
        base=Path(rawbase[4:]);dirs[:]=[n for n in dirs if base/n!=R]
        for n in files:
            p=base/n;st=os.stat(rawbase+"\\"+n,follow_symlinks=False)
            result[str(p)]={'bytes':st.st_size,'mtime_ns':st.st_mtime_ns}
    for n in read(P/'INPUT_BINDING.json')['protected_input_hashes']:
        p=Path(n);st=p.stat();result[str(p)]={'bytes':st.st_size,'mtime_ns':st.st_mtime_ns}
    return result
def checkpoint(label):
    baseline=read(R/'PROTECTED_METADATA.json');current=census()
    changed=[n for n in baseline.keys()|current.keys() if baseline.get(n)!=current.get(n)]
    d={'status':'PASS' if not changed else 'STOP_PROTECTED_AREA_CHANGED','at':now(),'files':len(current),'changed':changed,'metadata_only':True}
    write(R/'checks'/(label+'.json'),d);need(not changed,'STOP_PROTECTED_AREA_CHANGED');return d
def final_hashes(label):
    expected=read(R/'MAJOR_PROTECTED_HASHES.json')
    for n,h in expected.items():need(sha(n)==h,'STOP_PROTECTED_HASH_CHANGED '+n)
    d={'status':'PASS','at':now(),'count':len(expected),'expected_sha256':sha(R/'MAJOR_PROTECTED_HASHES.json')};write(R/'checks'/(label+'.json'),d);return d

def prepare():
    install()
    stop=P/'r2/STOP_G1_THIN_SLICE_ANALYSIS_CONTRACT_CONFLICT.json'
    need(sha(stop)=='043e5572bb35f63ee0a6c89964d424ea98f4bf4564c4438f26b95a2d873bdb69','STOP_CORRECTION_SOURCE_HASH')
    write(R/'THIN_SCOPE_CORRECTION_APPROVAL.json',{'approved_by':'USER','at':now(),'previous_STOP_sha256':sha(stop),'correction':'Thin slice: native encoding/pool/decoding, isolated outputs, RB1 replay, meaningful subset integrity and static analysis input contract only. No full T3, T4, Gates or winner in thin slice.','full_population_analysis_contract_unchanged':True,'autonomous_v1_4_approval_continues':True,'deadline':'2026-11-18T23:59:00+09:00'})
    b=read(P/'INPUT_BINDING.json');expected=dict(b['protected_input_hashes'])
    # Hash expectations come from earlier accepted records, not new self-pinning.
    old=read(P/'resume_val03/ORIGINAL_PROTECTED_MANIFEST.json')
    for n,x in old.items():
        q=Path(n)
        if 'g1_freeze' in q.parts or 'derived_baseline_2048' in q.parts:expected[n]=x['sha256']
    plan=read(P/'resume_val03/RESUME_APPROVAL_MANIFEST.json');prior=[];times=[]
    for e in plan['entries']:
        if e['selection']!='REUSE_VERIFIED_ORIGINAL':continue
        proof=e['reuse_proof'];rec=read(proof['record']['path']);times.append(rec['elapsed_seconds'])
        names=[x for x in proof['outputs'] if Path(x['relative_path']).name.startswith('H_') or Path(x['relative_path']).name in ('droplets.txt','encoded_oligos.txt')]
        need(len(names)==3,'STOP_PRIOR_COMPARISON_SHAPE')
        for f in names:expected[f['path']]=f['sha256']
        prior.append({'logical_key':e['logical_key'],'files':names})
    need(len(prior)==384,'STOP_PRIOR_COMPARISON_COUNT')
    freeze=read(P/'G1_ANALYSIS_CODE_FREEZE.json')
    for n,h in freeze['code_hashes'].items():expected[str(P/n)]=h
    for n,h in expected.items():need(sha(n)==h,'STOP_INITIAL_INPUT_HASH '+n)
    write(R/'MAJOR_PROTECTED_HASHES.json',expected)
    write(R/'PRIOR_384_COMPARISON_PLAN.json',prior)
    write(R/'ENCODING_TIME_ESTIMATE.json',{'prior_pairs':384,'elapsed_sum_seconds':sum(times),'mean_seconds':sum(times)/384,'four_worker_projected_seconds_4096':sum(times)/384*4096/4,'limitation':'RSD/G1 observed time only; RB1 runtime may differ','values_are_operational_only':True})
    write(R/'PROTECTED_METADATA.json',census())
    write(R/'PREPARATION_COMPLETE.json',{'status':'PASS','at':now(),'files':len(read(R/'PROTECTED_METADATA.json')),'major_hashes':len(expected),'correction_sha256':sha(R/'THIN_SCOPE_CORRECTION_APPROVAL.json'),'prior_384_plan_sha256':sha(R/'PRIOR_384_COMPARISON_PLAN.json')})
    print('PREPARATION_PASS',flush=True)
if __name__=='__main__':prepare()
