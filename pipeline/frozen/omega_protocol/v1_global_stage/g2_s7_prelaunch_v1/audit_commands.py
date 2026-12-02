"""Independent static verification of the exact command ledger and prior output bindings."""
from prelaunch_common import *
from collections import Counter
from bind_commands import exact_seed_authority, verify_fixed_argv
import shlex

def env_check(c, arm, r,t,sd,seed0,stage):
    env=c['controlled_environment']
    check((env['OMEGA_r'],env['OMEGA_t'],env['SAMPLING_SEED'],env['OMEGA_sampling_seed'])==
          (str(r),str(t),str(sd),str(sd)),'STOP_COMMAND_ENV_SEED')
    check((env['OMEGA_local_seed'],env['OMEGA_global_seed'])==
          tuple(str(seed0[key]) for key in ('local_seed','global_seed')),'STOP_COMMAND_ENCODING_META_SEED')
    check(env['WORKERS']=='1' and env['OMP_NUM_THREADS']=='1' and env['OMEGA_area']=='TUNING','STOP_COMMAND_ENV_CAP')
    check(env['OMEGA_global_tuple_id']==arm and env['OMEGA_global_policy']==('G2a' if arm=='G2a' else 'BASELINE_GLOBAL_FIXED'),
          'STOP_COMMAND_ROLE')
    check(env['OMEGA_t']==str(t) and env['TRIALS']=='1','STOP_COMMAND_INNER_TRIAL')
    check(Path(env['TEMP']).is_relative_to(Path(c['cwd'])),'STOP_COMMAND_TEMP_PATH')
    if stage in ('trace','extend_trace'):
        check(nt(env['OMEGA_STAGE2_TRACE_PATH'])==Path(c['cwd'])/f'r{r:02d}_t{t:02d}.csv','STOP_COMMAND_TRACE_PATH')

def value(argv,key):
    check(argv.count(key)==1,'STOP_COMMAND_FLAG '+key)
    return argv[argv.index(key)+1]

def main():
    inspection=read(OUT/'COMMAND_AND_INPUT_FREEZE.json')
    named=info(inspection['binding']['path'],inspection['binding']['sha256'])
    rpool=read(info(inspection['pools']['path'],inspection['pools']['sha256'])['path'])['pool_records']
    seeds,authority=exact_seed_authority()
    order=read(P/'TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    assigned_path=G.parent/'v1_baseline/TUNING_PREFIX_ASSIGNMENTS.csv'
    assigned=info(assigned_path,'55a94634dc084f41cee051d1e445c79dc5fe3d2ea0567baf473f7a8bfefb1f5e')
    old={(int(x['r']),x['prefix']):(int(x['i']),int(x['local_seed']),int(x['gseed'])) for x in rows(assigned_path)}
    check(len(old)==2048,'STOP_ASSIGNMENT_COVERAGE')
    seen=set()
    states=Counter()
    prior_outputs=[]
    cwd_set=set()
    sources=read(P/'STAGE_CONTRACT_REFERENCE.json')['existing_reserved_template']
    with Path(named['path']).open(encoding='utf8') as f:
        for line in f:
            row=json.loads(line)
            a,r,t=row['arm'],row['family'],row['trial']
            key=a,r,t
            check(key not in seen,'STOP_DUPLICATE_COMMAND_KEY')
            seen.add(key)
            states[a]+=1
            pool=rpool[row['pool_ref']]
            sd,label=seeds[r,'SAMPLING',t]
            uid=f'r{r:02d}_t{t:02d}'
            check(row['key']==a+'/'+uid and row['sampling_seed']==sd and row['sampling_label']==label,
                  'STOP_COMMAND_INDEPENDENT_SEED')
            prefix_set=[p for p in order if (r,p) not in PARTIAL]
            check(row['prefix_order']==order and len(row['encoding_seeds'])==32 and
                  pool['active_prefixes']==prefix_set and row['barcode_order']==[p+b for p in prefix_set for b in 'ATC'],
                  'STOP_COMMAND_PREFIX_ORDER')
            for i,(p,s) in enumerate(zip(order,row['encoding_seeds'],strict=True),1):
                check(s['prefix']==p and (i,s['local_seed'],s['global_seed'])==old[r,p] and
                      s['encoded']==(p in prefix_set),'STOP_COMMAND_MANIFEST_PAIR_SEED')
            expect=len(prefix_set)*1500
            n_local=len(prefix_set)*3
            check((expect,n_local)==(row['expected_total'],row['expected_local_barcodes']) and
                  pool['pool']['sha256']==row['pool_sha256'],'STOP_COMMAND_POOL_BIND')
            check(set(row['calls'])=={'sample','cluster','local','trace','extend_trace'}|({'ceiling'} if t==1 else set()),
                  'STOP_CELL_STAGE_COUNT')
            for stage,c in row['calls'].items():
                spec=sources['trace' if stage=='extend_trace' else stage]
                argv=c['argv']
                verify_fixed_argv(stage,argv,spec['argv'])
                check(c['command']==[*spec['command'][:4],'exec '+shlex.join(argv)] and
                      c['timeout_seconds']==spec['timeout'],'STOP_COMMAND_EXE_TIME')
                expected_cwd=OUT/'m'/('H20' if stage=='extend_trace' else 'H15')/a/uid
                check(Path(c['cwd'])==expected_cwd,'STOP_COMMAND_JOB_PATH')
                env_check(c,a,r,t,sd,row['encoding_seeds'][0],stage)
                if stage in ('sample','trace','extend_trace'):
                    check(nt(value(argv,'--input-file'))==Path(pool['pool']['path']) and str(sd)==value(argv,'--seed') and
                          value(argv,'--bias-seed')=='20260819','STOP_COMMAND_INPUT_OR_SEED')
                if stage=='sample':
                    check(value(argv,'--expected-total')==str(expect) and value(argv,'--expected-local-barcodes')==str(n_local)
                          and nt(value(argv,'--output-root'))==expected_cwd/'samples','STOP_COMMAND_GEOMETRY')
                if stage=='extend_trace':
                    check(nt(value(argv,'--file-decode-results'))==OUT/'m'/'H15'/a/uid/'local/decode_results_all.csv',
                          'STOP_EXTENSION_WRONG_STAGE1')
                if stage in ('trace','extend_trace'):
                    i=argv.index('--folder-rsns')+1
                    cap=20000 if stage=='extend_trace' else 15000
                    check(argv[i:i+cap//1000]==[str(h) for h in range(1000,cap+1,1000)],'STOP_H_GRID')
                states[stage]+=1
            if row['reuse']:
                p=Path(row['reuse']['reference'])
                expected=row['reuse']['expected_output_hashes']
                required=(uid+'.csv','local/decode_results_all.csv','fallback/fallback_per_trial.csv','ceiling/ceiling.csv')
                checked=[info(p/n,expected[n]) for n in required]
                prior_outputs.append({'key':row['key'],'retained_four_output_bindings':checked,
                    'same_full_pool_sha256':row['pool_sha256'],'action':'ADOPT_READ_ONLY_AT_AUTHORIZED_STAGE'})
    check(seen=={(a,r,t) for a in ('G0','G2a') for r in range(1,65) for t in range(1,14)} and
          len(prior_outputs)==18 and states['ceiling']==128,'STOP_COMMAND_AUDIT_COVERAGE')
    for p in rpool.values():
        check((p['expected_total'],p['expected_local_barcodes'],len(p['encoding_files'])) in ((46500,93,31),(48000,96,32)),
              'STOP_POOLS_COMPLETE')
        info(p['pool']['path'],p['pool']['sha256'])
    check(not (OUT/'m').exists(),'STOP_SCIENCE_OUTPUT_ROOT_ALREADY_EXISTS')
    put(OUT/'CELL_COMMANDS_AUDIT.json',dict(status='PASS_1664_COMPLETE_PHYSICAL_COMMAND_BINDINGS',counts=dict(states),
        logical_cells_per_arm=832,sampling_seed_matches=1664,prefix_seed_reference_matches=53248,
        pool_physical_hashes_verified=128,prior_trial1_output_bindings=prior_outputs,
        normalizer_version=inspection['normalizer'],inputs=[authority,assigned,named],Read_CRC_Peeling_launched=False))
    print('PASS command independent audit')
if __name__=='__main__':
    main()
