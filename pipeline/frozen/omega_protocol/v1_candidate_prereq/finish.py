from gates import *
import gzip,difflib
from collections import Counter
from datetime import datetime
D=Q/'diagnostics'
def verify():
    for z in obj(Q/'GATE0_IDENTITY.json')['checks']:
        require(sha(z['path'])==z['actual']==z['expected'],'STOP_CANDIDATE_PREREQUISITE_IDENTITY_MISMATCH')
    for name in ['GATE2.csv','INSTRUMENTATION.csv','C3_GLOBAL_PAYLOAD.csv']:
        data=rows(Q/name);require(len(data)==2046 and {(int(z['r']),z['prefix']) for z in data}==available,'coverage '+name)
    require(sum(z['canary_equal']=='YES' for z in rows(Q/'C3_GLOBAL_PAYLOAD.csv'))==4,'payload canary coverage')
    checked=rows(Q/'FAIL_CLOSED_TEST_MANIFEST.csv');require(all(x['passed']=='True' for x in checked) and {x['test'][8:] for x in checked if x['test'].startswith('missing_')}==required,'required field negatives')
    counts={}
    for i in range(1,7):
        expected=6138*({1:3,2:576,3:1,4:3,5:1,6:1}[i])
        name=f'D{i}.csv'+('.gz' if i==2 else '');p=D/name
        with (gzip.open(p,'rt',encoding='utf8') if i==2 else p.open(encoding='utf8')) as f:
            next(f);size=sum(1 for _ in f)
        require(size==expected,'incomplete '+name)
        counts[name]={'rows':size,'sha256':sha(p)}
    return counts
if __name__=='__main__':
    counts=verify()
    # Sum observed non-overlapping batch windows by stage; not scheduler-only runtime.
    vals=rows(Q/'B1_RUNTIME_STAGES.csv')
    table(Q/'B1_RUNTIME_ARM_STAGE.csv',[dict(arm=a,stage=typ,native_invocations=sum(int(z['invocations']) for z in vals if z['arm']==a and z['stage']==typ),sum_observed_batch_stage_spans_s=sum(float(z['observed_span_including_pauses_s']) for z in vals if z['arm']==a and z['stage']==typ),total_native_invocation_union_s=sum(float(z['observed_native_invocation_union_s']) for z in vals if z['arm']==a and z['stage']==typ)) for a in 'AB' for typ in ['encode','decode']])
    branch=obj(Q/'CANDIDATE_PRERULES_DIAGNOSTIC_RECORD.json')
    info=dict(D1='Full selected 432 rows or positive raw weight in the respective frozen local/folder profile. Histograms are ordered d=1..288.',D2='Constraint passes before duplicate filtering / droplet attempts at that degree. final_accepts stored separately. Primary SELECTED, secondary ALL across every attempted graph and seed. NA for 0 attempts.',D3='M=payload-eligible count E, coverage=U/M, M_eff=(sum pv)^2/sum(pv^2); analytic weighted occupancy moments conditional on m per Note03 cond2. z is NA for zero null variance. Maximum multiplicity and excess over first copy both provided.',D4='288 minus union of observed neighbor indices at each D1 population.',D5='Graph counts before and including first BP success. Seed attempts include failed seeds. Raw logged per-seed counters retained.',D6='Frozen source peel_quality_score = 1,000,000 +100*min_ripple +10*avg_ripple +2*initial_ripple +0.5*max_ripple. Full-precision offline peel in ascending row order checked against all 6,138 printed native score/component rows. Note03 explicitly lists min=100 and avg=10, which agree. Note03 uses init_ripple as a short name for initial_ripple.',pv_file=str(R/'note03_freeze/cond2/pv_iid.csv'),pv_sha256=sha(R/'note03_freeze/cond2/pv_iid.csv'),pv_cond2_output_manifest_sha256=sha(R/'note03_freeze/cond2/diagnostics/output_manifest.csv'),graphs=6138,r=64,arm='RSD+B',artifacts=counts)
    put(D/'REFERENCE.json',info)
    old=SRC.read_text('utf8');new=(Q/'candidate_encoder_B.c').read_text('utf8')
    sources=sorted([*Q.glob('*.py'),*Q.glob('*.c'),*Q.glob('*.h'),*Q.glob('native_array*/probe.gdb')])
    diffs=Q/'implementation.diff'
    with diffs.open('x',encoding='utf8',newline='\n') as f:
        for p in sources:
            former=old if p.name=='candidate_encoder_B.c' else ''
            f.writelines(difflib.unified_diff(former.splitlines(True),p.read_text('utf8').splitlines(True),fromfile=str(SRC) if former else '/dev/null',tofile=str(p)))
    impl=dict(scope='Candidate prerequisite isolated copy. Full-list reference and probe run on frozen native executable. No candidate registered.',parent_source=str(SRC),parent_sha256=sha(SRC),frozen_native_A_sha256=sha(N/'encoder/A/QBLT_encoding_96.exe'),frozen_native_B_sha256=sha(EX),wrapper_v2_read_only_sha256=sha(B/'wrapper_v2_tuning_binding/pipeline.py'),reserved_execution_ids=sorted(IDS),sources={str(p.relative_to(Q)):sha(p) for p in sources},compiler=str(C/'gcc.exe'),compiler_sha256=sha(C/'gcc.exe'),build_commands=['gcc -std=c99 -O2 -o candidate_encoder_B.exe candidate_encoder_B.c -lm','gcc -std=c99 -O2 -o probe.exe probe.c -lm'],cwd=str(Q),binaries={p.name:sha(p) for p in [Q/'candidate_encoder_B.exe',Q/'probe.exe']},native_source_diff_sha256=sha(Q/'encoder_B.diff'),all_source_diff_sha256=sha(diffs),pmf_loader_negative_cases_sha256=sha(Q/'PMF_LOADER_REJECTIONS.csv'),scientific_changes='Only local distribution binding. D2/D5 integer writes to a separate diagnostic stream; global routine and selector unchanged.',templates='Native child argv taken from frozen logs; required fields checked before launching. Scientific files generated only in this directory.')
    put(Q/'IMPLEMENTATION_MANIFEST.json',impl)
    at=rows(Q/'ATTEMPT_LOG.csv')
    bad=Counter(x['Gate'] for x in at if x['result']=='FAILED')
    require(all(n<3 for n in bad.values()),'Three failures')
    for name in ['Gate1','Gate2','Gate3','U5','FailClosed','Instrumentation','NativeCDFRead','LoaderRejections']:
        require(any(x['Gate']==name and x['result']=='PASS' for x in at),name)
    rec=dict(status='READY_FOR_CANDIDATE_DESIGN',created_kst=now(),candidate_prerules_sha256=ID,freeze_record_sha256=sha(Q/'CANDIDATE_PRERULES_FREEZE_RECORD.json'),gate0='PASS',gate0_record_sha256=sha(Q/'GATE0_IDENTITY.json'),C1=branch['C1'],C2=branch['C2'],C3=branch['C3'],C4=branch['C4'],global_payload_only_rule='Rows 1297..1500, 0-based ASCII bytes [40:400] of each 416-bit droplet, native bit order plus LF per row. Excludes barcode, rowseed and CRC. Four canary payload streams compared directly.',global_payload_only_hash_manifest_sha256=sha(Q/'C3_GLOBAL_PAYLOAD.csv'),diagnostic_record_sha256=sha(Q/'CANDIDATE_PRERULES_DIAGNOSTIC_RECORD.json'),implementation_scope_valid=True,implementation_manifest_sha256=sha(Q/'IMPLEMENTATION_MANIFEST.json'),implementation_attempts=len(at),failed_attempts=dict(bad),attempt_log_sha256=sha(Q/'ATTEMPT_LOG.csv'),fail_closed_required_fields='PASS',fail_closed_regression='BYTE_IDENTICAL',regression_tau_checkpoints='IDENTICAL',fail_closed_test_manifest_sha256=sha(Q/'FAIL_CLOSED_TEST_MANIFEST.csv'),U5='PASS',u5_manifest_sha256=sha(Q/'U5_TEST_MANIFEST.csv'),gate1='BIT_IDENTICAL',gate2='PASS',gate3='PASS',gate3_local_activation='PASS',gate3_fixed_global='PASS',instrumentation='BYTE_IDENTICAL',available_scope=2046,historical_whole_encoding_hash_available='YES',global_reference_source='NATIVE_REPLAY',gate_hashes={n:sha(Q/n) for n in ['GATE1.json','GATE2.csv','GATE3.json','INSTRUMENTATION.csv']},RSD_B_D1_D6='COMPLETE',reference_summary_sha256=sha(D/'REFERENCE.json'),D1_D6_artifacts=counts,runtime_status='PARTIAL',runtime_hashes={p.name:sha(p) for p in Q.glob('B1_RUNTIME*')},candidate_generated=False,RB1_registered=False,candidate_scientific_evaluation_started=False,heldout_used=False)
    p=Q/'CANDIDATE_PREREQUISITE_VALIDATION_RECORD.json';put(p,rec);p.with_suffix('.sha256').write_text(sha(p)+'\n','ascii')
    print(rec['status'],sha(p),flush=True)

