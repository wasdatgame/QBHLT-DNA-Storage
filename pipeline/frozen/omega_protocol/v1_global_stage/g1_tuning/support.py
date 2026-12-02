"""Local-only IO and subprocess support for the approved G1 run."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter,defaultdict
import csv,json,hashlib,os,subprocess,shlex,time,math,re,shutil,sys
P=Path(__file__).resolve().parent;E=P.parent;ROOT=E.parent
B=ROOT/'v1_baseline';T=ROOT/'v1_rb1_tuning';Q=ROOT/'v1_candidate_prereq'
C=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
ROLES=('RSD_G1_B','RB1_G1_B')
def require(x,code):
    if not x:raise RuntimeError(code)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def obj(p):return json.loads(Path(p).read_text('utf-8-sig'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def read(p):return Path(p).read_text('utf-8-sig')
def now():return datetime.now(timezone(timedelta(hours=9))).isoformat()
def put(p,x):
    p=Path(p).resolve();require(p.is_relative_to(P),'STOP_OUTPUT_NAMESPACE')
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def table(p,data,fields=None):
    p=Path(p).resolve();require(p.is_relative_to(P),'STOP_OUTPUT_NAMESPACE');p.parent.mkdir(parents=True,exist_ok=True)
    it=iter(data);first=next(it,None)
    require(first is not None or fields is not None,'STOP_EMPTY_TABLE_SCHEMA')
    with p.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(first),lineterminator='\n');w.writeheader()
        if first is not None:w.writerow(first)
        w.writerows(it)
def pos(p):
    s=Path(p).resolve().as_posix();return '/cygdrive/'+s[0].lower()+s[2:]
def environment():
    env={k:v for k,v in os.environ.items() if not k.startswith(('OMEGA_','GLOBAL_STAGE_','PREREQ_')) and k not in ('PYTHONPATH','PYTHONHOME')}
    env.update(PATH=str(C)+os.pathsep+env.get('PATH',''),PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',LC_ALL='C.UTF-8',LANG='C.UTF-8',TEMP=str(P/'tmp'),TMP=str(P/'tmp'),TMPDIR=pos(P/'tmp'))
    return env
def encoded(role,r):return P/'encoding'/role/f'r{r:02}'
def measured(role,r,t):return P/'measurement/H15000'/role/f'r{r:02}_t{t:02}'
def old_measure(role,r,t):return (B/'units/H15000/B' if role=='RSD_G1_B' else T/'units/H15000/RB1')/f'r{r:02}_t{t:02}'
def setarg(args,key,value):
    require(args.count(key)==1,'STOP_DIAGNOSTIC_ARGUMENT_SCHEMA');args[args.index(key)+1]=str(value)
def verified(p,h):require(Path(p).is_file() and sha(p)==h,'STOP_G1_TUNING_IDENTITY_MISMATCH '+str(p))
def completion(work,**extra):
    return dict(**extra,hashes={str(p.relative_to(work)):sha(p) for p in work.rglob('*') if p.is_file() and p.name!='COMPLETE.json'})
def run_aux(args,work,exe,expected,environment_extra=None,timeout=None,accepted_codes=(0,)):
    verified(exe,expected);work=Path(work).resolve();require(work.is_relative_to(P),'STOP_OUTPUT_NAMESPACE');work.mkdir(parents=True,exist_ok=True)
    env=environment();env.update(environment_extra or {})
    put(work/'invocation.json',dict(argv=args,exe=str(exe),exe_sha256=expected,environment_extra=environment_extra or {},scope='DIAGNOSTIC_ONLY_EXCLUDED_FROM_PRIMARY',at=now()))
    command=[str(C/'bash.exe'),'--noprofile','--norc','-c','exec '+shlex.join(args)]
    with (work/'stdout').open('xb') as out,(work/'stderr').open('xb') as err:
        try:rc=subprocess.run(command,cwd=work,env=env,stdout=out,stderr=err,timeout=timeout).returncode
        except subprocess.TimeoutExpired:raise RuntimeError('STOP_G1_ENCODE_TIMEOUT')
    require(rc in accepted_codes,'STOP_G1_DIAGNOSTIC_EXECUTION_ERROR');return rc
def global_parts(work):
    hs=list(work.glob('H_*.txt'));require(len(hs)==1,'STOP_G1_ENCODER_OUTPUT_SHAPE')
    partial=hs[0].name=='H_pending.txt'
    droplet=work/('droplets.pending.txt' if partial else 'droplets.txt')
    oligo=work/('encoded_oligos.pending.txt' if partial else 'encoded_oligos.txt')
    return [b''.join(x for x in hs[0].read_bytes().splitlines(keepends=True) if int(x.split()[0])>1296),b''.join(droplet.read_bytes().splitlines(keepends=True)[1296:]),b''.join(oligo.read_bytes().splitlines(keepends=True)[1296:])]
def graph(work):
    g=[[] for _ in range(1500)]
    for line in next(work.glob('H_*.txt')).read_text('ascii').splitlines():
        r,c=map(int,line.split())
        if c<=864:g[r-1].append(c-1)
    return g
