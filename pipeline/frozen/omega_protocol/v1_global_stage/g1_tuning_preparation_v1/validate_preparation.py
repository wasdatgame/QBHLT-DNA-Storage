"""Pure Python validation of the new invocation boundary; no old gate/experiment rerun."""
from pathlib import Path
import ast,copy,csv,json,hashlib,shutil,datetime
import g1_fail_closed_runner as r
P=Path(__file__).resolve().parent;E=P.parent
def put(n,d):r.put(P/n,d)
def main():
    for p in P.glob('*.py'):ast.parse(p.read_text('utf-8'),filename=str(p))
    calls=[]
    def forbidden(*args,**kwargs):calls.append(True);raise AssertionError('NO_NATIVE_PROCESS_ALLOWED_IN_PREPARATION')
    r.subprocess.run=forbidden
    b=r.binding();cfg=r.profile('RSD_G1_B',1,'ACA',1,'encoder',b['prefixes']);tests=[]
    def rejects(name,fn,expected):
        try:fn();actual='UNEXPECTED_PASS'
        except RuntimeError as e:actual=str(e).split(' ')[0]
        assert actual==expected,(name,actual,expected)
        tests.append(dict(test=name,status='PASS',observed=actual))
    for field in cfg:
        bad=copy.deepcopy(cfg);del bad[field]
        rejects('missing_'+field,lambda x=bad:r.validate(x),r.MISSING)
    for field,value in [('area','HELDOUT'),('arm','A'),('execution_id','RSD_G0_B'),('local_seed',1),('global_seed',1),('sampling_seed',1),('TRIALS',30),('graphs_per_seed',1001),('max_seed_attempts',6),('global_pmf_sha256','0'*64),('global_pmf_path',str(E/'global_build/NATIVE_G0_CANONICAL.pmf')),('local_tuple_id','RB1'),('global_tuple_id','G2'),('GLOBAL_POLICY','G0'),('FILE_SUB_RATE',0),('workers',4),('threads',4),('output_root',str(E.parent/'v1_baseline')),('deff_dump_enabled',False),('r',True),('active_prefixes',list(reversed(b['prefixes']))),('candidate_id','OTHER')]:
        bad=copy.deepcopy(cfg);bad[field]=value
        expected='STOP_G1_FORBIDDEN_AREA' if field in ('area','arm','execution_id') else r.MISMATCH
        rejects('changed_'+field,lambda x=bad:r.validate(x),expected)
    inv=r.invocation(cfg)
    for name,mutate in [('cli_seed',lambda x:x['argv'].__setitem__(x['argv'].index('--seed')+1,'1')),('env_seed',lambda x:x['controlled_environment'].__setitem__('SAMPLING_SEED','1')),('binary',lambda x:x['executable'].__setitem__('path',str(E/'global_build/RSD_A_global.exe'))),('output_path',lambda x:x.__setitem__('cwd',str(E.parent/'v1_finalist_prep')))]:
        bad=copy.deepcopy(inv);mutate(bad);rejects('invocation_'+name,lambda x=bad:r.check_invocation(cfg,x),r.MISMATCH)
    rejects('unclassified_exit',lambda:r.classify_encoder(1,'allocation failure'),'STOP_UNCLASSIFIED_ENCODER_FAILURE')
    assert r.classify_encoder(1,'[local1][FATAL] all 5 encoding-seed attempts failed\n')=='LOCAL_PREFIX_FAILURE'
    assert r.classify_encoder(1,'[local][SELECTED]\n'*3+'[global][FATAL] constraint/duplicate stuck: accepted=0, MAX_ATTEMPT=200000, constraint_reject_total=200000, duplicate_reject_total=0\n')=='GLOBAL_PREFIX_FAILURE'
    outcomes=r.failure_rows(cfg);assert len(outcomes['tau'])==39 and len(outcomes['checkpoints'])==624 and len(outcomes['ceiling'])==3
    assert all(x['tau']=='INF' for x in outcomes['tau']) and all(x['success']==0 for x in outcomes['checkpoints'])
    tests.append(dict(test='synthetic_failure_classification_and_fixed_denominators',status='PASS',observed='39 INF; 624 zero checkpoints; 3 ceiling failures'))
    # Exhaust all planned keys with no child process. This is not GG1-4 rerun.
    count=0;sampling=0;roles=['RSD_G1_B','RB1_G1_B'];encoder_jobs=[];decode_jobs=[]
    for role in roles:
        for family in range(1,65):
            for prefix in b['prefixes']:
                c=r.profile(role,family,prefix,1,'encoder',b['prefixes']);r.validate(c,verify_files=False);count+=1
                encoder_jobs.append(dict(role=role,r=family,prefix=prefix,local_seed=c['local_seed'],global_seed=c['global_seed']))
            for t in range(1,14):
                c=r.profile(role,family,b['prefixes'][0],t,'sample',b['prefixes']);r.validate(c,verify_files=False);sampling+=1
                decode_jobs.append(dict(role=role,r=family,t=t,sampling_seed=c['sampling_seed']))
    assert count==4096 and sampling==1664
    assert all(any(x['role']==role and x['r']==family and x['prefix']==prefix for x in encoder_jobs) for role in roles for family,prefix in [(21,'TCG'),(49,'GAG')])
    for role in roles:
        for stage in ('encoder','sample','cluster','local','fallback'):
            c=r.profile(role,1,'ACA',1,stage,b['prefixes']);spec=r.invocation(c);r.check_invocation(c,spec)
            put(f'{role}_{stage}_CONFIG.json',c)
            put(f'EXAMPLE_{role}_{stage}.json',{'config':c,'invocation':spec,'executed':False})
    assert not calls and not Path(b['run_root']).exists()
    tests.append(dict(test='all_planned_configurations',status='PASS',observed=f'{count} encoding keys; {sampling} family-trial decode keys; both former G0 failure keys retained'))
    put('NEW_RUNNER_VALIDATION.json',{'status':'PASS','tests':tests,'test_count':len(tests),'native_process_launches':0,'existing_gates_rerun':False,'scientific_experiments_rerun':False,'heldout_accessed':False,'testing_scope':'NEW wrapper schema/argv/environment failure injection and synthetic failure routing only; not a new scientific-equivalence assertion','runner_sha256':r.sha(P/'g1_fail_closed_runner.py'),'tester_sha256':r.sha(Path(__file__))})
    for name,data in [('ENCODING_PLAN.csv',encoder_jobs),('DECODING_PLAN.csv',decode_jobs)]:
        with (P/name).open('x',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
    plan={'status':'PREPARED_NOT_STARTED','area':'TUNING','roles':roles,'baseline_roles_reused':['RSD_G0_B','RB1_G0_B'],'families':64,'prefixes':b['prefixes'],'prefix_file_suffixes':['A','T','C'],'trials':13,'internal_trials':1,'primary_pairs_per_role':2048,'units_per_role':79872,'encoding_jobs':4096,'family_trial_decoding_jobs':1664,'H_initial':15000,'H_extension':20000,'batches':[{'id':i,'families':list(range(4*i-3,4*i+1)),'arm_order':roles,'native_children_max':4,'internal_workers':1,'internal_threads':1,'performance_metrics_in_batch_report':False} for i in range(1,17)],'run_root':b['run_root'],'encode_failure':'Preserve failed prefix; 39 tau=INF, all success checkpoints=0, 3 ceiling failures; no seed replacement; never decode partial files','G0_failed_keys_not_prefiltered':[[21,'TCG'],[49,'GAG']],'local_invariance':'At actual G1 encoding, compare local H/droplet/oligo against existing hash-anchored same-local G0 evidence, including preserved P0 partial local outputs','runtime_checks':['per-stage frozen input and executable hash','CLI/env/effective config exact agreement','per-stage disk floor and at least one of four OS lock slots','all 32 encoding dispositions before pooling','previous stage output hashes before next stage','prior batch gates before next batch','first-batch new candidate determinism before batch2','CRN input contract and frozen 72-unit subset read-order evidence for each new arm','D1-D13 and G-D1-D4 retained/derived per original r3; D_eff from validated local state dump','only one final analysis after all complete batches and extension decision'],'extension_rule':'One end-of-batches decision: any of four B tuples with P15000<0.90 and ceiling>=0.90 -> all four H20000. Preserve/re-censor H15000 tau and checkpoints; read order unchanged; mismatch STOP.','analysis_rules':'Original r3 Gates A-D, conditional comparisons and frozen global_winner_selection.py; no interim tuning or replacement candidate','end_to_end_scientific_controller':'Not auto-dispatched by this preparation. This package provides the fail-closed stage executor and exact job plan; the controlling scientific run must complete determinism/CRN, diagnostics, extension and one-shot analysis checks before reporting scientific completion.','read_only_originals':True,'old_gates_rerun':False,'heldout_execution':'FORBIDDEN','scientific_start_in_this_task':False}
    put('G1_TUNING_EXECUTION_PLAN.json',plan)
    put('PREPARATION_STATUS.json',{'status':'G1_TUNING_EXECUTION_PREPARATION_COMPLETE','erratum_appended':True,'input_integrity':'PASS','new_runner_validation':'PASS','disk_capacity':'PASS','native_processes_launched':0,'G1_scientific_execution_started':False,'heldout_accessed':False})
    codes={p.name:r.sha(p) for p in P.glob('*.py')}
    outputs={p.name:r.sha(p) for p in P.iterdir() if p.is_file() and p.suffix!='.py'}
    disk=r.obj(P/'DISK_CAPACITY_CHECK.json')
    put('G1_TUNING_PREPARATION_RECORD.json',{'status':'G1_TUNING_EXECUTION_PREPARATION_COMPLETE','recorded_at_kst':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(),'task_scope':'Append erratum and prepare execution only','r3_sha256':b['r3_sha256'],'erratum_path':str(E/'errata/GLOBAL_PRERULES_R3_SECTION5_ERRATUM_v1.md'),'erratum_sha256':b['erratum_sha256'],'input_binding_sha256':r.sha(P/'INPUT_BINDING.json'),'code_hashes':codes,'output_hashes':outputs,'input_integrity':'PASS','new_fail_closed_runner':'PASS_PURE_VALIDATION','disk_capacity':disk,'old_gates_reused_not_rerun':True,'native_scientific_processes_launched':0,'G1_tuning_started':False,'HELDOUT_accessed':False,'original_phase_B_record_unchanged':True,'scope_limit':'Stage invocation boundary and job/resource preparation; data-dependent runtime validations are still mandatory during the scientific run.'})
    print(json.dumps({'status':'G1_TUNING_EXECUTION_PREPARATION_COMPLETE','validation_tests':len(tests),'encoding_jobs':count,'decoding_jobs':sampling,'native_child_processes':0},ensure_ascii=False))
if __name__=='__main__':main()
