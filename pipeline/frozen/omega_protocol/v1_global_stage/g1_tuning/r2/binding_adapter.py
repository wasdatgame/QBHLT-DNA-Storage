"""Output/log adapter for the existing frozen G1 runner and batch functions.

Profiles, argv construction, classification, timeout and integrity functions
are imported unchanged. No new scientific implementation or resume database.
"""
from protection import *
import copy,types,builtins,shlex,shutil,time,subprocess,threading
import native_adapter
ROLES=('RSD_G1_B','RB1_G1_B')
def load(name,file,modules=None):
    source=Path(file);m=types.ModuleType('r2_'+name);m.__file__=str(source)
    imp=builtins.__import__
    def bound(n,g=None,l=None,fromlist=(),level=0):
        if modules and n in modules:return modules[n]
        return imp(n,g,l,fromlist,level)
    m.__dict__['__builtins__']={**vars(builtins),'__import__':bound}
    exec(compile(source.read_bytes(),str(source),'exec'),m.__dict__);return m
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def pos(p):
    s=Path(p).resolve().as_posix();return '/cygdrive/'+s[0].lower()+s[2:]
def map_value(x,a,b):
    for old,new in ((str(a),str(b)),(Path(a).as_posix(),Path(b).as_posix()),(pos(a),pos(b))):
        if x==old or x.startswith(old+'/') or x.startswith(old+'\\'):return new+x[len(old):]
    return x
class InputRoot:
    def __init__(self,root,inputs):self.root=root;self.inputs=inputs
    def __fspath__(self):return str(self.root)
    def __truediv__(self,x):return P/x if str(x) in self.inputs else self.root/x

class Binding:
    def __init__(self,root,emit=lambda **k:None,thin=False,measurement_map=None):
        self.root=safe(root);self.emit=emit;self.thin=thin
        self.measurement_map={};self.measurement_pairs={}
        for entry in measurement_map or []:
            key=(entry['role'],entry['r'],entry['t'])
            original=self.root/'measurement/H15000'/key[0]/f'r{key[1]:02}_t{key[2]:02}'
            selected=safe(entry['selected'])
            need(key not in self.measurement_map and Path(entry['original'])==original and selected==original.with_name(original.name+'_s1'),'STOP_MEASUREMENT_PATH_MAP')
            self.measurement_map[key]=selected;self.measurement_pairs[key]=(original,selected)
        freeze=read(P/'G1_ANALYSIS_CODE_FREEZE.json')
        for n,h in freeze['code_hashes'].items():need(sha(P/n)==h,'STOP_FROZEN_CODE_HASH')
        self.original=load('original_runner',P/'runner.py')
        self.modules={};s=load('support',P/'support.py');self.modules['support']=s
        inputs=set(freeze['code_hashes'])|{'G1_ANALYSIS_CODE_FREEZE.json','ANALYSIS_CORE_VALIDATION.json','DIAGNOSTIC_BINDING.json','G1_DEGREE_REPLAY_PROBE.json','degree_replay_probe.exe','G1_DISK_PREFLIGHT.json'}
        s.P=InputRoot(self.root,inputs);s.run_aux=self.run_aux;s.put=write
        original_measured=s.measured
        s.measured=lambda role,r,t:self.measurement_map.get((role,r,t),original_measured(role,r,t))
        self.support=s
        proxy=types.SimpleNamespace(**{n:getattr(self.original,n) for n in ('profile','binding','classify_encoder','encoding_timeout')})
        proxy.invocation=self.invocation;proxy.execute=self.execute;proxy.prepare_family_pool=self.pool
        self.modules['runner']=proxy
        self.modules['analysis_core']=load('analysis_core',P/'analysis_core.py',self.modules)
        self.audits=load('runtime_audits',P/'runtime_audits.py',self.modules);self.modules['runtime_audits']=self.audits
        self.controller=load('controller',P/'controller.py',self.modules)
        diagnostic=load('scientific_diagnostics',P/'scientific_diagnostics.py',self.modules)
        diagnostic.subprocess=types.SimpleNamespace(run=self.direct_aux,TimeoutExpired=subprocess.TimeoutExpired)
        self.modules['scientific_diagnostics']=diagnostic
        self.analysis=load('scientific_analysis',P/'scientific_analysis.py',self.modules)
    def affected_pairs(self,cfg):
        key=(cfg['execution_id'],cfg['r'],cfg['t'])
        return [self.measurement_pairs[key]] if cfg['stage']!='encoder' and key in self.measurement_pairs else []
    def invocation(self,cfg):
        spec=copy.deepcopy(self.original.invocation(cfg))
        spec['cwd']=map_value(spec['cwd'],P,self.root)
        spec['argv']=[map_value(x,P,self.root) for x in spec['argv']]
        spec['controlled_environment']={k:map_value(v,P,self.root) for k,v in spec['controlled_environment'].items()}
        for old,new in self.affected_pairs(cfg):
            spec['cwd']=map_value(spec['cwd'],old,new)
            spec['argv']=[map_value(x,old,new) for x in spec['argv']]
            spec['controlled_environment']={k:map_value(v,old,new) for k,v in spec['controlled_environment'].items()}
        work=Path(spec['cwd']);temp=work/'tmp'/cfg['stage']
        spec['controlled_environment'].update(TEMP=str(temp),TMP=str(temp),TMPDIR=pos(temp))
        return spec
    def check(self,cfg,spec):
        expected=self.original.invocation(cfg);logical=copy.deepcopy(spec)
        for old,new in self.affected_pairs(cfg):
            logical['cwd']=map_value(logical['cwd'],new,old)
            logical['argv']=[map_value(x,new,old) for x in logical['argv']]
            logical['controlled_environment']={k:map_value(v,new,old) for k,v in logical['controlled_environment'].items()}
        logical['cwd']=map_value(logical['cwd'],self.root,P)
        logical['argv']=[map_value(x,self.root,P) for x in logical['argv']]
        logical['controlled_environment']={k:map_value(v,self.root,P) for k,v in logical['controlled_environment'].items()}
        for k in ('TEMP','TMP','TMPDIR'):
            target=spec['controlled_environment'][k]
            if target.startswith('/cygdrive/'):target=target[10]+':/'+target[12:]
            need(safe(target)==Path(spec['cwd'])/'tmp'/cfg['stage'],'STOP_TEMP_BINDING')
            logical['controlled_environment'][k]=expected['controlled_environment'][k]
        need(logical==expected,'STOP_SCIENTIFIC_CONTRACT_DIFFERENCE')
        self.original.require_input(spec['executable']['path'],spec['executable']['sha256'])
        return {'config':cfg,'invocation':logical,'timeout':self.original.encoding_timeout(cfg) if cfg['stage']=='encoder' else None,'worker_cap':4}
    def environment(self,spec):
        env=self.support.environment();env.update(spec['controlled_environment']);return env
    def execute(self,cfg):
        spec=self.invocation(cfg);contract=self.check(cfg,spec);work=safe(spec['cwd']);stage=cfg['stage'];record=work/'logs'/f'{stage}.json'
        if record.exists():
            d=read(record);need(d['config']==cfg and d['invocation']==spec,'STOP_COMPLETED_CONTRACT_CHANGED')
            for n,h in d['output_hashes'].items():need(sha(work/n)==h,'STOP_COMPLETED_OUTPUT_CHANGED')
            return d
        need(not (work/'logs'/f'{stage}.stdout').exists(),'STOP_PARTIAL_JOB_REQUIRES_RECOVERY')
        if stage=='encoder':need(not work.exists(),'STOP_PARTIAL_JOB_REQUIRES_RECOVERY')
        else:
            family=self.root/'encoding'/cfg['execution_id']/f"r{cfg['r']:02}"
            pool=read(family/'POOL_COMPLETE.json');need(pool['active_prefixes']==cfg['active_prefixes'],'STOP_POOL_DISPOSITION_MISMATCH')
            need(pool.get('thin_slice',False)==self.thin,'STOP_THIN_PRIMARY_POOL_MIX')
            need(sha(family/'encoded_oligos_all_32_groups.txt')==pool['pool_sha256'],'STOP_POOL_HASH')
            for g,h in pool['encoder_record_hashes'].items():need(sha(family/g/'logs/encoder.json')==h,'STOP_POOL_PROVENANCE')
            if stage!='sample':
                prev={'cluster':'sample','local':'cluster','fallback':'local'}[stage];need((work/'logs'/f'{prev}.json').exists(),'STOP_STAGE_ORDER')
            batch=(cfg['r']-1)//4+1
            if batch>1 and not self.thin:need(read(self.root/f'batch_gates/batch{batch-1:02}.json')['status']=='PASS','STOP_PREVIOUS_BATCH_GATE_REQUIRED')
        work.mkdir(parents=True,exist_ok=True);(work/'logs').mkdir(exist_ok=True);safe(Path(spec['controlled_environment']['TEMP'])).mkdir(parents=True,exist_ok=True)
        b=self.original.binding();need(shutil.disk_usage(R).free>=b['runtime_disk_floor_bytes'],'STOP_G1_DISK_CAPACITY')
        write(work/'logs'/f'{stage}.invocation.json',{'config':cfg,'invocation':spec,'logical_contract_sha256':digest(contract),'timeout_seconds':contract['timeout']})
        argv=spec['argv'] if stage=='encoder' else [b['runtime']['bash.exe']['path'],'--noprofile','--norc','-c','exec '+shlex.join(spec['argv'])]
        start=time.perf_counter()
        with (work/'logs'/f'{stage}.stdout').open('xb') as out,(work/'logs'/f'{stage}.stderr').open('xb') as err:
            result=native_adapter.run(argv,cwd=work,env=self.environment(spec),stdout=out,stderr=err,timeout=contract['timeout'],emit=self.emit)
        status=self.original.classify_encoder(result.returncode,(work/'logs'/f'{stage}.stderr').read_text('utf8')) if stage=='encoder' else 'COMPLETE' if result.returncode==0 else 'STOP_G1_DECODER_ERROR'
        need(not status.startswith('STOP_'),status);proof=None
        if stage=='encoder':
            if status!='COMPLETE':write(work/'PREFIX_FAILURE_OUTCOMES.json',self.original.failure_rows(cfg))
            if status in ('COMPLETE','GLOBAL_PREFIX_FAILURE'):proof=self.original.check_local_invariance(cfg,work)
            if status=='COMPLETE':
                need(len((work/'encoded_oligos.txt').read_bytes().splitlines())==1500,'STOP_ENCODER_ARTIFACT_SHAPE')
                shutil.copyfile(work/'encoded_oligos.txt',work/f"encoded_oligos_{cfg['prefix']}.txt")
                for s in 'ATC':
                    f=b['sources'][f"source_{cfg['prefix']+s}.txt"];need(sha(f['path'])==f['sha256'],'STOP_SOURCE_HASH');shutil.copyfile(f['path'],work/Path(f['path']).name)
        outputs={str(f.relative_to(work)):sha(f) for f in work.rglob('*') if f.is_file()}
        d={'status':status,'config':cfg,'invocation':spec,'returncode':result.returncode,'elapsed_seconds':time.perf_counter()-start,'local_invariance':proof,'output_hashes':outputs}
        write(record,d);self.emit(event='SCIENTIFIC_STAGE_COMPLETE',stage=stage,role=cfg['execution_id'],r=cfg['r'],t=cfg['t'],prefix=cfg['prefix'],record=str(record),sha256=sha(record))
        if stage=='encoder' or stage=='fallback':readonly(work)
        return d
    def pool(self,role,r,prefixes=None):
        groups=prefixes or self.original.binding()['prefixes'];need(self.thin or groups==self.original.binding()['prefixes'],'STOP_PARTIAL_POOL_FORBIDDEN')
        root=self.root/'encoding'/role/f'r{r:02}';path=root/'POOL_COMPLETE.json'
        if path.exists():return read(path)['active_prefixes']
        active=[];hashes={};parts=[]
        for g in groups:
            rec=root/g/'logs/encoder.json';d=read(rec);hashes[g]=sha(rec)
            for n,h in d['output_hashes'].items():need(sha(root/g/n)==h,'STOP_POOL_SOURCE_CHANGED')
            if d['status']=='COMPLETE':active.append(g);parts.append(root/g/f'encoded_oligos_{g}.txt')
        pool=root/'encoded_oligos_all_32_groups.txt'
        with pool.open('xb') as out:
            for f in parts:out.write(f.read_bytes())
        write(path,{'active_prefixes':active,'all_32_prefixes_disposed':len(groups)==32,'pool_sha256':sha(pool),'encoder_record_hashes':hashes,'excluded_prefixes_have_failure_outcomes':True,'thin_slice':self.thin})
        readonly(root);return active
    def run_aux(self,args,work,exe,expected,environment_extra=None,timeout=None,accepted_codes=(0,)):
        work=safe(work);need(sha(exe)==expected,'STOP_AUX_BINARY_HASH');need(not (work/'stdout').exists(),'STOP_AUX_PARTIAL_REQUIRES_RECOVERY')
        work.mkdir(parents=True,exist_ok=True);temp=work/'tmp';temp.mkdir(exist_ok=True)
        env=self.support.environment();env.update(environment_extra or {});env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=pos(temp))
        # Both append and recovered-mask outputs belong to this auxiliary call.
        if 'PREREQ_DIAGNOSTIC' in env:env['PREREQ_DIAGNOSTIC']=pos(work/'diagnostic.csv')
        if 'GLOBAL_STAGE_DEFF_STATE_DIR' in env:env['GLOBAL_STAGE_DEFF_STATE_DIR']=pos(work/'diagnostic_state')
        write(work/'invocation.json',{'argv':args,'exe':str(exe),'exe_sha256':expected,'environment_extra':environment_extra or {},'actual_environment':env,'timeout':timeout,'auxiliary_only':True})
        command=[str(self.support.C/'bash.exe'),'--noprofile','--norc','-c','exec '+shlex.join(args)]
        with (work/'stdout').open('xb') as out,(work/'stderr').open('xb') as err:rc=native_adapter.run(command,cwd=work,env=env,stdout=out,stderr=err,timeout=timeout,emit=self.emit).returncode
        need(rc in accepted_codes,'STOP_G1_DIAGNOSTIC_EXECUTION_ERROR');return rc
    def direct_aux(self,args,*,cwd,env,stdout,stderr,timeout):
        work=safe(cwd);temp=work/'tmp';temp.mkdir(exist_ok=True);env=dict(env);env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=pos(temp))
        need(env.get('PREREQ_DIAGNOSTIC')==pos(work/'diagnostic.csv'),'STOP_AUX_DIAGNOSTIC_OUTPUT_ALIAS')
        return native_adapter.run(args,cwd=work,env=env,stdout=stdout,stderr=stderr,timeout=timeout,emit=self.emit)
