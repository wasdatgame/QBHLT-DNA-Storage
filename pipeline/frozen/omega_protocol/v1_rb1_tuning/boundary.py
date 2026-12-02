"""Candidate-prerequisite invocation boundary. Fields must be supplied by the caller."""
from common import *
from functools import lru_cache
ID='a89e973e9b8b900bb718a8f59d91be4c43cb01f382345a39b5e00926c70def4e'
IDS={'RB1','RSD_A_TUNING_REFERENCE','RSD_B_EXTENSION','RSD_B_FAILURE_DIAGNOSTIC'}
RB1_PMF=Q/'rb1_freeze/RB1_LOADER_INPUT.pmf'
RB1_HASH='a42489ebadb597cd15c06338372c1c3b1a407ef4262ddbbd0a456fb1284a3a14'
assign={(int(x['r']),x['prefix']):x for x in rows(B/'TUNING_PREFIX_ASSIGNMENTS.csv')}
samp={(int(x['r']),int(x['t'])):int(x['uint32']) for x in rows(B/'TUNING_SEED_SUBSET.csv') if x['namespace']=='SAMPLING'}
available={(int(x['r']),x['prefix']) for x in rows(B/'GLOBAL_FEASIBILITY_MANIFEST.csv') if x['status']=='AVAILABLE'}
fixed=dict(area='TUNING',profile='FROZEN_PRIMARY',prerules=ID,global_policy='BASELINE_GLOBAL_FIXED',K_l=288,N_l=432,N_g=204,graphs_per_seed=1000,max_seed_attempts=5,bias_seed=20260819,BASE_FILE_RSN=5000,FOLDER_STEP=1000,
 FILE_SIGMA_MEAN=1.05,FILE_SIGMA_SD=.15,FILE_SIGMA_MIN=.8,FILE_SIGMA_MAX=1.3,BIAS_MULTIPLIER=1.,WEIGHT_MEAN=1.,FILE_SUB_RATE=.00595,FILE_DEL_RATE=.0011,FILE_INS_RATE=.00025,FOLDER_SUB_RATE=.00595,FOLDER_DEL_RATE=.0011,FOLDER_INS_RATE=.00025,workers=1,threads=1,scheduler=sha(B.parent/'v1_pilot/scheduler_spec.json'))
required=set(fixed)|set('execution_id pmf_path pmf_sha arm selector r prefix t local_seed global_seed sampling_seed TRIALS MAX_FOLDER_RSN'.split())
missing='STOP_CANDIDATE_REQUIRED_FIELD_MISSING'
mismatch='STOP_CANDIDATE_EFFECTIVE_CONFIG_MISMATCH'
selector={'A':'SHIPPED_BEST_OF_UP_TO_100','B':'FIRST_BP_SUCCESS'}
def profile(execution_id,arm,r,g,t,pmf):
    z=assign[r,g]
    return dict(**fixed,execution_id=execution_id,arm=arm,selector=selector[arm],r=r,prefix=g,t=t,local_seed=int(z['local_seed']),global_seed=int(z['gseed']),sampling_seed=samp[r,t],pmf_path=str(pmf),pmf_sha='NATIVE_RSD' if pmf=='NATIVE_RSD' else sha(pmf),TRIALS=1,MAX_FOLDER_RSN=15000)
def validate(cfg):
    require(all(k in cfg and cfg[k] is not None and cfg[k]!='' for k in required),missing)
    require(all(cfg[k]==v for k,v in fixed.items()) and cfg['execution_id'] in IDS,mismatch)
    a=cfg['arm'];r=cfg['r'];g=cfg['prefix'];t=cfg['t'];require((r,g) in available and (r,t) in samp and a in selector and cfg['selector']==selector[a],mismatch)
    z=assign[r,g]
    require((cfg['local_seed'],cfg['global_seed'],cfg['sampling_seed'])==(int(z['local_seed']),int(z['gseed']),samp[r,t]) and cfg['TRIALS']==1 and cfg['MAX_FOLDER_RSN'] in (15000,20000),mismatch)
    if cfg['execution_id']=='RB1':
        require(a=='B' and Path(cfg['pmf_path'])==RB1_PMF and cfg['pmf_sha']==RB1_HASH==sha(RB1_PMF),mismatch)
    else:
        require(a==('A' if cfg['execution_id']=='RSD_A_TUNING_REFERENCE' else 'B') and cfg['pmf_path']==cfg['pmf_sha']=='NATIVE_RSD',mismatch)
def setarg(args,key,v):
    require(args.count(key)==1,mismatch);args[args.index(key)+1]=str(v)
def expect(args,key,value):
    require(args.count(key)==1,mismatch);actual=args[args.index(key)+1]
    if isinstance(value,(int,float)):require(float(actual)==value,mismatch)
    else:require(actual==value,mismatch)
def check_call(cfg,stage,args,e,effective,exe):
    validate(cfg)
    require(effective==cfg and all(e.get('OMEGA_'+k)==str(v) for k,v in cfg.items()),mismatch)
    require(all(e.get(k)=='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')),mismatch)
    require(all(e.get(k)==str(v) for k,v in child_fields(cfg).items()),mismatch)
    require(e.get('PREREQ_LOCAL_PMF')==(None if cfg['pmf_path']=='NATIVE_RSD' else pos(Path(cfg['pmf_path']))),mismatch)
    require(bool(e.get('PREREQ_DIAGNOSTIC'))==(cfg['execution_id']=='RB1' and stage=='encoder'),mismatch)
    a=cfg['arm'];g=cfg['prefix']
    if stage=='encoder':
        expected=N/f'encoder/{a}/QBLT_encoding_96.exe' if cfg['pmf_path']=='NATIVE_RSD' else Q/'candidate_encoder_B.exe'
        require(exe==expected and args[0]==pos(exe),mismatch)
        for flag,key in {'-K':'K_l','-N':'N_l','--N-global':'N_g','--gseed':'global_seed','--seed':'local_seed','--graphs-per-enc-seed':'graphs_per_seed','--max-enc-seed-attempts':'max_seed_attempts'}.items():expect(args,flag,cfg[key])
        for key,val in [('--local-c',.025),('--local-delta',.1),('--global-c',.01),('--global-delta',.001),('--global-low-mode','random'),('--global-high-mode','random'),('--global-barcode',g+'G')]:expect(args,key,val)
        for i,s in enumerate('ATC',1):expect(args,'--barcode'+str(i),g+s)
    else:
        require(cfg['execution_id'] in ('RB1','RSD_B_EXTENSION','RSD_B_FAILURE_DIAGNOSTIC') and pos(exe) in args,mismatch)
        expect(args,'--workers',cfg['workers'])
        if stage in ('sample','fallback'):
            prefix='FILE' if stage=='sample' else 'FOLDER'
            for k,field in [('sub-rate',prefix+'_SUB_RATE'),('ins-rate',prefix+'_INS_RATE'),('del-rate',prefix+'_DEL_RATE'),('seed','sampling_seed'),('bias-seed','bias_seed'),('weight-mean','WEIGHT_MEAN'),('bias-multiplier','BIAS_MULTIPLIER'),('file-sigma-mean','FILE_SIGMA_MEAN'),('file-sigma-sd','FILE_SIGMA_SD'),('file-sigma-min','FILE_SIGMA_MIN'),('file-sigma-max','FILE_SIGMA_MAX')]:expect(args,'--'+k,cfg[field])
            if stage=='sample':
                expect(args,'--sampling-numbers',cfg['BASE_FILE_RSN']);expect(args,'--trials',cfg['TRIALS'])
            else:
                i=args.index('--folder-rsns')+1;j=i
                while j<len(args) and not args[j].startswith('--'):j+=1
                require(args[i:j]==list(map(str,range(cfg['FOLDER_STEP'],cfg['MAX_FOLDER_RSN']+1,cfg['FOLDER_STEP']))),mismatch)
def child_fields(cfg):
    return {**{k:v for k,v in cfg.items() if k.isupper()},'BIAS_SEED':cfg['bias_seed'],'SAMPLING_SEED':cfg['sampling_seed'],'WORKERS':cfg['workers']}
def environment(cfg,w,stage):
    validate(cfg)
    e={k:v for k,v in env.items() if not k.startswith(('PREREQ_','OMEGA_'))}
    e.update({k:str(v) for k,v in child_fields(cfg).items()})
    e.update({'OMEGA_'+k:str(v) for k,v in cfg.items()})
    if cfg['pmf_path']!='NATIVE_RSD':e['PREREQ_LOCAL_PMF']=pos(Path(cfg['pmf_path']))
    if cfg['execution_id']=='RB1' and stage=='encoder':e['PREREQ_DIAGNOSTIC']=pos(w/'diagnostic.csv')
    return e
def invoke(cfg,stage,args,exe,w):
    e=environment(cfg,w,stage);effective=dict(cfg)
    check_call(cfg,stage,args,e,effective,exe)
    w.mkdir(parents=True,exist_ok=True)
    # Paths may contain spaces. Direct native encoder launch uses Win32 argv;
    # Python decoder stages follow the same Cygwin shell binding as the frozen wrapper.
    cmd=[str(exe),*args[1:]] if stage=='encoder' else [str(C/'bash.exe'),'--noprofile','--norc','-c','exec '+shlex.join(args)]
    with (w/(stage+'.stderr')).open('xb') as err,(w/(stage+'.stdout')).open('xb') as out:
        rc=subprocess.run(cmd,cwd=w,env=e,stdout=out,stderr=err).returncode
    put(w/(stage+'.json'),dict(config=cfg,effective_config=effective,argv=args,exe_sha256=sha(exe),exit_code=rc))
    return rc
def encode(cfg,root):
    validate(cfg)
    a,r,g=cfg['arm'],cfg['r'],cfg['prefix'];u=B/f'units/encode/{a}/r{r:02}/{g}';m=obj(u/'logs/encoder.json')
    args=m['argv'].copy();exe=Path(m['parent_path']) if cfg['pmf_path']=='NATIVE_RSD' else Q/'candidate_encoder_B.exe';args[0]=pos(exe)
    # Reference source files belong to the original unit and are opened read-only.
    for i,s in enumerate('ATC',1):
        p=u/f'source_{g}{s}.txt';expect(args,'--input'+str(i),pos(p))
    return invoke(cfg,'encoder',args,exe,root)
def encode_or_route(cfg,root,encoder,decode_prefix,on_failure):
    validate(cfg);rc=encoder(cfg,root)
    if rc==0:return decode_prefix(cfg,root)
    err=read(root/'encoder.stderr')
    if rc==1 and re.search(r'^\[local[123]\]\[FATAL\] all 5 encoding-seed attempts failed\s*$',err,re.M):
        return on_failure(cfg,root)
    raise RuntimeError('UNCLASSIFIED_ENCODER_FAILURE '+str(root))
def record_u5(cfg,root):
    r,g=cfg['r'],cfg['prefix'];h=cfg['MAX_FOLDER_RSN']
    require((r,g) in available,mismatch)
    keys=[dict(r=r,prefix=g,file=g+s,t=t) for s in 'ATC' for t in range(1,14)]
    table(root/'u5_tau.csv',[dict(**k,tau='INF',analysis_included=True) for k in keys])
    table(root/'u5_checkpoints.csv',[dict(**k,checkpoint=d,success=0) for k in keys for d in range(0,h+1,1000)])
    table(root/'u5_ceiling.csv',[dict(r=r,prefix=g,file=g+s,structural_success=0) for s in 'ATC'])
    return 'PREFIX_FAILURE'

