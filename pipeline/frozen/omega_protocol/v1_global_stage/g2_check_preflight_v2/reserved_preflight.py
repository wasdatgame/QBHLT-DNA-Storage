"""Run the approved reserved encoding-only preflight in its own namespace."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
import csv
import hashlib
import importlib.util
import json
import math
import os
import re
import struct
import sys
import traceback
import zipfile
from reserved_contract import FAMILIES, DEPTHS, plan as future_plan, audit_plan as audit_read_plan, require

OUT=Path(__file__).resolve().parent
G=OUT.parent
O=G.parent
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
D=G/'g2_design_score_2026_11_24_v2'
B=O/'v1_rb1_tuning/units/encode/RB1'
S=G/'QBHLT_G2_SPLIT_REVIEWED_CODEX_PACKET_2026-11-24'
V=D/'independent_design_review_01/G2_DESIGN_INDEPENDENT_REVIEW_BINDING.json'
BASE=O/'v1_baseline'
PREVIOUS=G/'g2_check_preflight_v1'
SEED_SUBSET=BASE/'TUNING_SEED_SUBSET.csv'
SEED_SUBSET_SHA='373201738c604372df4a6df989d022cc046ec5a0411067b35cb4f243783611c9'
PREVIOUS_RECORDS={
    'STOP_RECORD.json':'6f628e3818ec82237525e0643b74d7375cf00087bfbc0339c867232a77707c30',
    'G2_RESERVED_ENCODING_REVIEW_PACKAGE.zip':'66b12c4eda5e69030f067a8f17e33c0d8e5ca7f5c1633a7b1aded05e645bfb0c',
    'SEED_BINDING_DIAGNOSIS.json':'1b9a7bc15b022e30efb690212150d295eb2f572ba398010aae34a4dd9fd24029',
    'reserved_preflight.py':'f68bfaf44fb05575fc9325714c2cbe40fab6382cf6b0e3e0b127c29be6467276',
    'reserved_contract.py':'191211fc0a4b171f74f7b38a34b32bc04ed0046f036e1541e2d1e9a19cf476f3'
}
A_MODULE_SHA='bd480522c65fcaeed1517925f186382179017d16f2dc33ab7f9ad11965115481'
RULE_SHA='2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'
RESERVED_SHA='94993d1c5b8041387644cd80899a149ef0820ea75af969d5eb0e2080a3aec904'
PMF_SHA='4dbe275d2946e80cbfdc63dda622c5e207519213c93c2e105522c111dd4a95ef'
CDF_SHA='46a9666f5c17818ca1b5293b24c9143bf700b20978bf025d6eb975be55340f66'
ENC_SHA='c45e9c80eb74eed36e681d77e7e921f2eaf68faf48e7a1cfda04da33e94ef755'
STAGE2_SHA='cdf248f4dd4e570c7f58e43bd80a6b697d3500f9cd3581d71b29917e4988cbfa'
FILES={}
CHECKS={}
CONTEXT={'phase':'FREEZE','encoding_started':False}
STOP=Event()

class PreflightStop(ValueError):
    def __init__(self,code,detail):
        super().__init__(detail)
        self.code=code

def need(ok,detail,code='STOP_G2_CHECK_FREEZE_INCOMPLETE'):
    if not ok:
        raise PreflightStop(code,str(detail))

def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def raw_sha(data):
    return hashlib.sha256(data).hexdigest()

def track(p,expected=None):
    p=Path(p).resolve()
    need(not any(part.casefold().startswith('heldout') for part in p.parts) and
         not re.search(r'(^|[\\/])(?:measurement|H15000|H20000)(?:[\\/]|$)',str(p),re.I),
         'path outside approved metadata/encoding scope: '+str(p))
    val=sha(p)
    need((expected is None or val==expected) and (p not in FILES or FILES[p]==val),'hash changed: '+str(p))
    FILES[p]=val
    return val

def rd(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def csvrows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def writej(p,row):
    with Path(p).open('x',encoding='utf8',newline='\n') as f:
        json.dump(row,f,ensure_ascii=False,indent=2)
        f.write('\n')

def writec(p,table):
    need(bool(table),'empty evidence table: '+str(p))
    with Path(p).open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(table[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(table)

def put(p,data):
    with Path(p).open('xb') as f:
        f.write(data)

def stamp():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')

def phase(value):
    CONTEXT['phase']=value
    print(stamp(),value,flush=True)

def unique(rows,key):
    out={}
    for row in rows:
        k=key(row)
        need(k not in out,f'duplicate key or output: {k}')
        out[k]=row
    return out

def approved_module():
    p=A/'preflight_a.py'
    track(p,A_MODULE_SHA)
    spec=importlib.util.spec_from_file_location('original_preflight_a',p)
    a=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(a)
    need(a.PACKET==A/'lock_packet' and sha(a.EXE)==ENC_SHA and a.TRANSITIONS['G2a'],
         'original encoder helper provenance')
    # Redirect its operational output only. The helper's PMF, scientific logic and
    # executable paths retain the values they had in the independently reviewed A.
    a.OUT=OUT
    return a

def input_freeze(a):
    track(V,'c8d003a132778487230851c0e24e07f84d6dcbcaf4e17c8305e66c1d28ea8a12')
    review=rd(V)
    need(review['status']=='DESIGN_INDEPENDENT_REVIEW_PASS_RECORDED' and review['selected_candidate']=='G2a','design review')
    track(Path(review['external_review']['path']),review['external_review']['sha256'])
    design=D/'G2_CHECK_CANDIDATE_FREEZE.json'
    track(design,'8ec2e1c60b9bbd31f952f50f813697dcccbb6845de475adc73c74811761eefd7')
    selection=rd(design)
    need(selection['selected_candidate']=='G2a' and selection['selected_pmf_sha256']==PMF_SHA,'candidate identity')
    track(D/'G2_SCORE_GATE.json',selection['design_gate_sha256'])
    df=D/'G2_FIRST_SCORE_FREEZE_RECORD.json'
    track(df,selection['first_score_freeze_sha256'])
    d=rd(df)
    for name,expected in PREVIOUS_RECORDS.items():
        track(PREVIOUS/name,expected)
    track(SEED_SUBSET,SEED_SUBSET_SHA)
    baseline_plan=rd(BASE/'MAIN_BATCH_PLAN.json')
    need(baseline_plan['subset_sha256']==SEED_SUBSET_SHA,'baseline plan and seed subset link')
    track(OUT/'CODE_CHANGE_RECORD.json')
    changes=rd(OUT/'CODE_CHANGE_RECORD.json')
    track(OUT/'SEED_BINDING_FIX.diff',changes['diff_sha256'])
    for name in ('reserved_preflight.py','reserved_contract.py'):
        track(OUT/name,changes['code_sha256'][name]['after'])
    track(D/'input_packet/G2_RULES_v1_0_IMMUTABLE.md',RULE_SHA)
    track(A/'lock_packet/G2_RULES_v1_0_IMMUTABLE.md',RULE_SHA)
    track(A/'PREFLIGHT_A_STATUS.json','ed1b176c35f635f8f779a9550cff8274445344c2b188ac1021876dd72b177c7f')
    track(A/'REVIEW_PACKAGE_A_FINAL.zip','d28cf74a8ee3e5911930f8f17149dd2a3c7df46cbe2238cf15bd6b773392762e')
    with zipfile.ZipFile(A/'REVIEW_PACKAGE_A_FINAL.zip') as z:
        for n in ('preflight_a.py','WINDOWS_ENVIRONMENT_BINDING.json','G2_ENCODING_ONLY_APPLICATION_CHECK.json',
                  'RNG_PAIRING_PREFLIGHT.json','INPUT_INVENTORY_A.csv','lock_packet/G2_CANDIDATE_DEFINITION_LOCK.json',
                  'lock_packet/G0_NATIVE_CANONICAL.pmf','lock_packet/G2a_LOADER_INPUT.pmf',
                  'lock_packet/G2a_CDF_WITH_ZERO.f64le'):
            track(A/n,raw_sha(z.read(n)))
    need(rd(A/'PREFLIGHT_A_STATUS.json')['status']=='PASS' and
         rd(A/'G2_ENCODING_ONLY_APPLICATION_CHECK.json')['status']=='PASS','previous A evidence')
    a_env=rd(A/'WINDOWS_ENVIRONMENT_BINDING.json')
    track(a.EXE,ENC_SHA)
    track(Path(a_env['existing_loader']['source']),a_env['existing_loader']['source_sha256'])
    track(Path(a_env['existing_loader']['build_record']),a_env['existing_loader']['build_record_sha256'])
    track(G/'global_build/global_loader.h',a_env['loader_header_sha256'])
    track(a.NATIVE,a_env['existing_native']['sha256'])
    track(a.LOADER_PROBE,a_env['loader_probe_sha256'])
    track(a.LOCAL_PMF,a_env['constraints']['local_PMF_sha256'])
    track(G/'global_build/native_source_cdf.bin',a_env['cdf_sha256']['G0_NATIVE'])
    track(a.PACKET/'G0_NATIVE_CANONICAL.pmf',a_env['g0_provenance']['canonical_pmf_sha256'])
    track(a.PACKET/'G2a_LOADER_INPUT.pmf',PMF_SHA)
    track(a.PACKET/'G2a_CDF_WITH_ZERO.f64le',CDF_SHA)
    probe=G/'g1_tuning/G1_DEGREE_REPLAY_PROBE.json'
    track(probe,'9f565011e0654535c1482e72c1b7d3e507c7677975ecbae040eb796c0746d7d3')
    track(a.DP,rd(probe)['exe_sha256'])
    track(rd(probe)['source'],rd(probe)['source_sha256'])
    decoder={}
    encoder={}
    s=d['paths_and_sha256']
    reference_names=(
        'sampling_total_gaussian_file.py','decoding_file.py','qblt_exact_cluster_consensus_crc.exe',
        'qblt_fallback_stage2_trace.exe','ceiling_driver.exe','g2_design_gate.py','g2_trace_to_tau.py',
        'score_driver.py','score_audit.py','bash.exe','python3.12.exe','cygwin1.dll','cygstdc++-6.dll',
        'cyggcc_s-seh-1.dll','cyggomp-1.dll')
    for basename in reference_names:
        hits=[(p,h) for p,h in s.items() if Path(p).name==basename]
        if not hits and basename.startswith('cyg') and basename!='cygwin1.dll':
            continue
        need(len(hits)==1,'frozen code or runtime identity '+basename)
        p,h=hits[0]
        track(p,h)
        decoder[basename]=dict(path=p,sha256=h)
    need(decoder['qblt_fallback_stage2_trace.exe']['sha256']==STAGE2_SHA,'native Stage 2 artifact identity')
    for p in (a.EXE,a.NATIVE,a.LOADER_PROBE,a.DP,A/'preflight_a.py',OUT/'reserved_preflight.py'):
        encoder[p.name]=dict(path=str(p),sha256=FILES[p.resolve()])
    prior_plan=D/'DRIVER_PLAN.json'
    track(prior_plan,s[str(prior_plan)])
    a_inventory={row['path']:row['sha256'] for row in csvrows(A/'INPUT_INVENTORY_A.csv')}
    for p in (BASE/'MAIN_BATCH_PLAN.json',BASE/'TUNING_PREFIX_ASSIGNMENTS.csv'):
        track(p,a_inventory[str(p)])
    track(sys.executable)
    return a_env,decoder,encoder,rd(prior_plan)

def reserved_cells(a,prior):
    sample=S/'CHECK_RESERVED_288.csv'
    track(sample,RESERVED_SHA)
    dest=OUT/'CHECK_RESERVED_288.csv'
    put(dest,sample.read_bytes())
    track(dest,RESERVED_SHA)
    prefixes=rd(BASE/'MAIN_BATCH_PLAN.json')['prefixes']
    need(len(prefixes)==32 and len(set(prefixes))==32 and all(re.fullmatch('[ACGT]{3}',p) for p in prefixes) and
         rd(BASE/'MAIN_BATCH_PLAN.json')['concurrent_processes']==4 and
         rd(BASE/'MAIN_BATCH_PLAN.json')['threads_per_worker']==1,'frozen prefix or scheduler')
    need(prefixes==prior['prefixes'],'design prefix order')
    keyed=unique(csvrows(dest),lambda x:(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])))
    expected={(r,p,p+b,1) for r in FAMILIES for p in prefixes for b in 'ATC'}
    need(set(keyed)==expected and all(row['scope']=='TUNING' and row['compare_arm_2']=='RB1_G0_B'
        for row in keyed.values()),'reserved 288 manifest coverage')
    assign=unique((x for x in csvrows(BASE/'TUNING_PREFIX_ASSIGNMENTS.csv') if int(x['r']) in FAMILIES),
                  lambda x:(int(x['r']),x['prefix']))
    need(set(assign)=={(r,p) for r,p,_,_ in expected},'reserved input seed coverage')
    source_seeds=unique((x for x in csvrows(SEED_SUBSET) if
                         int(x['r']) in FAMILIES and x['area']=='TUNING' and
                         ((x['namespace'] in ('LOCAL','GLOBAL') and not x['t']) or
                          (x['namespace']=='SAMPLING' and x['t']=='1'))),
                        lambda x:(int(x['r']),x['namespace']))
    need(set(source_seeds)=={(r,k) for r in FAMILIES for k in ('LOCAL','GLOBAL','SAMPLING')},
         'frozen family seed namespaces')
    cells=[]
    audit=[]
    sessions={}
    for r in FAMILIES:
        base_local=source_seeds[r,'LOCAL']
        base_global=source_seeds[r,'GLOBAL']
        sampling=source_seeds[r,'SAMPLING']
        for prefix_index,p in enumerate(prefixes):
            base=B/f'r{r:02d}'/p
            receipt_path=base/'COMPLETE.json'
            track(receipt_path)
            receipt=rd(receipt_path)
            need((receipt['role'],receipt['r'],receipt['prefix'],receipt['status'])==('RB1',r,p,'COMPLETE'),
                'G0 encoding receipt '+str(base))
            names=[n for n in receipt['hashes'] if n.startswith('H_') and n.endswith('.txt')]
            need(len(names)==1 and Path(names[0]).name==names[0],'G0 H key')
            h,oligo,inv,stderr=(base/n for n in (names[0],f'encoded_oligos_{p}.txt','encoder.json','encoder.stderr'))
            for f in (h,oligo,inv,stderr):
                track(f,receipt['hashes'][f.name])
            original=rd(inv)
            argv,cfg=original['argv'],original['config']
            tied=assign[r,p]
            trio=[keyed[(r,p,p+b,1)] for b in 'ATC']
            family_local=int(base_local['uint32'])
            family_global=int(base_global['uint32'])
            sd=int(sampling['uint32'])
            effective_local=(family_local+1009*(prefix_index+1))%(1<<32)
            effective_global=(family_global+1009*(prefix_index+1))%(1<<32)
            need(int(tied['i'])==prefix_index+1 and [int(x['local_block']) for x in trio]==[1,2,3],
                 f'one-based index and local block ordering {r}/{p}')
            need(all(int(x['local_seed_uint32'])==family_local and x['local_seed_label']==base_local['final_label'] and
                     int(x['sampling_seed_uint32'])==sd and x['sampling_seed_label']==sampling['final_label']
                     for x in trio),f'family base Local and trial sampling seed metadata {r}/{p}')
            need(int(tied['local_seed'])==effective_local and int(tied['gseed'])==effective_global,
                 f'frozen per-prefix Local and Global derivation {r}/{p}')
            need(original['exit_code']==0 and cfg==original['effective_config'] and
                 a.nt(argv[0])==a.NATIVE and original['exe_sha256']==FILES[a.NATIVE.resolve()] and
                 (cfg['area'],cfg['execution_id'],cfg['arm'],cfg['selector'],cfg['global_policy'],cfg['r'],cfg['prefix'],cfg['t'])==
                  ('TUNING','RB1','B','FIRST_BP_SUCCESS','BASELINE_GLOBAL_FIXED',r,p,1) and
                 cfg['local_seed']==effective_local and cfg['global_seed']==effective_global
                 and cfg['sampling_seed']==sd and a.nt(cfg['pmf_path'])==a.LOCAL_PMF and
                 cfg['pmf_sha']==FILES[a.LOCAL_PMF.resolve()] and
                 (a.flag(argv,'--seed'),a.flag(argv,'--gseed'))==(str(effective_local),str(effective_global)),
                 f'frozen settings and actual G0 encoder argv {r}/{p}')
            for f,arg in (('-K','288'),('-N','432'),('--N-global','204'),('--local-c','0.025'),('--local-delta','0.1'),
                          ('--global-c','0.01'),('--global-low-mode','random'),('--global-high-mode','random'),
                          ('--graphs-per-enc-seed','1000'),('--max-enc-seed-attempts','5'),('--global-barcode',p+'G')):
                need(a.flag(argv,f)==arg, f'frozen encoder option {r}/{p} {f}')
            need(float(a.flag(argv,'--global-delta'))==.001,'global delta')
            for i,b in enumerate('ATC',1):
                source=a.nt(a.flag(argv,f'--input{i}'))
                name=f'source_{p}{b}.txt'
                need(source.name==name and a.flag(argv,f'--barcode{i}')==p+b,'origin barcode')
                need(source in (base/name,BASE/'units/encode/B'/f'r{r:02d}'/p/name),
                     'source is outside its frozen encoding input directory')
                track(source,receipt['hashes'][name])
                track(base/name,receipt['hashes'][name])
            provenance=dict(r=r,prefix=p,prefix_index_0_based=prefix_index,family_base_local_seed=family_local,
                            effective_local_encoder_seed=effective_local,family_base_global_seed=family_global,
                            effective_global_encoder_seed=effective_global,trial_sampling_seed=sd,
                            g0_argv_local_seed=int(a.flag(argv,'--seed')),g0_argv_global_seed=int(a.flag(argv,'--gseed')),
                            g0_config_local_seed=cfg['local_seed'],g0_config_global_seed=cfg['global_seed'],
                            g0_config_sampling_seed=cfg['sampling_seed'],g0_encoder_receipt=str(inv),
                            g0_encoder_receipt_sha256=FILES[inv.resolve()],status='PASS')
            audit.append(provenance)
            if prefix_index==0:
                sessions[r]=dict(sampling_seed=sd,base_local_seed=family_local,base_global_seed=family_global,
                                 first_prefix=p,first_prefix_effective_local_seed=effective_local,
                                 first_prefix_effective_global_seed=effective_global)
            else:
                family=sessions[r]
                need((sd,family_local,family_global)==
                     (family['sampling_seed'],family['base_local_seed'],family['base_global_seed']),
                     f'family base seeds changed within family {r}/{p}')
            cells.append(dict(r=r,prefix=p,argv=argv,config=cfg,gseed=effective_global,
                              ref_h=str(h),ref_oligo=str(oligo),reference_log=str(stderr),source_receipt=str(receipt_path)))
    need(len(cells)==len(audit)==96 and len(sessions)==len(FAMILIES),'reserved seed verification coverage')
    return cells,keyed,prefixes,sessions,audit

def freeze_run(a):
    env,decoder,encoder,prior=input_freeze(a)
    cells,keys,prefixes,sessions,seed_rows=reserved_cells(a,prior)
    track(OUT/'CHECK_RESERVED_288.csv',RESERVED_SHA)
    seed_audit=OUT/'RESERVED_SEED_BINDING_AUDIT_96.csv'
    writec(seed_audit,seed_rows)
    track(seed_audit)
    CHECKS['reserved_seed_binding_96']='PASS'
    template=prior['commands']['G0/r02_t01']
    projected=future_plan(template,OUT,sessions)
    planned_seed_rows=audit_read_plan(template,projected,sessions,prefixes[0])
    planned_seed_audit=OUT/'FUTURE_READ_SEED_PLAN_AUDIT_30.csv'
    writec(planned_seed_audit,planned_seed_rows)
    track(planned_seed_audit)
    CHECKS['future_read_seed_plan_static']='PASS'
    print('Seed binding 96/96 and future seed plan 30/30 PASS (metadata only)',flush=True)
    plan_path=OUT/'RESERVED_ENCODING_PLAN.json'
    writej(plan_path,dict(cells=cells,only_candidate='G2a',encoding_runs=96,isolated_determinism_repeats=96,
              existing_G0_is_read_only_encoding_reference=True,workers=4,threads_per_process=1,
              encoder_timeout_seconds=600,degree_probes=['G0 reference, only degree draw','G2a, only degree draw']))
    track(plan_path)
    later=OUT/'RESERVED_READ_INVOCATION_PLAN_NOT_AUTHORIZED.json'
    writej(later,dict(authority='NOT_AUTHORIZED',scope='future only',prefix_order=prefixes,
        command_plan=projected,sampling_seed_authority='reserved manifest and original TUNING trial-1 seed',
        encoding_seed_metadata='A family-wide read cell carries the first prefix effective seeds for provenance only',
        runtime_seed_sources='Stage 1 and Stage 2 --seed use trial sampling seed. --bias-seed remains the frozen abundance seed.',
        requirements=['later independent encoding application approval','verify planned argv/env and all input hashes',
                      'pool from approved encoding bytes only; preserve all keys including failed encodes',
                      'G0 performance comparison only during authorized reserved run',
                      'exact Stage 1 equality and paired Local and CRN; preserve admitted-row evidence',
                      'gate runs once; use a separate approved output root for execution']))
    track(later)
    inventory=OUT/'FROZEN_INPUT_SHA256.csv'
    writec(inventory,[dict(path=str(p),sha256=h,bytes=p.stat().st_size) for p,h in sorted(FILES.items())])
    record=dict(schema=1,status='RESERVED_ENCODING_ONLY_AUTHORIZED',recorded_at_kst=stamp(),
         source_approval='User approved §6 freeze and reserved encoding-only preflight in the current conversation',
         original_design_freeze_path=str(D/'G2_CHECK_CANDIDATE_FREEZE.json'),
         original_design_freeze_sha256=FILES[(D/'G2_CHECK_CANDIDATE_FREEZE.json').resolve()],
         design_independent_review_sha256=FILES[V.resolve()],frozen_rules_sha256=RULE_SHA,
         candidate=dict(id='G2a',pmf_path=str(a.PACKET/'G2a_LOADER_INPUT.pmf'),pmf_sha256=PMF_SHA,cdf_sha256=CDF_SHA),
         baseline=dict(id='G0',arm='RB1/G0/B',pmf_sha256=FILES[(a.PACKET/'G0_NATIVE_CANONICAL.pmf').resolve()],
              cdf_sha256=env['cdf_sha256']['G0_NATIVE'],only_G0_encoding_references_opened=True),
         sample=dict(path=str(OUT/'CHECK_RESERVED_288.csv'),sha256=RESERVED_SHA,families=list(FAMILIES),
                     quad_blocks=96,units=288,prefix_order=prefixes,
                     keys=[dict(r=r,prefix=p,barcode=b,trial=t,sampling_seed=int(keys[r,p,b,t]['sampling_seed_uint32']))
                           for r,p,b,t in sorted(keys)]),
         encoding_implementation=encoder,preserved_stage_code_and_runtime=decoder,
         replay_binding=dict(path=str(OUT/'reserved_contract.py'),sha256=FILES[(OUT/'reserved_contract.py').resolve()],
                    plan=str(later),plan_sha256=FILES[later.resolve()],execution_test='NOT_VERIFIED_NOT_AUTHORIZED'),
         metric_implementation=dict(path=str(OUT/'reserved_contract.py'),sha256=FILES[(OUT/'reserved_contract.py').resolve()],
                    original_M7_M15_function=decoder['g2_design_gate.py'],scientific_scoring_executed=False),
         comparison=dict(primary='RB1/G2a/B minus RB1/G0/B',local_pmf_sha256=FILES[a.LOCAL_PMF.resolve()],
                         selector_config='B / FIRST_BP_SUCCESS',stage1_read_budget=5000,stage2_grid=list(DEPTHS),
                         rng='same pair keys / frozen seeds, same CRN, abundance per slot and channel settings',
                         future_read_pairs='preserve full 288 per arm; INF and ceiling=0 for failed encode',
                         gate='exact delta M7 < 0, new G0-success to G2a-fail encoding losses = 0, ceiling losses = 0, Local and CRN PASS',
                         decision='one reserved evaluation; retain G0 if failed; no G2b substitution'),
         dna=dict(constraint_region='204 nt suffix after 4-nt barcode',gc_percent=[45,55],max_run=3,
                  implementation='C rejects the fourth identical base (parameter MAX_RUN=4)'),
         seed_binding=dict(checked_quad_blocks=96,local_formula='(base + 1009 * (prefix_index + 1)) mod 2^32',
                           prefix_index_origin=0,seed_audit_sha256=FILES[seed_audit.resolve()],
                           future_read_seed_plan_audit_sha256=FILES[planned_seed_audit.resolve()],
                           future_seed_plan_checked_calls=30,actual_future_reads_tested=False),
         previous_stop_sha256=PREVIOUS_RECORDS['STOP_RECORD.json'],
         previous_stop_package_sha256=PREVIOUS_RECORDS['G2_RESERVED_ENCODING_REVIEW_PACKAGE.zip'],
         code_change_record_sha256=FILES[(OUT/'CODE_CHANGE_RECORD.json').resolve()],
         encoding_plan_sha256=FILES[plan_path.resolve()],input_hash_inventory_sha256=sha(inventory),
         reserved_encoding_authorized=True,reserved_read_execution_authorized=False,
         heldout_authorized=False,existing_reserved_scoring_results_allowed=False)
    p=OUT/'G2_CHECK_CANDIDATE_FREEZE.json'
    writej(p,record)
    h=sha(p)
    put(OUT/'G2_CHECK_CANDIDATE_FREEZE.sha256',(h+'  '+p.name+'\n').encode('ascii'))
    need(sha(p)==h and sha(inventory)==record['input_hash_inventory_sha256'],'freeze readback')
    CHECKS['condition_freeze']='PASS'
    print('FREEZE',h,flush=True)
    return cells,env,h

def check_cdf(a,env):
    sub=OUT/'loader_probe'
    sub.mkdir()
    results={}
    for mode,expect in (('G0_LOADER',G/'global_build/native_source_cdf.bin'),
                        ('G2a',a.PACKET/'G2a_CDF_WITH_ZERO.f64le')):
        call=[a.LOADER_PROBE,a.pos(a.PACKET/a.PMFS[mode])]
        rc=a.call(call,sub,mode)
        need(rc==0,'frozen loader probe '+mode,'STOP_G2_DISTRIBUTION_NOT_APPLIED')
        values=[x.split() for x in (sub/(mode+'.stdout')).read_text(encoding='ascii').splitlines()]
        need(len(values)==865 and [int(v[0]) for v in values]==list(range(865)),
             'CDF size/indices '+mode,'STOP_G2_DISTRIBUTION_NOT_APPLIED')
        cdf=b''.join(struct.pack('<Q',int(v[2],16)) for v in values)
        need(cdf==expect.read_bytes() and raw_sha(cdf)==env['cdf_sha256'][mode],
             'effective loader CDF bytes '+mode,'STOP_G2_DISTRIBUTION_NOT_APPLIED')
        put(sub/(mode+'.cdf.f64le'),cdf)
        results[mode]=dict(path=str(expect),cdf_sha256=raw_sha(cdf),argv=list(map(str,call)))
    writej(OUT/'LOADER_CDF_VERIFICATION.json',dict(status='PASS',modes=results))
    CHECKS['actual_loader_cdf']='PASS'
    return {m:e['cdf_sha256'] for m,e in results.items()}

def check_dna(raw,p):
    sequences=raw.splitlines()
    need(len(sequences)==1500 and len(set(sequences))==1500,'duplicate DNA slot '+p,'STOP_G2_CHECK_ENCODING_VALIDATION')
    for slot,seq in enumerate(sequences,1):
        suffix=seq[4:]
        gc=suffix.count(b'G')+suffix.count(b'C')
        need(len(suffix)==204 and not set(suffix)-{65,67,71,84} and
             45*len(suffix)<=100*gc<=55*len(suffix) and re.search(rb'([ACGT])\1{3}',suffix) is None,
             f'{p} slot {slot} violates DNA constraints','STOP_G2_CHECK_ENCODING_VALIDATION')
    return len(sequences)

def draw(a,mode,gseed,out):
    check_active()
    cmd=[a.DP,a.pos(a.PACKET/a.PMFS[mode]),str(gseed)]
    label='degree_'+mode
    need(a.call(cmd,out,label)==0,'degree probe '+str(out)+'/'+mode,'STOP_G2_DISTRIBUTION_NOT_APPLIED')
    vals=[int(x) for x in (out/(label+'.stdout')).read_text(encoding='ascii').splitlines()]
    need(len(vals)==204,'degree probe count','STOP_G2_DISTRIBUTION_NOT_APPLIED')
    return vals,list(map(str,cmd))

def check_active():
    need(not STOP.is_set(),'another approved block failed; no additional invocation',
         'STOP_G2_CHECK_PARALLEL_BLOCK_FAILED')

def run_one(a,cell,cdfs):
    check_active()
    r,p=cell['r'],cell['prefix']
    _, H0,G0=a.read_h(Path(cell['ref_h']))
    o0,L0=a.oligos(Path(cell['ref_oligo']),p)
    check_active()
    work,h,o,status=a.encode(cell,'G2a',cdfs)
    _,H,L=a.read_h(h)
    seq,os_local=a.oligos(o,p)
    need(H==H0 and os_local==L0,f'{r}/{p} Local identity','STOP_G2_CHECK_ENCODING_VALIDATION')
    check_dna(o0,f'G0/{r}/{p}')
    checked=check_dna(seq,f'G2a/{r}/{p}')
    old,oldcmd=draw(a,'G0_LOADER',cell['gseed'],work)
    new,newcmd=draw(a,'G2a',cell['gseed'],work)
    degrees=[]
    for slot,(g0,g2) in enumerate(zip(G0[1297:],L[1297:],strict=True),1297):
        i=slot-1297
        x,y=len(g0),len(g2)
        valid=(x==old[i] and y==new[i] and y in a.TRANSITIONS['G2a'].get(x,{x})
            and y!=1 and not 72<=y<=85 and (x!=y or g0==g2))
        entry=dict(r=r,prefix=p,slot=slot,g0_degree=x,g2a_degree=y,g0_probe=old[i],g2a_probe=new[i],
                   same_degree_neighbor_identity=(g0==g2) if x==y else 'NOT_APPLICABLE')
        if not valid:
            writej(work/'DEGREE_INCONSISTENCY.json',entry)
            raise PreflightStop('STOP_G2_DISTRIBUTION_NOT_APPLIED',str(entry))
        degrees.append(entry)
    a_sig=a.retry_signature(Path(cell['reference_log']).read_text(encoding='utf-8',errors='replace'))
    def local_sig(trace):
        return [v for v in trace if v.startswith('[local]')]
    need(local_sig(a_sig)==local_sig(status['retry_signature']),f'{r}/{p} local retry signature',
         'STOP_G2_CHECK_ENCODING_VALIDATION')
    check_active()
    repeated,rh,ro,rstatus=a.encode(cell,'G2a',cdfs,repeat=True)
    need(sha(rh)==sha(h) and sha(ro)==sha(o) and rstatus['retry_signature']==status['retry_signature'],
         f'{r}/{p} deterministic repeat bytes or retry signature','STOP_G2_CHECK_ENCODING_VALIDATION')
    outputs=[]
    for mode,files in (('primary',{'H':h,'oligo':o}),('isolated_repeat',{'H':rh,'oligo':ro})):
        for kind,file in files.items():
            outputs.append(dict(arm='G2a',r=r,prefix=p,attempt=mode,kind=kind,path=file.relative_to(OUT).as_posix(),
                                bytes=file.stat().st_size,sha256=sha(file)))
    writec(work/'GLOBAL_DEGREE_ROWS.csv',degrees)
    details=dict(r=r,prefix=p,status='PASS',local_h_sha256=raw_sha(H),local_oligo_sha256=raw_sha(os_local),
         local_rows=1296,global_rows=204,checked_dna_rows_per_arm=checked,repeat_H_oligo_and_retry_identical=True,
         retry_signature_replayed=True,degree_probe_commands=[oldcmd,newcmd],
         degree_rows_path=(work/'GLOBAL_DEGREE_ROWS.csv').relative_to(OUT).as_posix(),
         degree_rows_sha256=sha(work/'GLOBAL_DEGREE_ROWS.csv'),g0_reference_h_sha256=sha(cell['ref_h']),
         g0_reference_oligo_sha256=sha(cell['ref_oligo']),input_receipt_sha256=sha(cell['source_receipt']),
         degree_changed=sum(v['g0_degree']!=v['g2a_degree'] for v in degrees))
    writej(work/'ENCODING_PAIR_VALIDATION.json',details)
    return details,outputs,degrees

def wrapper(a,cell,cdfs):
    try:
        return run_one(a,cell,cdfs)
    except Exception:
        STOP.set()
        raise

def verify_all():
    changed=[str(p) for p,d in FILES.items() if sha(p)!=d]
    need(not changed,'frozen files changed '+str(changed),'STOP_G2_CHECK_INPUT_INTEGRITY')

def archive(status):
    output='G2_RESERVED_ENCODING_REVIEW_PACKAGE.zip'
    manifest='ENCODING_REVIEW_PACKAGE_SHA256.csv'
    fl=[x for x in OUT.rglob('*') if x.is_file() and x.name not in (output,manifest,'REVIEW_PACKAGE_RECEIPT.json')]
    entries=[dict(path=p.relative_to(OUT).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(fl)]
    writec(OUT/manifest,entries)
    with zipfile.ZipFile(OUT/output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for row in entries: z.write(OUT/row['path'],row['path'])
        z.write(OUT/manifest,manifest)
    with zipfile.ZipFile(OUT/output) as z:
        need(len(z.infolist())==len(entries)+1 and z.read(manifest)==(OUT/manifest).read_bytes(),'Archive inventory')
        for row in entries:
            with z.open(row['path']) as f:
                need(hashlib.file_digest(f,'sha256').hexdigest()==row['sha256'],'Archive member '+row['path'])
    writej(OUT/'REVIEW_PACKAGE_RECEIPT.json',dict(status=status,archive=output,bytes=(OUT/output).stat().st_size,
          sha256=sha(OUT/output),members=len(entries)+1,package_manifest_sha256=sha(OUT/manifest)))

def main():
    CHECKS.update({k:'NOT_VERIFIED' for k in ('condition_freeze','reserved_seed_binding_96','future_read_seed_plan_static',
               'actual_loader_cdf','reserved_96_encoding',
               'local_H_oligo','degree_transitions_and_prng','DNA_constraints','isolated_replay',
               'original_hashes_unchanged','reserved_read_replay_and_pairing','ceiling_tau_M7','external_encoding_review')})
    exit_value=2
    try:
        a=approved_module()
        cells,env,freeze=freeze_run(a)
        phase('VERIFY_FROZEN_LOADER_CDF')
        cdfs=check_cdf(a,env)
        verify_all()
        need(sha(OUT/'G2_CHECK_CANDIDATE_FREEZE.json')==freeze,'freeze before encode')
        phase('RESERVED_ENCODING_ONLY')
        CONTEXT['encoding_started']=True
        records=[wrapper(a,cells[0],cdfs)]
        print('Reserved encoding verification 1/96',flush=True)
        for start in range(1,len(cells),4):
            failure=None
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures=[pool.submit(wrapper,a,cell,cdfs) for cell in cells[start:start+4]]
                for f in as_completed(futures):
                    try:
                        records.append(f.result())
                    except Exception as exc:
                        if failure is None or getattr(failure,'code',None)=='STOP_G2_CHECK_PARALLEL_BLOCK_FAILED':
                            failure=exc
            if failure is not None:
                raise failure
            if (start-1)%16==0 or len(records)==96:
                print(f'Reserved encoding verification {len(records)}/96',flush=True)
        need(len(records)==96 and len({(x[0]['r'],x[0]['prefix']) for x in records})==96,'all 96 completed')
        phase('FINAL_HASH_VERIFICATION')
        records.sort(key=lambda x:(x[0]['r'],x[0]['prefix']))
        outputs=[row for x in records for row in x[1]]
        degree=[row for x in records for row in x[2]]
        need(len(outputs)==384 and len(degree)==19584 and len({x['path'] for x in outputs})==384,'complete hashes and row coverage')
        for x in outputs:
            p=OUT/x['path']
            need(p.stat().st_size==x['bytes'] and sha(p)==x['sha256'],'output integrity '+x['path'],'STOP_G2_CHECK_INPUT_INTEGRITY')
        verify_all()
        need(sha(OUT/'G2_CHECK_CANDIDATE_FREEZE.json')==freeze,'frozen record changed')
        mf=OUT/'G2_ENCODING_FILE_MANIFEST.csv'
        tr=OUT/'G2_GLOBAL_DEGREE_TRANSITIONS_19584.csv'
        report=OUT/'G2_ENCODING_PAIR_VERIFICATION.json'
        writec(mf,outputs)
        writec(tr,degree)
        writej(report,dict(status='PASS',pairs=[x[0] for x in records]))
        CHECKS.update({k:'PASS' for k in ('reserved_96_encoding','local_H_oligo','degree_transitions_and_prng',
                                          'DNA_constraints','isolated_replay','original_hashes_unchanged')})
        status='READY_FOR_G2_RESERVED_ENCODING_INDEPENDENT_REVIEW'
        writej(OUT/'G2_RESERVED_ENCODING_PREFLIGHT_STATUS.json',dict(
            status=status,at_kst=stamp(),freeze_sha256=freeze,completed_candidate_quad_blocks=96,repeated=96,
            G0_encoding_reference_quad_blocks=96,G0_encoder_run_count=0,new_encoding_losses=0,
            local_rows_compared=96*1296,dna_rows_per_arm=96*1500,global_degree_transitions=len(degree),
            degree_changed=sum(x['g0_degree']!=x['g2a_degree'] for x in degree),
            encoding_manifest_sha256=sha(mf),degree_rows_sha256=sha(tr),pair_verification_sha256=sha(report),checks=CHECKS,
            reserved_read_execution_authorized=False,stage1_read_or_decoder_called=False,stage2_read_or_decoder_called=False,
            reserved_existing_performance_opened=False,tau_M7_evaluated=False,heldout_opened=False))
        exit_value=0
    except Exception as exc:
        default='STOP_G2_CHECK_FREEZE_INCOMPLETE' if CONTEXT['phase']=='FREEZE' else 'STOP_G2_CHECK_ENCODING_VALIDATION'
        status=exc.code if isinstance(exc,PreflightStop) else default
        failed={
          'FREEZE':'condition_freeze','VERIFY_FROZEN_LOADER_CDF':'actual_loader_cdf',
          'RESERVED_ENCODING_ONLY':'reserved_96_encoding','FINAL_HASH_VERIFICATION':'original_hashes_unchanged'}
        CHECKS[failed[CONTEXT['phase']]]='FAIL'
        writej(OUT/'STOP_RECORD.json',dict(status=status,at_kst=stamp(),**CONTEXT,detail=str(exc),
              traceback=traceback.format_exc(),checks=CHECKS,read_or_decode_called=False,
              existing_performance_opened=False,heldout_opened=False))
        print(status,str(exc),flush=True)
    archive(status)
    print(status,flush=True)
    return exit_value

if __name__=='__main__':
    sys.exit(main())
