"""Phase B-0. Read, inventory and verify only. No scientific subprocesses."""
from pathlib import Path
import csv, json, hashlib, shutil, math, subprocess, sys, re, collections
B=Path(__file__).resolve().parents[1]
F,D,P=[B.parent/n for n in ('v1_freeze','v1_diagnostics','v1_pilot')]
ROOT=B.parents[1]
GiB=2**30
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def js(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def put(n,data):
    with (B/n).open('x',encoding='utf-8',newline='\n') as f:f.write(data)
def dump(n,x):put(n,json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def table(n,rr):
    with (B/n).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rr[0].keys(),lineterminator='\n');w.writeheader();w.writerows(rr)
def check(value,code):
    if not value:raise RuntimeError(code)
def seal(n):put(str(Path(n).with_suffix('.sha256')),sha(B/n))
def checked(p,h,code):check(p.is_file() and sha(p)==h,code)
def disk_budget():
    inventory=[]; job=collections.defaultdict(collections.Counter);total=collections.Counter()
    for arm in 'AB':
        for stage in ('encode','decode'):
            root=P/'batches'/f'{stage}_{arm}'
            for p in root.rglob('*'):
                if not p.is_file():continue
                rel=p.relative_to(root).parts
                if stage=='encode':category='fixed' if rel[0]=='artifact' else 'encoding_audit'
                elif rel[0]=='science' and rel[2] in ('samples','clustered') and p.suffix=='.txt':category='local_intermediate'
                elif rel[0]=='science' and rel[2]=='fallback' and p.name in ('fallback_decoding_results.csv','fallback_per_trial.csv'):category='depth_science'
                else:category='other_science'
                key=rel[1] if stage=='decode' and rel[0]=='science' else 'batch'
                size=p.stat().st_size
                job[arm,key][category]+=size;total[category]+=size
                inventory.append(dict(stage=stage,arm=arm,classification=category,path=str(p),bytes=size))
    table('PILOT_DISK_INVENTORY.csv',inventory)
    # Preserve room for required per-checkpoint audit hashes and native state/read observations.
    # The native decoder stores its fallback read map in RAM; disk scratch is budgeted from D2 observation files.
    obs=[]
    for cap in (15,20):
        root=D/f'runs/Run{cap}';records=[]
        for f in root.rglob('*.indices'):
            tracefiles=[f,f.with_suffix('.states'),f.with_suffix('.recovered')]
            check(all(p.is_file() for p in tracefiles),'Missing D2 trace-size basis')
            records.append(sum(p.stat().st_size for p in tracefiles))
        check(records,'Missing D2 trace-size basis')
        obs.append(dict(H=cap*1000,units=len(records),max_unit_bytes=max(records),sum_bytes=sum(records)))
    # Upper bound at the representation used in D2, including even an entirely recovered graph.
    recovered_max=864*(2+90+1)+16
    observed15=max(obs[0]['max_unit_bytes'],15000*5+15*recovered_max+16*14000)
    trace15=96*observed15
    trace20=max(math.ceil(trace15*4/3),96*obs[1]['max_unit_bytes'])
    full_jobs=64*13*2;batch_jobs=4*13*2
    max_local=max(v['local_intermediate'] for v in job.values())
    fixed=math.ceil(total['fixed']*64/3)
    enc_audit=math.ceil(total['encoding_audit']*64/3)
    other=math.ceil(total['other_science']*full_jobs/18)
    depth=math.ceil(total['depth_science']*full_jobs/18)
    # Extra persistent bound per checkpoint for canonical results and identity/state hashes; audit logs and deletion journal per file.
    audit15=full_jobs*96*(16*1024+4096)
    audit20=full_jobs*96*(21*1024+4096)
    audit_common=3*GiB # ceiling drivers' inputs/outputs, replay gate, final tables, manifests, directory allocation
    science15=enc_audit+other+depth+audit15+audit_common
    # Retain the H15 scientific record as well as H20 if native replay is required.
    science20=science15+other+math.ceil(depth*4/3)+audit20
    inter15=full_jobs*(max_local+trace15)
    inter20=inter15+full_jobs*(max_local+trace20)
    peak15=batch_jobs*(max_local+trace15)
    peak20=batch_jobs*(max_local+trace20)
    free=shutil.disk_usage(B).free
    policy='DELETE_REPLAYABLE_INTERMEDIATE_AFTER_COMPLETE'
    est=dict(filesystem=B.drive,baseline_path=str(B),free_bytes_before_run=free,pilot_fixed_bytes_measured=total['fixed'],
        pilot_scientific_bytes_measured=total['encoding_audit']+total['other_science']+total['depth_science'],
        pilot_intermediate_bytes_measured=total['local_intermediate'],measured_classes=dict(total),pilot_canonical_decode_jobs=18,main_jobs_per_full_pass=full_jobs,
        logical_batch_jobs=batch_jobs,max_measured_local_scratch_bytes_per_job=max_local,trace_size_basis=obs,trace15_reserved_per_job_bytes=trace15,trace20_reserved_per_job_bytes=trace20,
        estimation_method='Canonical PILOT file sizes. Fixed and encoding logs scale 64/3. Science per job scales 1664/18. Local H-independent scratch uses largest measured full-prefix job. H-dependent read-index, RNG and recovery scratch uses D2 sizes and an all-recovered upper allowance. Only depth-dependent single-pass parts scale 4/3. H20 worst case retains H15 scientific records and includes a separate stateless H20 pass in cumulative totals. Under cleanup only one logical batch of scratch is live. 3 GiB extra common audit/ceiling allowance; per-unit journal and checkpoint allowances separately included.',
        persistent_scientific_allowance_by_pass=dict(per_checkpoint_bytes=1024,per_unit_journal_bytes=4096,extra_common_bytes=audit_common),
        estimated_fixed_main_bytes=fixed,estimated_scientific_H15000_bytes=science15,estimated_scientific_H20000_bytes=science20,
        persistent_retained_H15000_bytes=fixed+science15,persistent_retained_H20000_bytes=fixed+science20,
        estimated_intermediate_cumulative_H15000_bytes=inter15,estimated_intermediate_cumulative_H20000_bytes=inter20,
        peak_live_intermediate_H15000_bytes=peak15,peak_live_intermediate_H20000_bytes=peak20,
        estimated_total_no_cleanup_H15000_bytes=fixed+science15+inter15,estimated_total_no_cleanup_H20000_bytes=fixed+science20+inter20,
        required_peak_H15000_bytes=fixed+science15+peak15,required_peak_H20000_bytes=fixed+science20+peak20,
        disk_retention_policy=policy,cleanup_unit='after COMPLETE per family x arm x external trial, all 96 file keys accounted; conservative peak reserves all 104 jobs in one logical batch',deletion_manifest_required=True,
        interruption_reserve='On interruptions, quarantine and re-evaluate available space before resuming. Do not accumulate unbounded abandoned batches or remove scientific records.')
    for H in (15000,20000):est[f'free_minus_required_peak_H{H}_bytes']=free-est[f'required_peak_H{H}_bytes']
    est['disk_gate_pass']=est['free_minus_required_peak_H20000_bytes']>=0
    dump('DISK_BUDGET_ESTIMATE.json',est);seal('DISK_BUDGET_ESTIMATE.json')
    return est
def main():
    expected={'protocol':(F/'input/Omega_Baseline_Evaluation_Protocol_v1.md','c39a1b062a79f1274bb6478f06516a43cdaa8b197d29b2f36eb006938e115b09'),
    'seed':(F/'seed_manifest.csv','234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea'),
    'freeze':(F/'freeze_record.json','74bb80b5afbf6ef20d53ac84fc40a9116c7cb853ce30c1d20cee2524ed3982d6'),
    'diagnostic':(D/'diagnostic_record.json','1d28c4d256de33fe9fe531b1859e10849228d5bb0c06f31be0591fd6000b0e7a'),
    'pilot':(P/'pilot_record.json','1c1f586ebe08880ce148ed015f778060ab30ac5f4572f74e8e6e7b175eb729b7'),
    'wrapper':(P/'wrapper_record.json','694dd80537102372eb04a4fb24df8546f04ce5711011c55c4fed18bbe771a355'),
    'ST_inputs':(P/'ST_SELECTION_INPUT_HASHES.csv','2bdc41b6cc4f33ba5bb62548393cdef16388a29f7ff5b3ea17310a4265adbd22')}
    for key,(path,h) in expected.items():checked(path,h,'STOP_'+('FREEZE_GATE_MISMATCH' if key in ('protocol','seed','freeze') else 'DIAGNOSTIC_GATE_MISMATCH' if key=='diagnostic' else 'PILOT_GATE_MISMATCH'))
    for x in js(F/'freeze_record.json')['files']:checked(Path(x['path']),x['sha256'],'STOP_FREEZE_GATE_MISMATCH')
    d=js(D/'diagnostic_record.json');p=js(P/'pilot_record.json');w=js(P/'wrapper_record.json')
    check([d[k] for k in ('D1_status','D1_crn_status','D1_inference_structure','U4_status','D2_status','D3_primary_complete','D3_sensitivity_complete','D4_complete','D5_complete')]==['COMPLETE','FULL','PREFIX_CLUSTER_ONLY','RESOLVED','NESTED_EXTENSION_SUPPORTED',True,True,True,True] and d['D1_sampling_seed_mapping']['interface']=='WRAPPER_ONLY','STOP_DIAGNOSTIC_GATE_MISMATCH')
    check([p[k] for k in ('wrapper_validation_pass','pilot_complete','ST_selected','monotonicity_reversal_count','S_final','T_final','main_measurement_executed','tuning_seed_used','heldout_seed_used','omega_candidate_generated')]==[True,True,True,0,64,13,False,False,False,False] and w['W1a']==w['W1b']=='PASS','STOP_PILOT_GATE_MISMATCH')
    for row in rows(P/'ST_SELECTION_INPUT_HASHES.csv'):checked(Path(row['path']),row['sha256'],'STOP_PILOT_GATE_MISMATCH')
    checked(P/'ST_SELECTION.json',p['ST_selection_sha256'],'STOP_PILOT_GATE_MISMATCH')
    checked(P/'wrapper/pipeline.py',w['wrapper_source_sha256'],'STOP_WRAPPER_HASH_MISMATCH')
    checked(ROOT/'outputs/result_note02_reproduction/config/reproduction_config.json',w['config_sha256'],'STOP_WRAPPER_HASH_MISMATCH')
    checked(P/'scheduler_spec.json',p['scheduler_spec_sha256'],'STOP_SCHEDULER_HASH_MISMATCH')
    spec=js(P/'scheduler_spec.json');check([spec[k] for k in ('workers','threads_per_worker','concurrent_processes')]==[4,1,4],'STOP_SCHEDULER_HASH_MISMATCH')
    for row in rows(F/'code_hash_list.csv')+rows(F/'source_hash_list.csv'):checked(Path(row['path']),row['sha256'],'STOP_CODE_HASH_MISMATCH')
    ref=js(F/'reference_machine.json')
    cmd='$cpu=Get-CimInstance Win32_Processor; $os=Get-CimInstance Win32_OperatingSystem; $sys=Get-CimInstance Win32_ComputerSystem; [pscustomobject]@{model=$cpu.Name.Trim();cores=$cpu.NumberOfCores;threads=$cpu.NumberOfLogicalProcessors;ram=$sys.TotalPhysicalMemory;os=$os.Version}|ConvertTo-Json -Compress'
    mach=json.loads(subprocess.check_output(['powershell.exe','-NoProfile','-Command',cmd],text=True))
    check(mach==dict(model=ref['cpu'][0]['model'],cores=ref['physical_cores'],threads=ref['logical_threads'],ram=ref['RAM']['OS_visible_bytes'],os=ref['OS']['Version']),'STOP_REFERENCE_MACHINE_MISMATCH')
    checked(Path(ref['compiler']['actual_windows_path']),ref['compiler']['sha256'],'STOP_REFERENCE_MACHINE_MISMATCH')
    import numpy
    check(numpy.__version__==ref['python']['numpy_version'] and sys.version==ref['python']['version'],'STOP_REFERENCE_MACHINE_MISMATCH')
    audit={Path(x['path']).name:x for x in rows(P/'PILOT_HASHES.csv') if Path(x['path']).parent==P}
    for n in ('PILOT_REPORT_KO.md','PILOT_FILE_LEVEL_ANOVA_DESCRIPTIVE.csv','PILOT_EFFECTIVE_CONFIG.csv','PILOT_CRN_CHECK.csv'):
        if n.startswith('PILOT_FILE_LEVEL') and not (P/n).exists():continue
        checked(P/n,audit[n]['sha256'],'STOP_PILOT_REPORT_MISMATCH')
    report=(P/'PILOT_REPORT_KO.md').read_text(encoding='utf-8')
    check(all(t in report for t in ('S=64, T=13','CRN_FULL_INPUT_CONTRACT_VERIFIED','PILOT complete: YES','main baseline: NOT STARTED','TUNING used: NO','HELDOUT used: NO','Ω candidate generated: NO','| A | 0 | 0 |','| B | 0 | 0 |')),'STOP_PILOT_REPORT_MISMATCH')
    comp={x['component']:x for x in rows(P/'PILOT_VARIANCE_COMPONENTS.csv')}
    def value(k,column='truncated'):return float(comp[k][column])
    prefixse=math.sqrt((value('Ahat')+value('sigma_g2')/(3*64)+value('sigma_t2')/(3*64*13))/32)
    check(abs(prefixse-108.3922612552)<1e-8 and abs(prefixse-js(P/'ST_SELECTION.json')['SE_selected'])<1e-8,'STOP_PILOT_REPORT_MISMATCH')
    file_se=None
    if (P/'PILOT_FILE_LEVEL_ANOVA_DESCRIPTIVE.csv').exists():
        v={x['source']:float(x['truncated_component']) for x in rows(P/'PILOT_FILE_LEVEL_ANOVA_DESCRIPTIVE.csv')}
        file_se=math.sqrt((v['prefix']+v['file|prefix']/3+v['graph|file']/192+v['trial|graph']/2496)/32)
    configs=rows(P/'PILOT_EFFECTIVE_CONFIG.csv')
    check({(x['arm'],int(x['r']),int(x['t']),x['stage']) for x in configs}=={(a,r,t,k) for a in 'AB' for r in range(1,4) for t in range(1,4) for k in ('sample','fallback')},'STOP_PILOT_REPORT_MISMATCH')
    abundance={'--file-sigma-mean':1.05,'--file-sigma-sd':.15,'--file-sigma-min':.8,'--file-sigma-max':1.30,'--bias-multiplier':1.,'--weight-mean':1.,'--bias-seed':20260819}
    for row in configs:
        cli=json.loads(row['passed_fields']);check(all(float(cli[k])==v for k,v in abundance.items()) and 'seed=20260819' in row['native_effective_config_line'],'STOP_PILOT_REPORT_MISMATCH')
    crn=rows(P/'PILOT_CRN_CHECK.csv')
    check(all(x['exact']=='True' and x['A']==x['B'] for x in crn) and p['CRN_status']=='CRN_FULL_INPUT_CONTRACT_VERIFIED','STOP_PILOT_REPORT_MISMATCH')
    gates=dict(input_hashes={k:h for k,(path,h) in expected.items()},protocol='PASS',diagnostics='PASS',pilot='PASS',pilot_report='PASS',S=64,T=13,wrapper_hash='PASS',scheduler_hash='PASS',code_hash='PASS',machine='PASS',machine_observed=mach,
        Ahat_raw=value('Ahat','raw'),Ahat_truncated=value('Ahat'),sigma_g2_raw=value('sigma_g2','raw'),sigma_g2_truncated=value('sigma_g2'),sigma_t2_raw=value('sigma_t2','raw'),sigma_t2_final=value('sigma_t2'),negative_component_truncation=any(x['was_negative']=='True' for x in comp.values()),prefix_scale_SE_at_64_13=prefixse,file_level_descriptive_SE_at_64_13=file_se,expected_SE=108.3922612552,effective_primary_abundance=abundance,pilot_crn_verification_level='INPUT_CONTRACT_PLUS_SELECTED_SHARED_OUTPUT_HASHES',crn_components=sorted({x['component'] for x in crn}))
    dump('INPUT_GATE_RESULTS.json',gates)
    put('PILOT_REPORT_PREFLIGHT.md',f"""# PILOT 사전 검토

| 분산성분 | raw | final |
|---|---:|---:|
| Â | {value('Ahat','raw')} | {value('Ahat')} |
| σ_g² | {value('sigma_g2','raw')} | {value('sigma_g2')} |
| σ_t² | {value('sigma_t2','raw')} | {value('sigma_t2')} |

음수 절단은 없었다. σ_t²는 차분 추정치가 아니며 raw와 final이 같다. S=64, T=13에서 prefix-scale SE는 {prefixse:.12f}로 기록값 108.3922612552와 일치한다. file-level SE는 {file_se}이며 차이(file−prefix)는 {file_se-prefixse if file_se is not None else 'NA'}이다. 파일 분해에는 prefix + file/3 + graph/(3S) + trial/(3ST)를 사용한 뒤 32로 나누어 제곱근을 취했다. 표본 크기는 기존 결정 그대로이며 파일 분해는 기술 통계용이다.

실제 primary는 TruncNormal(1.05, 0.15, [0.80, 1.30]), BIAS_MULTIPLIER=1, WEIGHT_MEAN=1, BIAS_SEED=20260819였다. 36개 sampler/fallback 호출의 전달값과 native 설정 로그를 대조했다.

CRN 검증은 입력 계약과 일부 공유 산출물 해시까지다. 고정 source, global H/oligo 바이트, local/folder abundance profile, local stream 요약 및 실제 CLI가 일치했다. PILOT에서 개별 draw의 read 순서·오류 RNG 상태 전체를 직접 해시 비교한 기록은 없다. 해당 동작의 근거는 D1 계약이다.

PILOT 보고서, pilot_record, selection, raw/truncated 성분, effective config 및 CRN audit을 대조했다. SE 검산 PASS.
""")
    selected=[x for x in rows(F/'seed_manifest.csv') if x['area']=='TUNING' and 1<=int(x['r'])<=64 and (x['namespace'] in ('LOCAL','GLOBAL') or (x['namespace']=='SAMPLING' and 1<=int(x['t'])<=13))]
    check(len(selected)==960 and {(int(x['r']),int(x['t'])) for x in selected if x['namespace']=='SAMPLING'}=={(r,t) for r in range(1,65) for t in range(1,14)} and all(sum(x['namespace']==k for x in selected)==64 for k in ('LOCAL','GLOBAL')),'TUNING subset mismatch')
    table('TUNING_SEED_SUBSET.csv',selected)
    groups=js(ROOT/'note03_freeze/cond2/cond2_config.json')['groups']
    check(groups==sorted(groups) and groups==[x['prefix'] for x in rows(P/'prefix_index_mapping.csv')] and len(groups)==32 and groups[0]=='ACA' and groups[-1]=='TGT','Prefix mapping mismatch')
    bases={(int(x['r']),x['namespace']):int(x['uint32']) for x in selected if x['namespace']!='SAMPLING'}
    table('TUNING_PREFIX_ASSIGNMENTS.csv',[dict(r=r,prefix=g,i=i,local_seed=(bases[r,'LOCAL']+1009*i)%2**32,gseed=(bases[r,'GLOBAL']+1009*i)%2**32,shared_arms='A/B') for r in range(1,65) for i,g in enumerate(groups,1)])
    est=disk_budget()
    print(json.dumps({k:round(v/GiB,3) for k,v in est.items() if k.startswith(('required_peak','free_bytes','estimated_total_no_cleanup','free_minus_required'))}))
    check(est['disk_gate_pass'],'STOP_DISK_BUDGET_INSUFFICIENT')
    plan=dict(version='FINAL v2',S=64,T=13,arms=['RSD+A','RSD+B'],prefixes=groups,files_per_prefix=['A','T','C'],H_initial=15000,H_extension=20000,
        batch_size_families=4,batches=[dict(id=f'batch{j+1:02d}',first_r=4*j+1,last_r=4*j+4,r=list(range(4*j+1,4*j+5)),t=list(range(1,14)),both_arms=True,units=9984) for j in range(16)],
        scheduler_path=str(P/'scheduler_spec.json'),scheduler_sha256=sha(P/'scheduler_spec.json'),within_batch_order=spec['arm_order'],workers=4,threads_per_worker=1,concurrent_processes=4,
        primary_abundance=abundance,subset_sha256=sha(B/'TUNING_SEED_SUBSET.csv'),prefix_mapping_sha256=sha(B/'TUNING_PREFIX_ASSIGNMENTS.csv'),disk_budget_sha256=sha(B/'DISK_BUDGET_ESTIMATE.json'),
        retention=est['disk_retention_policy'],cleanup_unit=est['cleanup_unit'],per_arm_units=79872,total_units=159744,extension_same_partition=True,
        determinism=dict(after='first logical batch',r=1,arm='A',prefix='ACA',file='ACAA',t=1,exclude_from_sample=True),no_within_batch_performance_summary=True,
        H15000_completion_required_before_extension=True,ceiling_method='D3_IDENTICAL_PROCEDURE',execution_requires_both_user_supplied_hashes=True)
    dump('MAIN_BATCH_PLAN.json',plan);seal('MAIN_BATCH_PLAN.json')
    print('Read-only preflight and disk gate PASS; batch plan sealed; no scientific process launched.')
if __name__=='__main__':main()
