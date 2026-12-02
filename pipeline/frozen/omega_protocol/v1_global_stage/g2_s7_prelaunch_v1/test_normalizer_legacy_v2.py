from prelaunch_common import *
import section7_normalize as n
from test_normalizer import fixtures as previous_fixtures
from collections import Counter

def historical(order):
    legacy=read(R/'REGRESSION_G0_G1_BASELINE.json')
    standard={Path(x['path']).name:x for x in legacy['input_hashes']}
    paths={'G0':standard['RB1_TAU.csv'],'G1':standard['TAU.csv']}
    keys=n.roster(order)
    results={}
    for arm in ('G0','G1'):
        item=paths[arm]
        info(item['path'],item['sha256'])
        missing=frozenset(k for k in keys if k[:2] in PARTIAL) if arm=='G0' else frozenset()
        tau=n.historical_tau(rows(item['path']),keys,arm,missing)
        root=(OUT.parent.parent/'v1_rb1_tuning/units/H15000/RB1/r01_t01' if arm=='G0' else
              G/'g1_tuning/r2/main/measurement/H15000/RB1_G1_B/r01_t01')
        receipt=root/'COMPLETE.json'
        rc=read(receipt)
        check(rc['status']=='COMPLETE' and rc['r']==1 and rc['t']==1,'LEGACY_RECEIPT')
        by_rel={key.replace('\\','/'):val for key,val in rc['hashes'].items()}
        check(len(by_rel)==len(rc['hashes']),'LEGACY_RECEIPT_COLLISION')
        s1=[];raw=[];sources=[]
        if arm=='G0':
            pairs=[(f'audit/{p}/local.csv',f'audit/{p}/sidecar/fallback_per_trial.csv') for p in order]
        else:
            pairs=[('local/decode_results_all.csv','fallback/fallback_per_trial.csv')]
        for file1,file2 in pairs:
            sources.extend([info(root/file,by_rel[file]) for file in (file1,file2)])
            s1.extend(rows(root/file1));raw.extend(rows(root/file2))
        known={q['barcode']:n.bit(q,'success') for q in s1}
        for q in raw:
            b=q['barcode']
            check(q['file_success']==('1' if known[b] else '0') and q['fallback_attempted']==('0' if known[b] else '1'),
                  'LEGACY_FALLBACK_BIND')
        comp=[p+b for p in order for b in 'ATC']
        mask=dict.fromkeys(order,1)
        if arm=='G1':
            proof=standard['CEILING.csv']
            info(proof['path'],proof['sha256'])
            subset=[q for q in rows(proof['path']) if int(q['r'])==1]
            check(len(subset)==len(comp) and {q['file'] for q in subset}==set(comp),'LEGACY_CEILING_COVERAGE')
            ceiling={q['file']:int(n.bit(q,'BP_possible')) for q in subset}
            c_case='published T3 verified BP_possible table'
        else:
            cp=OUT.parent.parent/'v1_rb1_tuning/ceiling/r01/ceiling.csv'
            proof=info(cp,read(cp.with_name('COMPLETE.json'))['hashes'][cp.name])
            ceiling=n.one_ceiling(rows(cp),comp,mask)
            c_case='native structural D3 table'
        extracted=n.one_trial(s1,(q for q in raw if q['fallback_attempted']=='1'),comp,mask,ceiling,n.H15)
        check(len(extracted)==96 and all(tau[1,b[:3],b,1]==v for b,v in extracted.items()),
              'STOP_HISTORICAL_RAW_NORMALIZATION_MISMATCH '+arm)
        h=hashlib.sha256()
        for k in sorted(tau):
            h.update((','.join(map(str,(*k,tau[k] if tau[k] is not None else 'INF')))+'\n').encode())
        results[arm]=dict(raw_stage1_stage2_tau_matches=96,full_tau_units=len(tau),documented_missing_INFs=len(missing),
            canonical_tau_sequence_sha256=h.hexdigest(),scope='historical TUNING r01_t01; not the reserved review',
            tau_source=item,files=sources,ceil=proof,ceiling_type=c_case,receipt=info(receipt))
    return results

if __name__=='__main__':
    order=read(P/'TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    from importlib import import_module
    # Only the test output directory changes. Production normalization source remains byte-identical.
    vars=import_module('test_normalizer')
    vars.OUT=OUT/'normalization_fixture_v2'
    vars.OUT.mkdir()
    tests=previous_fixtures(order)
    prior=historical(order)
    put(OUT/'NORMALIZER_REGRESSION.json',dict(status='PASS',synthetic_tests=tests,historical=prior,
        data_access=['existing G0 and G1 TUNING only'],normalizer=info(OUT/'section7_normalize.py'),
        code=[info(Path(__file__)),info(OUT/'test_normalizer.py')],
        previous_issue='Original verifier expected the G1 monolithic path layout in legacy G0. This verifier resolves G0 per-prefix receipt layout; normalizer unchanged.',
        G0_future_replay_gate='REQUIRED_79872_EXACT; THIS_PREPARATION_RAN_NO_FULL_REPLAY',
        prior_independent_whole_statistical_regression=info(R/'REGRESSION_G0_G1_BASELINE.json'),
        full_g2_performance_read=False))
