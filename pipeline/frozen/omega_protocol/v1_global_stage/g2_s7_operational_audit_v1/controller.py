"""Versioned Controller for operational audit. Scope permits only isolated fixtures."""
import json,msvcrt,os,sys,time,uuid
from pathlib import Path
from threading import Event,Thread
from concurrent.futures import ThreadPoolExecutor, as_completed

from operating_guard import Capacity,verify,verify_path,scan,sha,validate_stage_layout

OUT=Path(__file__).resolve().parent
G=OUT.parent
PRE=G/'g2_s7_prelaunch_v1'
FINAL=G/'g2_s7_final_review_v1'
RID=G/'g2_s7_readiness_v1'
sys.path.extend([str(RID),str(FINAL),str(PRE)])
from readiness_controller import run_child
from replay_readiness import tree_module

def read(p):return json.loads(Path(p).read_bytes())
def receipt(p,d,prepare_only=False):
    p=Path(p)
    verify(not p.exists(),'STOP_IMMUTABLE_RECEIPT_EXISTS',p)
    tmp=p.with_name(p.name+'.pending')
    with tmp.open('x',encoding='utf8',newline='\n') as f:
        json.dump(d,f,ensure_ascii=False,sort_keys=True,indent=2); f.write('\n');f.flush();os.fsync(f.fileno())
    if not prepare_only:os.rename(tmp,p)
    return tmp

class RunContext:
    def __init__(self,folder,interrupt):
        self.folder=folder
        self.interrupt=interrupt
        self.empty=True
        self.tree=tree_module()
        self.children=[]
    def stage(self,argv,cwd,env,timeout,label):
        validate_stage_layout(self.folder,[],cwd/'logs',cwd/'tmp',[])
        for key in ('logs','tmp'):(cwd/key).mkdir(exist_ok=True)
        self.empty=False
        log=cwd/'logs'
        with (log/(label+'.stdout')).open('xb') as a,(log/(label+'.stderr')).open('xb') as b:
            status=run_child(self.tree,argv,cwd,env,a,b,timeout,self.interrupt)
        self.empty=status['tree']['active_processes']==0
        receipt(log/(label+'_EXIT.json'),status)
        self.children.append(status)
        verify(self.empty,'STOP_PROCESS_TREE_PENDING',label)
        if status['reason']=='CONTROLLED_STOP' and self.interrupt.is_set():
            raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
        verify(status['returncode']==0 and status['reason'] is None,'STOP_NATIVE_STAGE_FAILED',label)
        return status

class AuditController:
    def __init__(self,base,settings,*,signals=None):
        self.base=Path(base).resolve()
        verify(self.base.parent==OUT/'fixtures','STOP_PRODUCTION_AUTHORIZATION_REQUIRED',base)
        self.base.mkdir(parents=True,exist_ok=True)
        self.events=[]
        self.guard=Capacity(self.base,events=lambda n,x:self.events.append([n,x]),**settings,**(signals or {}))
        self.stop=Event()
        self.alert=[]
        self.cache={}
        self.last_phase=None
        self.active_process_proof=True

    def _payload(self,root,bindings):
        # The snapshot check precedes cryptographic inspection and rejects Windows reparse points.
        areas=self.guard._read(root,settle=True)
        verify(set(areas)==set(bindings),'STOP_FINAL_INVENTORY_MISMATCH',root)
        for n,h in bindings.items():
            verify(sha(root/n)==h,'STOP_DISK_DURABLE_HASH_MISMATCH',root/n)
        return areas

    def _restore(self,plan):
        for j in plan:
            key=j['key']
            target=self.base/key
            if not target.exists():continue
            verify_path(self.base,target)
            done=target/'COMPLETE.json'
            if done.is_file():
                body=read(done)
                verify(body['contract']==j,'STOP_RESUME_SEED_OR_INPUT_MISMATCH',key)
                self.cache[key]=body
            for attempt in sorted(target.iterdir()):
                if not attempt.name.startswith('a_'):continue
                verify_path(self.base,attempt)
                root=attempt/'payload'
                if key in self.cache and self.cache[key]['attempt']==attempt.name:
                    proof=self.cache[key]
                    token=key
                else:
                    cert=attempt/'ABORTED.json'
                    verify(cert.is_file(),'STOP_UNVERIFIED_PREVIOUS_CHILD',attempt)
                    proof=read(cert)
                    verify(proof['tree_empty'] is True,'STOP_UNVERIFIED_PREVIOUS_CHILD',attempt)
                    verify(proof['contract']==j,'STOP_RESUME_SEED_OR_INPUT_MISMATCH',key)
                    token=key+'#'+attempt.name
                files=self._payload(root,proof['hashes'])
                self.guard.closed[token]=dict(root=root,files=files,protected=proof['hashes'],journal_bytes=self.guard.probe(done if token==key else cert))
            verify(key not in self.cache or key in self.guard.closed,'STOP_DISK_DURABLE_WORK_FILE_MISSING',key)

    def _monitor(self,finished):
        while not finished.wait(.20):
            if (self.base/'REQUEST_STOP').exists():self.stop.set()
            if self.stop.is_set():return
            try:self.guard.sample()
            except Exception as exc:
                self.alert.append(str(exc))
                self.stop.set()
                return

    def _one(self,j,operation,minimum):
        key=j['key']
        if key in self.cache:
            return dict(disposition='REUSED',key=key,**self.cache[key]['result'])
        verify(not self.stop.is_set(),'STOP_ADMISSION_AFTER_STOP')
        par=self.base/key
        par.mkdir(exist_ok=True)
        attempt=par/('a_'+uuid.uuid4().hex[:14]);attempt.mkdir()
        target=attempt/'payload';target.mkdir()
        ctx=RunContext(target,self.stop)
        reserved=False
        try:
            self.guard.reserve(key,target,tuple(tuple(x) for x in j.get('publication',())),
                               idle_proven=lambda:self.active_process_proof,phase_minimum=minimum)
            reserved=True
            result=operation(j,ctx)
            verify(ctx.empty,'STOP_PROCESS_TREE_PENDING',key)
            verify(not self.stop.is_set(),'CONTROLLED_STOP_TREE_EMPTY')
            names=self.guard._read(target,settle=True)
            hashes={n:sha(target/n) for n in names}
            data=dict(contract=j,attempt=attempt.name,hashes=hashes,tree_empty=True,result=result)
            cert=par/'COMPLETE.json'
            staged=receipt(cert,data,prepare_only=True)
            self.guard.close(key,ctx.empty,hashes,extra_receipt_bytes=self.guard.probe(staged))
            os.rename(staged,cert)
            self.cache[key]=data
            return dict(disposition='EXECUTED',key=key,**result)
        except Exception as exc:
            self.stop.set()
            if not ctx.empty:self.active_process_proof=False
            if ctx.empty:
                preserved=self.guard._read(target,settle=True)
                hashes={n:sha(target/n) for n in preserved}
                receipt(attempt/'ABORTED.json',dict(contract=j,tree_empty=True,hashes=hashes,error=str(exc),children=ctx.children))
                # Partial data survive the next verified idle inventory. No new work is admitted in this run.
                self.events.append(['ABORTED_RESERVATION',dict(key=key,reserved=reserved,partial=sum(preserved.values()))])
            raise

    def run(self,jobs,operation,*,workers=4,phase_minimum=0):
        verify(1<=workers<=4,'STOP_WORKER_CAP')
        keys=[j['key'] for j in jobs]
        verify(len(keys)==len(set(keys)),'STOP_DUPLICATE_PLAN_KEY')
        verify(all(n and n not in ('.','..') and Path(n).name==n for n in keys),'STOP_JOB_KEY_SCOPE')
        one=self.base/'controller.lock'
        with one.open('a+b') as lock:
            lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e:raise RuntimeError('STOP_DUPLICATE_CONTROLLER') from e
            try:
                self._restore(jobs)
                finished=Event()
                monitor=Thread(target=self._monitor,args=(finished,))
                monitor.start()
                try:
                    result=[]
                    for a in range(0,len(jobs),workers):
                        verify(not self.stop.is_set(),'STOP_ADMISSION_AFTER_STOP')
                        with ThreadPoolExecutor(max_workers=workers) as pool:
                            pending=[pool.submit(self._one,j,operation,phase_minimum) for j in jobs[a:a+workers]]
                            errors=[]
                            for work in as_completed(pending):
                                try:result.append(work.result())
                                except Exception as e:errors.append(e);self.stop.set()
                            if errors:
                                if self.alert:raise RuntimeError(self.alert[0])
                                raise next((e for e in errors if 'CONTROLLED_STOP' not in str(e)),errors[0])
                    return result
                finally:finished.set();monitor.join()
            finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

def launch_production():
    raise RuntimeError('STOP_SECTION7_PRODUCTION_AUTHORIZATION_REQUIRED')
