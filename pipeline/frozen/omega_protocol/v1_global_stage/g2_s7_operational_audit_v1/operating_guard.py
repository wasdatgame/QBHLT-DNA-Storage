"""Windows filesystem accounting shared by launch-audit fixtures. No scientific code."""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import os
from pathlib import Path
from shutil import disk_usage
import stat
from threading import RLock
import time

K=C.WinDLL('kernel32',use_last_error=True)
class FileStandard(C.Structure):
    _fields_=[('allocation',C.c_longlong),('end',C.c_longlong),('links',W.DWORD),
              ('pending',C.c_ubyte),('directory',C.c_ubyte)]
K.CreateFileW.argtypes=(W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE)
K.CreateFileW.restype=W.HANDLE
K.GetFileInformationByHandleEx.argtypes=(W.HANDLE,C.c_int,C.c_void_p,W.DWORD)
K.GetFileInformationByHandleEx.restype=W.BOOL
K.CloseHandle.argtypes=(W.HANDLE,)
K.CloseHandle.restype=W.BOOL
class Memory(C.Structure):
    _fields_=[('length',W.DWORD),('pressure',W.DWORD)]+[(x,C.c_ulonglong) for x in
        ('total_phys','avail_phys','total_page','avail_page','total_virtual','avail_virtual','extended')]

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(ok,code,detail=''):
    if not ok:raise RuntimeError(code+(' '+str(detail) if detail else ''))
def no_reparse(p):
    s=p.lstat()
    verify(not(s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT),'STOP_DISK_REPARSE_POINT',p)
    return s
def ntfs_alloc(path):
    # Open without traversing a reparse point. Share read/write/delete with the owner.
    h=K.CreateFileW(str(path),0x80,7,None,3,0x00200000,None)
    if h==C.c_void_p(-1).value:raise C.WinError(C.get_last_error())
    try:
        data=FileStandard()
        if not K.GetFileInformationByHandleEx(h,1,C.byref(data),C.sizeof(data)):
            raise C.WinError(C.get_last_error())
        verify(not data.directory and data.links==1,'STOP_DISK_NONREGULAR_FILE',path)
        verify(not data.pending,'STOP_DISK_DELETE_PENDING',path)
        return data.allocation
    finally:K.CloseHandle(h)
def ram_available():
    m=Memory();m.length=C.sizeof(m)
    verify(K.GlobalMemoryStatusEx(C.byref(m)),'STOP_RAM_TELEMETRY_UNVERIFIED')
    return m.avail_phys

def verify_path(root,path,exists=True):
    root=Path(root);path=Path(path)
    verify(root.is_absolute() and path.is_relative_to(root),'STOP_OUTPUT_SCOPE',path)
    current=root
    no_reparse(current)
    for element in path.relative_to(root).parts:
        verify(element not in ('.','..'),'STOP_OUTPUT_SCOPE',path)
        current=current/element
        if current.exists() or exists:no_reparse(current)
    return path

def validate_stage_layout(root,outputs,logs,tmp,protected):
    root=Path(root)
    paths=[verify_path(root,x,False) for x in [*outputs,logs,tmp]]
    for i,a in enumerate(paths):
        for b in paths[i+1:]:
            verify(not(a.is_relative_to(b) or b.is_relative_to(a)),'STOP_OUTPUT_NAMESPACE_COLLISION',(a,b))
        for p in protected:
            verify(not(a.is_relative_to(p) or p.is_relative_to(a)),'STOP_PROTECTED_INPUT_OUTPUT_COLLISION',(a,p))

def scan(root, publications=(), *, settle=False, probe=ntfs_alloc, absent=lambda _:None):
    """Return NTFS AllocationSize by relative file. No unverified rename or delete is forgiven."""
    root=Path(root)
    no_reparse(root)
    map_out={Path(a):Path(b) for a,b in publications}
    attempts=1 if settle else 3
    unresolved={}
    for trial in range(attempts):
        result={}
        todo=[root]
        failed=None
        try:
            while todo:
                d=todo.pop()
                no_reparse(d)
                for p in sorted(d.iterdir()):
                    try:
                        s=no_reparse(p)
                        if stat.S_ISDIR(s.st_mode):
                            todo.append(p);continue
                        verify(stat.S_ISREG(s.st_mode),'STOP_DISK_NONREGULAR_FILE',p)
                        result[p.relative_to(root).as_posix()]=probe(p)
                    except FileNotFoundError:
                        failed=p
                        raise
            unresolved={a:b for a,b in unresolved.items() if a not in result and b not in result}
            if unresolved:
                verify(trial+1<attempts,'STOP_DISK_MONITOR_UNVERIFIED',str(unresolved))
                time.sleep(.012)
                continue
            return result
        except FileNotFoundError:
            path=failed if failed is not None else d
            rel=path.relative_to(root)
            successor=map_out.get(rel)
            if successor is None:
                absent(path)
                raise RuntimeError('STOP_DISK_DURABLE_WORK_FILE_MISSING '+str(path)) from None
            unresolved[rel.as_posix()]=successor.as_posix()
            destination=root/successor
            if not destination.is_file():
                absent(path)
                verify(trial+1<attempts,'STOP_DISK_MONITOR_UNVERIFIED',path)
            else:
                no_reparse(destination)
                absent(path)
                verify(trial+1<attempts,'STOP_DISK_MONITOR_UNVERIFIED',path)
            time.sleep(.012)
        except OSError as e:
            raise RuntimeError('STOP_DISK_MONITOR_UNVERIFIED '+str(e)) from e

class Capacity:
    def __init__(self,root,*,task_limit,emergency_floor,archive_buffer,retained_limit,ram_floor,per_worker_ram,
                 volume=None,memory=ram_available,pause=time.sleep,probe=ntfs_alloc,events=None):
        self.root=Path(root)
        self.task_limit=task_limit
        self.emergency=emergency_floor
        self.buffer=archive_buffer
        self.budget=retained_limit
        self.ram_floor=ram_floor
        self.per_worker_ram=per_worker_ram
        self.volume=volume or (lambda:disk_usage(self.root).free)
        self.memory=memory
        self.pause=pause
        self.probe=probe
        self.event=events or (lambda _name,_data:None)
        self.active={}
        self.closed={}
        self.lock=RLock()
    def _read(self,folder,publications=(),settle=False):
        verify_path(self.root,Path(folder))
        return scan(folder,publications,settle=settle,probe=self.probe,
                    absent=lambda p:self.event('SCAN_RECHECK',{'path':str(p)}))
    def _job(self,key,owned,observed):
        verify(observed<=self.task_limit,'STOP_DISK_JOB_TOTAL_ALLOCATION_EXCEEDED',(key,observed,self.task_limit))
        owned['usage']=observed
    def _capacity(self,new=0,minimum=0):
        retained=sum(sum(x['files'].values())+x.get('journal_bytes',0) for x in self.closed.values())
        active=sum(max(0,self.task_limit-c['usage']) for c in self.active.values())
        written=sum(x['usage'] for x in self.active.values())
        demand=active+new*self.task_limit+self.buffer
        free=self.volume()
        self.event('CAPACITY',dict(free=free,retained=retained,active_reserved_remaining=active,active_written=written,new_slots=new,
                                   archive_buffer=self.buffer,emergency_floor=self.emergency))
        verify(free>=max(minimum,self.emergency+demand),'STOP_DISK_PHYSICAL_HEADROOM',free)
        verify(self.budget is None or retained+written+demand<=self.budget,'STOP_DISK_ADMISSION_BUDGET',retained+written+demand)
    def reserve(self,key,folder,publications=(),*,idle_proven,phase_minimum=0):
        with self.lock:
            verify(key not in self.active and key not in self.closed and len(self.active)<4,'STOP_DUPLICATE_OR_WORKER_CAP',key)
            minimum=self.ram_floor+(len(self.active)+1)*self.per_worker_ram
            for step in range(3):
                room=self.memory()
                self.event('RAM_ADMISSION',dict(key=key,available=room,required=minimum,active=len(self.active),attempt=step))
                if room>=minimum:break
                verify(not self.active and idle_proven(),'STOP_PARALLEL_RAM_HEADROOM_ACTIVE_OR_UNVERIFIED',key)
                verify(step<2,'STOP_PARALLEL_RAM_HEADROOM',room)
                self.pause(.25)
            self._capacity(1,phase_minimum)
            self.active[key]=dict(root=Path(folder),publication=publications,usage=0,seen=set())
    def _durable_boundary(self,x,actual):
        allowed={Path(a).as_posix():Path(b).as_posix() for a,b in x['publication']}
        for name in x['seen']-set(actual):
            verify(allowed.get(name) in actual,'STOP_DISK_DURABLE_WORK_FILE_MISSING',x['root']/name)
        x['seen']=set(actual)

    def sample(self):
        with self.lock:
            verify(not self.active or self.memory()>=self.ram_floor,'STOP_RUNNING_RAM_HEADROOM')
            for key,x in self.active.items():
                found=self._read(x['root'],x['publication'])
                self._durable_boundary(x,found)
                self._job(key,x,sum(found.values()))
            self._capacity()
    def close(self,key,tree_empty,protected,extra_receipt_bytes=0):
        with self.lock:
            verify(tree_empty,'STOP_PROCESS_TREE_PENDING',key)
            x=self.active[key]
            final=self._read(x['root'],settle=True)
            self._durable_boundary(x,final)
            self._job(key,x,sum(final.values())+extra_receipt_bytes)
            verify(set(protected)==set(final),'STOP_FINAL_INVENTORY_MISMATCH',key)
            self.closed[key]=dict(root=x['root'],files=final,protected=dict(protected),journal_bytes=extra_receipt_bytes)
            del self.active[key]
            self.event('RESERVATION_RELEASED',dict(key=key,retained=sum(final.values()),active=len(self.active)))
    def reconcile(self,key,receipts):
        """Validate already committed file retention. Existing raw assets are never deleted here."""
        with self.lock:
            verify(not self.active,'STOP_RECONCILE_WHILE_WRITING')
            old=self.closed[key]
            actual=self._read(old['root'],settle=True)
            gone=set(old['protected'])-set(actual)
            verify(set(receipts)==gone,'STOP_DISK_DURABLE_WORK_FILE_MISSING',sorted(gone))
            verify(set(actual)<=set(old['protected']),'STOP_UNRECEIPTED_PROTECTED_OUTPUT')
            for name in gone:
                r=receipts[name]
                verify(r.get('approved') is True and r.get('expected_sha256')==old['protected'][name]
                       and r.get('key')==key and r.get('path')==name,'STOP_DELETION_RECEIPT_MISMATCH',name)
            protected={}
            for name in actual:
                verify(sha(old['root']/name)==old['protected'][name],'STOP_DISK_DURABLE_HASH_MISMATCH',name)
                protected[name]=old['protected'][name]
            previous=sum(old['files'].values())
            old.update(files=actual,protected=protected)
            self.event('INVENTORY_RECONCILED',dict(key=key,old_bytes=previous,new_bytes=sum(actual.values()),verified_releases=len(gone)))
