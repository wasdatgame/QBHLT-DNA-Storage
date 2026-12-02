"""Additional production-gate checks, plus read-only verification with final Controller source."""
from production import *
from native_fixture import relocated
from scheduler_fixture import cell,expect,case
import subprocess

def main():
    # No approval file is created for these tests.
    guard=subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/'production.py')],cwd=HERE,capture_output=True,timeout=30)
    need(guard.returncode!=0 and b'STOP_SECTION7_TEAM_LAUNCH_APPROVAL_REQUIRED' in guard.stderr
         and not (HERE/'live_state').exists() and not (PRE/'m').exists(),'STOP_UNAPPROVED_ENTRY_PATH')
    o=HERE/'fixtures/monitor_final'
    c=Scheduler(o/'control',o/'out',seam={'memory':lambda:20_000_000_000,'free':lambda:80_000_000_000})
    ask=cell(c.out,1,"from pathlib import Path; import time; Path('loan').write_bytes(b'fixture');time.sleep(1)")
    fault=[]
    def probe(p):
        if p.name=='loan' and not fault:
            fault.append(True);raise PermissionError(13,'injected unreadable work file',str(p))
        return ntfs_alloc(p)
    c.guard.allocator=probe
    stop=expect(lambda:c.run_phase([ask],15,pack=False),'STOP_DISK_MONITOR_UNVERIFIED')
    cert=read(next(c.owner(ask,15).glob('a*/sample_EXIT.json')))
    need(cert['tree']['active_processes']==0 and fault,'STOP_MONITOR_FAILURE_TREE')
    src=HERE/'fixtures/native'
    index=production_inputs(full_hash=False)
    model=[relocated(x,src/'out') for x in index.rows if x['key'] in ('G0/r02_t01','G0/r21_t01')]
    r=Scheduler(src/'control',src/'out',backend=lambda *a:(_ for _ in ()).throw(RuntimeError('STOP_UNEXPECTED_NATIVE_REEXECUTION')))
    def existing():
        r.restore(model)
        r.run_phase(model,15)
        r.run_phase(model[:1],20)
    r.locked(existing)
    need(len(r.result)==3,'STOP_READY_NATIVE_FIXTURE_KEYS')
    immutable(HERE/'PRODUCTION_BOUNDARY_FINAL.json',dict(status='PASS',no_approval_rejected=True,
       monitor_failure=stop,monitor_stopped_job_tree_empty=True,public_phase_reuse_using_final_source=3,
       terminal_public_allocated_bytes=sum(r.guard.retained.values()),native_reexecuted=False))
if __name__=='__main__':main()
