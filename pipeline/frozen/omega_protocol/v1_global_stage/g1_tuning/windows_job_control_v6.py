"""Windows byte locks and journals; no encoder, decoder, seed, or RNG logic."""
from pathlib import Path
from contextlib import contextmanager
from ctypes import wintypes
import ctypes,datetime,errno,hashlib,json,msvcrt,os,threading,uuid

WORKERS=4
class LockBusy(RuntimeError):
    def __init__(self,path,owner=None):
        self.path=str(path);self.owner=owner
        super().__init__('STOP_OPERATIONAL_LOCK_BUSY '+self.path)

def now():return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()
def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def process_identity(pid=None):
    pid=pid or os.getpid();kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)];kernel.GetProcessTimes.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
    handle=kernel.OpenProcess(0x1000,False,pid)
    if not handle:return {'pid':pid,'query_status':'UNAVAILABLE','winerror':ctypes.get_last_error()}
    try:
        times=[wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle,*[ctypes.byref(t) for t in times]):return {'pid':pid,'query_status':'UNAVAILABLE','winerror':ctypes.get_last_error()}
        created=(times[0].dwHighDateTime<<32)|times[0].dwLowDateTime
        return {'pid':pid,'creation_filetime':created,'query_status':'OBSERVED'}
    finally:kernel.CloseHandle(handle)

# Identity and liveness are intentionally different observations. A retained
# Windows handle can identify a process after it has terminated.
def _probe_process(pid):
    if type(pid) is not int or pid<=0:return {'query_status':'UNAVAILABLE','reason':'INVALID_PID'}
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)];kernel.GetProcessTimes.restype=wintypes.BOOL
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
    handle=kernel.OpenProcess(0x100000|0x1000,False,pid) # SYNCHRONIZE + QUERY_LIMITED_INFORMATION
    if not handle:return {'query_status':'UNAVAILABLE','winerror':ctypes.get_last_error()}
    try:
        times=[wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle,*[ctypes.byref(t) for t in times]):return {'query_status':'UNAVAILABLE','winerror':ctypes.get_last_error()}
        created=(times[0].dwHighDateTime<<32)|times[0].dwLowDateTime
        wait=kernel.WaitForSingleObject(handle,0)
        return {'query_status':'OBSERVED','pid':pid,'creation_filetime':created,'wait_code':int(wait),'winerror':ctypes.get_last_error() if wait==0xffffffff else 0}
    finally:kernel.CloseHandle(handle)

def process_state(identity):
    if not isinstance(identity,dict) or identity.get('query_status')!='OBSERVED' or type(identity.get('pid')) is not int or type(identity.get('creation_filetime')) is not int:
        return {'state':'UNKNOWN','reason':'IDENTITY_UNVERIFIED'}
    observation=_probe_process(identity['pid'])
    if observation.get('query_status')!='OBSERVED':state='UNKNOWN'
    elif observation.get('pid')!=identity['pid'] or observation.get('creation_filetime')!=identity['creation_filetime']:state='PID_REUSED'
    elif observation.get('wait_code')==0:state='TERMINATED'
    elif observation.get('wait_code')==258:state='ALIVE'
    else:state='UNKNOWN'
    return {'state':state,'identity':identity,'observation':observation}


P=Path(__file__).resolve().parent
REPAIR=P/'lock_repair_v6'
OPS=P/'.ops'
SCHEMA='G1_OPS_B_1'

def check_path(path,write=False):
    p=Path(os.path.abspath(path))
    if len(str(p).encode('utf-16-le'))//2>240 or any(len(x.encode('utf-16-le'))//2>128 for x in p.parts):raise RuntimeError('STOP_METADATA_PATH_LENGTH')
    if write and not p.is_relative_to(P):raise RuntimeError('STOP_OUTPUT_NAMESPACE')
    if p.resolve()!=p:raise RuntimeError('STOP_PATH_ALIAS')
    for q in [p,*p.parents]:
        if q.exists():
            s=q.stat(follow_symlinks=False)
            if getattr(s,'st_file_attributes',0)&0x400:raise RuntimeError('STOP_PATH_ALIAS')
            if q.is_file() and s.st_nlink!=1:raise RuntimeError('STOP_PATH_ALIAS')
    return p

def mkdir(p):
    p=check_path(p,True);p.mkdir(parents=True,exist_ok=True);return p

def state_lock_path(path):
    key=str(check_path(path)).casefold()
    return OPS/'l'/(hashlib.sha256(key.encode('utf8')).hexdigest()+'.lck')

@contextmanager
def raw_lock(path,wait=True):
    import time
    path=check_path(path,True);mkdir(path.parent)
    fd=os.open(str(path),os.O_RDWR|os.O_CREAT|os.O_BINARY,0o600)
    f=os.fdopen(fd,'r+b',buffering=0);owned=False;deadline=time.monotonic()+30
    try:
        while True:
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);owned=True;break
            except OSError as exc:
                if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):raise
                if not wait:raise LockBusy(path) from exc
                if time.monotonic()>=deadline:raise RuntimeError('STOP_STATE_ACCESS_LOCK_TIMEOUT') from exc
                time.sleep(.005)
        yield
    finally:
        try:
            if owned:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        finally:f.close()

@contextmanager
def state_access(path):
    lock=state_lock_path(path)
    with raw_lock(lock):
        mapping=check_path(lock.with_suffix('.key'),True)
        canonical=str(check_path(path)).casefold().encode('utf8')
        if mapping.exists():
            if mapping.read_bytes()!=canonical:raise RuntimeError('STOP_METADATA_IDENTITY_COLLISION')
        else:
            with mapping.open('xb') as f:f.write(canonical);f.flush();os.fsync(f.fileno())
        yield

def read_json(path):
    path=check_path(path)
    with state_access(path):
        with path.open('r',encoding='utf-8-sig') as f:return json.load(f)

def _reserve(directory,purpose):
    """Immutable monotonically numbered reservations, no counter overwrite."""
    directory=mkdir(directory)
    with raw_lock(state_lock_path(directory/'reservation')):
        store=mkdir(OPS/'n'/hashlib.sha256(str(directory).casefold().encode('utf8')).hexdigest())
        records=sorted(store.glob('n*.id'));numbers=[]
        for p in records:
            if len(p.name)!=20:raise RuntimeError('STOP_COUNTER_UNVERIFIED')
            try:
                number=int(p.stem[1:],16)
                with p.open(encoding='utf8') as f:record=json.load(f)
            except (ValueError,OSError) as exc:raise RuntimeError('STOP_COUNTER_UNVERIFIED') from exc
            if record.get('number')!=number or record.get('directory')!=str(directory):raise RuntimeError('STOP_COUNTER_UNVERIFIED')
            numbers.append(number)
        if numbers!=list(range(1,len(numbers)+1)):raise RuntimeError('STOP_COUNTER_REUSE_OR_GAP')
        number=len(numbers)+1
        if number>0xffffffffffffffff:raise RuntimeError('STOP_COUNTER_EXHAUSTED')
        # Any object using a future/unreserved ID is an inconsistency, not a retry.
        for p in list(directory.glob('t*.tmp'))+list((directory/'h').glob('*.json')):
            stem=p.stem[1:] if p.name.startswith('t') else p.stem
            if len(stem)!=16 or int(stem,16)>=number:raise RuntimeError('STOP_COUNTER_REUSE_OR_GAP')
        p=check_path(store/f'n{number:016x}.id',True)
        record={'number':number,'directory':str(directory),'purpose':purpose,'at':now()}
        with p.open('x',encoding='utf8',newline='\n') as f:json.dump(record,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
        return number

def atomic_json(path,data,history=None,*,create_only=False):
    path=check_path(path,True);mkdir(path.parent)
    # Strict serialization happens before any existing state or reservation changes.
    payload=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf8')
    with state_access(path):
        if create_only and path.exists():raise FileExistsError(str(path))
        previous=path.read_bytes() if path.exists() else None
        if previous is not None:json.loads(previous.decode('utf-8-sig'))
        number=_reserve(path.parent,{'target':str(path),'new_sha256':hashlib.sha256(payload).hexdigest(),'previous_sha256':hashlib.sha256(previous).hexdigest() if previous is not None else None})
        temp=check_path(path.with_name(f't{number:016x}.tmp'),True)
        with temp.open('xb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
        archive=None
        if previous is not None and history is not None:
            archive=check_path(mkdir(history)/f'{number:016x}.json',True)
            with archive.open('xb') as f:f.write(previous);f.flush();os.fsync(f.fileno())
            if archive.read_bytes()!=previous:raise RuntimeError('STOP_STATE_HISTORY_VERIFY_FAILED')
        os.replace(temp,path)
        with path.open('rb') as f:committed=f.read()
        if committed!=payload:raise RuntimeError('STOP_STATE_COMMIT_VERIFY_FAILED')
        if archive is not None and archive.read_bytes()!=previous:raise RuntimeError('STOP_STATE_HISTORY_VERIFY_FAILED')

def publish_json(path,data):atomic_json(path,data,create_only=True)

def init_root(root):
    root=check_path(root,True)
    header={'schema':SCHEMA,'canonical_root':str(root),'input_binding_sha256':digest(P/'INPUT_BINDING.json'),'architecture_sha256':'064babbdd9ef00b8568f3bcbdb982a48c0ff15a65990c2fce930052dd84fa957','code_hashes':{n:digest(P/n) for n in ['windows_job_control_v6.py','windows_process_tree_v6.py']}}
    path=root/'.ops/r.json'
    with raw_lock(state_lock_path(root/'initialize')):
        if path.exists():
            if read_json(path)!=header:raise RuntimeError('STOP_OPERATIONAL_SCHEMA_OR_CODE_IDENTITY')
        else:publish_json(path,header)
    return root

def journal_path(root,key):return Path(root)/'.ops/j'/job_digest(key)

def inspect_legacy(root):
    findings=[]
    for v in (2,3,4):
        base=Path(root)/f'operations_v{v}'
        if base.exists():
            for p in base.rglob('*.json'):
                check_path(p)
                try:d=read_json(p)
                except (ValueError,OSError) as exc:raise RuntimeError('STOP_LEGACY_JOURNAL_UNVERIFIED') from exc
                findings.append({'path':str(p),'sha256':digest(p),'status':d.get('status')})
    # No automatic migration/reclassification of old process-tree evidence.
    if findings:raise RuntimeError('STOP_LEGACY_JOURNAL_REVIEW_REQUIRED '+json.dumps(findings,ensure_ascii=False))
    return findings

def _held(path):
    if not Path(path).is_file():return False
    try:
        with raw_lock(path,False):return False
    except LockBusy:return True

def ensure_recovery_safe(previous,journal,completed):
    for p in Path(journal).glob('c/*/s.json'):
        child=read_json(p)
        if child.get('status')=='EXITED' and child.get('tree',{}).get('active_processes')==0 and child.get('termination',{}).get('state')=='TERMINATED':continue
        state=process_state(child.get('child_identity'))
        if state['state']=='ALIVE':raise RuntimeError('STOP_ACTIVE_CHILD_PROCESS')
        if state['state']!='TERMINATED':raise RuntimeError('STOP_CHILD_STATE_UNVERIFIED')
        raise RuntimeError('STOP_CHILD_TREE_UNVERIFIED')
    if previous and previous.get('status') in ('RUNNING','RESERVED'):
        state=process_state(previous.get('owner',{}).get('process'))
        if state['state']=='ALIVE':raise RuntimeError('STOP_OWNER_STILL_RUNNING')
        if state['state']!='TERMINATED':raise RuntimeError('STOP_OWNER_STATE_UNVERIFIED')

def ensure_no_abandoned_children(root):
    inspect_legacy(root)
    for path in (Path(root)/'.ops/j').glob('*/c/*/s.json'):
        child=read_json(path)
        if child.get('status')=='EXITED' and child.get('tree',{}).get('active_processes')==0 and child.get('termination',{}).get('state')=='TERMINATED':continue
        state_path=path.parents[2]/'s.json'
        state=read_json(state_path) if state_path.exists() else {}
        slot=state.get('slot',{}).get('path')
        healthy=process_state(child.get('parent_identity'))['state']=='ALIVE' and state.get('status')=='RUNNING' and slot and Path(slot).is_relative_to(Path(root)/'locks') and _held(slot)
        if healthy:continue
        if process_state(child.get('child_identity'))['state']=='ALIVE':raise RuntimeError('STOP_ACTIVE_CHILD_PROCESS')
        raise RuntimeError('STOP_CHILD_TREE_UNVERIFIED')

@contextmanager
def admission(root):
    with raw_lock(Path(root)/'.ops/a.lock'):
        ensure_no_abandoned_children(root)
        yield

def _take_slot(root):
    for i in range(WORKERS):
        lease=ByteLease(Path(root)/'locks'/f'worker{i}.lock',Path(root)/'.ops/o',{'kind':'worker','slot':i})
        try:return lease.acquire()
        except LockBusy:continue
    raise RuntimeError('STOP_CONCURRENCY_CAP')

@contextmanager
def worker_slot(root):
    init_root(root)
    with admission(root):lease=_take_slot(root)
    try:yield lease
    finally:lease.release()

_launch_context=threading.local()

def execute_job(root,key,action,completed):
    root=Path(root)
    if root==P:require_resume_approval(P)
    root=init_root(root);journal=journal_path(root,key);state=journal/'s.json'
    with ByteLease(root/'locks/jobs'/(job_digest(key)+'.lock'),root/'.ops/o',{'kind':'job','key':key}) as job:
        keypath=journal/'k.json'
        identity={'key':key,'sha256':job_digest(key),'canonical_root':str(root),'schema':SCHEMA}
        if keypath.exists():
            if read_json(keypath)!=identity:raise RuntimeError('STOP_METADATA_IDENTITY_COLLISION')
        else:publish_json(keypath,identity)
        previous=read_json(state) if state.exists() else None
        if previous and previous.get('key')!=key:raise RuntimeError('STOP_JOB_KEY_COLLISION')
        cached=completed();ensure_recovery_safe(previous,journal,cached is not None)
        if cached is not None:
            atomic_json(state,{'status':'COMPLETE_REUSED','key':key,'owner':job.owner,'at':now()},journal/'h');return cached
        if previous and previous.get('status') in ('COMPLETE','COMPLETE_REUSED'):raise RuntimeError('STOP_COMPLETED_OUTPUT_PROOF_MISSING')
        slot=None
        try:
            with admission(root):
                slot=_take_slot(root)
                atomic_json(state,{'status':'RUNNING','key':key,'owner':job.owner,'slot':slot.owner,'at':now()},journal/'h')
            old=getattr(_launch_context,'context',None);_launch_context.context=(root,journal,key)
            try:result=action()
            finally:_launch_context.context=old
            if completed() is None:raise RuntimeError('STOP_JOB_COMPLETION_PROOF_MISSING')
            ensure_recovery_safe(None,journal,True)
            atomic_json(state,{'status':'COMPLETE','key':key,'owner':job.owner,'at':now()},journal/'h')
            return result
        except BaseException as exc:
            try:atomic_json(state,{'status':'FAILED','key':key,'owner':job.owner,'error':str(exc),'error_type':type(exc).__name__,'at':now()},journal/'h')
            except BaseException as secondary:raise RuntimeError('STOP_STATE_AND_ERROR_RECORD_FAILED '+repr(exc)+' SECONDARY '+repr(secondary)) from exc
            raise
        finally:
            # OS slot release is not permission to reuse: admission rechecks
            # every incomplete tree and blocks globally while it is unverified.
            if slot is not None:slot.release()

def tracked_run(args,*,timeout=None,**kwargs):
    context=getattr(_launch_context,'context',None)
    if context is None:raise RuntimeError('STOP_CHILD_JOURNAL_REQUIRED')
    root,journal,key=context
    if root.is_relative_to(REPAIR/'t'):
        import sys
        if Path(args[0]).resolve()!=Path(sys.executable).resolve():raise RuntimeError('STOP_TEST_SCIENTIFIC_CHILD_FORBIDDEN')
    else:require_resume_approval(P)
    from windows_process_tree_v6 import contained_run
    return contained_run(args,timeout=timeout,root=root,journal=journal,ops=__import__(__name__),**kwargs)

def execute_aux(args,*,cwd,env,stdout,stderr,timeout=None):
    import subprocess
    require_resume_approval(P)
    key={'area':'TUNING','stage':'AUX','output_root':str(P).casefold(),'cwd':str(Path(cwd).resolve()),'argv':list(args)}
    record=journal_path(P,key)/'a.json'
    contract={'argv':list(args),'cwd':str(cwd),'environment':env,'timeout':timeout}
    def completed():
        if not record.exists():return None
        d=read_json(record)
        if d['contract']!=contract:raise RuntimeError('STOP_AUX_CONTRACT_CHANGED')
        for n,h in d['output_hashes'].items():
            if digest(n)!=h:raise RuntimeError('STOP_AUX_OUTPUT_CHANGED')
        return subprocess.CompletedProcess(args,d['returncode'])
    def action():
        result=tracked_run(args,cwd=cwd,env=env,stdout=stdout,stderr=stderr,timeout=timeout)
        stdout.flush();stderr.flush()
        publish_json(record,{'contract':contract,'returncode':result.returncode,'output_hashes':{str(stdout.name):digest(stdout.name),str(stderr.name):digest(stderr.name)}})
        return result
    return execute_job(P,key,action,completed)

def write_status(root,data):atomic_json(Path(root)/'.ops/s.json',data,Path(root)/'.ops/h')

class ByteLease:
    """Never read/write a lock byte before acquiring it. Existing locks survive."""
    def __init__(self,path,owner_root,purpose):
        self.path=check_path(path,True);self.owner_root=check_path(owner_root,True);self.purpose=purpose
        self.owner_path=self.owner_root/(hashlib.sha256(str(self.path).casefold().encode('utf8')).hexdigest()+'.json')
        self.file=None;self.token=None;self.thread=None;self.pid=None
    def acquire(self):
        if self.file is not None:raise RuntimeError('STOP_LOCK_DOUBLE_ACQUIRE')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(str(self.path),os.O_RDWR|os.O_CREAT|os.O_BINARY,0o600)
        f=os.fdopen(fd,'r+b',buffering=0)
        try:
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:
                if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):raise
                try:owner=read_json(self.owner_path)
                except (OSError,ValueError):owner=None
                raise LockBusy(self.path,owner) from exc
        except BaseException:f.close();raise
        self.file=f;self.token=uuid.uuid4().hex;self.thread=threading.get_ident();self.pid=os.getpid()
        try:
            # Locking beyond EOF is valid on Windows. Initialize empty files only
            # after the lock succeeds; no race with another owner's locked byte.
            if os.fstat(f.fileno()).st_size==0:f.seek(0);f.write(b'0');os.fsync(f.fileno())
            self.owner={'status':'OWNED','token':self.token,'process':process_identity(),'thread_id':self.thread,'path':str(self.path),'purpose':self.purpose,'acquired_at':now()}
            if self.owner['process'].get('query_status')!='OBSERVED':raise RuntimeError('STOP_OWNER_IDENTITY_UNVERIFIED')
            atomic_json(self.owner_path,self.owner,self.owner_root/'h')
            return self
        except BaseException:
            try:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            finally:f.close();self.file=None
            raise
    def release(self):
        if self.file is None:return
        if os.getpid()!=self.pid or threading.get_ident()!=self.thread:raise RuntimeError('STOP_LOCK_RELEASE_NOT_OWNER')
        f=self.file
        try:
            current=read_json(self.owner_path)
            if current.get('token')!=self.token:raise RuntimeError('STOP_LOCK_OWNER_METADATA_CHANGED')
            atomic_json(self.owner_path,{**self.owner,'status':'RELEASED','released_at':now()},self.owner_root/'h')
        finally:
            try:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            finally:f.close();self.file=None
    def __enter__(self):return self.acquire()
    def __exit__(self,*exc):self.release()


def job_digest(key):return hashlib.sha256(json.dumps(key,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()

def require_resume_approval(root,startup=False):
    """No approval is created by the repair. Future explicit approval binds v6."""
    root=Path(root);p=root/'G1_LOCK_V6_RESUME_APPROVAL.json'
    if not p.is_file():raise RuntimeError('STOP_G1_RESUME_APPROVAL_REQUIRED')
    approval=read_json(p)
    if approval.get('approved_by')!='USER' or approval.get('scope')!='G1_TUNING_RESUME':raise RuntimeError('STOP_G1_RESUME_APPROVAL_REQUIRED')
    manifest=root/'lock_repair_v6/G1_LOCK_REPAIR_RECORD.json'
    if not manifest.is_file() or digest(manifest)!=approval.get('repair_record_sha256'):raise RuntimeError('STOP_G1_RESUME_APPROVAL_HASH_MISMATCH')
    record=read_json(manifest)
    if record.get('status')!='READY_FOR_G1_TUNING_RESUME_APPROVAL':raise RuntimeError('STOP_G1_REPAIR_NOT_VALIDATED')
    for name,h in record['operational_code_hashes'].items():
        if digest(root/name)!=h:raise RuntimeError('STOP_G1_OPERATIONAL_CODE_IDENTITY')
    stops={str(p.relative_to(root)):digest(p) for p in root.glob('STOP_*.json')}
    if stops!=approval.get('reviewed_stop_hashes'):raise RuntimeError('STOP_G1_UNREVIEWED_FAILURE')
    if digest(root/'EXECUTION_STARTED.json')!=approval.get('previous_execution_started_sha256'):raise RuntimeError('STOP_G1_RESUME_ATTEMPT_IDENTITY')
    if startup and ((root/'encoding').exists() or (root/'measurement').exists()):raise RuntimeError('STOP_RESUME_REQUIRES_BATCH_INVENTORY')
    if not startup:
        start=root/'G1_RESUME_START_v6.json'
        if not start.is_file() or read_json(start).get('resume_approval_sha256')!=digest(p):raise RuntimeError('STOP_G1_RESUME_CONTROLLER_REQUIRED')
    if (root/'ANALYSIS_STARTED.json').exists():raise RuntimeError('STOP_G1_ANALYSIS_ALREADY_STARTED')
    return approval
