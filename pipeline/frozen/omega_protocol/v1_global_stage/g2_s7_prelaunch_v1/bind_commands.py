"""Materialize closed input pools and bind actual Windows argv for review. Never launches argv."""
from prelaunch_common import *
from collections import defaultdict
import shlex, shutil, sys

CYG=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
B=G.parent/'v1_baseline'
ROLES=('G0','G2a')
STAGES=('sample','cluster','local','trace','ceiling')
POOL=OUT/'p'
FORECAST=OUT/'m'
REG=G.parent/'v1_rb1_tuning/RB1_TAU.csv'
PRIOR=R/'TRIAL1_REPLAY_APPROVED_INDEX.json'

def exact_seed_authority():
    counter=set()
    seed={}
    fn=B/'TUNING_SEED_SUBSET.csv'
    binding=info(fn,'373201738c604372df4a6df989d022cc046ec5a0411067b35cb4f243783611c9')
    for x in rows(fn):
        key=(int(x['r']),x['namespace'],int(x['t'] or 0))
        v=int(x['uint32'])
        check(x['area']=='TUNING' and key not in seed and v not in counter and
              v==int.from_bytes(hashlib.sha256(x['final_label'].encode()).digest()[:4],'big'),
              'STOP_BAD_SEED_MANIFEST')
        seed[key]=(v,x['final_label']); counter.add(v)
    needed={(r,n,0) for r in range(1,65) for n in ('LOCAL','GLOBAL')}|{(r,'SAMPLING',t) for r in range(1,65) for t in range(1,14)}
    check(set(seed)==needed,'STOP_SEED_INVENTORY')
    return seed,binding

def add_copy(source,target):
    source=Path(source['path'])
    expected=target.parent.resolve()
    check(expected.is_relative_to(POOL.resolve()) and not target.exists() and target.resolve()==target,
          'STOP_DUPLICATE_POOL_OUTPUT')
    # Copies keep the approved source read-only and avoid shared mutation via hardlinks.
    proof=info(source)
    with target.open('xb') as out,source.open('rb') as inp:
        shutil.copyfileobj(inp,out)
    copied=info(target,proof['sha256'])
    return dict(**copied,source=proof)

def materialize(sheets, order):
    seal=read(OUT/'G2A_ENCODING_INDEX.json')
    check(seal['status']=='PASS' and seal['success']==2046,'STOP_ENCODING_VERIFICATION_INCOMPLETE')
    receipts={}
    for p in seal['receipts']:
        file=Path(p['path']);info(file,p['sha256'])
        raw=read(file)
        obs=raw['observations']; x=raw['job']['sheet']
        check(obs['status']=='COMPLETE' and obs['degree_rows']==204 and obs['payload_xor_rows']==1500 and
              obs['DNA_rows']==1500 and obs['local_H_identical'],'STOP_ENCODING_RECEIPT_MISMATCH')
        receipts[int(x['r']),x['prefix']]=dict(**obs,receipt=p)
    check(set(receipts)==set(sheets)-PARTIAL,'STOP_FINAL_ENCODING_COVERAGE')
    pack={}
    for arm in ROLES:
        for family in range(1,65):
            root=POOL/arm/f'r{family:02d}'
            root.mkdir(parents=True)
            prefix_files=[]
            active=[k for k in order if (family,k) not in PARTIAL]
            inactive=[k for k in order if (family,k) in PARTIAL]
            poolpath=root/'pool.txt'
            with poolpath.open('xb') as merged:
                for prefix in active:
                    key=(family,prefix)
                    r=receipts[key]
                    sheet=sheets[key]
                    source_files=r['inputs']
                    h=r['H' if arm=='G2a' else 'G0_H']
                    o=r['oligo' if arm=='G2a' else 'G0_oligo']
                    ref=info(sheet['G0_receipt']) if arm=='G0' else r['receipt']
                    group=root/prefix; group.mkdir()
                    check(digest(o['path'])==o['sha256'] and digest(h['path'])==h['sha256'],'STOP_POOL_ENCODING_HASH')
                    bindings=[add_copy(h,group/Path(h['path']).name),add_copy(o,group/f'encoded_oligos_{prefix}.txt')]
                    for suf,src in zip('ATC',source_files,strict=True):
                        check(Path(src['path']).name==f'source_{prefix+suf}.txt' and digest(src['path'])==src['sha256'],
                              'STOP_POOL_SOURCE_BIND')
                        bindings.append(add_copy(src,group/f'source_{prefix+suf}.txt'))
                    raw=Path(bindings[1]['path']).read_bytes()
                    check(len(raw.splitlines())==1500 and raw.endswith(b'\n'),'STOP_POOL_QUAD_GEOMETRY')
                    merged.write(raw)
                    prefix_files.append(dict(prefix=prefix,input_receipt=ref,files=bindings))
            expected=46500 if family in (21,49) else 48000
            check(len(active)*1500==expected and len(inactive)==(1 if family in (21,49) else 0),'STOP_POOL_PREFIX_GEOMETRY')
            pack[arm,family]=dict(root=str(root),pool=info(poolpath),active_prefixes=active,failed_prefixes=inactive,
                expected_total=expected,expected_local_barcodes=len(active)*3,barcodes=[p+b for p in active for b in 'ATC'],
                encoding_files=prefix_files)
    return pack

def flat(stage,pool,cwd,trace_filename,seed,grid,template):
    source=template['argv']
    start=source[:2] if source[0]=='python3' else source[:1]
    root=Path(pool['root'])
    p=pos(Path(pool['pool']['path']))
    out=pos(cwd)
    folder=pos(root)
    weights=['--bias-seed','20260819','--bias-multiplier','1','--weight-mean','1','--file-sigma-mean','1.05',
             '--file-sigma-sd','0.15','--file-sigma-min','0.8','--file-sigma-max','1.3']
    rng=['--sub-rate','0.00595','--del-rate','0.0011','--ins-rate','0.00025','--seed',str(seed)]
    if stage=='sample':
        parts=['--input-file',p,'--output-root',out+'/samples','--sampling-numbers','5000','--trials','1',
               *rng,*weights,'--expected-total',str(pool['expected_total']),'--expected-per-barcode','432','--workers','1',
               '--expected-local-barcodes',str(pool['expected_local_barcodes'])]
    elif stage=='cluster':
        parts=['--input-root',out+'/samples','--output-root',out+'/clustered','--min-cluster-size','1','--workers','1']
    elif stage=='local':
        parts=['--clustered-root',out+'/clustered','--encoded-root',folder,'--output-dir',out+'/local','--workers','1']
    elif stage in ('trace','extend_trace'):
        h15=out if stage=='trace' else pos(cwd.parent.parent.parent/'H15'/cwd.parent.name/cwd.name)
        # H20's stage1 and clustered inputs are the exact H15 artifacts for this cell.
        if stage=='extend_trace':
            check(cwd.parent.parent.name=='H20','STOP_H20_PATH')
            h15=pos(cwd.parent.parent.parent/'H15'/cwd.parent.name/cwd.name)
        parts=['--input-file',p,'--file-decode-results',h15+'/local/decode_results_all.csv','--file-clustered-root',
               h15+'/clustered','--encoded-root',folder,'--output-dir',out+'/fallback','--folder-rsns',
               *[str(k) for k in range(1000,grid+1,1000)],*rng,*weights,'--expected-length','208','--min-cluster-size','1','--workers','1']
    else:
        parts=[p,folder,out+'/ceiling/local_positive','primary',out+'/ceiling/ceiling.csv']
    return start+parts

def environment(t,family,trial,samp,l,g,arm,stage,cwd,trace_filename,grid):
    env=dict(t['controlled_environment'])
    p=cwd/'tmp'/stage
    env.update({'TEMP':str(p),'TMP':str(p),'TMPDIR':pos(p),'OMEGA_t':str(trial),'OMEGA_r':str(family),
        'SAMPLING_SEED':str(samp),'OMEGA_sampling_seed':str(samp),'OMEGA_local_seed':str(l),
        'OMEGA_global_seed':str(g),'MAX_FOLDER_RSN':str(grid),'OMEGA_MAX_FOLDER_RSN':str(grid),
        'OMEGA_execution_id':'SECTION7_'+arm,'OMEGA_global_policy':'G2a' if arm=='G2a' else 'BASELINE_GLOBAL_FIXED',
        'OMEGA_global_tuple_id':arm,'PYTHONDONTWRITEBYTECODE':'1'})
    if stage in ('trace','extend_trace'):
        env['OMEGA_STAGE2_TRACE_PATH']=pos(cwd/trace_filename)
    else:
        check('OMEGA_STAGE2_TRACE_PATH' not in env,'STOP_FOREIGN_TRACE_ENV')
    return env

def verify_fixed_argv(stage,argv,source):
    if stage=='ceiling':
        check(argv[0]==source[0] and len(argv)==len(source)==6 and argv[4]==source[4]=='primary','STOP_CEILING_COMMAND')
        return
    if stage=='extend_trace':
        argv=[x for x in argv if x not in ('16000','17000','18000','19000','20000')]
    mutable={'--input-file','--output-root','--input-root','--clustered-root','--encoded-root','--output-dir',
             '--file-decode-results','--file-clustered-root','--expected-total','--expected-local-barcodes','--seed'}
    check(len(argv)==len(source),'STOP_SCIENTIFIC_ARG_COUNT '+stage)
    for i,(old,new) in enumerate(zip(source,argv,strict=True)):
        if i==0 or source[i-1] not in mutable:
            check(old==new,'STOP_SCIENTIFIC_ARG_DIFF '+str((stage,i,old,new)))

def prior_reuse(a,r,t,pool,stage_map,evidence):
    if (a,r,t) not in evidence:
        return None
    old=evidence[a,r,t]
    known=Path(old['reference'])
    old_sample=old['calls'][0]['argv']
    old_pool=nt(old_sample[old_sample.index('--input-file')+1])
    check(digest(old_pool)==pool['pool']['sha256'],'STOP_TRIAL1_POOL_BYTES '+str((a,r,t)))
    # Source and H links must match by exact basename or explicit historical canonical family suffix.
    for block in pool['encoding_files']:
        depth=old_pool.parent/block['prefix']
        g2name=depth/f"encoded_oligos_{block['prefix']}.txt"
        for entry in block['files']:
            oldpath=depth/Path(entry['path']).name
            if not oldpath.is_file() and oldpath.name==g2name.name:
                oldpath=depth/'encoded_oligos.txt'
            check(oldpath.is_file() and digest(oldpath)==entry['sha256'],'STOP_TRIAL1_INPUT_COMPARISON '+str(oldpath))
    for old_stage in old['calls']:
        stage=old_stage['stage']
        verify_fixed_argv(stage,stage_map[stage]['argv'],old_stage['argv'])
        if stage in ('sample','trace'):
            j=old_stage['argv'].index('--seed')+1
            check(old_stage['argv'][j]==stage_map[stage]['argv'][j],'STOP_TRIAL1_SAMPLING_SEED')
    return dict(reference=str(known),expected_output_hashes=old['comparison_hashes'],
        proof_of_previous_18_cell_byte_replay=info(R/'CONTROLLER_REPLAY_AUDIT.json'),
        source_eligibility=True,adoption_requires_original_receipt_and_output_hashes=True)

def main():
    import datetime
    F=read(P/'G2_SECTION7_PREPARATION_FREEZE.json')
    index=info(P/'TUNING_QUAD_BLOCK_PLAN_2048.csv',F['records_sha256']['TUNING_QUAD_BLOCK_PLAN_2048.csv'])
    tasks_source=info(P/'TUNING_MEASUREMENT_JOBS_1664.csv',F['records_sha256']['TUNING_MEASUREMENT_JOBS_1664.csv'])
    logical_source=info(P/'TUNING_UNIT_KEYS_79872.csv',F['records_sha256']['TUNING_UNIT_KEYS_79872.csv'])
    contract=info(P/'STAGE_CONTRACT_REFERENCE.json','54535a43464897e04631eaab29798c7d7d406b06f0d04a368ba2f9d15d1a2c63')
    contract_body=read(contract['path'])
    template=contract_body['existing_reserved_template']
    for path in contract_body['decoder_and_sampler_sources'].values():info(path['path'],path['sha256'])
    order=read(P/'TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    check(len(order)==len(set(order))==32 and order==sorted(order),'STOP_PREFIX_ORDER')
    seed,binding=exact_seed_authority()
    sheets={(int(x['r']),x['prefix']):x for x in rows(index['path'])}
    prefix_refs=info(B/'TUNING_PREFIX_ASSIGNMENTS.csv','55a94634dc084f41cee051d1e445c79dc5fe3d2ea0567baF473f7a8bfefb1f5e'.lower())
    assigned={(int(x['r']),x['prefix']):x for x in rows(prefix_refs['path'])}
    check(len(sheets)==len(assigned)==2048 and set(sheets)==set(assigned),'STOP_SOURCE_SLOT_COVERAGE')
    for (r,p),x in sheets.items():
        i=order.index(p)
        for name in ('LOCAL','GLOBAL'):
            base=seed[r,name,0][0]
            check(int(x['prefix_index_0based'])==i and int(x['base_'+name.lower()])==base and
                  int(x[name.lower()+'_seed'])==((base+1009*(i+1))&0xffffffff),'STOP_DERIVED_SEED_BINDING')
    pack=materialize(sheets,order)
    full=OUT/'POOL_BINDINGS_128.json'
    put(full,{'status':'BOUND_ENCODING_ONLY', 'pool_records':{a+'/'+str(r):x for (a,r),x in pack.items()}})
    prior_receipt=info(PRIOR,'7b9dba193218bebf503666ac287fdc5ca66593ee50e1db46461b5a731e8b7042')
    e={(x['arm'],x['r'],x['trial']):x for x in read(PRIOR)}
    seen=set(); reused=0
    target=OUT/'CELL_COMMANDS_1664.jsonl'
    with target.open('x',encoding='utf8',newline='\n') as f:
        for raw in rows(tasks_source['path']):
            a=raw['arm']; r=int(raw['r']); t=int(raw['trial'])
            k=(a,r,t)
            check(k not in seen and a in ROLES and 1<=r<=64 and 1<=t<=13,'STOP_DUPLICATE_CELL')
            seen.add(k)
            sd,label=seed[r,'SAMPLING',t]
            pool=pack[a,r]
            check(sd==int(raw['sampling_seed']) and raw['stage1_reads']=='5000' and raw['stage2_max_additional_reads']=='15000'
                  and raw['n_units']=='96' and raw['bias_seed']=='20260819','STOP_CELL_SCIENTIFIC_CONTRACT')
            uid=f'r{r:02d}_t{t:02d}'
            trace_name=uid+'.csv'
            base=FORECAST/'H15'/a/uid
            ext=FORECAST/'H20'/a/uid
            calls={}
            enc=[dict(prefix=p,local_seed=int(sheets[r,p]['local_seed']),global_seed=int(sheets[r,p]['global_seed']),
                        encoded=p in pool['active_prefixes']) for p in order]
            for stage in (*STAGES,'extend_trace'):
                if stage=='ceiling' and t!=1:continue
                tmpl=template['trace' if stage=='extend_trace' else stage]
                ceiling=20000 if stage=='extend_trace' else 15000
                cwd=ext if stage=='extend_trace' else base
                argv=flat(stage,pool,cwd,trace_name,sd,ceiling,tmpl)
                verify_fixed_argv(stage,argv,tmpl['argv'])
                env=environment(tmpl,r,t,sd,enc[0]['local_seed'],enc[0]['global_seed'],a,stage,cwd,trace_name,ceiling)
                check(all('g2_check_preflight_v2' not in x for x in (*argv,*env.values())),'STOP_STALE_EXAMPLE_PATH')
                calls[stage]=dict(argv=argv,command=[*tmpl['command'][:4],'exec '+shlex.join(argv)],cwd=str(cwd),
                                  controlled_environment=env,timeout_seconds=tmpl['timeout'])
            reuse=prior_reuse(a,r,t,pool,calls,e)
            reused+=int(reuse is not None)
            obj=dict(arm=a,family=r,trial=t,key=f'{a}/{uid}',sampling_seed=sd,sampling_label=label,
                     prefix_order=order,encoding_seeds=enc,pool_ref=a+'/'+str(r),pool_sha256=pool['pool']['sha256'],
                     expected_total=pool['expected_total'],expected_local_barcodes=pool['expected_local_barcodes'],
                     barcode_order=pool['barcodes'],calls=calls,reuse=reuse)
            f.write(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n')
    check(len(seen)==1664 and reused==18,'STOP_FINAL_MEASUREMENT_PLAN')
    docs=OUT/'COMMAND_AND_INPUT_FREEZE.json'
    put(docs,dict(status='BOUND_1664_NOT_LAUNCH_AUTHORIZED',recorded_at_kst=now(),jobs=1664,planned_H15_ceiling_calls=128,
       reused_trial1_eligible=18,logical_units_per_arm=79872,exact_prefix_derivation_2048=True,
       binding=info(target),pools=info(full),inputs=[index,tasks_source,logical_source,contract,binding,prefix_refs,prior_receipt],
       toolchain=contract_body['decoder_and_sampler_sources'],normalizer=info(OUT/'section7_normalize.py'),
       section7_analysis=info(P/'section7_analysis.py','dc3e5a7206ccc77553e08a2b76350418362084b47bef4f0025eb01732d483dce'),
       G0_GATE='Existing historical tau plus known INF 78; compare all 79,872 with freshly approved G0 before G2 normalization or analysis.',
       conditional_H20='both arms as frozen; nested stage2 with H15 Stage1 input and exact H15 common-prefix records',
       production_launch_authorized=False))
    print('PASS 1664 actual commands and 128 bound pools',flush=True)
if __name__=='__main__':
    main()
