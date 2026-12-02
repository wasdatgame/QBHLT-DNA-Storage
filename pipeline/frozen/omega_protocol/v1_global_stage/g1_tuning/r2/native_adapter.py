"""Small process-lifetime adapter around the verified suspended-launch helper."""
from protection import *
import ctypes,sys,time,subprocess,_winapi,threading
from ctypes import wintypes as W
sys.path.insert(0,str(P))
import windows_process_tree_v8 as tree
from windows_job_control_v8 import process_identity
K=tree.K
class Limits(ctypes.Structure):
    _fields_=[('PerProcessUserTimeLimit',ctypes.c_longlong),('PerJobUserTimeLimit',ctypes.c_longlong),('LimitFlags',W.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),('ActiveProcessLimit',W.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',W.DWORD),('SchedulingClass',W.DWORD)]
class IOCounters(ctypes.Structure):
    _fields_=[(n,ctypes.c_ulonglong) for n in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class Extended(ctypes.Structure):
    _fields_=[('BasicLimitInformation',Limits),('IoInfo',IOCounters),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
K.SetInformationJobObject.argtypes=[W.HANDLE,ctypes.c_int,ctypes.c_void_p,W.DWORD];K.SetInformationJobObject.restype=W.BOOL
K.TerminateJobObject.argtypes=[W.HANDLE,W.UINT];K.TerminateJobObject.restype=W.BOOL
DEADLINE=datetime.datetime(2026,11,18,23,59,tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
SLOTS=threading.BoundedSemaphore(4)
def check_deadline():need(datetime.datetime.now(DEADLINE.tzinfo)<DEADLINE,'G1_NOT_EVALUATED_OPERATIONAL')
def run(args,*,cwd,env,stdout,stderr,timeout=None,emit=lambda **k:None):
    cwd=safe(cwd);check_deadline();job=hp=ht=None;identity=None
    for name in ('TEMP','TMP','TMPDIR','PREREQ_DIAGNOSTIC','GLOBAL_STAGE_DEFF_STATE_DIR'):
        if name in env:
            x=env[name]
            if x.startswith('/cygdrive/'):x=x[10]+':/'+x[12:]
            q=safe(x);need(q.is_relative_to(cwd),'STOP_NATIVE_OUTPUT_ENV_ESCAPE '+name)
    with SLOTS:
        try:
            job=K.CreateJobObjectW(None,None);need(bool(job),'STOP_JOB_OBJECT_CREATE_FAILED')
            limit=Extended();limit.BasicLimitInformation.LimitFlags=0x2000
            need(K.SetInformationJobObject(job,9,ctypes.byref(limit),ctypes.sizeof(limit)),'STOP_JOB_KILL_ON_CLOSE_SETUP')
            check=Extended();need(K.QueryInformationJobObject(job,9,ctypes.byref(check),ctypes.sizeof(check),None),'STOP_JOB_LIMIT_QUERY')
            need(check.BasicLimitInformation.LimitFlags==0x2000,'STOP_JOB_LIMIT_UNVERIFIED')
            hp,ht,pid,tid=tree.create_suspended(args,cwd,env,stdout,stderr)
            tree.assign(job,hp);identity=process_identity(pid)
            need(identity.get('query_status')=='OBSERVED','STOP_CHILD_IDENTITY_UNVERIFIED')
            emit(event='CHILD_REGISTERED_SUSPENDED',identity=identity,argv=args,cwd=str(cwd),timeout=timeout,kill_on_close=True)
            need(K.ResumeThread(ht)==1,'STOP_CHILD_RESUME_FAILED');_winapi.CloseHandle(ht);ht=None
            started=time.monotonic();expired=False
            while _winapi.WaitForSingleObject(hp,200)==258:
                check_deadline()
                if timeout is not None and time.monotonic()-started>=timeout:expired=True;break
            if expired:
                need(K.TerminateJobObject(job,1),'STOP_TREE_TERMINATION_FAILED');_winapi.WaitForSingleObject(hp,10000)
            need(_winapi.WaitForSingleObject(hp,0)==0,'STOP_CHILD_WAIT_UNVERIFIED')
            rc=_winapi.GetExitCodeProcess(hp)
            end=time.monotonic()+5
            while tree.tree_state(job)['active_processes'] and time.monotonic()<end:time.sleep(.05)
            state=tree.tree_state(job);need(state['active_processes']==0,'STOP_CHILD_TREE_ACTIVE')
            stdout.flush();stderr.flush()
            emit(event='CHILD_EXITED',identity=identity,returncode=rc,tree=state,watchdog_timeout=expired)
            if expired:raise subprocess.TimeoutExpired(args,timeout)
            return subprocess.CompletedProcess(args,rc)
        except BaseException as exc:
            if job:
                need(K.TerminateJobObject(job,1),'STOP_TREE_TERMINATION_FAILED')
                if hp:_winapi.WaitForSingleObject(hp,10000)
                end=time.monotonic()+5
                while tree.tree_state(job)['active_processes'] and time.monotonic()<end:time.sleep(.05)
                need(tree.tree_state(job)['active_processes']==0,'STOP_CHILD_TREE_UNVERIFIED')
            emit(event='CHILD_ABORTED',identity=identity,error=str(exc),tree_empty=True)
            raise
        finally:
            if ht:_winapi.CloseHandle(ht)
            if hp:_winapi.CloseHandle(hp)
            if job:K.CloseHandle(job)
