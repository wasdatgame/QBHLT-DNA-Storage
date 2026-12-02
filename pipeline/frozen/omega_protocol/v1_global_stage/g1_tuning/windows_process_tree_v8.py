"""Windows suspended launch + Job Object supervision. No scientific policy."""
import ctypes,os,sys,time,math,subprocess,msvcrt,_winapi,uuid
from ctypes import wintypes
from pathlib import Path
K=ctypes.WinDLL('kernel32',use_last_error=True)
for name,args,ret in [
 ('CreateJobObjectW',[ctypes.c_void_p,wintypes.LPCWSTR],wintypes.HANDLE),
 ('AssignProcessToJobObject',[wintypes.HANDLE,wintypes.HANDLE],wintypes.BOOL),
 ('QueryInformationJobObject',[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p],wintypes.BOOL),
 ('IsProcessInJob',[wintypes.HANDLE,wintypes.HANDLE,ctypes.POINTER(wintypes.BOOL)],wintypes.BOOL),
 ('ResumeThread',[wintypes.HANDLE],wintypes.DWORD),
 ('CloseHandle',[wintypes.HANDLE],wintypes.BOOL)]:
    fn=getattr(K,name);fn.argtypes=args;fn.restype=ret

class Accounting(ctypes.Structure):
    _fields_=[('TotalUserTime',ctypes.c_longlong),('TotalKernelTime',ctypes.c_longlong),('ThisPeriodTotalUserTime',ctypes.c_longlong),('ThisPeriodTotalKernelTime',ctypes.c_longlong),('TotalPageFaultCount',wintypes.DWORD),('TotalProcesses',wintypes.DWORD),('ActiveProcesses',wintypes.DWORD),('TotalTerminatedProcesses',wintypes.DWORD)]

def tree_state(job):
    value=Accounting()
    if not K.QueryInformationJobObject(job,1,ctypes.byref(value),ctypes.sizeof(value),None):raise RuntimeError('STOP_JOB_OBJECT_QUERY_FAILED '+str(ctypes.get_last_error()))
    return {'active_processes':int(value.ActiveProcesses),'total_processes':int(value.TotalProcesses),'evidence':'JobObjectBasicAccountingInformation','breakaway_enabled':False}

def assign(job,process):
    if not K.AssignProcessToJobObject(job,process):raise RuntimeError('STOP_JOB_OBJECT_ASSIGN_FAILED '+str(ctypes.get_last_error()))
    member=wintypes.BOOL()
    if not K.IsProcessInJob(process,job,ctypes.byref(member)) or not member.value:raise RuntimeError('STOP_JOB_MEMBERSHIP_UNVERIFIED')

def create_suspended(args,cwd=None,env=None,stdout=None,stderr=None):
    """Mirror CPython's list2cmdline/handle whitelist, retain primary thread."""
    si=subprocess.STARTUPINFO();duplicates=[];owned=[]
    def duplicate(stream,std,mode):
        if stream is None:
            handle=_winapi.GetStdHandle(std)
            if handle in (None,0,-1):
                file=open(os.devnull,mode);owned.append(file);handle=msvcrt.get_osfhandle(file.fileno())
        else:handle=msvcrt.get_osfhandle(stream.fileno())
        dup=_winapi.DuplicateHandle(_winapi.GetCurrentProcess(),handle,_winapi.GetCurrentProcess(),0,True,_winapi.DUPLICATE_SAME_ACCESS)
        duplicates.append(dup);return dup
    try:
        si.hStdInput=duplicate(None,_winapi.STD_INPUT_HANDLE,'rb')
        si.hStdOutput=duplicate(stdout,_winapi.STD_OUTPUT_HANDLE,'wb')
        si.hStdError=duplicate(stderr,_winapi.STD_ERROR_HANDLE,'wb')
        si.dwFlags|=_winapi.STARTF_USESTDHANDLES
        si.lpAttributeList={'handle_list':duplicates}
        command=subprocess.list2cmdline([os.fspath(x) for x in args])
        sys.audit('g1.native.create_suspended',args,cwd,env)
        return _winapi.CreateProcess(None,command,None,None,True,0x4,env,os.fspath(cwd) if cwd is not None else None,si)
    finally:
        for h in duplicates:_winapi.CloseHandle(h)
        for f in owned:f.close()

def contained_run(args,*,timeout,root,journal,ops,cwd=None,env=None,stdout=None,stderr=None):
    root=Path(root);journal=Path(journal);hp=ht=job=None;resumed=False;identity=None;path=None;intent=None
    started=None
    try:
        with ops.admission(root,phase='child_registration'):
            childdir=ops.mkdir(journal/'c')
            number=ops._reserve(childdir,{'kind':'child'})
            directory=ops.mkdir(childdir/f'{number:016x}');path=directory/'s.json'
            name='Local\\G1_'+uuid.uuid4().hex
            intent={'status':'LAUNCH_INTENT','child_id':number,'parent_identity':ops.process_identity(),'child_identity':None,'job_object_name':name,'argv':list(args),'cwd':str(cwd) if cwd is not None else None,'timeout':timeout,'at':ops.now()}
            ops.atomic_json(path,intent,directory/'h')
            ctypes.set_last_error(0);job=K.CreateJobObjectW(None,name);last=ctypes.get_last_error()
            if not job or last==183:raise RuntimeError('STOP_JOB_OBJECT_CREATE_FAILED '+str(last))
            # A fresh Job Object has no BREAKAWAY flags; no kill-on-close policy.
            hp,ht,pid,tid=create_suspended(args,cwd,env,stdout,stderr)
            assign(job,hp)
            identity=ops.process_identity(pid)
            if identity.get('query_status')!='OBSERVED':raise RuntimeError('STOP_CHILD_IDENTITY_UNVERIFIED')
            active={**intent,'status':'ACTIVE','child_identity':identity,'registered_before_resume':True,'tree':tree_state(job)}
            ops.atomic_json(path,active,directory/'h')
            if K.ResumeThread(ht)!=1:raise RuntimeError('STOP_CHILD_RESUME_FAILED '+str(ctypes.get_last_error()))
            resumed=True;started=time.monotonic()
        _winapi.CloseHandle(ht);ht=None
        duration=0xffffffff if timeout is None else max(0,min(0xfffffffe,math.ceil(timeout*1000)))
        wait=_winapi.WaitForSingleObject(hp,duration)
        timed_out=wait==258
        if timed_out:
            # Preserve former subprocess.run timeout: terminate direct process.
            _winapi.TerminateProcess(hp,1);_winapi.WaitForSingleObject(hp,0xffffffff)
        elif wait!=0:raise RuntimeError('STOP_CHILD_WAIT_UNVERIFIED '+str(wait))
        rc=_winapi.GetExitCodeProcess(hp);termination=ops.process_state(identity)
        if termination['state']!='TERMINATED':raise RuntimeError('STOP_CHILD_TERMINATION_UNVERIFIED')
        tree=tree_state(job)
        record={**active,'status':'EXITED' if tree['active_processes']==0 else 'TREE_PENDING','termination':termination,'tree':tree,'returncode':rc,'watchdog_timeout':timed_out,'wait_elapsed':time.monotonic()-started}
        ops.atomic_json(path,record,directory/'h')
        if tree['active_processes']!=0:raise RuntimeError('STOP_CHILD_TREE_ACTIVE')
        if timed_out:raise subprocess.TimeoutExpired(args,timeout)
        return subprocess.CompletedProcess(args,rc)
    except BaseException as exc:
        # A not-yet-resumed process has never executed user/native code. Reap it
        # if registration fails; never kill an already running orphan here.
        if hp is not None and not resumed:
            _winapi.TerminateProcess(hp,1);_winapi.WaitForSingleObject(hp,0xffffffff)
        if path is not None:
            try:
                failure={**intent,'status':'LAUNCH_ERROR','child_identity':identity,'resumed':resumed,'error':repr(exc),'tree':tree_state(job) if job else None,'at':ops.now()}
                ops.atomic_json(path.parent/'e.json',failure,path.parent/'h')
            except BaseException as secondary:raise RuntimeError('STOP_CHILD_AND_ERROR_RECORD_FAILED '+repr(exc)+' SECONDARY '+repr(secondary)) from exc
        raise
    finally:
        if ht is not None:_winapi.CloseHandle(ht)
        if hp is not None:_winapi.CloseHandle(hp)
        if job:K.CloseHandle(job)
