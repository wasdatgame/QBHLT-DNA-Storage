"""Eight historical patterns and independent fail-closed tests on fixture NTFS files."""
from controller import *
from operating_guard import ntfs_alloc,ram_available
import lzma, shutil, subprocess
from pathlib import Path
from threading import Thread

GB=10**9
SET=dict(task_limit=400_000_000,emergency_floor=20*GB,archive_buffer=GB,retained_limit=None,
         ram_floor=3*GB,per_worker_ram=700_000_000)
RANGES=OUT/'fixtures'/'cases'
RANGES.mkdir(parents=True)
rows=[]
metrics=[]
def item(root,name,data=b'a'*16384):
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p
def place(name):
    p=RANGES/name;p.mkdir();return p
def cap(root,**opts):
    fixed=dict(SET)
    probe=opts.pop('probe',None)
    if probe:fixed['probe']=probe
    fixed.update(opts)
    defaults=dict(volume=lambda:80*GB,memory=lambda:12*GB,pause=lambda _:None,
                  events=lambda a,b:metrics.append([a,b]))
    defaults.update(fixed)
    return Capacity(root,**defaults)
def pass_(name,ref=None,detail=None):
    rows.append(dict(case=name,result='PASS',HELDOUT_incident=ref,evidence=detail))
def reject(name,call,code):
    try:call()
    except Exception as e:
        verify(str(e).startswith(code),'STOP_UNEXPECTED_REGRESSION_RESULT',(name,str(e),code))
        pass_(name,detail=str(e))
    else:raise RuntimeError('STOP_FAULT_NOT_REJECTED '+name)
def old_reject(delta,limit):return delta>limit
def reserve(a,folder,**opts):a.reserve('x',folder,idle_proven=lambda:True,**opts)
def volume_cases():
    for name,phase,bytes_ in [('v4','encoder',1_197_104),('v8.1','ceiling',7_442_432),('v8.2_cleanup','cleanup_receipt',67_488)]:
        root=place(name)
        folder=root/'w';folder.mkdir()
        path=item(folder,'owned.bin',b'b'*bytes_)
        fake=[80*GB]
        a=cap(root,volume=lambda:fake[0])
        reserve(a,folder)
        delta=400_000_001
        fake[0]-=delta
        a.sample()
        a.close('x',True,{path.name:sha(path)})
        verify(old_reject(delta,144_000_000 if name=='v4' else 224_000_000),'old comparison not recreated')
        pass_('outside volume consumption '+phase,name,dict(owned_ntfs_alloc=ntfs_alloc(path),injected_other_process_delta_bytes=delta,
                    legacy_volume_delta_would_stop=True))
    p=place('physical')
    a=cap(p,volume=lambda:20*GB)
    reject('true global headroom failure',lambda:reserve(a,p),'STOP_DISK_PHYSICAL_HEADROOM')
    p=place('hard_limit')
    f=item(p,'huge','x'.encode()*8192)
    a=cap(p,task_limit=4096)
    reserve(a,p)
    reject('real task allocation above reservation',a.sample,'STOP_DISK_JOB_TOTAL_ALLOCATION_EXCEEDED')

def publication_cases():
    cases=[('v5.1','tt.tmp','IDENTITY.json','lstat->allocation fixture for old nonregular classifier'),
           ('v5.2','receipt.tmp','IDENTITY.json','WinError 2 exactly between lstat and handle open'),
           ('v6','droplets.pending.txt','droplets.txt','encoder final publication')]
    for code,src,dst,detail in cases:
        root=place(code)
        path=item(root,src)
        value=sha(path)
        shifted=[]
        def allocation(p):
            if p.name==src and not shifted:
                os.replace(p,p.with_name(dst))
                shifted.append(True)
            return ntfs_alloc(p)
        a=cap(root,probe=allocation)
        reserve(a,root,publications=((src,dst),))
        a.sample()
        a.close('x',True,{dst:value})
        verify(not path.exists() and sha(root/dst)==value,'STOP_BAD_PUBLICATION_TEST')
        pass_('known atomic rename '+src,code,detail)
    p=place('unbound')
    f=item(p,'durable')
    def vanish(x):
        if x.exists():x.unlink()
        return ntfs_alloc(x)
    reject('unbound volume disappearance',lambda:scan(p,probe=vanish),'STOP_DISK_DURABLE_WORK_FILE_MISSING')
    p=place('missing_destination')
    item(p,'droplets.pending.txt')
    reject('known temp without final completion',lambda:scan(p,[('droplets.pending.txt','droplets.txt')],probe=vanish),
           'STOP_DISK_MONITOR_UNVERIFIED')
    p=place('between')
    f=item(p,'durable.txt')
    a=cap(p)
    reserve(a,p);a.sample();f.unlink()
    reject('durable disappearance between polls',a.sample,'STOP_DISK_DURABLE_WORK_FILE_MISSING')
    p=place('junction')
    j=p/'cycle'
    q=subprocess.run(['cmd','/c','mklink','/J',str(j),str(p)],capture_output=True)
    verify(q.returncode==0 and j.exists(),'STOP_JUNCTION_FIXTURE_CONSTRUCTION')
    reject('Windows real cycle junction',lambda:scan(p),'STOP_DISK_REPARSE_POINT')
    reject('sampler output / tmp collision',lambda:validate_stage_layout(p,[p/'tmp'],p/'logs',p/'tmp',[]),
           'STOP_OUTPUT_NAMESPACE_COLLISION')

def rebase_cases():
    root=place('v7')
    folder=root/'w';folder.mkdir()
    raw=item(folder,'scratch',b'k'*262144)
    archive=item(folder,'archive.xz',lzma.compress(raw.read_bytes()))
    verify(lzma.decompress(archive.read_bytes())==raw.read_bytes(),'STOP_ARCHIVE_ROUNDTRIP')
    a=cap(root,task_limit=500_000_000,archive_buffer=0,retained_limit=1_000_000_000)
    reserve(a,folder)
    before={x.name:sha(x) for x in (raw,archive)}
    a.close('x',True,before)
    verify(not a.active and a.closed['x']['files']['scratch']==ntfs_alloc(raw),'STOP_RESERVATION_NOT_RELEASED')
    original=ntfs_alloc(raw)
    restored=ntfs_alloc(archive)
    raw.unlink()
    reject('actual deletion without receipt',lambda:a.reconcile('x',{}),'STOP_DISK_DURABLE_WORK_FILE_MISSING')
    r=dict(approved=True,expected_sha256=before['scratch'],key='x',path='scratch')
    a.reconcile('x',{'scratch':r})
    verify(set(a.closed['x']['files'])=={'archive.xz'} and sum(a.closed['x']['files'].values())==restored,'STOP_REBASE_SIZE')
    verify(600_000_000+500_000_000>1_000_000_000,'STOP_LEGACY_TEST_SCENARIO')
    another=root/'next';another.mkdir();a.reserve('next',another,idle_proven=lambda:True)
    pass_('release dormant reservation and account only actual retained files','v7',
          dict(archived_original_alloc=original,verified_archive_alloc=restored,stale_model_reserved_bytes=600_000_000))
    q=place('retained_budget')
    item(q,'retained')
    a=cap(q,task_limit=500_000_000,archive_buffer=0,retained_limit=500_000_000)
    reserve(a,q);a.close('x',True,{'retained':sha(q/'retained')})
    reject('genuine retained capacity ceiling',lambda:a.reserve('other',q,idle_proven=lambda:True),'STOP_DISK_ADMISSION_BUDGET')

def ram_cases():
    p=place('v8_2_ram')
    f=iter((2*GB,2*GB,12*GB))
    a=cap(p,memory=lambda:next(f))
    reserve(a,p)
    pass_('two low idle RAM observations then legitimate recovery','v8.2 RAM',
          dict(real_windows_available_ram_in_fixture=ram_available(),active_when_waiting=0))
    p=place('sustained')
    reject('sustained idle RAM pressure',lambda:reserve(cap(p,memory=lambda:2*GB),p),'STOP_PARALLEL_RAM_HEADROOM')
    a=cap(p,memory=lambda:2*GB)
    reject('low RAM with unverified idle',lambda:a.reserve('x',p,idle_proven=lambda:False),'STOP_PARALLEL_RAM_HEADROOM_ACTIVE_OR_UNVERIFIED')
    p=place('tree')
    a=cap(p)
    reserve(a,p)
    reject('tree still contains process',lambda:a.close('x',False,{}),'STOP_PROCESS_TREE_PENDING')

def lifecycle():
    base=OUT/'fixtures'/'lifecycles'
    standard={'key':'committed','seed':729,'pool':'sha-a'}
    interrupted={'key':'interrupted','seed':819,'pool':'sha-b'}
    def operation(job,ctx):
        source="from pathlib import Path; import time; Path('snapshot').write_bytes(b'fixture'); time.sleep(15)" if job['key']=='interrupted' and not (base/'RETRY_ALLOWED').exists() else "from pathlib import Path; Path('snapshot').write_bytes(b'fixture')"
        rc=ctx.stage([sys.executable,'-B','-c',source],ctx.folder,os.environ.copy(),25,'fixture')
        return dict(tree=rc['tree'])
    c=AuditController(base,SET)
    c.run([standard],operation,workers=1)
    prior=sha(base/'committed/COMPLETE.json')
    q=AuditController(base,SET)
    def flag():
        until=time.monotonic()+8
        while time.monotonic()<until:
            if list((base/'interrupted').glob('a_*/payload/snapshot')):
                q.stop.set();return
            time.sleep(.025)
    t=Thread(target=flag)
    t.start()
    try:reject('controlled Windows stop waits for Job Object tree-empty',lambda:q.run([interrupted],operation,workers=1),'CONTROLLED_STOP_TREE_EMPTY')
    finally:t.join()
    preserved=next((base/'interrupted').glob('a_*/ABORTED.json'))
    proof=read(preserved)
    verify(proof['children'][0]['tree']['active_processes']==0 and proof['tree_empty'],'STOP_FIXTURE_EXIT_EVIDENCE')
    old=sha(preserved)
    (base/'RETRY_ALLOWED').touch()
    z=AuditController(base,SET).run([standard,interrupted],operation,workers=1)
    verify({x['disposition'] for x in z}=={'REUSED','EXECUTED'} and sha(preserved)==old and sha(base/'committed/COMPLETE.json')==prior,
           'STOP_REPLAY_CHANGED_ORIGINAL')
    pass_('idempotent resume and preserved partial',detail=dict(receipt=prior,prior_partial=old,tree=proof['children'][0]['tree']))
    mismatch={**standard,'seed':728}
    reject('changed Seed on reuse',lambda:AuditController(base,SET).run([mismatch],operation),'STOP_RESUME_SEED_OR_INPUT_MISMATCH')
    reject('changed input on reuse',lambda:AuditController(base,SET).run([{**standard,'pool':'sha-x'}],operation),'STOP_RESUME_SEED_OR_INPUT_MISMATCH')
    reject('duplicate cell',lambda:AuditController(base,SET).run([standard,standard],operation),'STOP_DUPLICATE_PLAN_KEY')
    close=read(base/'committed/COMPLETE.json')
    data=base/'committed'/close['attempt']/'payload/snapshot'
    data.write_bytes(b'damaged')
    reject('damaged committed artifact',lambda:AuditController(base,SET).run([standard],operation),'STOP_DISK_DURABLE_HASH_MISMATCH')
    unverified=base/'unknown/a_inflight/payload';unverified.mkdir(parents=True)
    reject('no prior child termination evidence',lambda:AuditController(base,SET).run([{'key':'unknown'}],operation),'STOP_UNVERIFIED_PREVIOUS_CHILD')

if __name__=='__main__':
    volume_cases();publication_cases();rebase_cases();ram_cases();lifecycle()
    receipt(OUT/'REGRESSION_MATRIX.json',dict(status='PASS',cases=rows,resources=metrics,
      historical_incidents=8,scope='real NTFS and isolated Windows Job Object; pressure events reproducibly injected'))
