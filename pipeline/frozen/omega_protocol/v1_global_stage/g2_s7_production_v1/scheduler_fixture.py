"""Real Windows Job Objects and files, isolated command ledgers, pressure/failure injection."""
from production import *
import shutil,subprocess
from tempfile import TemporaryDirectory

GB=10**9
BASE=HERE/'fixtures'/'scheduler'
BASE.mkdir(parents=True,exist_ok=True)

def expect(fn,prefix):
    try:fn()
    except (RuntimeError,ValueError) as e:
        need(str(e).startswith(prefix),'STOP_WRONG_REGRESSION_RESULT',(prefix,str(e)))
        return str(e)
    raise RuntimeError('STOP_NEGATIVE_REGRESSION_NOT_REJECTED '+prefix)

def cell(out,r,work):
    k=f'G0/r{r:02d}_t02'
    cwd=out/'H15'/k
    calls={}
    for name in ('sample','cluster','local','trace'):
        cmd=[sys.executable,'-B','-c',work if name=='sample' else 'pass']
        temp=str(cwd/'tmp'/name)
        calls[name]=dict(command=cmd,argv=cmd,cwd=str(cwd),
                         controlled_environment={'TEMP':temp,'TMP':temp},timeout_seconds=24)
    return dict(key=k,trial=2,arm='G0',family=r,calls=calls,reuse=None)

def case(name,**opts):
    p=BASE/name
    return Scheduler(p/'control',p/'out',**opts)
def read_events(c):
    return [json.loads(x) for x in (c.state/'events.jsonl').read_bytes().splitlines()]

def four_and_resume():
    c=case('wave4')
    w="from pathlib import Path; import time; Path('artifact').write_bytes(b'controlled test data'); time.sleep(1.0)"
    rows=[cell(c.out,i,w) for i in range(1,5)]
    def run():
        code=("import sys; from pathlib import Path; from dispatch import Scheduler; "
              "Scheduler(Path(sys.argv[1]),Path(sys.argv[2])).locked(lambda:None)")
        cross=subprocess.run([sys.executable,'-B','-c',code,str(c.state),str(c.out)],cwd=HERE,capture_output=True,timeout=15)
        need(cross.returncode!=0 and b'STOP_DUPLICATE_CONTROLLER' in cross.stderr,'STOP_DUPLICATE_PROCESS_NOT_REJECTED')
        return c.run_phase(rows,15)
    done=c.locked(run)
    ev=read_events(c)
    peak=max(x['total'] for x in ev if x['kind']=='RESERVED')
    need(peak==1_600_000_000 and not c.guard.active and all(x['empty'] for x in done),'STOP_FOUR_TASK_RESERVATION')
    a=case('wave4',backend=lambda *a:(_ for _ in ()).throw(RuntimeError('STOP_RESUME_REEXECUTED')))
    need(a.locked(lambda:(a.restore(rows),a.run_phase(rows,15))[1])==done,'STOP_REUSE_NOT_EXACT')
    file=a.outputs(rows[0],15)/'artifact'
    old=file.read_bytes()
    file.write_bytes(b'fault')
    try:
        z=case('wave4')
        fault=expect(lambda:z.locked(lambda:z.restore(rows)),'STOP_FROZEN_INPUT_HASH')
    finally:file.write_bytes(old)
    i=case('wave4')
    changed=[{**rows[0],'sampling_seed':182},*rows[1:]]
    seed=expect(lambda:i.locked(lambda:i.restore(changed)),'STOP_RESUME_COMMAND_OR_TREE')
    return dict(reservation_peak_bytes=peak,restored_tasks=4,forged_output_fault=fault,seed_contract_fault=seed,
                hash_after_restore=digest(file),windows_separate_process_lock=True)

def thresholds():
    rows=[]
    for label,room,want in [('floor_equal',ADMISSION_FLOOR,None),('floor_minus_one',ADMISSION_FLOOR-1,'STOP_DISK_ADMISSION_BUDGET')]:
        c=case(label,seam={'free':lambda:room,'memory':lambda:20*GB})
        job=cell(c.out,1,"from pathlib import Path; Path('sent').write_bytes(b'ok')")
        if want:
            rows.append(dict(case=label,rejection=expect(lambda:c.run_phase([job],15,pack=False),want)))
            need(not (c.outputs(job,15)/'sent').exists(),'STOP_ADMISSION_RAN_NATIVE')
        else:rows.append(dict(case=label,ok=c.run_phase([job],15,pack=False)[0]['empty']))
    a=[80*GB]
    b=case('external',seam={'free':lambda:a[0],'memory':lambda:20*GB})
    t=cell(b.out,1,"from pathlib import Path; import time; Path('mark').write_bytes(b'work'); time.sleep(.7)")
    finished=Event()
    def unrelated():
        for i in range(200):
            if (b.outputs(t,15)/'mark').exists():
                a[0]-=600_000_000;break
            if finished.wait(.01):break
    peer=Thread(target=unrelated);peer.start()
    try:done=b.run_phase([t],15,pack=False)
    finally:finished.set();peer.join()
    need(done[0]['empty'] and a[0]==80*GB-600_000_000,'STOP_EXTERNAL_CHURN_FIXTURE')
    return dict(floor_tests=rows,unrelated_injected_delta=600_000_000,job_passed=True,job_allocation=b.guard.retained_total)

def work_cap():
    c=case('real_task_limit',seam={'free':lambda:80*GB,'memory':lambda:20*GB})
    w="from pathlib import Path; import time\nwith Path('sized').open('xb') as f:\n for _ in range(410): f.write(b'x'*1000000)\ntime.sleep(2)"
    t=cell(c.out,1,w)
    failure=expect(lambda:c.run_phase([t],15,pack=False),'STOP_DISK_JOB_TOTAL_ALLOCATION_EXCEEDED')
    file=c.outputs(t,15)/'sized'
    evidence=next(c.owner(t,15).glob('a*/ABORTED.json'))
    need(read(evidence)['empty'] is True and ntfs_alloc(file)>TASK and not c.guard.active,'STOP_OVERRUN_DRAIN_NOT_VERIFIED')
    return dict(fault=failure,actual_ntfs=ntfs_alloc(file),original_retained=digest(file),abort_receipt=digest(evidence))

def force_stop():
    c=case('burst_pressure',seam={'memory':lambda:20*GB})
    code=("from pathlib import Path; import time, subprocess, sys\n"
          "p=subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(20)'])\n"
          "with Path('burst').open('xb') as f:\n"
          " for j in range(200):\n  f.write(b'x'*1000000); f.flush(); time.sleep(.03)\n")
    marker=c.state/'FIXTURE_RESUME_ONLY'
    run_body="from pathlib import Path\nif Path("+repr(str(marker))+").exists():\n Path('burst').write_bytes(b'after verified resume')\nelse:\n"+''.join(' '+line+'\n' for line in code.splitlines())
    plan=[cell(c.out,i,run_body) for i in range(1,5)]
    vals=[]
    def free():
        active=[c.outputs(j,15)/'burst' for j in plan]
        if all(p.exists() for p in active):
            if not vals:vals.append((time.monotonic(),sum(ntfs_alloc(p) for p in active),sum(p.stat().st_size for p in active)))
            return 20_100_000_000
        return 80*GB
    c.guard.free=free
    reason=expect(lambda:c.run_phase(plan,15,pack=False),'STOP_DISK_PHYSICAL_HEADROOM')
    collected=[read(next(c.owner(j,15).glob('a*/sample_EXIT.json'))) for j in plan]
    need(all(a['tree']['active_processes']==0 and a['tree']['total_processes']>=2 for a in collected),
         'STOP_CHILDREN_NOT_DRAINED_IN_FIXTURE')
    need(len(vals)==1 and not c.guard.active,'STOP_DRAIN_PRESSURE_NOT_TRIGGERED')
    wall=time.monotonic()-vals[0][0]
    bounds=sum(ntfs_alloc(c.outputs(j,15)/'burst') for j in plan)
    file_increase=sum((c.outputs(j,15)/'burst').stat().st_size for j in plan)-vals[0][2]
    need(0<=file_increase<1_600_000_000 and max(0,bounds-vals[0][1])<1_600_000_000,'STOP_FIXTURE_DRAIN_VOLUME')
    preserved={j['key']:digest(c.outputs(j,15)/'burst') for j in plan}
    next_run=case('burst_pressure',seam={'free':lambda:80*GB,'memory':lambda:20*GB})
    next_run.locked(lambda:next_run.restore(plan))
    for j in plan:
        d=next(c.owner(j,15).glob('a*/payload/burst'))
        need(digest(d)==preserved[j['key']],'STOP_ABORTED_BYTES_CHANGED')
    marker.touch()
    resumed=next_run.locked(lambda:next_run.run_phase(plan,15,pack=False))
    need(len(resumed)==4 and all(x['empty'] for x in resumed) and all(
         digest(next(c.owner(j,15).glob('a*/payload/burst')))==preserved[j['key']] for j in plan),'STOP_FAILED_RESUME')
    return dict(resumed_tasks=4,reason=reason,actual_files_at_trigger_alloc_bytes=vals[0][1],actual_files_when_empty_alloc_bytes=bounds,
                additional_logical_bytes_after_pressure=file_increase,net_ntfs_allocation_change=bounds-vals[0][1],drain_wall_seconds=wall,
                four_job_objects_empty=True,each_tree_had_grandchild=True,preserved=preserved,
                note='Real I/O and Job Object drain. Free-space reading was pressure-injected. NTFS can return buffered preallocation at close. Logical delta measures actual append bytes.')

def ram():
    sequence=iter([2*GB,2*GB,12*GB])
    t=case('ram',seam={'memory':lambda:next(sequence,12*GB),'wait':lambda _:None,'free':lambda:80*GB})
    j=cell(t.out,1,'pass')
    need(t.run_phase([j],15,pack=False)[0]['empty'],'STOP_RAM_RETRY_DID_NOT_RECOVER')
    v=case('ram_low',seam={'memory':lambda:2*GB,'wait':lambda _:None,'free':lambda:80*GB})
    reason=expect(lambda:v.run_phase([cell(v.out,1,'pass')],15,pack=False),'STOP_PARALLEL_RAM_HEADROOM')
    return dict(recovered_after_two_idle_checks=True,sustained_low_ram_result=reason,actual_available_ram_bytes=ram_available())

def rename_and_rebase():
    done=[]
    for i,(temp,final) in enumerate((('identity.tmp','IDENTITY.json'),('receipt.tmp','RECEIPT.json'),
                                     ('droplets.pending.txt','droplets.txt')),1):
        a=case('publish'+str(i),seam={'free':lambda:80*GB,'memory':lambda:20*GB})
        code="from pathlib import Path; import time; Path("+repr(temp)+").write_bytes(b'owned bytes'); time.sleep(.60)"
        row=cell(a.out,1,code)
        row['publications']=[(temp,final)]
        moved=[]
        def alloc(p):
            if p.name==temp and not moved:
                os.replace(p,p.with_name(final));moved.append(True)
            return ntfs_alloc(p)
        a.guard.allocator=alloc
        result=a.run_phase([row],15,pack=False)
        need(moved and final in result[0]['files'] and temp not in result[0]['files'],'STOP_RENAME_NOT_OBSERVED')
        # Closed allocations, not the reserved amount, become the durable accounting balance.
        need(a.guard.retained_total<TASK and not a.guard.active,'STOP_STALE_COMPLETED_RESERVATION')
        done.append(dict(before=temp,after=final,allocated_closed=a.guard.retained_total))
    return done

if __name__=='__main__':
    tests=dict(four_and_resume=four_and_resume(),thresholds=thresholds(),task_limit=work_cap(),force_stop=force_stop(),ram=ram(),rename_and_rebase=rename_and_rebase())
    immutable(HERE/'PRODUCTION_SCHEDULER_REGRESSION.json',dict(status='PASS',tests=tests,scope='isolated Windows Jobs',production_started=False))
