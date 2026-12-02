from pathlib import Path
from datetime import datetime,timezone,timedelta
import argparse,csv,hashlib,json,os,shlex,shutil,subprocess,sys,struct,re,math
Q=Path(__file__).resolve().parent
B=Q.parent/'v1_baseline';F=Q.parent/'v1_freeze';R=Q.parents[1]
N=R/'outputs/result_note02_reproduction';C=Path.home()/'.cache/qblt-reproduction-tools/cygwin/bin'
EX=N/'encoder/B/QBLT_encoding_96.exe'; SRC=EX.with_suffix('.c')
tmp=Q/'tmp';tmp.mkdir(exist_ok=True)
def pos(p):
    s=Path(p).absolute().as_posix();return '/cygdrive/'+s[0].lower()+s[2:]
env={**os.environ,'PATH':str(C)+os.pathsep+os.environ['PATH'],'LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TMPDIR':pos(tmp),'TEMP':str(tmp),'TMP':str(tmp),'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p):return Path(p).read_text('utf-8-sig')
def obj(p):return json.loads(read(p))
def put(p,data):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def table(p,data):
    with Path(p).open('x',newline='',encoding='utf8') as f:
        it=iter(data);first=next(it);w=csv.DictWriter(f,fieldnames=list(first),lineterminator='\n');w.writeheader();w.writerow(first);w.writerows(it)
def now():return datetime.now(timezone(timedelta(hours=9))).isoformat()
def log(gate,change,reason,result,hashes):
    path=Q/'ATTEMPT_LOG.csv'
    old=rows(path) if path.exists() else []
    with path.open('a',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        if not old:w.writerow(['attempt','timestamp','changed_code','reason','Gate','result','relevant_hashes'])
        w.writerow([1+sum(x['Gate']==gate for x in old),now(),change,reason,gate,result,json.dumps(hashes,sort_keys=True)])
def build(cmd):
    subprocess.run([str(C/'bash.exe'),'--noprofile','--norc','-c',shlex.join(cmd)],cwd=Q,env=env,check=True)

