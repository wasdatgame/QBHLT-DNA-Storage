"""Tests use synthetic fixtures and existing legacy G0/G1 TUNING only."""
from prelaunch_common import *
import section7_normalize as n
from collections import Counter
from multiprocessing import freeze_support
import io

def rejected(name, tests, callable_, reason):
    try:callable_()
    except ValueError as error:
        check(reason in str(error),f'wrong STOP {name}: {error}')
        tests.append(name)
    else:raise ValueError('STOP_TEST_DID_NOT_REJECT '+name)

def table(path, keys, content):
    with path.open('x',encoding='utf8',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(keys); out.writerows(content)
    return info(path)

def fixtures(order):
    root=OUT/'normalization_fixture';root.mkdir()
    plan='synthetic:84-deterministic-groups'
    arms=('G0','G2a')
    keys=n.roster(order)
    roster=set(keys)
    masks={a:{(r,p):int((r,p) not in PARTIAL) for r,p,b,t in keys} for a in arms}
    tests=[]
    native={}
    spec1=('barcode','prefix','trial','sampling_number','success')
    spec2=('barcode','trial','folder_rsn','fallback_success')
    spec3=('prefix','file','BP_possible','recovered_count','target_count','inconsistent','value_mismatch')
    for r,missing in ((1,None),(21,'TCG'),(49,'GAG')):
        avail=[p+b for p in order if p!=missing for b in 'ATC']
        stage1=[(b,b[:3],1,5000,int(i>=2)) for i,b in enumerate(avail)]
        def trace(H):
            return [(b,1,h,int(b==avail[0] and h==7000)) for b in avail[:2] for h in H]
        one=table(root/f'{r}_s1.csv',spec1,stage1)
        two=table(root/f'{r}_h15.csv',spec2,trace(n.H15))
        twenty=table(root/f'{r}_h20.csv',spec2,trace(n.H20))
        ceil=table(root/f'{r}_ceil.csv',spec3,[(b[:3],b,1,288,288,0,0) for b in avail])
        native[missing]=dict(stage1=one,trace=two,ceiling=ceil,h20=twenty)
    receipts15=[]
    receipts20=[]
    for arm in arms:
        for r in range(1,65):
            mask=next((p for key,p in PARTIAL if key==r),None)
            v=native[mask]
            for t in range(1,14):
                rc=dict(status='COMPLETE',arm=arm,family=r,trial=t,plan_sha256=plan,
                        stage1=v['stage1'],trace=v['trace'])
                if t==1:rc['ceiling']=v['ceiling']
                receipts15.append(rc)
                receipts20.append(dict(**{**rc,'trace':v['h20']},trace_H15=v['trace']))
    obs, enc, ceilings, produced=n.normalize(receipts15,masks,order,15,plan)
    units={k for k in keys if k[:2] in PARTIAL}
    check(len(units)==78 and tuple(produced)==keys and sum(ceilings['G0'].values())==6138,'SYNTHETIC_POPULATION')
    check(all(obs['G0'][k] is None and not ceilings['G0'][k[:3]] for k in units),'SYNTHETIC_INF')
    check(obs['G0'][1,order[0],order[0]+'A',1]==7 and obs['G0'][1,order[0],order[0]+'T',1] is None,'first success test')
    n.guard_g0_tau(obs['G0'],obs['G2a'],keys)
    tests.extend(('full 79872 and 6144', '78 retained failure units', 'first success can later be false','G0 identical gate'))
    cert=dict(rule_trigger_verified=True,nested_rng_verified=True,plan_sha256=plan)
    check(n.normalize(receipts20,masks,order,20,plan,cert)[0]==obs,'SYNTHETIC_NESTED_H20')
    tests.append('H20 nested byte common coverage')
    rejected('incomplete unit ledger',tests,lambda:n.ledger([],roster),'STOP_FULL_UNIT_COVERAGE')
    rejected('duplicate receipt',tests,lambda:n.normalize(receipts15+[receipts15[0]],masks,order,15,plan),'STOP_CELL_RECEIPT_IDENTITY')
    rejected('missing receipt',tests,lambda:n.normalize(receipts15[1:],masks,order,15,plan),'STOP_CELL_RECEIPT_COVERAGE')
    rejected('nontriggered extension',tests,lambda:n.normalize(receipts20,masks,order,20,plan),'STOP_H20_EXTENSION_RECEIPT')
    rejected('H20 common corrupted',tests,lambda:n.normalize([dict(receipts20[0],trace_H15=receipts20[0]['trace']),
             *receipts20[1:]],masks,order,20,plan,cert),'STOP_H20_PREFIX_MISMATCH')
    rejected('unbound input',tests,lambda:n.normalize([dict(receipts15[0],stage1=dict(receipts15[0]['stage1'],sha256='0'*64)),
            *receipts15[1:]],masks,order,15,plan),'STOP_RAW_RECEIPT_HASH')
    rejected('invalid G0 replay',tests,lambda:n.guard_g0_tau(obs['G0'],dict(obs['G2a'])|{keys[0]:11},keys),'STOP_SECTION7_G0_TAU_79872_MISMATCH')
    return tests

def historical(order):
    legacy=read(R/'REGRESSION_G0_G1_BASELINE.json')
    standard={Path(x['path']).name:x for x in legacy['input_hashes']}
    tau_paths={'G0':standard['RB1_TAU.csv'],'G1':standard['TAU.csv']}
    keys=n.roster(order)
    reports={}
    for arm in ('G0','G1'):
        item=tau_paths[arm]
        info(item['path'],item['sha256'])
        rs=rows(item['path'])
        misses=frozenset(k for k in keys if k[:2] in PARTIAL) if arm=='G0' else frozenset()
        values=n.historical_tau(rs,keys,arm,misses)
        check(len(values)==79872 and (len(misses)==78 if arm=='G0' else not misses),'HISTORICAL_POPULATION')
        r_guess=OUT.parent.parent/'v1_rb1_tuning/units/H15000/RB1/r01_t01' if arm=='G0' else G/'g1_tuning/r2/main/measurement/H15000/RB1_G1_B/r01_t01'
        receipt=r_guess/'COMPLETE.json'
        rc=read(receipt)
        check(rc['status']=='COMPLETE' and rc['r']==1 and rc['t']==1,'LEGACY_RECEIPT')
        main=r_guess/'local/decode_results_all.csv'
        alt=r_guess/'fallback/fallback_per_trial.csv'
        def tied(path):
            rel=str(path.relative_to(r_guess))
            return info(path,rc['hashes'][rel] if rel in rc['hashes'] else rc['hashes'][Path(rel).as_posix()])
        sources=[tied(main),tied(alt)]
        comp=[p+b for p in order for b in 'ATC']
        s1=rows(main)
        known={q['barcode']:n.bit(q,'success') for q in s1}
        raw=rows(alt)
        for q in raw:
            b=q['barcode']
            check(q['file_success']==('1' if known[b] else '0') and q['fallback_attempted']==('0' if known[b] else '1'),
                  'LEGACY_FALLBACK_BIND')
        if arm=='G1':
            proof=standard['CEILING.csv']
            info(proof['path'],proof['sha256'])
            subset=[q for q in rows(proof['path']) if int(q['r'])==1]
        else:
            cp=OUT.parent.parent/'v1_rb1_tuning/ceiling/r01/ceiling.csv'
            check(cp.exists(),'LEGACY_CEILING_PATH')
            completion=read(cp.with_name('COMPLETE.json'))
            proof=info(cp,completion['ceiling_sha256'] if 'ceiling_sha256' in completion else completion['hashes'][cp.name])
            subset=rows(cp)
        mask=dict.fromkeys(order,1)
        # The producer's ceiling is BP_possible; keep the published value for raw normalization.
        if all('BP_possible' in z and 'file' in z and 'inconsistent' in z and 'value_mismatch' in z and 'target_count' in z for z in subset):
            ceiling=n.one_ceiling(subset,comp,mask)
            ceiling_case='structural native table'
        else:
            ceiling={z['file']:int(z['ceiling']) for z in subset}
            check(set(ceiling)==set(comp),'LEGACY_CEILING_COVERAGE')
            ceiling_case='published verified table'
        raw_result=n.one_trial(s1,(x for x in raw if x['fallback_attempted']=='1'),comp,mask,ceiling,n.H15)
        check(all(values[1,b[:3],b,1]==v for b,v in raw_result.items()),'STOP_HISTORICAL_RAW_NORMALIZATION_MISMATCH '+arm)
        reports[arm]=dict(verified_tau_keys=len(values),raw_stage1_stage2_tau_matches=len(raw_result),cell='r01_t01',
            historical_tau=item,stage_files=sources,ceiling=proof,ceiling_case=ceiling_case)
    return reports

def main():
    order=read(P/'TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    tests=fixtures(order)
    previous=historical(order)
    put(OUT/'NORMALIZER_REGRESSION.json',dict(status='PASS',synthetic_tests=tests,historical=previous,
        normalizer=info(OUT/'section7_normalize.py'),test_code=info(Path(__file__)),
        prior_whole_statistical_regression=info(R/'REGRESSION_G0_G1_BASELINE.json'),
        G0_future_replay_gate='REQUIRED_79872_EXACT; THIS_PREPARATION_RAN_NO_FULL_REPLAY',
        full_G2_results_accessed=False))
if __name__=='__main__':
    main()
