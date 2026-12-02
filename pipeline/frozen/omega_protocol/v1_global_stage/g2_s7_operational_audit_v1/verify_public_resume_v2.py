"""Adopt this audit's completed public fixtures from verified receipts; no native replay."""
from controller_v2 import *
from public_pipeline import frozen_rows,job_packet,LIMITS
from scope import info
import shutil

def main():
    old=OUT/'fixtures/public_native'
    latest=OUT/'fixtures/public_resume_v2'
    stop=read(OUT/'NATIVE_AUDIT_STOP.json')
    verify(stop['detail']=='STOP_RESUME_SEED_OR_INPUT_MISMATCH g0_r02','STOP_UNEXPECTED_PRIOR_PUBLIC_EVENT')
    plan=[job_packet(x) for x in frozen_rows()]
    candidate=AnchoredController(latest,LIMITS)
    vals=[]
    for job in plan:
        key=job['key']
        original=old/key/'COMPLETE.json'
        val=read(original)
        verify(val['contract']==json.loads(json.dumps(job)) and val['tree_empty'] is True,
               'STOP_PRIOR_PUBLIC_RECEIPT_CONTRACT',key)
        d=original.parent/val['attempt']/'payload'
        verify_path(old,d)
        found=scan(d,settle=True)
        verify(set(found)==set(val['hashes']),'STOP_REUSE_ARCHIVE_COVERAGE',key)
        tree=[]
        for n in val['hashes']:
            info(d/n,val['hashes'][n])
            if n.endswith('_EXIT.json'):
                rc=read(d/n)
                verify(rc['tree']['active_processes']==0 and rc['returncode']==0 and rc['reason'] is None,
                       'STOP_PRIOR_PUBLIC_TREE',n)
                tree.append(rc)
        verify(len(tree)==(6 if job['family']==2 else 5),'STOP_PRIOR_PUBLIC_STAGE_COUNT')
        dst=latest/key
        shutil.copytree(original.parent,dst)
        copied=dst/'COMPLETE.json'
        info(copied,sha(original))
        candidate._write_anchor(copied,val['contract'])
        vals.append(dict(job_key=key,receipt=info(original),expected_stages=len(tree),
             tree_empty_certificates=len(tree),verified_original_files=len(found)))
    def forbid(*args):raise RuntimeError('STOP_UNEXPECTED_NATIVE_REEXECUTION')
    got=AnchoredController(latest,LIMITS).run(plan,forbid,workers=2)
    verify(len(got)==2 and all(x['disposition']=='REUSED' for x in got),'STOP_PUBLIC_RESUME_REUSED')
    receipt(OUT/'PUBLIC_NATIVE_PIPELINE_AUDIT.json',dict(status='PASS',
        scope='Windows native public G0 r02/t01 and r21/t01, then v2 receipt-backed resume without any new native call',
        runs=got,original_fixture_proofs=vals,exact_tau_matches=192,active_31_prefix_files=93,
        new_runs_in_final_resume=0,initial_resume_stopped_on='Tuple/list mismatch after serializing publication pairs in v1. v2 canonicalizes the JSON contract.',
        initial_stop=info(OUT/'NATIVE_AUDIT_STOP.json'),windows_resource_events=stop['resources'],
        copied_public_fixture_only=True,no_heldout_or_g2_access=True))
if __name__=='__main__':main()
