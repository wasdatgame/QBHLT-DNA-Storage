"""Windows readiness controller. Production authority is deliberately absent."""
import ctypes, _winapi, subprocess, msvcrt, hashlib, json, os, time, uuid
from ctypes import wintypes
from pathlib import Path
from threading import Event
from concurrent.futures import ThreadPoolExecutor, as_completed

def must(ok,why):
    if not ok: raise RuntimeError(why)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rd(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def record(p,d):
    p=Path(p)
    must(not p.exists(),'immutable receipt exists '+str(p))
    tmp=p.parent/('_'+uuid.uuid4().hex[:12]+'.tmp')
    with tmp.open('x',encoding='utf8',newline='\n') as f:
        json.dump(d,f,ensure_ascii=False,indent=2)
        f.write('\n');f.flush();os.fsync(f.fileno())
    os.rename(tmp,p)
def manifest(folder):
    return {p.relative_to(folder).as_posix():dict(bytes=p.stat().st_size,sha256=sha(p))
            for p in sorted(folder.rglob('*')) if p.is_file()}

class Basic(ctypes.Structure):
    _fields_=[('PerProcessUserTimeLimit',ctypes.c_longlong),('PerJobUserTimeLimit',ctypes.c_longlong),
              ('LimitFlags',wintypes.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),
              ('ActiveProcessLimit',wintypes.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',wintypes.DWORD),
              ('SchedulingClass',wintypes.DWORD)]
class Io(ctypes.Structure):
    _fields_=[(k,ctypes.c_ulonglong) for k in ('ReadCalls','WriteCalls','OtherCalls','ReadBytes','WriteBytes','OtherBytes')]
class Extended(ctypes.Structure):
    _fields_=[('BasicLimitInformation',Basic),('IoInfo',Io),('ProcessMemoryLimit',ctypes.c_size_t),
              ('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]

def run_child(tree,args,cwd,env,stdout,stderr,timeout,stop):
    must(not stop.is_set(),'CONTROLLED_STOP_BEFORE_LAUNCH')
    job=tree.K.CreateJobObjectW(None,None)
    must(job,'STOP_JOB_CREATE')
    h=t=None
    registered=False
    try:
        setinfo=tree.K.SetInformationJobObject
        setinfo.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
        setinfo.restype=wintypes.BOOL
        limits=Extended()
        limits.BasicLimitInformation.LimitFlags=0x2000 # KILL_ON_JOB_CLOSE, no breakaway
        must(setinfo(job,9,ctypes.byref(limits),ctypes.sizeof(limits)),'STOP_JOB_LIMIT_ASSIGN')
        h,t,pid,_=tree.create_suspended(args,cwd,env,stdout,stderr)
        tree.assign(job,h)
        registered=True
        must(tree.K.ResumeThread(t)==1,'STOP_SUSPENDED_THREAD_RESUME')
        elapsed=time.monotonic()
        reason=None
        while True:
            wait=_winapi.WaitForSingleObject(h,100)
            if wait==0:break
            must(wait==258,'STOP_JOB_WAIT')
            if stop.is_set() or time.monotonic()-elapsed>=timeout:
                reason='CONTROLLED_STOP' if stop.is_set() else 'NATIVE_TIMEOUT'
                terminate=tree.K.TerminateJobObject
                terminate.argtypes=[wintypes.HANDLE,wintypes.UINT]
                terminate.restype=wintypes.BOOL
                must(terminate(job,1),'STOP_JOB_TERMINATE')
                must(_winapi.WaitForSingleObject(h,10000)==0,'STOP_DIRECT_PROCESS_TREE_PENDING')
                break
        until=time.monotonic()+10
        state=tree.tree_state(job)
        while state['active_processes'] and time.monotonic()<until:
            time.sleep(.05);state=tree.tree_state(job)
        must(state['active_processes']==0,'STOP_PROCESS_TREE_PENDING')
        return dict(pid=pid,returncode=_winapi.GetExitCodeProcess(h),reason=reason,tree=state,wall_seconds=time.monotonic()-elapsed)
    finally:
        if h is not None and not registered:
            _winapi.TerminateProcess(h,1);_winapi.WaitForSingleObject(h,10000)
        if t is not None:_winapi.CloseHandle(t)
        if h is not None:_winapi.CloseHandle(h)
        tree.K.CloseHandle(job)

class Controller:
    """Fixture-authorized durable execution, receipts and complete-input reuse."""
    def __init__(self,root,max_workers=4):
        self.root=Path(root).resolve()
        must(self.root.name in ('control_fixture','trial1_replay','partial_fixture') and self.root.parent.name=='g2_s7_readiness_v1',
             'STOP_SCOPE_NOT_APPROVED')
        must(1<=max_workers<=4,'worker upper bound')
        self.root.mkdir(exist_ok=True)
        self.workers=max_workers
    def run(self,jobs,operation,stop=None):
        stop=stop or Event()
        must(len(jobs)==len({x['key'] for x in jobs}),'STOP_DUPLICATE_PLAN_KEY')
        with (self.root/'guard.lock').open('a+b') as lock:
            lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e: raise RuntimeError('STOP_DUPLICATE_CONTROLLER') from e
            try:
                if (self.root/'REQUEST_STOP').exists():stop.set()
                return self._dispatch(jobs,operation,stop)
            finally:
                lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
    def _dispatch(self,jobs,op,stop):
        def one(job):
            target=self.root/job['key']
            must(target.parent==self.root and target.resolve()==target,'job namespace')
            target.mkdir(exist_ok=True)
            meta=target/'COMPLETE.json'
            if meta.exists():
                old=rd(meta)
                bound=target/old['attempt']/'payload'
                must(old['job']==job and manifest(bound)==old['payload'],'STOP_COMPLETE_HASH_OR_CONTRACT_MISMATCH')
                return dict(key=job['key'],disposition='REUSED',receipt_sha256=sha(meta))
            for old in target.glob('a*'):
                released=old/'FAILURE.json'
                must(released.is_file() and rd(released)['safe_to_resume'] is True,'STOP_UNVERIFIED_PREVIOUS_CHILD')
            must(not stop.is_set(),'CONTROLLED_STOP_BEFORE_NEXT_JOB')
            attempt=target/('a'+uuid.uuid4().hex[:10])
            attempt.mkdir()
            cwd=attempt/'payload';cwd.mkdir()
            try:
                out=op(job,cwd,stop)
                must(not stop.is_set(),'CONTROLLED_STOP_AFTER_OPERATION')
                record(meta,dict(job=job,attempt=attempt.name,payload=manifest(cwd),observations=out))
                return dict(key=job['key'],disposition='EXECUTED',receipt_sha256=sha(meta))
            except BaseException as e:
                record(attempt/'FAILURE.json',dict(detail=str(e),safe_to_resume=str(e) in
                       ('CONTROLLED_STOP_AFTER_OPERATION','CONTROLLED_STOP_TREE_EMPTY'),payload=manifest(cwd)))
                stop.set()
                raise
        output=[]
        for start in range(0,len(jobs),self.workers):
            if (self.root/'REQUEST_STOP').exists():stop.set()
            must(not stop.is_set(),'CONTROLLED_STOP_DISPATCH')
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                handles=[pool.submit(one,j) for j in jobs[start:start+self.workers]]
                failures=[]
                for h in as_completed(handles):
                    try:output.append(h.result())
                    except Exception as e:failures.append(e)
                if failures:
                    raise next((e for e in failures if not str(e).startswith('CONTROLLED_')),failures[0])
        return output

