"""Frozen §6 reserved replay binding. Importing or running this module performs no Read, decode or score."""
import importlib.util
from pathlib import Path
import shlex

ARMS = ('G0','G2a')
FAMILIES = (9,26,56)
DEPTHS = tuple(range(1000,15001,1000))
HOW = {
    'sample': ('--input-file','--output-root'),
    'cluster': ('--input-root','--output-root'),
    'local': ('--clustered-root','--encoded-root','--output-dir'),
    'trace': ('--input-file','--file-decode-results','--file-clustered-root','--encoded-root','--output-dir')
}

def require(ok, description):
    if not ok:
        raise ValueError(description)

def pos(path):
    p=Path(path).resolve()
    return '/cygdrive/'+p.drive[0].lower()+'/'+p.as_posix()[3:]

def plan(template, out, by_family):
    """Bind only approved key seeds and physical paths into identical design CLI options."""
    projected=[]
    for arm in ARMS:
        for r in FAMILIES:
            slot=f'r{r:02d}_t01'
            seeds=by_family[r]
            seed=seeds['sampling_seed']
            local=seeds['first_prefix_effective_local_seed']
            gseed=seeds['first_prefix_effective_global_seed']
            folder=out/'future_read'/arm/slot
            enc=out/'future_input'/arm/f'r{r:02d}'
            pool=enc/'encoded_oligos_all_32_groups.txt'
            transport={
                'sample': (pool,folder/'samples'),
                'cluster': (folder/'samples',folder/'clustered'),
                'local': (folder/'clustered',enc,folder/'local'),
                'trace': (pool,folder/'local/decode_results_all.csv',folder/'clustered',enc,folder/'fallback')
            }
            for original in template:
                stage=original['stage']
                argv=original['argv'].copy()
                if stage in HOW:
                    for flag,path in zip(HOW[stage],transport[stage],strict=True):
                        require(argv.count(flag)==1,flag)
                        argv[argv.index(flag)+1]=pos(path)
                    if stage in ('sample','trace'):
                        require(argv.count('--seed')==1,'sampling seed binding')
                        argv[argv.index('--seed')+1]=str(seed)
                else:
                    require(stage=='ceiling' and len(argv)==6 and argv[4]=='primary','ceiling policy')
                    argv[1:4]=list(map(pos,(pool,enc,folder/'ceiling/local_positive')))
                    argv[5]=pos(folder/'ceiling/ceiling.csv')
                temp=folder/'tmp'/stage
                env={**original['controlled_environment'],
                     'TEMP':str(temp),'TMP':str(temp),'TMPDIR':pos(temp),
                     'OMEGA_r':str(r),'OMEGA_local_seed':str(local),'OMEGA_global_seed':str(gseed),
                     'SAMPLING_SEED':str(seed),'OMEGA_sampling_seed':str(seed),
                     'OMEGA_global_policy':'BASELINE_GLOBAL_FIXED' if arm=='G0' else 'G2a'}
                if stage=='trace':
                    env['OMEGA_STAGE2_TRACE_PATH']=pos(folder/(slot+'.csv'))
                command=original['command'][:4]+['exec '+shlex.join(argv)]
                require(command[:4]==original['command'][:4] and command[1:4]==['--noprofile','--norc','-c'],
                        'existing Cygwin launcher')
                projected.append(dict(arm=arm,r=r,stage=stage,argv=argv,command=command,cwd=str(folder),
                                      controlled_environment=env,timeout=original['timeout'],
                                      encoding_metadata_prefix=seeds['first_prefix']))
    require(len(projected)==30,'six cells with five original stages per cell')
    return projected

def audit_plan(template, projected, by_family, first_prefix):
    """Static check only. Reconcile the program arguments and the provenance environment separately."""
    originals={x['stage']:x for x in template}
    require(set(originals)=={'sample','cluster','local','trace','ceiling'},'original stages and seed roles')
    expected={(a,r,s) for a in ARMS for r in FAMILIES for s in originals}
    keys=[(x['arm'],x['r'],x['stage']) for x in projected]
    require(len(keys)==len(expected)==30 and set(keys)==expected,'30 invocation keys')
    out=[]
    for record in projected:
        arm,r,stage=record['arm'],record['r'],record['stage']
        seed=by_family[r]
        original=originals[stage]
        argv=record['argv']
        env=record['controlled_environment']
        require(record['encoding_metadata_prefix']==seed['first_prefix']==first_prefix,
                'first-prefix provenance')
        require((seed['first_prefix_effective_local_seed'],seed['first_prefix_effective_global_seed'])==
                ((seed['base_local_seed']+1009)%(1<<32),(seed['base_global_seed']+1009)%(1<<32)),
                'first-prefix derivation')
        require(env['OMEGA_local_seed']==str(seed['first_prefix_effective_local_seed']) and
                env['OMEGA_global_seed']==str(seed['first_prefix_effective_global_seed']) and
                env['OMEGA_r']==str(r) and env['OMEGA_t']=='1','encoding seed provenance')
        require(env['SAMPLING_SEED']==env['OMEGA_sampling_seed']==str(seed['sampling_seed']),
                'reserved sampling seed environment')
        require(env['BIAS_SEED']==env['OMEGA_bias_seed']==original['controlled_environment']['BIAS_SEED'],
                'unchanged abundance seed environment')
        need_runtime_seed=stage in ('sample','trace')
        if need_runtime_seed:
            require(argv.count('--seed')==argv.count('--bias-seed')==1 and
                    argv[argv.index('--seed')+1]==str(seed['sampling_seed']) and
                    argv[argv.index('--bias-seed')+1]==env['BIAS_SEED'],'native Read/abundance seeds')
        else:
            require('--seed' not in argv and '--bias-seed' not in argv,'no sampling arg in this stage')
        if stage in HOW:
            allowed={argv.index(flag)+1 for flag in HOW[stage]}
            if need_runtime_seed:
                allowed.add(argv.index('--seed')+1)
        else:
            allowed={1,2,3,5}
        require(all(a==b or i in allowed for i,(a,b) in enumerate(zip(argv,original['argv'],strict=True))),
                'non-path, non-sampling argv unchanged')
        out.append(dict(arm=arm,r=r,stage=stage,trial_sampling_seed=seed['sampling_seed'],
                 native_sampling_argument=seed['sampling_seed'] if need_runtime_seed else 'NOT_APPLICABLE',
                 original_abundance_seed=env['BIAS_SEED'],family_base_local_seed=seed['base_local_seed'],
                 encoding_provenance_prefix=first_prefix,
                 effective_local_seed_for_provenance=seed['first_prefix_effective_local_seed'],
                 effective_global_seed_for_provenance=seed['first_prefix_effective_global_seed'],
                 status='PASS_STATIC_ONLY'))
    return out

def derive_tau(stage1_status, trace_success, encoding_status):
    """One unit. None is INF. Apply only after future paired replay and key validation."""
    if not encoding_status:
        require(stage1_status is None and not trace_success,'failed encoding has replay rows')
        return None
    require(stage1_status in (0,1),'missing Stage 1 result')
    if stage1_status==1:
        require(not trace_success,'Stage 1 success unexpectedly has Stage 2 rows')
        return 0
    require(set(trace_success)==set(DEPTHS) and set(trace_success.values())<={0,1},
            'missing, extra, or invalid Stage 2 checkpoint')
    return next((h//1000 for h in DEPTHS if trace_success[h]==1),None)

def evaluate(observations, encoded, pairing_ok, keys, design_metric_module):
    """§6 gate on paired, unique and separately validated unit keys. Never chooses a new candidate."""
    require(set(observations)==set(encoded)==set(ARMS),'arm scope')
    require(len(keys)==288 and len(set(keys))==288 and {k[0] for k in keys}==set(FAMILIES),'reserved keys')
    pairs={k[:2] for k in keys}
    require(len(pairs)==96 and set(pairing_ok)==set(keys) and all(x is True for x in pairing_ok.values()),
            'missing key or Local / CRN mismatch')
    for arm in ARMS:
        require(set(encoded[arm])==pairs and set(observations[arm])==set(keys),'missing encode/observation evidence')
        require(set(encoded[arm].values())<={0,1},'bad encoding flag')
    t={}
    for arm in ARMS:
        t[arm]={}
        for k,item in observations[arm].items():
            tau,ceil=item
            require(ceil in (0,1) and (tau is None or (isinstance(tau,int) and 0<=tau<=15 and ceil==1)),
                    'invalid tau or ceiling')
            require(encoded[arm][k[:2]]==1 or (tau is None and ceil==0),'failed encoding must remain INF and ceiling zero')
            t[arm][k]=tau
    # Import only the existing M7/M15 aggregation, leaving the original design gate untouched.
    p=Path(design_metric_module)
    spec=importlib.util.spec_from_file_location('frozen_design_metric',p)
    frozen=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(frozen)
    stats={a:frozen.read_stats(t[a],keys) for a in ARMS}
    delta=stats['G2a'][0]-stats['G0'][0]
    enc_loss=sum(encoded['G0'][k]==1 and encoded['G2a'][k]==0 for k in pairs)
    ceil_loss=sum(observations['G0'][k][1]==1 and observations['G2a'][k][1]==0 for k in keys)
    return dict(status='PASS' if delta<0 and enc_loss==ceil_loss==0 else 'FAIL',
                stage2_min_tau_sums=stats,delta_M7_exact_numerator=1000*delta,delta_M7_exact_denominator=288,
                new_encoding_loss=enc_loss,new_ceiling_loss=ceil_loss)
