"""Preparation only: hash existing TUNING inputs, write a new execution contract."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import csv,json,hashlib,shutil,math
P=Path(__file__).resolve().parent;E=P.parent;ROOT=E.parent
B=ROOT/'v1_baseline';Q=ROOT/'v1_candidate_prereq';T=ROOT/'v1_rb1_tuning';F=ROOT/'v1_freeze'
C=Path(r'$USER_PROFILE\.cache\qblt-reproduction-tools\cygwin\bin')
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def obj(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def put(n,x):
    with (P/n).open('x',encoding='utf8',newline='\n') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
def main():
    checked={}
    def check(p,h):
        p=Path(p)
        if 'heldout' in str(p).lower() or 'v1_finalist_prep' in str(p).lower() or p==F/'seed_manifest.csv':raise RuntimeError('STOP_PREP_FORBIDDEN_INPUT')
        if sha(p)!=h:raise RuntimeError('STOP_G1_INPUT_IDENTITY_MISMATCH '+str(p))
        checked[str(p)]=h
    fixed={E/'Global_Stage_PreRules_v1_FROZEN.md':'4f9a9d786ac6fa5cd1533c34ab4c139b587bf57899407570781a41b2d8c67ec2',E/'GLOBAL_STAGE_PREREQ_RECORD.json':'f993bb92a97a252daf32255b9edfa891363fbb3c84a1281bb74625e907db3c48',E/'PHASE_B_COMPLETION_RECORD.json':'414ba5abcbf715bd0004ea13f434a5ef1ed22d09895deef4649f04d884046aa9',E/'GLOBAL_IMPLEMENTATION_MANIFEST.json':'1c43e96218be25f29404126e307252d7fe6a99743fbeb4988fd216b2549780e3',E/'g1_freeze/CANDIDATE_G1_FREEZE_RECORD.json':'7fbf5630732ec525e9fe0523c2139d9bd3e13996b7a1c43fffe50f474463ebf7',E/'errata/GLOBAL_PRERULES_R3_SECTION5_ERRATUM_v1.md':'6d7241679c78e892cac53c96b7dab8a005341b97d6b8e2b8eff8608bb9f7ec22',B/'TUNING_SEED_SUBSET.csv':'373201738c604372df4a6df989d022cc046ec5a0411067b35cb4f243783611c9',B/'TUNING_PREFIX_ASSIGNMENTS.csv':'55a94634dc084f41cee051d1e445c79dc5fe3d2ea0567baf473f7a8bfefb1f5e',B/'MAIN_BATCH_PLAN.json':'9cfba8d875995c312f917436d72f4999167310c94874b448484790a0af9b8595',B/'D2_AUDIT_SUBSET.csv':'e5976558991fc88efc13186d10717ae031cea1a6fa9581fd6d9c535f1239f3c8',F/'source_hash_list.csv':'79ec1254746823e5981897c438cd07abadc427538bf7d7c5753fff48eb68ed24',ROOT/'v1_pilot/scheduler_spec.json':'36f7106fe2090046fa33a5cdda43af7f904a611623a0e28dc19d161207e8c7ea',T/'RB1_TUNING_RESULT_RECORD.json':'04763316d94b291d4b17469a3ac520184368361162860f4b201b37d1ef2051b5',B/'BASELINE_INPUT_HASHES.csv':'02f6b1fea7719042c666558503f4741073ec2bc284ee94c6332311eb4f5f7305',F/'input/Omega_Baseline_Evaluation_Protocol_v1.md':'c39a1b062a79f1274bb6478f06516a43cdaa8b197d29b2f36eb006938e115b09',Path('$USER_PROFILE/Downloads/Omega_Candidate_Stage_PreRules_v1_DRAFT_r4.md'):'a89e973e9b8b900bb718a8f59d91be4c43cb01f382345a39b5e00926c70def4e'}
    for p,h in fixed.items():check(p,h)
    phase=obj(E/'GLOBAL_STAGE_PREREQ_RECORD.json')
    assert phase['status']=='READY_FOR_G1_TUNING_APPROVAL' and not phase['g1_tuning_started']
    names=['GLOBAL_ENCODER_IMPLEMENTATION.json','DEFF_IMPLEMENTATION.json','GG1_ARRAY_IDENTITY.json','GG2_GLOBAL_IDENTITY.json','GG2_GLOBAL_IDENTITY.csv','P0_REPLAY_RECORD.json','GG3_CANARY_FORCED_D1.json','GG4_FAILCLOSED_INSTRUMENTATION.json','DERIVED_BASELINE_2048.json','DERIVED_BASELINE_2048.csv','DERIVED_BASELINE_2048_SUMMARY.csv','CANDIDATE_REGISTRY_GLOBAL_v1.csv','global_winner_selection.py']
    impl=obj(E/'GLOBAL_IMPLEMENTATION_MANIFEST.json')
    for n in names:
        h=phase['output_hashes'].get(n)
        if n=='GLOBAL_ENCODER_IMPLEMENTATION.json':h=impl['encoder_implementation_record_sha256']
        if n=='DEFF_IMPLEMENTATION.json':h=impl['decoder_implementation_record_sha256']
        check(E/n,h)
    for n,h in impl['implementation_files'].items():check(E/n,h)
    g1=obj(E/'g1_freeze/CANDIDATE_G1_FREEZE_RECORD.json')
    for n,h in g1['artifacts'].items():check(E/'g1_freeze'/n,h)
    rb=obj(T/'RB1_TUNING_RESULT_RECORD.json')
    rbpmf=Q/'rb1_freeze/RB1_LOADER_INPUT.pmf';check(rbpmf,'a42489ebadb597cd15c06338372c1c3b1a407ef4262ddbbd0a456fb1284a3a14')
    sources={Path(x['path']).name:{'path':x['path'],'sha256':x['sha256']} for x in rows(F/'source_hash_list.csv')}
    assert len(sources)==96
    for s in sources.values():check(s['path'],s['sha256'])
    plan=obj(B/'MAIN_BATCH_PLAN.json');prefixes=plan['prefixes'];seeds=rows(B/'TUNING_SEED_SUBSET.csv');assign=rows(B/'TUNING_PREFIX_ASSIGNMENTS.csv')
    assert len(assign)==2048 and len({(x['r'],x['prefix']) for x in assign})==2048
    assert all(x['area']=='TUNING' for x in seeds)
    sm={(x['namespace'],int(x['r']),x['t']):int(x['uint32']) for x in seeds}
    assert len(sm)==960 and {r for ns,r,t in sm}==set(range(1,65))
    for x in assign:
        r=int(x['r']);i=prefixes.index(x['prefix'])+1
        assert int(x['local_seed'])==(sm['LOCAL',r,'']+1009*i)&0xffffffff
        assert int(x['gseed'])==(sm['GLOBAL',r,'']+1009*i)&0xffffffff
    templates={}
    for stage in ('sample','cluster','local','fallback'):
        m=obj(B/f'units/H15000/B/r01_t01/logs/{stage}.json');check(m['parent_path'],m['parent_sha256']);templates[stage]={'path':m['parent_path'],'sha256':m['parent_sha256'],'argv':m['argv']}
    # Verify native script dependencies from the original frozen code list.
    check(F/'code_hash_list.csv','f0d0f4875adc5eb00f2ad18ec72f51d4024d6a9f79a597db7ae1df2799bae606')
    for x in rows(F/'code_hash_list.csv'):
        if '/decoder/' in x['path'].replace('\\','/'):check(x['path'],x['sha256'])
    tools={}
    for n in ('bash.exe','python3.12.exe','cygwin1.dll'):
        p=C/n
        if not p.is_file():raise RuntimeError('STOP_REQUIRED_RUNTIME_MISSING '+str(p))
        checked[str(p)]=sha(p);tools[n]={'path':str(p),'sha256':sha(p),'anchor':'observed_runtime_hash; not represented as historical frozen digest'}
    # Reuse and verify existing G0 derived datasets, never rerun their scientific measurements.
    derived=obj(E/'DERIVED_BASELINE_2048.json')
    for x in derived['provenance']:
        check(x['derived_path'],x['derived_sha256']);check(x['source'],x['source_sha256'])
    budget_path=B/'DISK_BUDGET_ESTIMATE.json'
    expected_budget=None
    with (B/'BASELINE_INPUT_HASHES.csv').open(encoding='utf-8-sig',newline='') as f:
        for x in csv.DictReader(f):
            if x['path']==str(budget_path):expected_budget=x['sha256'];break
    if expected_budget:check(budget_path,expected_budget)
    else:checked[str(budget_path)]=sha(budget_path)
    old=obj(budget_path);factor=2048/2046
    sidecars=2*2048*13*262144;other=8*1024**3;reserve=10*1024**3
    h15=math.ceil((old['persistent_retained_H15000_bytes']+old['peak_live_intermediate_H15000_bytes'])*factor)+sidecars+other+reserve
    # Both G1 arms H15+H20, plus the incremental H20 pass for both existing G0 arms.
    h20=math.ceil((old['persistent_retained_H20000_bytes']+(old['persistent_retained_H20000_bytes']-old['persistent_retained_H15000_bytes'])+old['peak_live_intermediate_H20000_bytes'])*factor)+sidecars+other+reserve
    free=shutil.disk_usage(E).free
    disk={'status':'PASS' if free>=max(h15,h20) else 'STOP_G1_DISK_CAPACITY','free_bytes':free,'H15000_required_additional_peak_bytes':h15,'H20000_four_arm_required_additional_peak_bytes':h20,'margin_after_worst_case_bytes':free-max(h15,h20),'historical_budget_path':str(budget_path),'historical_budget_sha256':sha(budget_path),'historical_budget_anchored':bool(expected_budget),'population_factor':factor,'G0_H15000_data_already_on_disk':True,'G0_extension_increment_bytes':old['persistent_retained_H20000_bytes']-old['persistent_retained_H15000_bytes'],'new_diagnostic_sidecar_allowance_bytes':sidecars,'additional_diagnostics_allowance_bytes':other,'free_reserve_bytes':reserve,'concurrent_processes':4,'scratch_peak_policy':'One logical 4-family batch maximum; retain scientific records, verified COMPLETE, diagnostic/CRN evidence; only then remove replayable intermediate files with a deletion manifest. No deletion performed during preparation.','estimate_not_observed_G1_usage':True,'runtime_recheck_required':True}
    put('DISK_CAPACITY_CHECK.json',disk)
    if disk['status']!='PASS':raise RuntimeError(disk['status'])
    enc=obj(E/'GLOBAL_ENCODER_IMPLEMENTATION.json');deff=obj(E/'DEFF_IMPLEMENTATION.json')
    binding={'schema':1,'area':'TUNING','preparation_scope':'PREPARATION_ONLY; no scientific process launched','run_root':str(E/'g1_tuning_run_v1'),'r3_sha256':fixed[E/'Global_Stage_PreRules_v1_FROZEN.md'],'erratum_sha256':fixed[E/'errata/GLOBAL_PRERULES_R3_SECTION5_ERRATUM_v1.md'],'global_PMF':{'path':str(E/'g1_freeze/CANDIDATE_G1_LOADER_INPUT.pmf'),'sha256':g1['artifacts']['CANDIDATE_G1_LOADER_INPUT.pmf']},'local_RB1_PMF':{'path':str(rbpmf),'sha256':sha(rbpmf)},'fixed':rb['execution_config'],'prefixes':prefixes,'assignments':assign,'sampling_seeds':{f'{r}:{t}':sm['SAMPLING',r,str(t)] for r in range(1,65) for t in range(1,14)},'sources':sources,'encoders':{role:{'path':enc['encoders'][parent]['exe'],'sha256':enc['encoders'][parent]['exe_sha256']} for role,parent in [('RSD_G1_B','RSD_B'),('RB1_G1_B','RB1_B')]},'decoder_templates':templates,'deff_decoder':{'path':deff['instrumented_path'],'sha256':deff['instrumented_sha256']},'runtime':tools,'protected_input_hashes':checked,'no_available_pair_filter':True,'primary_pairs_per_arm':2048,'units_per_arm':79872,'runtime_disk_floor_bytes':reserve+math.ceil(old['peak_live_intermediate_H20000_bytes']/104*4),'retention_policy':'verified persistent outputs first; bounded scratch with deletion manifest','phase_B_complete_record_sha256':sha(E/'PHASE_B_COMPLETION_RECORD.json')}
    put('INPUT_BINDING.json',binding)
    (P/'INPUT_BINDING.sha256').write_text(sha(P/'INPUT_BINDING.json')+'\n',encoding='ascii')
    put('INPUT_INTEGRITY_CHECK.json',{'status':'PASS','checked_files':checked,'file_count':len(checked),'seed_area':'TUNING_ONLY','seed_rows':len(seeds),'family_prefix_pairs':len(assign),'existing_gates':'REUSED_BY_HASH_NO_RERUN','heldout_files_accessed':False,'mixed_area_seed_manifest_opened':False,'new_encoder_or_decoder_processes':0,'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat()})
    print(json.dumps({'status':'INPUTS_AND_DISK_PASS','checked_files':len(checked),'free_bytes':free,'required_peak_bytes':h20,'margin_bytes':free-h20},ensure_ascii=False))
if __name__=='__main__':main()
