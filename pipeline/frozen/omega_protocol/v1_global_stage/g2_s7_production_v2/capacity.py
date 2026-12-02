"""Actual Windows assignment guard for the frozen Section 7 Controller."""
from frozen_inputs import *
from operating_guard import scan,ntfs_alloc,ram_available,no_reparse,verify_path
from shutil import disk_usage
from threading import Lock
import time

TASK=400_000_000
MAX_WORKERS=4
ADMISSION_FLOOR=22_600_000_000
EMERGENCY_FLOOR=20_000_000_000
ARCHIVE_ALLOWANCE=1_000_000_000
H15_GUIDE=330_000_000_000
H20_INCREMENT_GUIDE=58_000_000_000
RAM_FLOOR=3_000_000_000
RAM_SLOT=700_000_000

class Guard:
    def __init__(self,volume,log,*,free=None,memory=ram_available,allocator=ntfs_alloc,wait=time.sleep,snapshot=scan):
        self.volume=Path(volume)
        self.free=free or (lambda:disk_usage(self.volume).free)
        self.memory=memory
        self.log=log
        self.allocator=allocator
        self.snapshot=snapshot
        self.wait=wait
        self.active={}
        self.retained_total=0
        self.partial_total=0
        self.retained={}
        self.lock=Lock()

    def areas(self,root,publications=(),stable=False):
        return self.snapshot(root,publications,settle=stable,probe=self.allocator,
            absent=lambda p:self.log('MONITOR_RECHECK',{'relative_path':str(p)}))

    def recorded(self,key,root,files,receipts=(),partial=False):
        need(key not in self.retained,'STOP_DUPLICATE_RETAINED_KEY',key)
        actual=self.areas(root,stable=True)
        need(set(actual)==set(files),'STOP_DISK_DURABLE_WORK_FILE_MISSING',root)
        for f,h in files.items():bind(root/f,h)
        size=sum(actual.values())+sum(self.allocator(p) for p in receipts)
        self.retained[key]=size
        if partial:self.partial_total+=size
        else:self.retained_total+=size
        return size

    def check_volume(self,new=False):
        room=self.free()
        pending=sum(max(0,TASK-x['actual']) for x in self.active.values())
        line=ADMISSION_FLOOR if new else EMERGENCY_FLOOR+ARCHIVE_ALLOWANCE+pending
        self.log('CAPACITY',dict(free=room,threshold=line,active=len(self.active),
          charged_active_bytes=sum(x['actual'] for x in self.active.values()),remaining_active_reservations=pending,
          total_active_reservation=TASK*len(self.active),settled_bytes=self.retained_total,partial_bytes=self.partial_total))
        need(room>=line,'STOP_DISK_ADMISSION_BUDGET' if new else 'STOP_DISK_PHYSICAL_HEADROOM',room)
        return room

    def reserve(self,key,root,owned_receipts,*,idle,publications=()):
        with self.lock:
            need(key not in self.active and len(self.active)<MAX_WORKERS,'STOP_ACTIVE_LIMIT',key)
            self.check_volume(new=True)
            for attempt in range(3):
                free=self.memory()
                self.log('RAM',dict(available=free,required=RAM_FLOOR+(len(self.active)+1)*RAM_SLOT,retry=attempt))
                if free>=RAM_FLOOR+(len(self.active)+1)*RAM_SLOT:break
                need(not self.active and idle(),'STOP_PARALLEL_RAM_HEADROOM_ACTIVE_OR_UNVERIFIED')
                need(attempt<2,'STOP_PARALLEL_RAM_HEADROOM',free)
                self.wait(1)
            self.check_volume(new=True)
            self.active[key]=dict(root=root,actual=0,seen=set(),publications=tuple(publications),receipts=owned_receipts)
            self.log('RESERVED',dict(key=key,active=len(self.active),total=TASK*len(self.active)))

    def _account(self,key,*,final=False):
        item=self.active[key]
        observed=self.areas(item['root'],item['publications'],stable=final)
        publications=dict(item['publications'])
        for name in item['seen']-set(observed):
            need(publications.get(name) in observed,'STOP_DISK_DURABLE_WORK_FILE_MISSING',item['root']/name)
        extra=0
        # Owner-supplied supervisor receipts have canonical stable names outside the work directory.
        for p in item['receipts']():
            try:extra+=self.allocator(p)
            except FileNotFoundError:
                need(not final,'STOP_DISK_DURABLE_WORK_FILE_MISSING',p)
                # The journal may be between durable publication names; pending -> final pairs are
                # evaluated by the next sample. These files are committed only after writers stop.
        amount=sum(observed.values())+extra
        item['actual']=amount
        item['seen']=set(observed)
        need(amount<=TASK,'STOP_DISK_JOB_TOTAL_ALLOCATION_EXCEEDED',(key,amount,TASK))
        return observed,amount

    def tick(self):
        with self.lock:
            need(not self.active or self.memory()>=RAM_FLOOR,'STOP_RUNNING_RAM_HEADROOM')
            for key in list(self.active):self._account(key)
            self.check_volume()

    def close(self,key,*,tree_empty,partial):
        with self.lock:
            need(tree_empty,'STOP_PROCESS_TREE_PENDING',key)
            try:
                _,n=self._account(key,final=True)
            except (RuntimeError,OSError):
                if not partial:raise
                # Keep the originally measured amount in this terminated process. A new run
                # must remeasure the preserved partial and validate its independent evidence.
                n=self.active[key]['actual']
            del self.active[key]
            if partial:self.partial_total+=n
            else:self.retained_total+=n
            self.log('SETTLED',dict(key=key,physical_bytes=n,partial=partial,active=len(self.active)))
            return n
