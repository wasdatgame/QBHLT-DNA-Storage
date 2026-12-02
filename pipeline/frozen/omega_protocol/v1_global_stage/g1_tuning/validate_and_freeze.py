"""Complete pre-scientific validation and freeze; never starts science."""
from support import *
import ast,copy
import runner
from analysis_core import metric,gates,expansion
def main():
    for p in P.glob('*.py'):ast.parse(read(p),filename=str(p))
    tests=[];cfg=runner.profile(ROLES[0],1,'ACA',1,'encoder',runner.binding()['prefixes'])
    for k in cfg:
        bad=copy.deepcopy(cfg);del bad[k]
        try:runner.validate(bad);raise AssertionError('Unexpected missing-field pass')
        except RuntimeError as e:require(str(e)==runner.MISSING,'STOP_WRAPPER_VALIDATION')
        tests.append('missing '+k)
    for k,v in [('area','HELDOUT'),('arm','A'),('global_tuple_id','G0'),('GLOBAL_POLICY','FROZEN_G1_PMF'),('global_seed',0),('local_seed',0),('TRIALS',30),('MAX_FOLDER_RSN',20000),('deff_dump_enabled',False)]:
        bad=copy.deepcopy(cfg);bad[k]=v
        try:runner.validate(bad);raise AssertionError('Unexpected changed-field pass')
        except RuntimeError:tests.append('rejected changed '+k)
    count=0
    for role in ROLES:
        for r in range(1,65):
            for g in runner.binding()['prefixes']:
                c=runner.profile(role,r,g,1,'encoder',runner.binding()['prefixes']);runner.validate(c,verify_files=False);require(c['global_seed']>0,'STOP_G1_PROBE_ZERO_SEED_DOMAIN');count+=1
            for t in range(1,14):
                c=runner.profile(role,r,'ACA',t,'sample',runner.binding()['prefixes']);runner.validate(c,verify_files=False)
        for stage in ['encoder','sample','cluster','local','fallback']:
            c=runner.profile(role,1,'ACA',1,stage,runner.binding()['prefixes']);runner.check_invocation(c,runner.invocation(c))
    require(count==4096,'STOP_WRAPPER_KEY_COUNT')
    # Replay only numerical analysis on already-frozen derived G0 rows.
    from scientific_analysis import old_data
    base,ceil=old_data();failed={(21,'TCG'),(49,'GAG')}
    out=gates(base['RB1_B'],[base['RSD_B']],failed,failed,ceil['RB1_B'],[ceil['RSD_B']])
    require(base['RB1_B']['E_R_H090']==8603.878705929488 and base['RB1_B']['H090']==7000 and out['gates']==dict.fromkeys('ABCD','PASS'),'STOP_G1_ANALYSIS_CODE_UNVERIFIED')
    badceil=dict(ceil['RB1_B']);successkey=next(k for k,v in badceil.items() if v);badceil[successkey]=0
    require(gates(base['RB1_B'],[base['RSD_B']],failed|{(1,'ACA')},failed,badceil,[ceil['RSD_B']])['gates']['C']=='FAIL','STOP_ANALYSIS_SYNTHETIC_VALIDATION')
    require(gates(base['RB1_B'],[base['RSD_B']],failed,failed,badceil,[ceil['RSD_B']])['gates']['D']=='FAIL','STOP_ANALYSIS_SYNTHETIC_VALIDATION')
    qrecord=Q/'CANDIDATE_PREREQUISITE_VALIDATION_RECORD.json';qr=obj(qrecord)
    # Anchor this historical record through its already-frozen digest sidecar.
    verified(qrecord,(Q/'CANDIDATE_PREREQUISITE_VALIDATION_RECORD.sha256').read_text().strip())
    verified(Q/'GATE1.json',qr['gate_hashes']['GATE1.json']);nativeh=obj(Q/'GATE1.json')['file_sha256'];verified(Q/'native_rsd.pmf',nativeh)
    refs={str(Q/'diagnostics'/name):x['sha256'] for name,x in qr['D1_D6_artifacts'].items()}
    tr=obj(T/'RB1_TUNING_RESULT_RECORD.json')
    refs.update({str(T/name):h for name,h in tr['artifact_hashes'].items() if name.replace('\\','/').startswith('diagnostics/RB1/')})
    for p,h in refs.items():verified(p,h)
    put(P/'DIAGNOSTIC_BINDING.json',dict(native_RSD_pmf_sha256=nativeh,native_RSD_array_gate_reused_sha256=sha(Q/'GATE1.json'),local_diagnostic_reference_hashes=refs,D2_RSD_missing_pairs=[[21,'TCG'],[49,'GAG']],D2_replay='Only if these G1 RSD pairs succeed: already-frozen RB1_B_global binary + verified native RSD local PMF + G1 global PMF; excluded from primary; full scientific H/droplet/oligo must match G1 primary before using counters. No new encoder binary; no G0 or old Gate rerun.',D_eff_mask='Per target-file unit; only its local 288 symbols can be recovered at local-read endpoint; remaining 576 start unrecovered.',D12_consensus_retention='All clustered consensus is an input to final diagnostic replay and is retained. Only sample read TXT outside evidence may be deleted.'))
    # Add permanent consensus inputs to the measured disk budget, retaining v1.
    disk=obj(P/'G1_DISK_PREFLIGHT.json');census=obj(P/'DISK_SIZE_MEASUREMENTS.json')
    extra=2*census['folders'][3]['categories']['scratch/clustered']['bytes']
    history=P/'preflight_history';history.mkdir(exist_ok=True);shutil.copyfile(P/'G1_DISK_PREFLIGHT.json',history/'G1_DISK_PREFLIGHT_v1.json')
    disk['supersedes_sha256']=sha(history/'G1_DISK_PREFLIGHT_v1.json');disk['estimate_components_bytes']['permanent_D12_consensus_inputs']=extra
    disk['expected_peak_bytes']+=extra;disk['required_free_bytes_1_5x']=math.ceil(1.5*disk['expected_peak_bytes']);disk['free_bytes']=shutil.disk_usage(P).free
    disk['status']='PASS' if disk['free_bytes']>=disk['required_free_bytes_1_5x'] else 'STOP_G1_DISK_INSUFFICIENT'
    (P/'G1_DISK_PREFLIGHT.json').write_text(json.dumps(disk,indent=2)+'\n',encoding='utf8')
    require(disk['status']=='PASS','STOP_G1_DISK_INSUFFICIENT')
    # All code is now fixed before any G1 encoding or diagnostic outcome.
    codes={p.name:sha(p) for p in P.glob('*.py')}
    put(P/'G1_ANALYSIS_CODE_FREEZE.json',dict(status='FROZEN_BEFORE_G1_RESULTS',code_hashes=codes,derived_validation_sha256=sha(P/'ANALYSIS_CORE_VALIDATION.json'),validation_reproduction='PASS',baseline_expected=dict(E_R_H090=8603.878705929488,H090=7000,gates=out['gates']),diagnostic_binding_sha256=sha(P/'DIAGNOSTIC_BINDING.json'),analysis_attempts_failed=0,scientific_execution_started=False,at=now()))
    put(P/'G1_TUNING_IMPLEMENTATION.json',dict(code_hashes=codes,runner_sha256=sha(P/'runner.py'),required_field_rejection_tests=len(tests),validated_encoding_configs=4096,validated_decode_configs=1664,native_scientific_processes_launched=0,existing_gates_rerun=False,compiler_only_probe_record_sha256=sha(P/'G1_DEGREE_REPLAY_PROBE.json')))
    put(P/'EXECUTION_READY.json',dict(status='PASS',T0='PASS',T1='PASS',T2_decoder='PASS',T2_analysis='FROZEN',T2_disk='PASS',code_hashes=codes,input_binding_sha256=sha(P/'INPUT_BINDING.json'),analysis_freeze_sha256=sha(P/'G1_ANALYSIS_CODE_FREEZE.json'),disk_preflight_sha256=sha(P/'G1_DISK_PREFLIGHT.json'),implementation_sha256=sha(P/'G1_TUNING_IMPLEMENTATION.json'),at=now()))
    print(json.dumps(dict(status='EXECUTION_READY',validated_encoding_configs=4096,validated_decode_configs=1664,analysis_freeze_sha256=sha(P/'G1_ANALYSIS_CODE_FREEZE.json'),disk_required_free_bytes=disk['required_free_bytes_1_5x'],free_bytes=disk['free_bytes'])))
if __name__=='__main__':main()
