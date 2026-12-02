"""Run only fresh §8 encodings with the two frozen encoder binaries."""
import msvcrt
import re
from datetime import datetime,timedelta,timezone
from pathlib import Path
from shutil import disk_usage
import sys
import traceback

from confirm_common import *

ENC=HERE/'enc'
NATIVE=G.parent/'v1_candidate_prereq/candidate_encoder_B.exe'
LOADER=G/'global_build/RB1_B_global.exe'
LOCAL=G.parent/'v1_candidate_prereq/rb1_freeze/RB1_LOADER_INPUT.pmf'
G0=G/'global_build/NATIVE_G0_CANONICAL.pmf'
G2=A/'lock_packet/G2a_LOADER_INPUT.pmf'
PROBE=G/'g1_tuning/degree_replay_probe.exe'
CYG=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
FATAL=re.compile(r'^\[global\]\[FATAL\] constraint/duplicate stuck: accepted=(\d+),',re.M)
KST=timezone(timedelta(hours=9))

def register_seeds(p):
    frozen=inputs()
    cmp=module(A/'preflight_b.py','s8_seed_contract','74c9e13b9530f45541fb35f84bd03bb407c52644615be40004d4ab7e063bea71')
    legacy=module(F/'tools/regenerate_manifest.py','s8_seed_legacy','9c57ad5c384a4b5da1d973d1fef70c6e6ba96b123873c124c8b42830cdf40022')
    source=csvrows(proof(OFFICIAL_SEEDS,'234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea')['path'])
    observed=csvrows(A/'G2CONFIRM1_SEED_MANIFEST.csv')
    order=load(A/'CONFIRM_BOOTSTRAP_INDICES.json')['prefix_order']
    from collections import Counter
    import random
    key=lambda x:(x['namespace'],int(x['r'] or 0),int(x['t'] or 0))
    rows={key(x):x for x in observed if x['area']=='G2CONFIRM1'}
    tuning={key(x):x for x in source if x['area']=='TUNING'}
    need(set(rows)==set(tuning) and len(rows)==4224 and len(observed)==4225,'STOP_S8_SEED_TEMPLATE')
    prior=load(A/'SEED_COLLISION_PROOF.json')
    need(prior['status']=='PASS' and prior['accepted_overlap_n']==0 and not prior['rejected_candidates'],
         'STOP_S8_SEED_EVIDENCE')
    memory={}
    for old in source+[csvrows(A/'G2TUNING_BOOTSTRAP_SEED.csv')[0]]:
        need(cmp.seed32(old['final_label'])==int(old['uint32']),'STOP_S8_SEED_AUTHORITY')
        for kind,values in cmp.measure_assignments(old['namespace'],int(old['uint32']),legacy).items():
            memory.setdefault(kind,set()).update(values)
    memory['LOCAL_BLOCK_RETRY'].update(x for seed in legacy.OLD_BASES for x in legacy.local_values(seed)[1])
    memory['GLOBAL_GSEED'].update(444+1009*i for i in range(1,33))
    for k,x in rows.items():
        label=tuning[k]['base_label'].replace('OMEGA-TUNING-','OMEGA-G2CONFIRM1-',1)
        seed=int(x['uint32'])
        need(x['base_label']==x['final_label']==label and seed==cmp.seed32(label),'STOP_S8_SEED_LABEL',k)
        for kind,seq in cmp.measure_assignments(k[0],seed,legacy).items():
            use=memory[kind]
            need(len(seq)==len(set(seq)) and not use.intersection(seq) and 0 not in seq,'STOP_S8_SEED_COLLISION',k)
            use.update(seq)
    boot,=[x for x in observed if x['namespace']=='BOOT']
    n=int(boot['uint32'])
    need(boot['final_label']=='OMEGA-G2CONFIRM1-BOOT-001' and n==cmp.seed32(boot['final_label'])
         and n not in memory['SAMPLING_AND_BOOT'],'STOP_S8_BOOT_SEED')
    rng=random.Random(n)
    indices=[json.loads(line) for line in (A/'CONFIRM_BOOTSTRAP_INDICES.jsonl').read_bytes().splitlines()]
    need(len(indices)==10000 and all(d==[rng.randrange(32) for _ in range(32)] for d in indices),'STOP_S8_BOOT_INDICES')
    blocks={}
    for r in range(1,65):
        local,retries=legacy.local_values(int(rows['LOCAL',r,0]['uint32']))
        glob=int(rows['GLOBAL',r,0]['uint32'])
        for i,pre in enumerate(order):
            blocks[r,pre]=(local[i],(glob+1009*(i+1))&cmp.M32,retries[15*i:15*i+15])
    seen=set()
    for x in csvrows(A/'G2CONFIRM1_DERIVED_ENCODING_SEEDS.csv'):
        r,pre,tag,attempt=int(x['r']),x['prefix'],x['file'],int(x['local_retry_offset'])
        key=(r,pre,tag,attempt)
        b,g,derived=blocks[r,pre]
        need(key not in seen and tag in {pre+c for c in 'ATC'} and 0<=attempt<5 and
             (int(x['local_master']),int(x['global_gseed']),int(x['local_block_seed']))==
             (b,g,derived['ATC'.index(tag[-1])*5+attempt]),'STOP_S8_DERIVED_ENCODING',key)
        seen.add(key)
    need(len(seen)==30720,'STOP_S8_ENCODE_KEY_COUNT')
    roster=set()
    for x in csvrows(A/'G2CONFIRM1_UNIT_MANIFEST.csv'):
        r,pre,tag,t=int(x['r']),x['prefix'],x['file'],int(x['outer_trial'])
        key=(r,pre,tag,t)
        seed=rows['SAMPLING',r,t]
        b,g,_=blocks[r,pre]
        v=int(seed['uint32'])
        need(x['area']=='G2CONFIRM1' and x['internal_trial']=='1' and key not in roster and
             1<=t<=13 and tag in {pre+c for c in 'ATC'} and
             (x['sampling_label'],int(x['sampling_uint32']),int(x['local_master_uint32']),int(x['global_gseed_uint32']))==
             (seed['final_label'],v,b,g) and tuple(int(x[k]) for k in cmp.STREAM_NAMES)==cmp.stream_values(v,tag),
             'STOP_S8_DERIVED_UNIT',key)
        roster.add(key)
    need(len(roster)==79872,'STOP_S8_UNIT_COUNT')
    result={'status':'PASS','prefix_order':order,'scope':'Seed metadata, no existing HELDOUT files',
            'seed_roster_by_role':dict(Counter(x['namespace'] for x in observed)),
            'derived_encoding_seeds_verified':len(seen),'unit_keys_verified':len(roster),
            'unit_read_substream_values_verified':len(roster)*6,'bootstrap_indices_verified':len(indices),
            'cross_area_read_substream_collision_proof_reused':frozen['frozen_inputs']['SEED_COLLISION_PROOF.json'],
            'previously_frozen_inputs':frozen['frozen_inputs']}
    p.stable_stamp(HERE/'SEED_VERIFICATION.json',result)
    return order, rows, blocks

def pins():
    freeze=G/'g2_check_preflight_v2/G2_CHECK_CANDIDATE_FREEZE.json'
    proof(freeze,'de225ac52332df6318cbe1689af1bcd2ef5024bb0f15e386d68201cdab41e0dd')
    status=load(freeze)
    bound=[proof(x,status['encoding_implementation'][x.name]['sha256']) for x in (NATIVE,LOADER,PROBE)]
    bound.extend(proof(status['preserved_stage_code_and_runtime'][x]['path'],
                       status['preserved_stage_code_and_runtime'][x]['sha256'])
                 for x in ('bash.exe','cygwin1.dll','cygstdc++-6.dll','cyggcc_s-seh-1.dll','cyggomp-1.dll'))
    bound.extend([proof(LOCAL,status['comparison']['local_pmf_sha256']),
                  proof(G0,'9c9d2dbbfa2dce77f91a5541447ed6a4518f170c834bb8a65e40d2f6a8f5a110'),
                  proof(G2,'4dbe275d2946e80cbfdc63dda622c5e207519213c93c2e105522c111dd4a95ef'),
                  proof(A/'loader_probe/G0_LOADER.cdf.f64le','588d2feb2d20f1489ebbff47ae929704009e4847dc11171dead6f1499ef49984'),
                  proof(A/'loader_probe/G2a.cdf.f64le','46a9666f5c17818ca1b5293b24c9143bf700b20978bf025d6eb975be55340f66')])
    return bound

def plan(order,rows,blocks):
    sources={}
    for x in csvrows(proof(PREFIX_SOURCE,'79ec1254746823e5981897c438cd07abadc427538bf7d7c5753fff48eb68ed24')['path']):
        k=Path(x['path']).stem.removeprefix('source_')
        need(k not in sources,'STOP_S8_SOURCE_DUPLICATE',k)
        sources[k]=proof(x['path'],x['sha256'])
    need(set(sources)=={p+b for p in order for b in 'ATC'},'STOP_S8_SOURCE_ROSTER')
    base=load(proof(G.parent/'v1_rb1_tuning/units/encode/RB1/r01/ACA/encoder.json',
                    'ec9707b5d1dc5debfe79aee3aabb981d94ed45508aa780414405f5e9a7ac0a4f')['path'])
    all_jobs=[]
    for (r,pre),(local,glob,_) in blocks.items():
        samp=int(rows['SAMPLING',r,1]['uint32'])
        raw=base['argv'][1:].copy()
        for tag,value in {'--seed':local,'--gseed':glob,'--global-barcode':pre+'G',
                          **{f'--barcode{i}':pre+b for i,b in enumerate('ATC',1)},
                          **{f'--input{i}':pos(sources[pre+b]['path']) for i,b in enumerate('ATC',1)}}.items():
            raw[raw.index(tag)+1]=str(value)
        cfg=dict(base['config'],area='G2CONFIRM1',r=r,prefix=pre,t=1,local_seed=local,global_seed=glob,
                 sampling_seed=samp)
        root={role:dict(argv=[str(exe),*raw],config=dict(cfg,execution_id='G2CONFIRM1_'+role,
                        global_policy='BASELINE_GLOBAL_FIXED' if role=='G0' else 'G2a'))
              for role,exe in (('G0',NATIVE),('G2a',LOADER))}
        all_jobs.append(dict(key=f'r{r:02d}_{pre}',family=r,prefix=pre,local_seed=local,global_seed=glob,
                             sources=[sources[pre+b] for b in 'ATC'],calls=root))
    return all_jobs

def runner(p, stop, exe, argv, cwd, env, stage):
    need(exe in (NATIVE,LOADER,PROBE),'STOP_S8_NOT_ENCODER',exe)
    need(disk_usage(HERE).free>=10_016_000_000,'STOP_S8_ENCODING_DISK_RESERVE')
    p.immutable(cwd/(stage+'_COMMAND.json'),dict(argv=argv,cwd=str(cwd),environment=env))
    env=p.host_env(env,CYG/'bash.exe')
    for key in ('GLOBAL_POLICY','GLOBAL_STAGE_PMF'):
        if key not in p.read(cwd/(stage+'_COMMAND.json'))['environment']:env.pop(key,None)
    with (cwd/(stage+'.stdout')).open('xb') as so,(cwd/(stage+'.stderr')).open('xb') as se:
        result=p.run_child(p.windows_tree,argv,cwd,env,so,se,600,stop)
    p.immutable(cwd/(stage+'_EXIT.json'),result)
    if result['reason']=='CONTROLLED_STOP':raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
    need(result['reason'] is None and result['tree']['active_processes']==0,'STOP_S8_ENCODER_TREE',stage)
    return result['returncode']

def encode_arm(p, preflight, verifier, job, destination, stop, arm):
    destination.mkdir()
    cmd=job['calls'][arm]
    cfg=cmd['config']
    environment={k:str(v) for k,v in cfg.items() if k.isupper()}
    environment.update({'OMEGA_'+k:str(v) for k,v in cfg.items()})
    pmf=G0 if arm=='G0' else G2
    environment.update(BIAS_SEED=str(cfg['bias_seed']),SAMPLING_SEED=str(cfg['sampling_seed']),
         PREREQ_LOCAL_PMF=pos(LOCAL),PREREQ_DIAGNOSTIC=pos(destination/'diagnostic.csv'),
         GLOBAL_POLICY=cfg['global_policy'],WORKERS='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
         LC_ALL='C.UTF-8',LANG='C.UTF-8',TEMP=str(destination),TMP=str(destination),TMPDIR=pos(destination))
    if arm=='G2a':environment['GLOBAL_STAGE_PMF']=pos(pmf)
    rc=runner(p,stop,Path(cmd['argv'][0]),cmd['argv'],destination,environment,'encode')
    stderr=(destination/'encode.stderr').read_text(encoding='utf8',errors='replace')
    need(stderr.count('[local][SELECTED]')==3,'STOP_S8_LOCAL_BASELINE_FAILURE',job['key']+'/'+arm)
    if rc:
        match=FATAL.search(stderr)
        need(rc==1 and match,'STOP_S8_UNCLASSIFIED_ENCODER_FAILURE',job['key']+'/'+arm)
        return {'status':'ENCODING_FAILED','accepted_global':int(match[1]),'stderr':proof(destination/'encode.stderr')},None
    hs=list(h for h in destination.glob('H_*.txt') if h.name!='H_pending.txt')
    need(len(hs)==1 and '[sanity] row_global=1500' in stderr,'STOP_S8_OUTPUT_GEOMETRY',job['key']+'/'+arm)
    h=hs[0];o=destination/'encoded_oligos.txt'
    _,local_h,graph=preflight.read_h(h)
    data,local_o=preflight.oligos(o,job['prefix'])
    dna=verifier.payload_and_dna(data,[None]+graph[1:],[Path(x['path']) for x in job['sources']],job['key']+'/'+arm)
    check_env=dict(TEMP=str(destination),TMP=str(destination),TMPDIR=pos(destination),OMP_NUM_THREADS='1')
    need(runner(p,stop,PROBE,[str(PROBE),pos(pmf),str(job['global_seed'])],destination,check_env,'degrees')==0,
         'STOP_S8_DEGREE_PROBE',job['key']+'/'+arm)
    drawn=[int(x) for x in (destination/'degrees.stdout').read_bytes().splitlines()]
    need(len(drawn)==204 and drawn==[len(x) for x in graph[1297:]],'STOP_S8_DEGREE_DRAWS',job['key']+'/'+arm)
    return {'status':'COMPLETE','H':proof(h),'oligo':proof(o),'payload_dna_rows':dna},(local_h,local_o,graph)

def main():
    need(disk_usage(HERE).free>=16_000_000_000,'STOP_S8_ENCODING_DISK_START')
    p=production()
    order,rows,blocks=register_seeds(p)
    toolchain=pins()
    jobs=plan(order,rows,blocks)
    pdf=p.read(CLOSURE)
    need(pdf['status']=='SECTION7_CLOSED_INDEPENDENT_RECALCULATION_PASS' and len(jobs)==2048,'STOP_S8_APPROVAL_SCOPE')
    p.stable_stamp(HERE/'ENCODING_PLAN.json',{'status':'ENCODING_ONLY','jobs':jobs,'toolchain':toolchain,
            'workers_max':4,'threads_per_worker':1,'performance_approved':False,'section7_closure':proof(CLOSURE,CORE_SHA)})
    pv=module(A/'preflight_a.py','s8_encoder_validators','bd480522c65fcaeed1517925f186382179017d16f2dc33ab7f9ad11965115481')
    v=module(PRE/'encoding_only.py','s8_payload_validator','afd10ada6d45a727288ac59dbc329362ddd4d4a730db7fad96a3113cad43fd4b')
    from readiness_controller import Controller
    class FreshEncoding(Controller):
        def __init__(self):
            self.root=ENC.resolve()
            need(self.root==ENC and self.root.parent==HERE,'STOP_S8_ENCODING_SCOPE')
            self.root.mkdir(exist_ok=True)
            self.workers=4
    def work(job,cwd,stop):
        g0,b0=encode_arm(p,pv,v,job,cwd/'G0',stop,'G0')
        g2,b2=encode_arm(p,pv,v,job,cwd/'G2a',stop,'G2a')
        diff={'G0':g0,'G2a':g2}
        if b0 is None or b2 is None:
            p.immutable(cwd/'ENCODING_OUTCOMES.json',diff)
            if b0 is not None:raise RuntimeError('STOP_S8_NEW_ENCODING_LOSS '+job['key'])
            if b2 is not None:raise RuntimeError('STOP_S8_ASYMMETRIC_ENCODING_SUPPORT '+job['key'])
            return dict(**diff,status='BOTH_FAILED',logical_INF_count_per_arm=39)
        need(b0[:2]==b2[:2],'STOP_S8_LOCAL_IDENTITY',job['key'])
        for i,(a,b) in enumerate(zip(b0[2][1297:],b2[2][1297:],strict=True),1297):
            need(len(b) in pv.TRANSITIONS['G2a'].get(len(a),{len(a)}) and len(b)!=1 and not 72<=len(b)<=85
                 and (len(a)!=len(b) or a==b),'STOP_S8_GLOBAL_DEGREE_TRANSITION',(job['key'],i))
        return dict(**diff,status='COMPLETE_PAIRED',local_H_and_oligo_identical=True,degree_rows=204)
    ctrl=FreshEncoding()
    records=[]
    for start in range(0,len(jobs),128):
        receipts=ctrl.run(jobs[start:start+128],work)
        records.extend(proof(ENC/x['key']/'COMPLETE.json',x['receipt_sha256']) for x in receipts)
        print('Verified pairs',len(records),'of',len(jobs),flush=True)
    p.immutable(HERE/'ENCODING_INDEX.json',{'status':'PASS','pairs':len(records),'receipts':records,'no_performance_execution':True})

if __name__=='__main__':
    try:
        with (HERE/'encoder_session.lock').open('a+b') as f:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            main()
    except BaseException as err:
        path=HERE/('ENCODING_STOP_'+datetime.now(KST).strftime('%Y%m%d_%H%M%S_%f')+'.json')
        with path.open('x',encoding='utf8') as f:
            json.dump({'status':'STOP','at_kst':datetime.now(KST).isoformat(),'reason':str(err),
                       'attempts_completed':len(list(ENC.glob('*/COMPLETE.json'))),'traceback':traceback.format_exc()},f,ensure_ascii=False,indent=2)
        raise

