"""TUNING-only scientific invocation boundary. Default CLI mode validates only.

This module never imports old common/boundary modules and never reads the mixed
TUNING/HELDOUT seed manifest. Every dispatched value is supplied explicitly.
It is a stage executor, not an automatic final-analysis/HELDOUT controller.
"""
from pathlib import Path
import argparse,csv,hashlib,json,os,re,shlex,shutil,subprocess,time
P=Path(__file__).resolve().parent;E=P.parent
MISSING='STOP_CANDIDATE_REQUIRED_FIELD_MISSING'
MISMATCH='STOP_CANDIDATE_EFFECTIVE_CONFIG_MISMATCH'
_BINDING_CACHE=None
def require(ok,code):
    if not ok:raise RuntimeError(code)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def obj(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def put(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
def pos(p):
    x=Path(p).resolve().as_posix();return '/cygdrive/'+x[0].lower()+x[2:]
def binding():
    global _BINDING_CACHE
    p=P/'INPUT_BINDING.json'
    expected=(P/'INPUT_BINDING.sha256').read_text().strip();st=p.stat();key=(st.st_mtime_ns,st.st_size,expected)
    if _BINDING_CACHE is None or _BINDING_CACHE[0]!=key:
        require(sha(p)==expected,'STOP_G1_BINDING_IDENTITY');_BINDING_CACHE=(key,obj(p))
    return _BINDING_CACHE[1]
def require_input(path,h):
    s=str(path).lower()
    require('heldout' not in s and 'v1_finalist_prep' not in s and not s.endswith('v1_freeze\\seed_manifest.csv'),'STOP_G1_FORBIDDEN_AREA')
    require(Path(path).is_file() and sha(path)==h,'STOP_G1_INPUT_IDENTITY_MISMATCH '+str(path))

def profile(role,r,g,t,stage,active_prefixes,h=15000):
    b=binding();require(role in b['encoders'],MISMATCH)
    require(type(r) is int and 1<=r<=64 and type(t) is int and 1<=t<=13 and g in b['prefixes'],MISMATCH)
    require(stage in ('encoder','sample','cluster','local','fallback'),MISMATCH)
    require(type(h) is int and h == 15000,MISMATCH)
    z=next(x for x in b['assignments'] if int(x['r'])==r and x['prefix']==g)
    local='RB1' if role=='RB1_G1_B' else 'RSD'
    cfg=dict(b['fixed']);cfg.update(area='TUNING',execution_id=role,candidate_id=role,global_prerules_sha256=b['r3_sha256'],
      arm='B',selector='FIRST_BP_SUCCESS',r=r,prefix=g,t=t,stage=stage,active_prefixes=active_prefixes,
      local_seed=int(z['local_seed']),global_seed=int(z['gseed']),sampling_seed=b['sampling_seeds'][f'{r}:{t}'],
      TRIALS=1,MAX_FOLDER_RSN=h,local_tuple_id=local,global_tuple_id='G1',GLOBAL_POLICY='G1_RESIDUAL_RSD_B5000_v1',global_policy='G1_RESIDUAL_RSD_B5000_v1',
      pmf_path=b['local_RB1_PMF']['path'] if local=='RB1' else 'NATIVE_RSD',pmf_sha=b['local_RB1_PMF']['sha256'] if local=='RB1' else 'NATIVE_RSD',
      global_pmf_path=b['global_PMF']['path'],global_pmf_sha256=b['global_PMF']['sha256'],
      output_root=b['run_root'],deff_dump_enabled=True,extension_record_path='NOT_APPLICABLE',extension_record_sha256='NOT_APPLICABLE')
    return cfg

def validate(c,verify_files=True):
    b=binding();template=profile('RSD_G1_B',1,b['prefixes'][0],1,'encoder',b['prefixes'])
    require(all(k in c and c[k] is not None and c[k]!='' for k in template),MISSING)
    require(set(c)==set(template),MISMATCH)
    require(c['area']=='TUNING' and c['arm']=='B' and c['execution_id'] in b['encoders'],'STOP_G1_FORBIDDEN_AREA')
    active=c['active_prefixes'];require(isinstance(active,list) and active and active==[g for g in b['prefixes'] if g in active],MISMATCH)
    require(c['stage']!='encoder' or (c['t']==1 and c['active_prefixes']==b['prefixes']),MISMATCH)
    expected=profile(c['execution_id'],c['r'],c['prefix'],c['t'],c['stage'],active,c['MAX_FOLDER_RSN'])
    require(json.dumps(c,sort_keys=True)==json.dumps(expected,sort_keys=True),MISMATCH)
    if verify_files:
        require_input(c['global_pmf_path'],c['global_pmf_sha256'])
        if c['local_tuple_id']=='RB1':require_input(c['pmf_path'],c['pmf_sha'])
    return b

def locations(c):
    root=Path(c['output_root']).resolve();b=binding()
    require(root==Path(b['run_root']).resolve(),MISMATCH)
    enc=root/'encoding'/c['execution_id']/f"r{c['r']:02}"
    work=enc/c['prefix'] if c['stage']=='encoder' else root/'measurement'/f"H{c['MAX_FOLDER_RSN']}"/c['execution_id']/f"r{c['r']:02}_t{c['t']:02}"
    require(work.is_relative_to(root),MISMATCH);return root,enc,work

def setarg(args,k,v):
    require(args.count(k)==1,MISMATCH);args[args.index(k)+1]=str(v)

def invocation(c):
    b=validate(c);root,enc,work=locations(c);stage=c['stage']
    if stage=='encoder':
        executable=b['encoders'][c['execution_id']];g=c['prefix']
        args=[executable['path'],'-K','288','-N','432','--N-global','204','--local-c','0.025','--local-delta','0.1','--global-c','0.01','--global-delta','0.001','--global-low-mode','random','--global-high-mode','random']
        for i,s in enumerate('ATC',1):args+=['--barcode'+str(i),g+s,'--input'+str(i),pos(b['sources'][f'source_{g+s}.txt']['path'])]
        args+=['--global-barcode',g+'G','--seed',str(c['local_seed']),'--gseed',str(c['global_seed']),'--graphs-per-enc-seed','1000','--max-enc-seed-attempts','5']
    else:
        template=b['decoder_templates'][stage];executable={k:template[k] for k in ('path','sha256')};args=template['argv'].copy()
        if stage=='local':executable=b['deff_decoder'];args[1]=pos(executable['path'])
        if args[0]=='python3':args[0]=pos(b['runtime']['python3.12.exe']['path'])
        pool=enc/'encoded_oligos_all_32_groups.txt'
        changes={'sample':{'--input-file':pool,'--output-root':work/'samples'},'cluster':{'--input-root':work/'samples','--output-root':work/'clustered'},'local':{'--clustered-root':work/'clustered','--encoded-root':enc,'--output-dir':work/'local'},'fallback':{'--input-file':pool,'--file-decode-results':work/'local/decode_results_all.csv','--file-clustered-root':work/'clustered','--encoded-root':enc,'--output-dir':work/'fallback'}}[stage]
        for flag,p in changes.items():setarg(args,flag,pos(p))
        if stage in ('sample','fallback'):setarg(args,'--seed',c['sampling_seed'])
        if stage=='sample':setarg(args,'--expected-total',1500*len(c['active_prefixes']));args+=['--expected-local-barcodes',str(3*len(c['active_prefixes']))]
        if stage=='fallback':
            i=args.index('--folder-rsns')+1;j=i
            while j<len(args) and not args[j].startswith('--'):j+=1
            args[i:j]=[str(h) for h in range(1000,c['MAX_FOLDER_RSN']+1,1000)]
    controlled={k:str(v) for k,v in c.items() if k.isupper()}
    controlled.update({'OMEGA_'+k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else str(v) for k,v in c.items()})
    controlled.update(BIAS_SEED=str(c['bias_seed']),SAMPLING_SEED=str(c['sampling_seed']),WORKERS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',LANG='C.UTF-8',TEMP=str(root/'tmp'),TMP=str(root/'tmp'),TMPDIR=pos(root/'tmp'))
    if stage=='encoder':
        controlled['GLOBAL_STAGE_PMF']=pos(c['global_pmf_path'])
        if c['local_tuple_id']=='RB1':controlled.update(PREREQ_LOCAL_PMF=pos(c['pmf_path']),PREREQ_DIAGNOSTIC=pos(work/'diagnostic.csv'))
    if stage=='local':controlled['GLOBAL_STAGE_DEFF_STATE_DIR']=pos(work/'diagnostic_state')
    return {'argv':args,'executable':executable,'controlled_environment':controlled,'cwd':str(work),'stage':stage}

def check_invocation(c,spec):
    expected=invocation(c)
    require(spec==expected,MISMATCH)
    require_input(spec['executable']['path'],spec['executable']['sha256'])
    return expected

def classify_encoder(rc,stderr):
    if rc==0:return 'COMPLETE'
    if rc==1 and re.search(r'^\[local[123]\]\[FATAL\] all 5 encoding-seed attempts failed\s*$',stderr,re.M):return 'LOCAL_PREFIX_FAILURE'
    if rc==1 and stderr.count('[local][SELECTED]')==3 and re.search(r'^\[global\]\[FATAL\] constraint/duplicate stuck: accepted=\d+, MAX_ATTEMPT=200000, constraint_reject_total=\d+, duplicate_reject_total=\d+$',stderr,re.M):return 'GLOBAL_PREFIX_FAILURE'
    raise RuntimeError('STOP_G1_ENCODER_ERROR')

def failure_rows(c):
    keys=[dict(execution_id=c['execution_id'],arm='B',r=c['r'],prefix=c['prefix'],file=c['prefix']+s,t=t) for s in 'ATC' for t in range(1,14)]
    return {'tau':[dict(**k,tau='INF',included=True) for k in keys],'checkpoints':[dict(**k,H=h,success=0) for k in keys for h in range(0,c['MAX_FOLDER_RSN']+1,1000)],'ceiling':[dict(r=c['r'],prefix=c['prefix'],file=c['prefix']+s,success=0) for s in 'ATC']}

def verify_stage_record(path):
    d=obj(path)
    for p,h in d['output_hashes'].items():require_input(path.parent.parent/p,h)
    return d

def check_local_invariance(c,work):
    """During future G1 execution, compare local bytes to committed G0 evidence."""
    role='RB1_B' if c['local_tuple_id']=='RB1' else 'RSD_B';r=c['r'];g=c['prefix']
    if (r,g) in {(21,'TCG'),(49,'GAG')}:
        base=E/'p0'/role/f'r{r:02}'/g;ref=base/'custom';record_path=base/'COMPLETE.json'
        h=obj(E/'P0_REPLAY_RECORD.json')['evidence_hashes'][str(record_path)]
    else:
        base=E/'gg2'/role/f'r{r:02}'/g;ref=base;record_path=base/'COMPLETE.json'
        with (E/'GG2_GLOBAL_IDENTITY.csv').open(encoding='utf8',newline='') as f:
            h=next(x['complete_sha256'] for x in csv.DictReader(f) if x['role']==role and int(x['r'])==r and x['prefix']==g)
    require_input(record_path,h);committed=obj(record_path)['output_hashes']
    def files(root):
        hs=list(root.glob('H_*.txt'));require(len(hs)==1,'STOP_ENCODER_ARTIFACT_SHAPE')
        partial=hs[0].name=='H_pending.txt'
        return [hs[0],root/('droplets.pending.txt' if partial else 'droplets.txt'),root/('encoded_oligos.pending.txt' if partial else 'encoded_oligos.txt')]
    original=files(ref);actual=files(work)
    for p in original:require_input(p,committed[str(p.relative_to(base))])
    def local_bytes(ps):
        return [b''.join(x for x in ps[0].read_bytes().splitlines(keepends=True) if int(x.split()[0])<=1296),*[b''.join(p.read_bytes().splitlines(keepends=True)[:1296]) for p in ps[1:]]]
    require(local_bytes(original)==local_bytes(actual),'STOP_G1_LOCAL_INVARIANCE_BROKEN')
    return {'reference_complete_sha256':h,'comparison':'LOCAL_H_DROPLET_OLIGO_BYTE_IDENTICAL'}

def prepare_family_pool(role,r):
    """Future controller helper: never include a partial prefix in the pool."""
    b=binding();require(role in b['encoders'] and type(r) is int and 1<=r<=64,MISMATCH)
    enc=Path(b['run_root'])/'encoding'/role/f'r{r:02}';active=[];parts=[];evidence={}
    for g in b['prefixes']:
        record=enc/g/'logs/encoder.json';require(record.is_file(),'STOP_PREFIX_DISPOSITION_MISSING')
        d=verify_stage_record(record);evidence[g]=sha(record)
        require(d['config']['execution_id']==role and d['config']['r']==r and d['config']['prefix']==g,'STOP_POOL_DISPOSITION_MISMATCH')
        require(d['status'] in ('COMPLETE','LOCAL_PREFIX_FAILURE','GLOBAL_PREFIX_FAILURE'),'STOP_G1_ENCODER_ERROR')
        if d['status']=='COMPLETE':active.append(g);parts.append((enc/g/f'encoded_oligos_{g}.txt').read_bytes())
    if not active:
        put(enc/'ALL_PREFIXES_FAILED.json',{'all_32_prefixes_disposed':True,'decoder_dispatch':False,'evidence_hashes':evidence});return []
    pool=enc/'encoded_oligos_all_32_groups.txt'
    with pool.open('xb') as f:
        for part in parts:f.write(part)
    put(enc/'POOL_COMPLETE.json',{'active_prefixes':active,'all_32_prefixes_disposed':True,'pool_sha256':sha(pool),'encoder_record_hashes':evidence,'excluded_prefixes_have_failure_outcomes':True})
    return active

def encoding_timeout(c):
    role='RB1' if c['local_tuple_id']=='RB1' else 'B'
    base=E.parent/('v1_rb1_tuning' if role=='RB1' else 'v1_baseline')
    root=base/'units/encode'/role/f"r{c['r']:02}"/c['prefix']
    path=root/'COMPLETE.json'
    if path.is_file():
        d=obj(path)
        seconds=d.get('encoding_seconds')
        if isinstance(seconds,(int,float)) and seconds>=0:return max(600.,20*seconds)
    path=root/'logs/encoder.json'
    if path.is_file():
        d=obj(path)
        seconds=d.get('elapsed_seconds')
        if isinstance(seconds,(int,float)) and seconds>=0:return max(600.,20*seconds)
    return 600.

def _execute_locked(c,spec=None):
    """Launch one native stage only after fixed-input, state and disk checks.

    A batch controller must write the hash-verified pool record and obey the
    execution plan. This entry does not bypass that requirement or auto-analyze.
    """
    b=validate(c);spec=invocation(c) if spec is None else spec;check_invocation(c,spec)
    approval=obj(P/'EXECUTION_READY.json')
    require(approval['status']=='PASS','STOP_G1_PREFLIGHT_INCOMPLETE')
    for p,h in approval['code_hashes'].items():require_input(P/p,h)
    require_input(P/'INPUT_BINDING.json',approval['input_binding_sha256'])
    for p,h in b['protected_input_hashes'].items():require_input(p,h)
    root,enc,work=locations(c);stage=c['stage']
    require(shutil.disk_usage(E).free>=b['runtime_disk_floor_bytes'],'STOP_G1_DISK_CAPACITY')
    job_control.require_resume_approval(root)
    batch=(c['r']-1)//4+1
    if batch>1 and stage!='encoder':
        gate=root/'batch_gates'/f'batch{batch-1:02}.json'
        require(gate.is_file(),'STOP_PREVIOUS_BATCH_GATE_REQUIRED')
        d=obj(gate);require(d.get('status')=='PASS' and d.get('both_G1_arms_complete') is True,'STOP_PREVIOUS_BATCH_GATE_REQUIRED')
        if batch==2:require(d.get('first_batch_determinism')=='PASS','STOP_FIRST_BATCH_DETERMINISM_REQUIRED')
    log=work/'logs'/stage
    require(not log.with_suffix('.json').exists() and not log.with_suffix('.stdout').exists(),'STOP_EXISTING_STAGE_REQUIRES_HASH_RESUME')
    if stage=='encoder':require(not work.exists(),'STOP_INCOMPLETE_ENCODING_REQUIRES_REVIEW')
    else:
        pool=enc/'POOL_COMPLETE.json';require(pool.is_file(),'STOP_VERIFIED_POOL_REQUIRED')
        pr=obj(pool);require(pr['active_prefixes']==c['active_prefixes'] and pr['all_32_prefixes_disposed'] is True,'STOP_POOL_DISPOSITION_MISMATCH')
        require_input(enc/'encoded_oligos_all_32_groups.txt',pr['pool_sha256'])
        for g in b['prefixes']:
            complete=enc/g/'logs/encoder.json';require(complete.is_file(),'STOP_PREFIX_DISPOSITION_MISSING')
            d=verify_stage_record(complete)
            require((d['status']=='COMPLETE')==(g in c['active_prefixes']),'STOP_PARTIAL_POOL_FORBIDDEN')
        if stage!='sample':
            previous={'cluster':'sample','local':'cluster','fallback':'local'}[stage]
            record=work/'logs'/f'{previous}.json';require(record.is_file(),'STOP_STAGE_ORDER')
            require(verify_stage_record(record)['status']=='COMPLETE','STOP_STAGE_ORDER')
    work.mkdir(parents=True,exist_ok=True);log.parent.mkdir(exist_ok=True);(root/'tmp').mkdir(parents=True,exist_ok=True)
    environment={k:v for k,v in os.environ.items() if not k.startswith(('OMEGA_','PREREQ_','GLOBAL_STAGE_')) and k not in ('PYTHONPATH','PYTHONHOME')}
    environment.update(spec['controlled_environment']);environment['PATH']=str(Path(b['runtime']['bash.exe']['path']).parent)+os.pathsep+environment.get('PATH','')
    argv=spec['argv'] if stage=='encoder' else [b['runtime']['bash.exe']['path'],'--noprofile','--norc','-c','exec '+shlex.join(spec['argv'])]
    started=time.perf_counter()
    try:
        timeout=encoding_timeout(c) if stage=='encoder' else None
        put(log.with_suffix('.invocation.json'),{'config':c,'invocation':spec,'executable_sha256':sha(spec['executable']['path']),'global_pmf_sha256':sha(c['global_pmf_path']),'timeout_seconds':timeout})
        with log.with_suffix('.stdout').open('xb') as out,log.with_suffix('.stderr').open('xb') as err:
            try:rc=job_control.tracked_run(argv,cwd=work,env=environment,stdout=out,stderr=err,timeout=timeout).returncode
            except subprocess.TimeoutExpired:raise RuntimeError('STOP_G1_ENCODE_TIMEOUT')
        status=classify_encoder(rc,log.with_suffix('.stderr').read_text('utf8')) if stage=='encoder' else 'COMPLETE' if rc==0 else 'STOP_G1_DECODER_ERROR'
        require(not status.startswith('STOP_'),status)
        if stage=='encoder' and status!='COMPLETE':put(work/'PREFIX_FAILURE_OUTCOMES.json',failure_rows(c))
        local_proof=None
        if stage=='encoder' and status in ('COMPLETE','GLOBAL_PREFIX_FAILURE'):local_proof=check_local_invariance(c,work)
        if stage=='encoder' and status=='COMPLETE':
            require(len((work/'encoded_oligos.txt').read_bytes().splitlines())==1500,'STOP_ENCODER_ARTIFACT_SHAPE')
            shutil.copyfile(work/'encoded_oligos.txt',work/f"encoded_oligos_{c['prefix']}.txt")
            for suffix in 'ATC':
                s=b['sources'][f"source_{c['prefix']+suffix}.txt"];require_input(s['path'],s['sha256']);shutil.copyfile(s['path'],work/Path(s['path']).name)
        record={'status':status,'config':c,'invocation':spec,'returncode':rc,'elapsed_seconds':time.perf_counter()-started,'local_invariance':local_proof,'output_hashes':{str(p.relative_to(work)):sha(p) for p in work.rglob('*') if p.is_file()}}
        put(log.with_suffix('.json'),record)
        return record
    except BaseException as exc:
        put(root/f'STOP_{time.time_ns()}.json',{'code':str(exc),'role':c['execution_id'],'r':c['r'],'t':c['t'],'prefix':c['prefix'],'stage':stage});raise


import windows_job_control_v3 as job_control

def execute(c,spec=None):
    job_control.require_resume_approval(P)
    validate(c)
    spec=invocation(c) if spec is None else spec
    check_invocation(c,spec)
    root,enc,work=locations(c)
    key={k:c[k] for k in ('area','execution_id','r','prefix','t','stage','MAX_FOLDER_RSN')}
    key['output_root']=str(root.resolve()).casefold()
    record=work/'logs'/(c['stage']+'.json')
    def completed():
        if not record.exists():return None
        d=verify_stage_record(record)
        require(d['config']==c and d['invocation']==spec,'STOP_COMPLETED_JOB_CONTRACT_MISMATCH')
        require(d['status'] in ('COMPLETE','LOCAL_PREFIX_FAILURE','GLOBAL_PREFIX_FAILURE'),'STOP_COMPLETED_JOB_STATUS')
        return d
    # Both task-key exclusion and the unchanged four-worker limit cover all
    # output creation, child execution, completion commit, and exception paths.
    return job_control.execute_job(root,key,lambda:_execute_locked(c,spec),completed)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',required=True);ap.add_argument('--execute',action='store_true');a=ap.parse_args()
    c=obj(Path(a.config));spec=invocation(c);check_invocation(c,spec)
    if not a.execute:print(json.dumps({'status':'VALIDATED_ONLY','child_started':False,'invocation':spec},ensure_ascii=False))
    else:print(json.dumps({'status':execute(c,spec)['status']},ensure_ascii=False))
if __name__=='__main__':main()
