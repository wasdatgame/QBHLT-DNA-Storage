"""Verify independent completion anchors, zero duplicate work, and subset resume accounting."""
from controller_v2 import *
from pathlib import Path
import json,os
GIG=10**9
SET=dict(task_limit=400_000_000,emergency_floor=20*GIG,archive_buffer=1*GIG,retained_limit=None,
         ram_floor=3*GIG,per_worker_ram=700_000_000)

def main():
    root=OUT/'fixtures/anchor_audit'
    j={'key':'alpha','seed':701,'pool':'test1'}
    k={'key':'beta','seed':702,'pool':'test2'}
    calls=[]
    def stage(job,ctx):
        calls.append(job['key'])
        rc=ctx.stage([sys.executable,'-B','-c',"from pathlib import Path; Path('output').write_bytes(b'payload')"],
                     ctx.folder,os.environ.copy(),20,'native_dummy')
        return dict(tree=rc['tree'])
    c=AnchoredController(root,SET)
    c.run([j,k],stage,workers=2)
    d=AnchoredController(root,SET)
    got=d.run([j],stage,workers=1)
    verify(got[0]['disposition']=='REUSED' and sorted(calls)==['alpha','beta'],'STOP_DUPLICATE_NATIVE_SIDE_EFFECT')
    verify(set(d.guard.closed)=={'alpha','beta'} and not d.guard.active,'STOP_RESUME_OMITTED_RETAINED_JOB')
    anchor=next(root.glob('receipt_anchors/*.json'))
    p=root/read(anchor)['relative_path']
    old=p.read_bytes()
    with p.open('ab') as f:f.write(b' ')
    def reject(code):
        try:AnchoredController(root,SET).run([j,k],stage,workers=2)
        except RuntimeError as exc:verify(str(exc).startswith(code),'STOP_BAD_ANCHOR_GUARD',exc)
        else:raise RuntimeError('STOP_ANCHOR_TEST_DID_NOT_REJECT '+code)
    reject('STOP_DURABLE_RECEIPT_HASH_MISMATCH')
    p.write_bytes(old)
    # Move only the expressly generated fixture receipt to simulate loss.
    p.rename(p.with_name('detached_fixture_copy'))
    reject('STOP_DISK_DURABLE_WORK_FILE_MISSING')
    verify(len(calls)==2,'STOP_DUPLICATE_NATIVE_AFTER_FAULT')
    receipt(OUT/'ANCHOR_REGRESSION.json',dict(status='PASS',cases=['subset resume counts durable data of other prior job',
        'completed child never rerun','receipt mutation rejected','missing receipt denied reuse or rerun'],actual_dummy_native_calls=2,
        anchor_integrity_use='Additional sidecar independent of mutable task directory. Full SHA-256 once per resume, no mtime-only cache.'))
if __name__=='__main__':main()
