"""G2 §7 metadata, input-byte and plan validation only. No native process runner."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import csv, hashlib, json, random, re, shutil, sys
from collections import Counter, defaultdict
from fractions import Fraction
import section7_analysis as metrics

OUT=Path(__file__).resolve().parent
G=OUT.parent
O=G.parent
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
E=G/'g2_check_preflight_v2'
D=G/'g2_design_score_2026_11_24_v2'
R=G/'g2_reserved_read_v1'
B=O/'v1_baseline'
RB=O/'v1_rb1_tuning'
RULE='2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'
REVIEW='de96b2df9abb973cb7d69f419aa166349bf1e1fe49a9bac6624936960844f24c'
STOP_PRE='76b4e1dde950ffa6d858838ba5c28ca24f6f9fd33a4c7c2fdc4c9be77356aa61'
BOOT='976d94387a6a8add05ca98398f398ad60745193a20a7f07973fc9fba1c170c75'
BOOT_LABEL='OMEGA-G2TUNING-BOOT-001'
BOOT_UINT=164067584
DESIGN=(2,13,23,31,44,57)
RESERVED=(9,26,56)
TRACKED={}

def need(ok,msg):
    if not ok: raise ValueError(msg)
def stamp():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def check_path(p):
    p=Path(p).resolve()
    need(not any(x.casefold().startswith('heldout') or x.casefold() in ('h15000','h20000','measurement')
                 for x in p.parts),'outside §7 metadata/encoding preparation scope '+str(p))
    return p
def track(p,expected=None,scope='existing input'):
    p=check_path(p)
    h=sha(p)
    need((expected is None or h==expected) and (p not in TRACKED or h==TRACKED[p]['sha256']),'immutable SHA-256 '+str(p))
    if p not in TRACKED: TRACKED[p]=dict(path=str(p),sha256=h,bytes=p.stat().st_size,scope=scope)
    return h
def rd(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def csvr(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def put(p,data):
    with p.open('xb') as f: f.write(data)
def putj(p,data):
    put(p,(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf8'))
def putc(p,data):
    with p.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
def frozen_copy(src,dest,h):
    track(src,h)
    put(dest,src.read_bytes());track(dest,h,'byte-identical evidence copy')
def index(rows,key,wanted=None):
    d={key(x):x for x in rows}
    need(len(d)==len(rows) and (wanted is None or set(d)==wanted),'duplicate or missing inventory keys')
    return d
def nt(p):
    return Path(p[10]+':/'+p[12:]).resolve() if p.startswith('/cygdrive/') else Path(p).resolve()
def flag(argv,name):
    need(argv.count(name)==1,'flag '+name)
    return argv[argv.index(name)+1]

def bind_review():
    doc=Path('$USER_PROFILE/Downloads/G2_점검용288_독립검산_판정문_2026-11-24.md')
    prior=G/'g2_reserved_read_precheck_01/STOP_RECORD.json'
    evidence=OUT/'evidence'
    evidence.mkdir()
    frozen_copy(doc,evidence/doc.name,REVIEW)
    frozen_copy(prior,evidence/'RESERVED_PRECHECK_STOP_RECORD.json',STOP_PRE)
    archived=rd(prior)
    need(archived['phase']=='PRELAUNCH_REVIEW_EVIDENCE' and archived['g0_scientific_execution_started'] is False and
         archived['g2a_scientific_execution_started'] is False and archived['existing_reserved_tuning_tau_opened'] is False,
         'previous STOP occurred before native execution')
    text=doc.read_text(encoding='utf-8-sig')
    need('작성: Claude' in text and '동결 규칙 §6의 방향 확인은 통과다' in text and
         '미해결 불일치는 없다' in text,'verified reviewer PASS for §6')
    existing={
      'G2_RESERVED_SCORE_GATE.json':'a7af379ad0455918ad7ace2a53c4319ab182c4adc00d02b8b4afa53aa096e9c1',
      'G2_RESERVED_READ_REVIEW.zip':'07882330a937848b83cff100bd6e0d8ddd4307ad8e0925fed7c47bb7f8af2c6a',
      'RESULT_RECORD.json':'ab813aca626430fda87a218510234274b220e5e4e4e86d1dd8f50702dae2752f',
      'RESERVED_READ_APPROVAL_BINDING.json':'008b2ffda876262a917a5757cbb8ac2cbf350d0f23d00cf56b6214ba95bdc836'}
    for name,h in existing.items(): track(R/name,h,'prior §6 result evidence')
    need(existing['G2_RESERVED_SCORE_GATE.json'][:8] in text and existing['G2_RESERVED_READ_REVIEW.zip'] in text and
         rd(R/'RESULT_RECORD.json')['state']['gate_calls']==1,'recording and review lineage')
    out=OUT/'G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json'
    putj(out,dict(status='RESERVED_INDEPENDENT_PASS_RECORDED',candidate='G2a',recorded_at_kst=stamp(),
          review_path=str(evidence/doc.name),review_sha256=REVIEW,reviewer='Claude (as stated in preserved report)',
          reserved_original_evidence=existing,prelaunch_stop_path=str(evidence/'RESERVED_PRECHECK_STOP_RECORD.json'),
          prelaunch_stop_sha256=STOP_PRE,reserved_experiment_repeated=False,whole_tuning_launched=False,
          qualification='Recorded outcomes and file hashes verified; external reconstruction is reviewer evidence.',
          not_verified=['Original Stage 2 raw read / consensus strings not retained',
                        'Windows binary-to-source bitwise rebuild',
                        'Access outside the provided logs']))
    return track(out,scope='new append-only reviewer binding')

def bind_existing():
    track(D/'input_packet/G2_RULES_v1_0_IMMUTABLE.md',RULE)
    track(D/'G2_FIRST_SCORE_FREEZE_RECORD.json','8cbedf01b74c67f87dec7904b52cbfe4e6416bd7bcc18e41aacc5b9bdd20161b')
    track(D/'G2_CHECK_CANDIDATE_FREEZE.json','8ec2e1c60b9bbd31f952f50f813697dcccbb6845de475adc73c74811761eefd7')
    track(E/'G2_CHECK_CANDIDATE_FREEZE.json','de225ac52332df6318cbe1689af1bcd2ef5024bb0f15e386d68201cdab41e0dd')
    f=rd(E/'G2_CHECK_CANDIDATE_FREEZE.json')
    need(f['candidate']['id']=='G2a','only frozen winner')
    for area in ('encoding_implementation','preserved_stage_code_and_runtime'):
        for node in f[area].values(): track(node['path'],node['sha256'],area)
    track(f['metric_implementation']['path'],f['metric_implementation']['sha256'],'§6 analysis, scope-limited')
    track(f['replay_binding']['plan'],f['replay_binding']['plan_sha256'],'§6 invocation template, scope-limited')
    pmf=Path(f['candidate']['pmf_path'])
    track(pmf,f['candidate']['pmf_sha256'],'G2a PMF')
    track(pmf.with_name('G2a_CDF_WITH_ZERO.f64le'),f['candidate']['cdf_sha256'],'G2a CDF')
    track(pmf.with_name('G0_NATIVE_CANONICAL.pmf'),f['baseline']['pmf_sha256'],'G0 canonical PMF')
    track(G/'global_build/native_source_cdf.bin',f['baseline']['cdf_sha256'],'G0 CDF')
    track(O/'v1_candidate_prereq/rb1_freeze/RB1_LOADER_INPUT.pmf',f['comparison']['local_pmf_sha256'],'shared RB1 Local PMF')
    track(R/'reserved_launch.py','6c9e2bfb11565f7ba63ba3d56dcb7c738a22447cd58097dfdd24e24a78ecb1cf','previous reserved-only runner')
    track(R/'reserved_audit.py','bde77757eba45c4452fb2292dc534a68233fef080e0079031df489db7d0ed15c','previous reserved-only audit')
    track(D/'REVIEW_PACKAGE_SHA256SUMS.csv','9f3581da240cd401f8bdee4181d31899ba78e32fae5e34befe58dff62f320937')
    track(R/'REVIEW_MEMBERS_SHA256.csv','81ec2ffc49100e2e39ae2a132d1968f8145ca91d8ff867afa2c5fd2b0c4aac42')
    track(OUT/'plan_section7.py',scope='static preparation only')
    track(OUT/'section7_analysis.py',scope='prospective §7 implementation, no TUNING result access')
    track(sys.executable,scope='Python runtime bytes')
    plan_path=B/'MAIN_BATCH_PLAN.json'
    track(plan_path,'9cfba8d875995c312f917436d72f4999167310c94874b448484790a0af9b8595')
    plan=rd(plan_path)
    need((plan['S'],plan['T'],plan['per_arm_units'],plan['concurrent_processes'],plan['threads_per_worker'])==(64,13,79872,4,1),
         'historical full execution geometry')
    track(B/'TUNING_SEED_SUBSET.csv',plan['subset_sha256'])
    track(B/'TUNING_PREFIX_ASSIGNMENTS.csv',plan['prefix_mapping_sha256'])
    track(B/'DISK_BUDGET_ESTIMATE.json',plan['disk_budget_sha256'])
    return f,plan

def bootstrap(prefixes):
    proof=A/'PREFLIGHT_B_STATUS.json'
    track(proof,'f57e7634064136ab672469a83d7f7a75612d24733b9a0907f98c80fb4eabacd5','prior B preparation')
    b=rd(proof)
    need(b['status']=='PASS' and b['no_performance_computed'] and b['actual_units_per_arm']==79872,'B preparation proof')
    need(b['TUNING_bootstrap']['prefix_order']==prefixes and b['TUNING_bootstrap']['sha256']==BOOT,'index configuration')
    collision=A/'SEED_COLLISION_PROOF.json'
    track(collision,b['hashes'][collision.name], 'existing seed collision proof; no HELDOUT file read')
    need(rd(collision)['status']=='PASS','seed collision prior proof')
    label_file=A/'G2TUNING_BOOTSTRAP_SEED.csv'
    track(label_file,b['hashes'][label_file.name])
    label=csvr(label_file)
    need(len(label)==1 and label[0]['base_label']==label[0]['final_label']==BOOT_LABEL and int(label[0]['uint32'])==BOOT_UINT,
         'frozen seed')
    need(int.from_bytes(hashlib.sha256(BOOT_LABEL.encode()).digest()[:4],'big')==BOOT_UINT,'label derivation')
    p=A/'TUNING_BOOTSTRAP_INDICES.jsonl'
    frozen_copy(p,OUT/p.name,BOOT)
    manifest=A/'TUNING_BOOTSTRAP_INDICES.json'
    frozen_copy(manifest,OUT/manifest.name,b['hashes'][manifest.name])
    rng=random.Random(BOOT_UINT)
    with (OUT/p.name).open(encoding='utf-8-sig') as f:
        data=[json.loads(x) for x in f]
    need(len(data)==10000 and all(len(x)==32 and all(type(c) is int and 0<=c<32 for c in x) for x in data),'indices geometry')
    need(all(x==[rng.randrange(32) for _ in range(32)] for x in data),'existing whole bootstrap sequence replay')
    return dict(label=BOOT_LABEL,uint32=BOOT_UINT,rows=10000,indices_per_row=32,prefix_order=prefixes,
                original_file=str(p),frozen_file=str(OUT/p.name),sha256=BOOT,prior_B_collision_proof_sha256=TRACKED[collision]['sha256'],
                validation='10000/10000 exact draws using original Python Random; checked indices only')

def source_plan(f,plan):
    prefixes=plan['prefixes']
    need(len(prefixes)==len(set(prefixes))==32 and all(re.fullmatch('[ACGT]{3}',p) for p in prefixes),'prefix registry')
    seed=csvr(B/'TUNING_SEED_SUBSET.csv')
    needed={(r,n,0) for r in range(1,65) for n in ('LOCAL','GLOBAL')}|{(r,'SAMPLING',t) for r in range(1,65) for t in range(1,14)}
    seeds=index(seed,lambda x:(int(x['r']),x['namespace'],int(x['t'] or 0)),needed)
    need(all(x['area']=='TUNING' for x in seeds.values()),'no non-TUNING seeds')
    enc_keys={(r,p) for r in range(1,65) for p in prefixes}
    assigned=index(csvr(B/'TUNING_PREFIX_ASSIGNMENTS.csv'),lambda x:(int(x['r']),x['prefix']),enc_keys)
    feas=B/'GLOBAL_FEASIBILITY_MANIFEST.csv'
    side=(B/'GLOBAL_FEASIBILITY_MANIFEST.sha256').read_text(encoding='utf-8-sig').split()[0].lower()
    track(feas,side,'historical encoding feasibility, no τ read')
    ledger=index(csvr(feas),lambda x:(int(x['r']),x['prefix']),enc_keys)
    failures={k for k,v in ledger.items() if v['status']=='GLOBAL_INPUT_UNAVAILABLE'}
    need(failures=={(21,'TCG'),(49,'GAG')} and all(ledger[k]['status']=='AVAILABLE' for k in enc_keys-failures),
         'historical availability mask')
    dman=A/'G2_ENCODING_FILE_MANIFEST.csv'
    rman=E/'G2_ENCODING_FILE_MANIFEST.csv'
    track(dman,'9d8219c8041f5a6d69d1668114edb21005d1435eae07ae2fbbe3a4c755c3e1a7')
    track(rman,'37f09d3c0db23a1fcfcffe2f62af043aae901e7791fa0cc4e5f6dba500558001')
    existing={}
    for root,manifest,wanted in ((A,dman,DESIGN),(E,rman,RESERVED)):
        subset=[x for x in csvr(manifest) if (x.get('arm') or x.get('candidate'))=='G2a' and x.get('attempt','primary')=='primary']
        keys={(r,p,k) for r in wanted for p in prefixes for k in ('H','oligo')}
        given=index(subset,lambda x:(int(x['r']),x['prefix'],x['kind']),keys)
        for k,x in given.items():
            path=(root/x['path']).resolve()
            need(path.is_relative_to(root/'encode'/'G2a'),'frozen G2a selection path')
            track(path,x['sha256'],'frozen G2a primary encoding')
            existing[k]=path
    enc=[]; unit=[]; missing=[]; ready_g0=0
    for r in range(1,65):
        lv=int(seeds[r,'LOCAL',0]['uint32'])
        gv=int(seeds[r,'GLOBAL',0]['uint32'])
        seed_one=int(seeds[r,'SAMPLING',1]['uint32'])
        for ix,p in enumerate(prefixes,1):
            key=r,p
            a=assigned[key]
            li=(lv+1009*ix)%(1<<32)
            gi=(gv+1009*ix)%(1<<32)
            need((int(a['i']),int(a['local_seed']),int(a['gseed']))==(ix,li,gi) and int(ledger[key]['gseed'])==gi,
                 'original derived encoding seeds '+str(key))
            base=RB/'units/encode/RB1'/f'r{r:02d}'/p
            old=base/'COMPLETE.json'
            base_status='ENCODING_FAILURE_INF_CEILING_0' if key in failures else 'REUSE_G0_ENCODING'
            ref={}; sources={}
            if key in failures:
                need(not old.is_file(),'unexpected existing successful encoding record '+str(key))
                missing.append(dict(r=r,prefix=p,g0_encoding_status=ledger[key]['status'],g0_failure_position=ledger[key]['failure_position'],
                                    g0_fatal_summary=ledger[key]['fatal_summary'],affected_units_per_arm=39,
                                    missing_candidate_input='No source receipt at standard G0 RB1/B or original B path; bind same original source and exact command.',
                                    g2a_failure_inferred=False))
            else:
                rc=track(old,scope='historical G0 encoding receipt')
                rr=rd(old)
                need((rr['role'],rr['r'],rr['prefix'],rr['status'])==('RB1',r,p,'COMPLETE'),'G0 encoding key '+str(key))
                hfiles=[x for x in rr['hashes'] if x.startswith('H_') and x.endswith('.txt')]
                need(len(hfiles)==1,'G0 H inventory '+str(key))
                inv=base/'encoder.json'
                track(inv,rr['hashes']['encoder.json'],'original G0 encoder invocation')
                ir=rd(inv); cfg=ir['config']
                need(ir['exit_code']==0 and ir['exe_sha256']==f['encoding_implementation']['candidate_encoder_B.exe']['sha256'] and
                     cfg==ir['effective_config'] and (cfg['r'],cfg['prefix'],cfg['arm'],cfg['local_seed'],cfg['global_seed'],cfg['sampling_seed'])==
                     (r,p,'B',li,gi,seed_one) and (flag(ir['argv'],'--seed'),flag(ir['argv'],'--gseed'))==(str(li),str(gi)),
                     'G0 native argv and seed '+str(key))
                for n,s in (('H',hfiles[0]),('oligo',f'encoded_oligos_{p}.txt')):
                    path=base/s
                    track(path,rr['hashes'][s],'original G0 encoding output')
                    ref[n]=str(path)
                for j,b in enumerate('ATC',1):
                    name=f'source_{p}{b}.txt'
                    source=nt(flag(ir['argv'],f'--input{j}'))
                    safe={base/name,B/'units/encode/B'/f'r{r:02d}'/p/name}
                    need(source in safe and flag(ir['argv'],f'--barcode{j}')==p+b,'exact original source path '+str(source))
                    track(source,rr['hashes'][name],'original TUNING source')
                    sources[b]=str(source)
                ready_g0+=1
            g2h=existing.get((r,p,'H'));g2o=existing.get((r,p,'oligo'))
            state='REUSE_VERIFIED_G2a_ENCODING' if g2h else 'BIND_ORIGINAL_FAILED_PAIR_SOURCE' if key in failures else 'PLAN_G2a_ENCODING'
            enc.append(dict(r=r,prefix=p,prefix_index_0based=ix-1,base_local=lv,local_seed=li,base_global=gv,global_seed=gi,
                G0_state=base_status,G0_H=ref.get('H',''),G0_oligo=ref.get('oligo',''),G0_receipt=str(old) if ref else str(feas),
                G2a_state=state,G2a_H=str(g2h) if g2h else '',G2a_oligo=str(g2o) if g2o else '',
                source_A=sources.get('A',''),source_T=sources.get('T',''),source_C=sources.get('C','')))
            for b in 'ATC':
                for t in range(1,14):
                    s=seeds[r,'SAMPLING',t]
                    unit.append(dict(r=r,prefix=p,barcode=p+b,trial=t,local_seed=li,global_seed=gi,
                                     seed_label=s['final_label'],sampling_seed_uint32=s['uint32'],G0_encoding=base_status,
                                     G2a_encoding=state,reserved_trial1=(r in RESERVED and t==1),
                                     design_trial1=(r in DESIGN and t==1)))
        if r%16==0: print('Original encoding input receipts checked through family',r,flush=True)
    need(ready_g0==2046 and len(unit)==79872 and len({(x['r'],x['prefix'],x['barcode'],x['trial']) for x in unit})==79872,
         'preserve all 79872 logical units')
    need(Counter(x['prefix'] for x in unit)==dict.fromkeys(prefixes,2496),'each prefix cluster contains all 2496 keys')
    return prefixes,seeds,enc,unit,missing

def prior_cells():
    a=index(csvr(D/'REVIEW_PACKAGE_SHA256SUMS.csv'),lambda x:x['path'])
    b=index(csvr(R/'REVIEW_MEMBERS_SHA256.csv'),lambda x:x['path'])
    reuse=[]
    for r in (*DESIGN,*RESERVED):
        for arm in ('G0','G2a'):
            where,dir,inv=(D,'raw',a) if r in DESIGN else (R,'future_read',b)
            cell=f'{dir}/{arm}/r{r:02d}_t01'
            files=[f'{cell}/{n}' for n in (f'r{r:02d}_t01.csv','local/decode_results_all.csv',
                  'fallback/fallback_per_trial.csv','ceiling/ceiling.csv','samples/oligo_abundance_profile.csv')]
            for file in files:
                track(where/file,inv[file]['sha256'],'prior authorized trial-1 evidence bytes only')
            reuse.append(dict(r=r,arm=arm,trial=1,root=str(where),cell=cell,
                 raw_trace_sha256=inv[files[0]]['sha256'],local_sha256=inv[files[1]]['sha256'],
                 per_trial_sha256=inv[files[2]]['sha256'],ceiling_sha256=inv[files[3]]['sha256'],
                 disposition='REUSE_ONLY_AFTER_POOL_SEED_AND_PROVENANCE_BINDING; RESERVED_NO_REPEAT'
                 if r in RESERVED else 'REUSE_AFTER_APPROVED_FULL_CONTRACT_CHECK'))
    return reuse

def planned_commands(f,seeds,reuse,missing):
    """Static per-cell dispatch index. No work directory, subprocess, or dummy science."""
    template=rd(f['replay_binding']['plan'])['command_plan']
    base={x['stage']:x for x in template if x['arm']=='G0' and x['r']==9}
    need(set(base)=={'sample','cluster','local','trace','ceiling'},'exact native scientific stages')
    require_same_seed={k:str(seeds[9,'SAMPLING',1]['uint32']) for k in ('sample','trace')}
    for stage,val in require_same_seed.items():
        need(flag(base[stage]['argv'],'--seed')==val and flag(base[stage]['argv'],'--bias-seed')=='20260819','frozen seed slots')
    reuse_keys={(row['arm'],row['r'],row['trial']) for row in reuse}
    rows=[]
    for arm in ('G0','G2a'):
        for r in range(1,65):
            for t in range(1,14):
                s=seeds[r,'SAMPLING',t]
                partial=r in {x['r'] for x in missing}
                disposition=('VERIFY_REUSE_RESERVATION_NO_REPEAT' if r in RESERVED else 'VERIFY_REUSE_DESIGN') if (arm,r,t) in reuse_keys else 'PLANNED_NATIVE'
                rows.append(dict(arm=arm,r=r,trial=t,n_units=96,pair_key=f'r{r:02d}_t{t:02d}',sampling_seed=s['uint32'],
                                  bias_seed=20260819,stage1_reads=5000,stage2_max_additional_reads=15000,
                                  original_native_sequence='sample|cluster|local|trace',
                                  ceiling='per arm and family, frozen D3 positive-abundance inputs',disposition=disposition,
                                  partial_pool_prelaunch_binding_required=partial))
    need(len(rows)==1664,'1664 paired cell slots')
    return rows,base

def self_check():
    # Toy arithmetic only. No call to the full analysis function or trial data.
    hist=Counter({0:1,6:8,None:1})
    curve,h,expected=metrics.grid_statistics(hist,15)
    need(len(curve)==16 and h==6 and expected==10400 and metrics.bootstrap_expectation(hist,15)==expected,
         'exact 90% and capped expected reads')
    need(metrics.delta_against_G0(None,Fraction(1))=='-INF' and metrics.delta_against_G0(Fraction(1),None)=='+INF' and
         metrics.delta_against_G0(None,None)=='INDETERMINATE','nonfinite sign conventions')
    vals=[Fraction(-1)]*9749+['INDETERMINATE']*251
    lo,hi=metrics.nearest_bounds(vals)
    need(lo==float('-inf') and hi==float('inf'),'nearest ranks and conservative indeterminate handling')
    return dict(status='PASS_SYNTHETIC_ARITHMETIC_ONLY',real_TUNING_performance_computed=False,
                checks=['exact H090 90% threshold; capped E_read with INF','paired bootstrap expectation algebra',
                        'nonfinite signs and nearest-rank ties with 251 INDETERMINATE'])

def capacity():
    manifest=csvr(R/'REVIEW_MEMBERS_SHA256.csv')
    jobs=defaultdict(int)
    for x in manifest:
        match=re.match(r'future_read/(G0|G2a)/(r(?:09|26|56)_t01)/',x['path'])
        if match:
            jobs[match.groups()]+=int(x['bytes'])
    need(len(jobs)==6,'six actual observed prior reserved cells')
    peak=max(jobs.values())
    fixed=rd(B/'DISK_BUDGET_ESTIMATE.json')['estimated_fixed_main_bytes']
    h15=1664*peak+fixed
    additional=(1664*peak*4+2)//3
    combined=h15+additional
    space=shutil.disk_usage(OUT).free
    return dict(volume=str(OUT.drive),measurement_time_kst=stamp(),free_bytes=space,
      prior_reservation_cell_bytes={a+'/'+r:n for (a,r),n in jobs.items()},observed_max_bytes_per_cell=peak,
      fixed_bytes_legacy_plan_estimate=fixed,
      retained_no_cleanup_h15_estimate_bytes=h15,
      estimated_h20_second_full_pass_additional_bytes=additional,estimated_combined_h15_h20_bytes=combined,
      estimated_combined_h15_h20_plus_25pct_illustrative_reserve_bytes=(combined*5+3)//4,
      assumptions=['Largest of six actual H15 archived family/arm trial-1 cells times all 1664 cell slots, plus legacy fixed estimate.',
                   'Full second pass at 4/3 of the observed H15 bytes per cell. Max case retains H15. Archived checks copied separately would add space.',
                   'Neither observation nor 25% scenario is a proven producer limit. NTFS allocation, transient files, failure attempts and cleanup behavior may change peak.'],
      windows_actual_peak_for_this_production='NOT_VERIFIED',
      launch_condition='Re-measure production allocation and use authorized fail-closed reservation; approve retention/cleanup and H20 delivery before launch.',
      automatically_deleted_files=0)

def main():
    review=bind_review()
    f,plan=bind_existing()
    boots=bootstrap(plan['prefixes'])
    print('§6 evidence and bootstrap indices verified',flush=True)
    prefixes,seeds,enc,units,missing=source_plan(f,plan)
    past=prior_cells()
    dispatch,native=planned_commands(f,seeds,past,missing)
    files=(
      ('TUNING_UNIT_KEYS_79872.csv',units),('TUNING_QUAD_BLOCK_PLAN_2048.csv',enc),
      ('TUNING_MEASUREMENT_JOBS_1664.csv',dispatch),('TRIAL1_REUSE_BINDINGS_18.csv',past))
    for name,x in files: putc(OUT/name,x)
    putj(OUT/'STAGE_CONTRACT_REFERENCE.json',dict(
        existing_reserved_template=native,decoder_and_sampler_sources=f['preserved_stage_code_and_runtime'],
        original_values=dict(K_local=288,N_local=432,N_global=204,policy='RB1+B',bias_seed=20260819,
          stage1_reads=5000,initial_grid=list(range(0,15001,1000)),extension_grid=list(range(0,20001,1000)),
          workers_upper_bound=4,threads_per_worker=1),
        mapping='Measurement indices replace family/trial/physical paths and use the frozen indexed sampling seed. Never call a reserved-only or design-only wrapper on the full grid.',
        pool_failure='Preserve logical rows. No synthetic oligos. A physical pool must contain the approved available prefixes only; its geometry and CRN must be verified on both arms before any real work.',
        ceiling='Frozen D3. Prior ceiling copied only if positive file and folder slot and solver input hashes match.',
        native_production_invocations_validated=False,read_and_decoder_calls=0))
    putj(OUT/'ANALYSIS_ARITHMETIC_CHECK.json',self_check())
    d=capacity();putj(OUT/'TUNING_DISK_PLAN.json',d)
    fixed=[
      'Neither reviewed design first-score freeze nor B seed/index evidence binds an actual full-§7 two-arm analysis implementation before first G2 score. The new §7 implementation is dated now and needs review of the chronology against the frozen rule.',
      'No tested full-§7 controller or invocation manifest with real pools, state/STOP and restart evidence is provided. The existing reserved and design drivers hard-code their smaller scopes.',
      'Recover and bind the exact original source/command for r21/TCG and r49/GAG, and verify 31-prefix and asymmetric pool handling, retained failure keys and CRN. Do not omit units or infer G2a encoding outcomes from G0.',
      'Complete conditional H20 common-prefix replay and current allocation/preflight validation for the actual frozen production retention mode.',
      'Bind existing trial-1 outputs to the exact full-run expected seed/pool/slot contract before reuse, particularly the once-only §6 data.',
      'Separate user authorization to launch full TUNING.']
    putj(OUT/'OPEN_ITEMS.json',dict(status='LAUNCH_BLOCKED',items=fixed,encoding_source_gaps=missing))
    need(all(sha(p)==x['sha256'] for p,x in TRACKED.items()),'all checked originals and evidence remain byte-identical')
    for name in ('EXECUTION_AND_ANALYSIS_PLAN.md','TUNING_BOOTSTRAP_INDICES.jsonl','TUNING_BOOTSTRAP_INDICES.json'):
        track(OUT/name,scope='frozen plan evidence')
    putc(OUT/'INPUT_AND_CODE_SHA256.csv',[x for _,x in sorted(TRACKED.items())])
    authoritative=['EXECUTION_AND_ANALYSIS_PLAN.md','section7_analysis.py','plan_section7.py','G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json',
      'TUNING_UNIT_KEYS_79872.csv','TUNING_QUAD_BLOCK_PLAN_2048.csv','TUNING_MEASUREMENT_JOBS_1664.csv','TRIAL1_REUSE_BINDINGS_18.csv',
      'STAGE_CONTRACT_REFERENCE.json','ANALYSIS_ARITHMETIC_CHECK.json','TUNING_DISK_PLAN.json','OPEN_ITEMS.json',
      'INPUT_AND_CODE_SHA256.csv','TUNING_BOOTSTRAP_INDICES.jsonl','TUNING_BOOTSTRAP_INDICES.json']
    freeze=OUT/'G2_SECTION7_PREPARATION_FREEZE.json'
    putj(freeze,dict(status='SECTION7_PREPARATION_FROZEN_LAUNCH_BLOCKED',time_kst=stamp(),
          immutable_rules_version='v1.0 §7',rules_sha256=RULE,selected_candidate='G2a',control='G0',
          PMF=f['candidate'],G0=f['baseline'],cross_arm_units=159744,units_per_arm=79872,quad_blocks_per_arm=2048,
          measurement_slots_per_arm=832,ceilings_per_arm=6144,existing_G0_complete_encoding_keys=2046,
          documented_G0_unavailable_keys=2,documented_G0_failed_units_retained=78,verified_G2a_encoding_keys=288,
          future_G2a_encoder_keys_including_open_source_bindings=1760,
          independent_reserved_review_binding_sha256=review,bootstrap=boots,
          executable_contract_binding=f['preserved_stage_code_and_runtime'],inventory_count=len(TRACKED),
          analysis_chronology='New prospective implementation frozen with preparation; pre-first-G2-score full §7 code freeze NOT VERIFIED.',
          launch_blockers=fixed,records_sha256={n:sha(OUT/n) for n in authoritative},
          executed_native_read_or_decode=False,calculated_real_performance=False,heldout_accessed=False,
          TUNING_execution_authorized=False))
    h=sha(freeze)
    put(OUT/'G2_SECTION7_PREPARATION_FREEZE.sha256',(h+'  '+freeze.name+'\n').encode())
    print('PREPARATION FREEZE',h,'documented unavailable',len(missing),'tracked inputs',len(TRACKED),flush=True)

if __name__=='__main__':
    main()
