from pathlib import Path
import csv,json,hashlib,os,subprocess,shlex,time,datetime
D=Path(__file__).resolve().parents[1];P=D.parents[1];F=D.parent/'v1_freeze'
N=P/'outputs/result_note02_reproduction';C=N/'decoder/source'
CYG=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
PREFIXES=['ACA','ACG','ACT','AGA']
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
 with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def dump(n,x):
 p=D/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def write(n,rows):
 p=D/n;p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def now():return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()
def guard(ok,msg):
 if not ok:
  dump('STOP.json',dict(at=now(),reason=msg));raise RuntimeError(msg)
def pos(p):
 s=Path(p).resolve().as_posix();return '/cygdrive/'+s[0].lower()+s[2:]
FROZEN={str(Path(x['path']).resolve()):x['sha256'] for x in read(F/'code_hash_list.csv')}
def gate(p):guard(str(Path(p).resolve()) in FROZEN and sha(p)==FROZEN[str(Path(p).resolve())],'STOP_CODE_HASH_MISMATCH '+str(p))
def artifact(arm):return P/'encoding/50%_qblt_encoded_96_0.025_0.1_0.01_0.001_random_random' if arm=='A' else N/f'encoder/{arm}/artifact'
def oligos(arm,prefix):return artifact(arm)/prefix/f'encoded_oligos_{prefix}.txt'
def run(name,args,cwd=None,parents=(),instrument=False):
 for p in parents:gate(p)
 if instrument:
  spec=load(D/'instrumentation/identity.json')
  for arg in args:
   for path,h in spec['outputs'].items():
    if arg==pos(Path(path)):guard(sha(path)==h,'STOP_CODE_HASH_MISMATCH instrument '+path)
 cwd=cwd or D
 env=os.environ.copy();env.update(PATH=str(CYG)+os.pathsep+env.get('PATH',''),LC_ALL='C.UTF-8',LANG='C.UTF-8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
 cmd=[str(CYG/'bash.exe'),'--noprofile','--norc','-c','cd '+shlex.quote(pos(cwd))+' && exec '+shlex.join([str(x) for x in args])]
 rec=dict(name=name,args=args,cwd=str(cwd),at=now(),threads_per_worker=1,workers=4,concurrent_processes=4)
 guard(not (D/f'logs/{name}.exit.json').exists(),'Unexpected rerun '+name)
 dump(f'logs/{name}.command.json',rec)
 with (D/f'logs/{name}.out').open('wb') as out,(D/f'logs/{name}.err').open('wb') as err:
  start=time.perf_counter();cp=subprocess.run(cmd,env=env,stdout=out,stderr=err);elapsed=time.perf_counter()-start
 rec.update(wall_seconds=elapsed,returncode=cp.returncode,finished_at=now());dump(f'logs/{name}.exit.json',rec)
 guard(cp.returncode==0,'DIAGNOSTIC_EXECUTION_FAILED '+name)
 return rec
def fallback_args(arm,prefix,hmax,out,input_csv=None,instrument=False):
 exe=D/'instrumentation/fallback_observe.exe' if instrument else C/'qblt_fallback_global_gaussian_exact.exe'
 return [pos(exe),'--input-file',pos(oligos(arm,prefix)),
 '--file-decode-results',pos(input_csv or D/f'inputs/{arm}_{prefix}.csv'),
 '--file-clustered-root',pos(N/f'decoder/{arm}/file_clustered'),'--encoded-root',pos(artifact(arm)),
 '--output-dir',pos(out),'--folder-rsns',*[str(x) for x in range(1000,hmax+1,1000)],
 '--sub-rate','0.00595','--del-rate','0.0011','--ins-rate','0.00025','--seed','20260808','--bias-seed','20260819',
 '--bias-multiplier','1','--weight-mean','1','--file-sigma-mean','1.05','--file-sigma-sd','0.15','--file-sigma-min','0.8','--file-sigma-max','1.3',
 '--expected-length','208','--min-cluster-size','1','--workers','1']
