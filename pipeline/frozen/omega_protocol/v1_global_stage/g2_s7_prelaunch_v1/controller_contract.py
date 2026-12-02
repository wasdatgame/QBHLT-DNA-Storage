"""Prelaunch controller contracts. Native measurement is hard-blocked at this stage."""
from prelaunch_common import *
import os, sys, time
from threading import Event, Thread

sys.path.insert(0,str(R))
from readiness_controller import Controller, run_child, manifest
from replay_readiness import tree_module
from section7_normalize import guard_g0_tau, historical_tau, roster
from shutil import disk_usage

class PrelaunchController(Controller):
    def __init__(self, root, workers=4):
        self.root=Path(root).resolve()
        check(self.root.is_relative_to(OUT/'controller_fixture') and self.root.parent==OUT/'controller_fixture',
              'STOP_MEASUREMENT_NOT_AUTHORIZED')
        check(1<=workers<=4,'STOP_WORKER_CAP')
        self.root.mkdir(parents=True,exist_ok=True)
        self.workers=workers

def reject_launch():
    raise ValueError('STOP_SECTION7_MEASUREMENT_APPROVAL_ABSENT')

def gate_from_receipts(reference, g0_normalized, keys, evidence, plan_sha256):
    check(evidence['plan_sha256']==plan_sha256 and evidence['arm']=='G0'
          and evidence['stage']=='H15' and evidence['all_receipts_hash_verified'] is True,
          'STOP_G0_REPLAY_EVIDENCE_MISSING')
    guard_g0_tau(reference,g0_normalized,keys)
    return dict(status='PASS',g0_tau_matches=79872,plan_sha256=plan_sha256)

def estimate_retention():
    old=read(P/'TUNING_DISK_PLAN.json')
    free=disk_usage(OUT).free
    h15=old['retained_no_cleanup_h15_estimate_bytes']
    extend=old['estimated_h20_second_full_pass_additional_bytes']
    bare=h15+extend
    example=old['estimated_combined_h15_h20_plus_25pct_illustrative_reserve_bytes']
    paths=('p','encode_only')
    measured={x:sum(p.stat().st_size for p in (OUT/x).rglob('*') if p.is_file()) for x in paths if (OUT/x).is_dir()}
    put(OUT/'DISK_AND_RETENTION_DECISION.json',dict(
        status='STOP_SECTION7_H20_RETENTION_CAPACITY_UNVERIFIED',
        measured_at_kst=now(), volume=OUT.anchor,current_free_bytes=free,
        new_tree_logical_bytes_already_reflected_in_free=measured,
        archived_h15_estimate=h15,archived_h20_additional_estimate=extend,
        unpadded_combined_estimate=bare,headroom_unpadded=free-bare,
        illustrative_25pct_capacity=example,shortfall_to_illustrative=max(0,example-free),
        assessment='An unpadded estimate does not cover failed attempts, filesystem allocation noise and the verification archive. The 25% case is illustrative, not an upper bound.',
        real_production_disk_peak='NOT_VERIFIED',
        preservation=['Store H15 traces and immutable receipts, failed attempts and input H/oligo; verify every H15 row preserved in an H20 extension.',
                      'Use lossless xz blocks with SHA-256 of compressed and decompressed bytes. Approval of an archive replacement or off-volume relocation is separate.',
                      'Stage review packages on an approved extra volume if planned margin is unavailable. No archive credit until bytes verify and removal is separately authorized.',
                      'Set fail-closed free-space admission before Read; keep STOP records and reserve for in-flight writes. Do not use performance to decide storage.' ],
        new_or_original_cleanup=False, old_heldout_accessed=False, execution_authorized=False))

def fixture():
    root=OUT/'controller_fixture'/'run'
    c=PrelaunchController(root)
    t=tree_module()
    job={'key':'G0_r01_t01','stage':'dummy'}
    pending={'key':'G0_r01_t02','stage':'dummy'}
    def run(n,cwd,event):
        code="from pathlib import Path; import time; Path('raw').write_bytes(b'frozen evidence'); "
        if n['key']==pending['key'] and not (root/'ALLOW_RESUME').exists():
            code+='time.sleep(30)'
        with (cwd/'stdout').open('xb') as so,(cwd/'stderr').open('xb') as err:
            result=run_child(t,[sys.executable,'-B','-c',code],cwd,os.environ.copy(),so,err,40,event)
        put(cwd/'EXIT.json',result)
        if result['reason']=='CONTROLLED_STOP':
            raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
        check(result['returncode']==0,'STOP_TEST_NATIVE_FAILURE')
        return result
    c.run([job],run)
    stable=digest(root/job['key']/'COMPLETE.json')
    stop=Event()
    def stop_after_start():
        until=time.monotonic()+12
        while time.monotonic()<until and not list((root/pending['key']).rglob('raw')):
            time.sleep(.05)
        stop.set()
    monitor=Thread(target=stop_after_start)
    monitor.start()
    try:
        c.run([pending],run,stop)
    except RuntimeError as e:
        check(str(e)=='CONTROLLED_STOP_TREE_EMPTY','STOP_WRONG_FIXTURE_STOP '+str(e))
    finally:
        monitor.join()
    old=list((root/pending['key']).glob('a*/FAILURE.json'))
    check(len(old)==1 and read(old[0])['safe_to_resume'], 'STOP_FIXTURE_PRIOR_TREE')
    dig=digest(old[0])
    (root/'ALLOW_RESUME').touch()
    result=c.run([job,pending],run)
    check({x['disposition'] for x in result}=={'REUSED','EXECUTED'} and digest(old[0])==dig and
          digest(root/job['key']/'COMPLETE.json')==stable,'STOP_BAD_FIXTURE_RESUME')
    for label,call,want in (('measurement',reject_launch,'STOP_SECTION7_MEASUREMENT_APPROVAL_ABSENT'),
                           ('duplicate',lambda:c.run([job,job],run),'STOP_DUPLICATE_PLAN_KEY'),
                           ('scope',lambda:PrelaunchController(OUT/'m'),'STOP_MEASUREMENT_NOT_AUTHORIZED')):
        try:call()
        except (ValueError,RuntimeError) as e:check(str(e)==want,'STOP_WRONG_FIXTURE_RESULT '+label)
        else:raise ValueError('STOP_FIXTURE_DID_NOT_REJECT '+label)
    test_rc=list((root/pending['key']).glob('a*/payload/EXIT.json'))
    outputs=[read(p) for p in test_rc]
    check(len(outputs)==2 and all(x['tree']['active_processes']==0 for x in outputs),'STOP_FIXTURE_TREE_ACTIVITY')
    put(OUT/'CONTROLLER_PRELAUNCH_AUDIT.json',dict(status='PASS_WINDOWS_NON_SCIENCE_FIXTURE',
        tests=['Job Object stopped known tree','partial evidence unchanged','isolated new attempt','verified completed task reused',
               'duplicate key blocked','unapproved measurement blocked','wrong physical root blocked'],
        Windows_child_results=outputs,
        prior_native_trial1_and_cross_process_lock_verified=[info(R/'CONTROLLER_LIFECYCLE_FIXTURE.json'),info(R/'CONTROLLER_REPLAY_AUDIT.json')],
        G0_measurement_then_exact_tau_gate_required=True, actual_native_production_lifecycle='NOT_RUN'))
if __name__=='__main__':
    fixture()
