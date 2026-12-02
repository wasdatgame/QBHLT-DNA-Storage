from prelaunch_common import *
import section7_normalize_v2 as normalizer
import test_normalizer as fixture_code
from collections import Counter

def test_history(order):
    archive=read(R/'REGRESSION_G0_G1_BASELINE.json')
    standard={Path(x['path']).name:x for x in archive['input_hashes']}
    keys=normalizer.roster(order)
    proof={}
    for arm in ('G0','G1'):
        tau=standard['RB1_TAU.csv' if arm=='G0' else 'TAU.csv']
        info(tau['path'],tau['sha256'])
        known_missing={k for k in keys if k[:2] in PARTIAL} if arm=='G0' else set()
        canonical=normalizer.historical_tau(rows(tau['path']),keys,arm,known_missing)
        comp=[p+b for p in order for b in 'ATC']
        mask=dict.fromkeys(order,1)
        if arm=='G0':
            a=R/'TRIAL1_REPLAY_APPROVED_INDEX.json'
            authority=info(a,'7b9dba193218bebf503666ac287fdc5ca66593ee50e1db46461b5a731e8b7042')
            old=next(x for x in read(a) if x['arm']=='G0' and x['r']==2)
            root=Path(old['reference'])
            fz={'s1':'local/decode_results_all.csv','trace':'r02_t01.csv','ceiling':'ceiling/ceiling.csv'}
            bound={tag:info(root/name,old['comparison_hashes'][name]) for tag,name in fz.items()}
            stage1,trace,ceil=(rows(bound[tag]['path']) for tag in ('s1','trace','ceiling'))
            ceiling=normalizer.one_ceiling(ceil,comp,mask)
            r=2
        else:
            root=G/'g1_tuning/r2/main/measurement/H15000/RB1_G1_B/r01_t01'
            rec=root/'COMPLETE.json'
            receipt=read(rec)
            check(receipt['status']=='COMPLETE' and receipt['role']=='RB1_G1_B' and receipt['r']==1 and receipt['t']==1,
                  'STOP_LEGACY_G1_RECEIPT')
            authority=info(rec)
            hashes={k.replace('\\','/'):v for k,v in receipt['hashes'].items()}
            names={'s1':'local/decode_results_all.csv','trace':'fallback/fallback_per_trial.csv'}
            bound={tag:info(root/n,hashes[n]) for tag,n in names.items()}
            stage1=rows(bound['s1']['path'])
            source_trace=rows(bound['trace']['path'])
            trace=[x for x in source_trace if x['fallback_attempted']=='1']
            check(all(x['file_success']=='0' for x in trace),'STOP_LEGACY_G1_FALLBACK_INPUT')
            ce=standard['CEILING.csv']; bound['ceiling']=info(ce['path'],ce['sha256'])
            ce_rows=[x for x in rows(ce['path']) if x['r']=='1']
            check({x['file'] for x in ce_rows}==set(comp) and len(ce_rows)==96,'STOP_LEGACY_G1_CEILING')
            ceiling={x['file']:int(normalizer.bit(x,'BP_possible')) for x in ce_rows}
            r=1
        old=normalizer.one_trial(stage1,trace,comp,mask,ceiling,normalizer.H15)
        check(len(old)==96 and all(canonical[r,b[:3],b,1]==v for b,v in old.items()),
              'STOP_HISTORICAL_RAW_NORMALIZATION_MISMATCH '+arm)
        h=hashlib.sha256()
        for key in sorted(canonical):
            h.update((','.join(map(str,(*key,canonical[key] if canonical[key] is not None else 'INF')))+'\n').encode())
        proof[arm]=dict(raw_cell=f'r{r:02d}_t01',raw_stage1_stage2_tau_matches=len(old),
             full_tau_units=len(canonical),documented_missing_INFs=len(known_missing),canonical_sha256=h.hexdigest(),
             receipt_provenance=authority,raw_bindings=bound,public_TAU_source=tau)
    return proof

if __name__=='__main__':
    order=read(P/'TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    fixture_code.n=normalizer
    fixture_code.OUT=OUT/'normalization_fixture_final'
    fixture_code.OUT.mkdir()
    tests=fixture_code.fixtures(order)
    historical=test_history(order)
    put(OUT/'NORMALIZER_REGRESSION.json',dict(status='PASS',synthetic_tests=tests,historical=historical,
         normalizer=info(OUT/'section7_normalize_v2.py'), prior_v1=info(OUT/'section7_normalize.py'),
         code=[info(Path(__file__)),info(OUT/'test_normalizer.py')],new_G2_results_read=False,
         old_verifier_problem='The older G0 r01 receipt retains audit outputs only for four prefixes. G0 regression now uses the previously verified nonreserved r02 trial-1 receipt.',
         prior_whole_statistical_regression=info(R/'REGRESSION_G0_G1_BASELINE.json'),
         future_G0_replay_gate='REQUIRED exact 79872 of 79872 following separately approved G0 replay'))
    prior=read(OUT/'COMMAND_AND_INPUT_FREEZE.json')
    command=info(prior['binding']['path'],prior['binding']['sha256'])
    put(OUT/'COMMAND_AND_NORMALIZER_FINAL_FREEZE.json',dict(
         status='FROZEN_BEFORE_WHOLE_TUNING_G2_ACCESS',
         prior=info(OUT/'COMMAND_AND_INPUT_FREEZE.json'),
         command=command,analysis=prior['section7_analysis'],
         normalizer=info(OUT/'section7_normalize_v2.py'),
         normalization_regression=info(OUT/'NORMALIZER_REGRESSION.json'),whole_tuning_execution_authorized=False))
