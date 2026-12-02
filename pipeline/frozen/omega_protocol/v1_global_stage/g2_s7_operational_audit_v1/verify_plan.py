"""Read-only check of the 1,664 production commands."""
from controller import *
from collections import Counter
from scope import pins, info, nt
from bind_commands import verify_fixed_argv, exact_seed_authority
import shlex

def main():
    pin=pins()
    earlier=read(PRE/'COMMAND_AND_INPUT_FREEZE.json')
    pools=read(info(PRE/'POOL_BINDINGS_128.json',earlier['pools']['sha256'])['path'])['pool_records']
    template=read(G/'g2_tuning_section7_prep_v1/STAGE_CONTRACT_REFERENCE.json')['existing_reserved_template']
    verify(len(pools)==128,'STOP_POOL_COUNT')
    count_files=0
    for key,item in pools.items():
        arm,r=key.split('/')
        expected=(46500,93) if int(r) in (21,49) else (48000,96)
        verify((item['expected_total'],item['expected_local_barcodes'])==expected,'STOP_PARTIAL_POOL_COUNT',key)
        info(item['pool']['path'],item['pool']['sha256'])
        for block in item['encoding_files']:
            for member in block['files']:
                info(member['path'],member['sha256'])
                count_files+=1
    order=read(G/'g2_tuning_section7_prep_v1/TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    seed,identity=exact_seed_authority()
    key_set=set()
    stages=Counter()
    for line in Path(pin['command']['path']).open(encoding='utf8'):
        cell=json.loads(line)
        ar,r,t=cell['arm'],cell['family'],cell['trial']
        verify((ar,r,t) not in key_set,'STOP_DUPLICATE_FULL_CELL')
        key_set.add((ar,r,t))
        p=pools[cell['pool_ref']]
        verify(cell['pool_ref']==ar+'/'+str(r) and cell['pool_sha256']==p['pool']['sha256'] and
               cell['sampling_seed']==seed[r,'SAMPLING',t][0] and cell['prefix_order']==order,'STOP_FULL_CELL_BINDING',cell['key'])
        verify(cell['barcode_order']==[x+b for x in p['active_prefixes'] for b in 'ATC'],'STOP_FULL_BARCODE_BINDING',cell['key'])
        for i,x in enumerate(cell['encoding_seeds'],1):
            verify(x['prefix']==order[i-1] and x['local_seed']==((seed[r,'LOCAL',0][0]+1009*i)&0xffffffff)
                   and x['global_seed']==((seed[r,'GLOBAL',0][0]+1009*i)&0xffffffff)
                   and x['encoded']==(x['prefix'] in p['active_prefixes']),'STOP_FULL_ENCODER_SEED',cell['key'])
        verify(len(cell['encoding_seeds'])==32,'STOP_FULL_ENCODER_LENGTH',cell['key'])
        verify(set(cell['calls'])=={'sample','cluster','local','trace','extend_trace'}|({'ceiling'} if t==1 else set()),
               'STOP_FULL_STAGE_COVERAGE',cell['key'])
        for name,c in cell['calls'].items():
            source=template['trace' if name=='extend_trace' else name]
            a=c['argv']
            verify_fixed_argv(name,a,source['argv'])
            verify(c['command']==source['command'][:4]+['exec '+shlex.join(a)],'STOP_FULL_ARGV',cell['key'])
            env=c['controlled_environment']
            verify((env['OMEGA_r'],env['OMEGA_t'],env['SAMPLING_SEED'])==(str(r),str(t),str(cell['sampling_seed'])),
                   'STOP_FULL_ENV_SEED',cell['key'])
            if name in ('sample','trace','extend_trace'):
                verify(a[a.index('--seed')+1]==str(cell['sampling_seed']) and nt(a[a.index('--input-file')+1])==Path(p['pool']['path']),
                  'STOP_FULL_ARGV_SEED',cell['key'])
            stages[name]+=1
    verify(key_set=={(a,r,t) for a in ('G0','G2a') for r in range(1,65) for t in range(1,14)},'STOP_FULL_CELL_KEYS')
    verify(not (PRE/'m').exists(),'STOP_PRODUCTION_OUTPUT_ROOT_EXISTS')
    receipt(OUT/'COMMAND_BINDING_AUDIT.json',dict(status='PASS',commands=pin['command'],cells=len(key_set),pools=len(pools),
         hashes_of_physical_pool_members=count_files,seed=identity,stages=dict(stages),
         four_partial_family_arm_pools=4,execution_started=False))

if __name__=='__main__':main()
