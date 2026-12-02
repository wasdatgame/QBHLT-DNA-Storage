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

def ensure_recovery_safe(previous,journal,completed):
    # An unlocked parent job is not proof that its child process/tree exited.
    # Check children first so an orphan is explicitly identified even if the
    # parent's process object can no longer be queried.
    children=Path(journal)/'children'
    records=[read_json(p) for p in sorted(children.glob('*.json'))] if children.exists() else []
    for child in records:
        if child.get('status')=='EXITED' and child.get('termination',{}).get('state')=='TERMINATED':continue
        state=process_state(child.get('child_identity'))
        if state['state']=='ALIVE':raise RuntimeError('STOP_ACTIVE_CHILD_PROCESS')
        if state['state']!='TERMINATED':raise RuntimeError('STOP_CHILD_STATE_UNVERIFIED')
        # Direct-child termination is not evidence for every descendant. No
        # automatic retry of an abandoned scientific child/tree is authorized.
        raise RuntimeError('STOP_CHILD_TREE_UNVERIFIED')
    if previous and previous.get('status')=='RUNNING':
        owner=process_state(previous.get('owner',{}).get('process'))
        if owner['state']=='ALIVE':raise RuntimeError('STOP_OWNER_STILL_RUNNING')
        if owner['state']!='TERMINATED':raise RuntimeError('STOP_OWNER_STATE_UNVERIFIED')
    if records and not completed:
        raise RuntimeError('STOP_CHILD_TREE_UNVERIFIED')

def ensure_no_abandoned_children(root):
    """An orphan must not become an uncounted fifth scientific worker."""
    root=Path(root).resolve()
    for path in (root/'operations_v4/jobs').glob('*/children/*.json'):
        child=read_json(path)
        if child.get('status')=='EXITED' and child.get('termination',{}).get('state')=='TERMINATED':continue
        state_path=path.parent.parent/'state.json'
        state=read_json(state_path) if state_path.exists() else {}
        parent=process_state(child.get('parent_identity'))
        held=False
        slot=Path(state.get('slot',{}).get('path',root/'MISSING')).resolve()
        if parent['state']=='ALIVE' and state.get('status')=='RUNNING' and slot.is_relative_to(root/'locks') and slot.is_file():
            with slot.open('r+b',buffering=0) as f:
                f.seek(0)
                try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                except OSError as exc:
                    if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):raise
                    held=True
                else:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        if held:continue
        result=process_state(child.get('child_identity'))
        if result['state']=='ALIVE':raise RuntimeError('STOP_ACTIVE_CHILD_PROCESS')
        if result['state']!='TERMINATED':raise RuntimeError('STOP_CHILD_STATE_UNVERIFIED')
        raise RuntimeError('STOP_CHILD_TREE_UNVERIFIED')

_launch_context=threading.local()
def tracked_run(args,*,timeout=None,**kwargs):
    """Same Popen arguments/environment and wait behavior, plus durable intent.
    No child is launched until an intent exists. Parent death during the PID
    registration window leaves an unknown intent, which blocks retry.
    """
    import subprocess
    journal=getattr(_launch_context,'journal',None)
    if journal is None:raise RuntimeError('STOP_CHILD_JOURNAL_REQUIRED')
    children=Path(journal)/'children';children.mkdir(parents=True,exist_ok=True)
    path=children/(uuid.uuid4().hex+'.json')
    intent={'status':'LAUNCH_INTENT','argv':list(args),'cwd':str(kwargs.get('cwd','')),'parent_identity':process_identity(),'created_at':now(),'child_identity':None}
    atomic_json(path,intent,children/'history')
    process=subprocess.Popen(args,**kwargs)
    identity=process_identity(process.pid)
    atomic_json(path,{**intent,'status':'ACTIVE','child_identity':identity},children/'history')
    try:
        try:rc=process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill();process.wait()
            atomic_json(path,{**intent,'status':'EXITED','child_identity':identity,'termination':process_state(identity),'returncode':process.returncode,'watchdog_timeout':True},children/'history')
            raise
        termination=process_state(identity)
        if termination['state']!='TERMINATED':raise RuntimeError('STOP_CHILD_TERMINATION_UNVERIFIED')
        atomic_json(path,{**intent,'status':'EXITED','child_identity':identity,'termination':termination,'returncode':rc},children/'history')
        return subprocess.CompletedProcess(args,rc)
    finally:
        # Popen's handle remains valid until termination observation above.
        # No assumption is made that querying an exited process later succeeds.
        if process.poll() is not None:
            process.__exit__(None,None,None)


STATE_LOCK_TIMEOUT_SECONDS=30.0
STATE_LOCK_ROOT=Path(__file__).resolve().parent/'lock_repair_v4/state_access_locks'

def state_lock_path(path):
    canonical=str(Path(path).resolve()).casefold()
    return STATE_LOCK_ROOT/(hashlib.sha256(canonical.encode('utf8')).hexdigest()+'.lock')

@contextmanager
def state_access(path):
    """One OS mutex per JSON path, shared by readers and writers.

    Deliberately independent of ByteLease: ownership JSON uses this primitive
    too, so using ByteLease here would recursively acquire metadata locks.
    These persistent lock files are never replaced, deleted, or read unlocked.
    """
    import time
    lock=state_lock_path(path);lock.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(str(lock),os.O_RDWR|os.O_CREAT|os.O_BINARY,0o600)
    f=os.fdopen(fd,'r+b',buffering=0);owned=False
    deadline=time.monotonic()+STATE_LOCK_TIMEOUT_SECONDS
    try:
        while True:
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);owned=True;break
            except OSError as exc:
                if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):raise
                if time.monotonic()>=deadline:raise RuntimeError('STOP_STATE_ACCESS_LOCK_TIMEOUT '+str(path)) from exc
                time.sleep(.005)
        yield
    finally:
        try:
            if owned:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        finally:f.close()

def read_json(path):
    with state_access(path):
        # The file handle closes before state_access releases the OS mutex.
        with Path(path).open('r',encoding='utf-8-sig') as f:return json.load(f)

def atomic_json(path,data,history=None,*,create_only=False):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with state_access(path):
        if create_only and path.exists():raise FileExistsError(str(path))
        token=uuid.uuid4().hex
        payload=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf8')
        # Serialize/validate before touching any existing record.
        json.loads(payload)
        temp=path.with_name(path.name+'.'+token+'.tmp')
        with temp.open('xb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
        archived=None;previous=None
        if history is not None and path.exists():
            with path.open('rb') as f:previous=f.read()
            json.loads(previous.decode('utf-8-sig'))
            hist=Path(history);hist.mkdir(parents=True,exist_ok=True)
            archived=hist/(token+'.json')
            with archived.open('xb') as f:f.write(previous);f.flush();os.fsync(f.fileno())
            if archived.read_bytes()!=previous:raise RuntimeError('STOP_STATE_HISTORY_VERIFY_FAILED')
        # No destination reader owned by this protocol can be open here.
        # On failure retain old current, immutable archive, and complete temp.
        os.replace(temp,path)
        with path.open('rb') as f:committed=f.read()
        if committed!=payload:raise RuntimeError('STOP_STATE_COMMIT_VERIFY_FAILED')
        json.loads(committed)
        if archived is not None and archived.read_bytes()!=previous:raise RuntimeError('STOP_STATE_HISTORY_VERIFY_FAILED')

def publish_json(path,data):
    """Existing create-once output policy, with closed atomic publication."""
    atomic_json(path,data,create_only=True)


class ByteLease:
    """Never read/write a lock byte before acquiring it. Existing locks survive."""
    def __init__(self,path,owner_root,purpose):
        self.path=Path(path).resolve();self.owner_root=Path(owner_root).resolve();self.purpose=purpose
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
            atomic_json(self.owner_path,self.owner,self.owner_root/'history')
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
            atomic_json(self.owner_path,{**self.owner,'status':'RELEASED','released_at':now()},self.owner_root/'history')
        finally:
            try:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            finally:f.close();self.file=None
    def __enter__(self):return self.acquire()
    def __exit__(self,*exc):self.release()

@contextmanager
def worker_slot(root):
    root=Path(root);chosen=None
    ensure_no_abandoned_children(root)
    for i in range(WORKERS):
        lease=ByteLease(root/'locks'/f'worker{i}.lock',root/'operations_v4/owners',{'kind':'worker','slot':i})
        try:lease.acquire();chosen=lease;break
        except LockBusy:continue
    if chosen is None:raise RuntimeError('STOP_CONCURRENCY_CAP')
    try:yield chosen
    finally:chosen.release()

def job_digest(key):return hashlib.sha256(json.dumps(key,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()
def execute_job(root,key,action,completed):
    """Serialized job, hash-verified reuse, durable state; no output deletion.
    `completed` validates the committed output and returns it, or None. An
    incomplete action may retry only if its own output policy permits it.
    """
    root=Path(root);identity=job_digest(key);journal=root/'operations_v4/jobs'/identity;state=journal/'state.json'
    with ByteLease(root/'locks/jobs'/(identity+'.lock'),root/'operations_v4/owners',{'kind':'job','key':key}) as job:
        previous=read_json(state) if state.exists() else None
        if previous and previous['key']!=key:raise RuntimeError('STOP_JOB_KEY_COLLISION')
        cached=completed()
        ensure_recovery_safe(previous,journal,cached is not None)
        if cached is not None:
            atomic_json(state,{'status':'COMPLETE_REUSED','key':key,'verified_at':now(),'owner':job.owner},journal/'history')
            return cached
        if previous and previous['status'] in ('COMPLETE','COMPLETE_REUSED'):raise RuntimeError('STOP_COMPLETED_OUTPUT_PROOF_MISSING')
        attempt=uuid.uuid4().hex
        try:
            with worker_slot(root) as slot:
                atomic_json(state,{'status':'RUNNING','key':key,'attempt':attempt,'owner':job.owner,'slot':slot.owner,'previous_status':previous.get('status') if previous else None,'at':now()},journal/'history')
                old_journal=getattr(_launch_context,'journal',None)
                _launch_context.journal=journal
                try:result=action()
                finally:_launch_context.journal=old_journal
                validated=completed()
                if validated is None:raise RuntimeError('STOP_JOB_COMPLETION_PROOF_MISSING')
                atomic_json(state,{'status':'COMPLETE','key':key,'attempt':attempt,'owner':job.owner,'at':now()},journal/'history')
                return result
        except BaseException as exc:
            atomic_json(state,{'status':'FAILED','key':key,'attempt':attempt,'error_type':type(exc).__name__,'error':str(exc),'owner':job.owner,'at':now(),'outputs_deleted':False},journal/'history')
            raise

def write_status(root,data):
    root=Path(root)
    atomic_json(root/'G1_TUNING_STATUS.json',data,root/'status_history')

def require_resume_approval(root,startup=False):
    """No approval is created by the repair. Future explicit approval binds v4."""
    root=Path(root);p=root/'G1_LOCK_V4_RESUME_APPROVAL.json'
    if not p.is_file():raise RuntimeError('STOP_G1_RESUME_APPROVAL_REQUIRED')
    approval=read_json(p)
    if approval.get('approved_by')!='USER' or approval.get('scope')!='G1_TUNING_RESUME':raise RuntimeError('STOP_G1_RESUME_APPROVAL_REQUIRED')
    manifest=root/'lock_repair_v4/G1_LOCK_REPAIR_RECORD.json'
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
        start=root/'G1_RESUME_START_v4.json'
        if not start.is_file() or read_json(start).get('resume_approval_sha256')!=digest(p):raise RuntimeError('STOP_G1_RESUME_CONTROLLER_REQUIRED')
    if (root/'ANALYSIS_STARTED.json').exists():raise RuntimeError('STOP_G1_ANALYSIS_ALREADY_STARTED')
    return approval
