"""Bind new encoded payloads and static §8 commands. Never starts those commands."""
from concurrent.futures import ThreadPoolExecutor
import json
import shlex
from confirm_common import *
from production_confirm import FINAL_FREEZE, OUTPUT, PAIR_SHA, verified_corpus

SEED_SHA='54955aed3394ba5c9c6ac462af7c4a610e9e7edc839f717e79e28e8909d4f47a'
BINDER_SHA='aec23f48dcaf69703f56b5e5d0feacf05b3274e419e3c5018ec56884aa9194e3'
STAGES=G/'g2_tuning_section7_prep_v1/STAGE_CONTRACT_REFERENCE.json'
ARMS=('G0','G2a')

def collect():
    enc=load(HERE/'ENCODING_INDEX.json')
    need(enc['status']=='PASS' and enc['pairs']==2048,'STOP_S8_MISSING_ENCODINGS')
    pairs={}
    for ref in enc['receipts']:
        receipt=load(proof(ref['path'],ref['sha256'])['path'])
        job=receipt['job'];key=(job['family'],job['prefix'])
        need(key not in pairs,'STOP_S8_DUPLICATE_PAIR',key)
        pairs[key]=(job,receipt['observations'],ref)
    return pairs

def copy(bound, target):
    path=Path(bound['path'])
    data=path.read_bytes()
    need(hashlib.sha256(data).hexdigest()==bound['sha256'],'STOP_S8_ENCODER_OUTPUT_SHA',path)
    with target.open('xb') as f:f.write(data)
    return proof(target,bound['sha256']),data

def create_pool(pairs,order,arm,r):
    root=HERE/'p'/arm/f'r{r:02d}'
    root.mkdir(parents=True)
    dest=root/'pool.txt'
    present=[];files=[]
    with dest.open('xb') as big:
        for prefix in order:
            key=r,prefix
            job,obs,ref=pairs[key]
            if obs['status']=='BOTH_FAILED':continue
            need(obs['status']=='COMPLETE_PAIRED' and obs['local_H_and_oligo_identical'],'STOP_S8_ENCODE_STATUS',key)
            present.append(prefix)
            folder=root/prefix
            folder.mkdir()
            h,_=copy(obs[arm]['H'],folder/Path(obs[arm]['H']['path']).name)
            o,strands=copy(obs[arm]['oligo'],folder/f'encoded_oligos_{prefix}.txt')
            need(len(strands.splitlines())==1500 and strands.endswith(b'\n'),'STOP_S8_OLIGO_COUNT',key)
            big.write(strands)
            source=[copy(item,folder/Path(item['path']).name)[0] for item in job['sources']]
            files.append(dict(prefix=prefix,input_receipt=ref,files=[h,o,*source]))
    need(present,'STOP_S8_EMPTY_FAMILY_POOL',(arm,r))
    return dict(root=str(root),pool=proof(dest),active_prefixes=present,failed_prefixes=[x for x in order if x not in present],
                expected_total=len(present)*1500,expected_local_barcodes=len(present)*3,
                barcodes=[x+b for x in present for b in 'ATC'],encoding_files=files)

def main():
    p=production()
    authorized_seed=inputs()
    pairs=collect()
    order=load(A/'CONFIRM_BOOTSTRAP_INDICES.json')['prefix_order']
    need(set(pairs)=={(r,k) for r in range(1,65) for k in order},'STOP_S8_ENCODING_KEYSET')
    seeds={(int(x['r']),int(x['t'])):x for x in csvrows(proof(A/'G2CONFIRM1_SEED_MANIFEST.csv',SEED_SHA)['path'])
           if x['namespace']=='SAMPLING'}
    need(len(seeds)==4096,'STOP_S8_SAMPLING_KEYSET')
    contract=load(proof(STAGES,'54535a43464897e04631eaab29798c7d7d406b06f0d04a368ba2f9d15d1a2c63')['path'])
    toolchain=list(contract['decoder_and_sampler_sources'].values())
    for item in toolchain:proof(item['path'],item['sha256'])
    binder=module(PRE/'bind_commands.py','section7_static_binding_helpers',BINDER_SHA)
    compare=module(HERE/'paired_audit_confirm.py','s8_command_pair_check',PAIR_SHA)
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures={f'{a}/{r}':executor.submit(create_pool,pairs,order,a,r) for a in ARMS for r in range(1,65)}
        pools={key:future.result() for key,future in futures.items()}
    need(len(pools)==128,'STOP_S8_POOL_COUNT')
    pool_index=HERE/'CONFIRM_POOL_BINDINGS_128.json'
    p.immutable(pool_index,dict(status='BOUND_CONFIRMATION_ENCODING_ONLY',pool_records=pools))
    ledger=HERE/'CONFIRM_CELL_COMMANDS_1664.jsonl'
    cells={}
    from copy import deepcopy
    with ledger.open('x',encoding='utf8',newline='\n') as f:
        for arm in ARMS:
            for r in range(1,65):
                pool=pools[f'{arm}/{r}']
                encode=[dict(prefix=pre,local_seed=pairs[r,pre][0]['local_seed'],
                   global_seed=pairs[r,pre][0]['global_seed'],encoded=pre in pool['active_prefixes']) for pre in order]
                for t in range(1,14):
                    seed=seeds[r,t]
                    sampling=int(seed['uint32'])
                    uid=f'r{r:02d}_t{t:02d}'
                    calls={}
                    for phase in ('sample','cluster','local','trace','ceiling','extend_trace'):
                        if phase=='ceiling' and t!=1:continue
                        h=20 if phase=='extend_trace' else 15
                        template=contract['existing_reserved_template']['trace' if h==20 else phase]
                        cwd=OUTPUT/f'H{h}'/arm/uid
                        argv=binder.flat(phase,pool,cwd,uid+'.csv',sampling,h*1000,template)
                        binder.verify_fixed_argv(phase,argv,template['argv'])
                        env=binder.environment(template,r,t,sampling,encode[0]['local_seed'],encode[0]['global_seed'],arm,
                                              phase,cwd,uid+'.csv',h*1000)
                        env.update(OMEGA_area='G2CONFIRM1',OMEGA_execution_id='G2CONFIRM1_'+arm)
                        need(all('g2_check_preflight_v2' not in x for x in (*argv,*env.values())),
                             'STOP_S8_STALE_INVOCATION_PATH',(arm,r,t,phase))
                        calls[phase]=dict(argv=argv,command=[*template['command'][:4],'exec '+shlex.join(argv)],cwd=str(cwd),
                            controlled_environment=env,timeout_seconds=template['timeout'])
                    cell=dict(arm=arm,family=r,trial=t,key=f'{arm}/{uid}',sampling_seed=sampling,sampling_label=seed['final_label'],
                       prefix_order=order,encoding_seeds=encode,pool_ref=f'{arm}/{r}',pool_sha256=pool['pool']['sha256'],
                       expected_total=pool['expected_total'],expected_local_barcodes=pool['expected_local_barcodes'],
                       barcode_order=pool['barcodes'],calls=calls,reuse=None)
                    p.plan_cell(cell,OUTPUT)
                    cells[arm,r,t]=cell
                    f.write(json.dumps(cell,ensure_ascii=False,separators=(',',':'))+'\n')
    failed={k for k,(_,o,_) in pairs.items() if o['status']=='BOTH_FAILED'}
    for r,t in sorted(compare.PAIRS):compare.pair_contract(cells['G0',r,t],cells['G2a',r,t],order,(r,t),failed)
    need(len(cells)==1664 and not OUTPUT.exists(),'STOP_S8_MEASUREMENT_PLAN')
    paths=['confirm_common.py','encode_confirmation.py','paired_audit_confirm.py','production_confirm.py','bind_confirmation.py','test_confirm_wiring.py']
    files=[ledger,pool_index,HERE/'ENCODING_INDEX.json',HERE/'SEED_VERIFICATION.json',HERE/'ENCODING_PLAN.json']
    p.immutable(FINAL_FREEZE,dict(status='PRELAUNCH_REVIEW_PENDING',performance_authorized=False,files=[proof(x) for x in files],
        implementation=[proof(HERE/f) for f in paths], section7_parent=proof(P/'PRODUCTION_CONTROLLER_FREEZE.json',
        '0a62e44c1b8d5db0a0584d9773c265cce6bfe6e19c9b5c4c2e9879d22c8fecef'),
        runtime_toolchain=toolchain,frozen_analysis=authorized_seed,section7_closed=proof(CLOSURE,CORE_SHA),paired_argv_verified=832,
        cells=1664,units_per_arm=79872,failed_pairs_in_both_arms=sorted(failed),expected_H20_replay_calls=1664,
        no_measurement_reuse=True,worker_limit=4,threads_per_process=1))
    confirmed=verified_corpus(p)
    need(confirmed.failed==failed,'STOP_S8_LIVE_BINDING_MISMATCH')
    p.immutable(HERE/'STATIC_CONTROLLER_VALIDATION.json',dict(status='PASS',controller_path=proof(HERE/'production_confirm.py'),
                all_cells_bound=len(confirmed.rows),all_pools_bound=len(confirmed.pools),pairs_compared=832,
                native_confirmation_measurements_started=False,actual_archived_runtime_configuration_used=True))
if __name__=='__main__':
    main()

