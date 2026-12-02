"""Continue existing G1 batch/audit/analysis functions after the native thin slice.

The only control state is an append-only event log and an advisory summary.
"""
from binding_adapter import *
import csv,msvcrt,traceback,stat
import thin_slice as progress
PHASE='MAIN';RETRY_COUNTS={}
def event(**d):progress.event(phase=PHASE,**d)
def events():
    p=R/'RUN_EVENTS.jsonl'
    if not p.exists():return []
    raw=p.read_bytes();need(not raw or raw.endswith(b'\n'),'STOP_PARTIAL_EVENT_LINE_REVIEW_REQUIRED')
    return [json.loads(x) for x in raw.splitlines() if x]
def operational(exc):
    return isinstance(exc,(OSError,subprocess.TimeoutExpired)) or str(exc) in {
        'STOP_G1_ENCODER_ERROR','STOP_G1_DECODER_ERROR','STOP_PARTIAL_JOB_REQUIRES_RECOVERY',
        'STOP_AUX_PARTIAL_REQUIRES_RECOVERY','STOP_G1_DIAGNOSTIC_EXECUTION_ERROR','STOP_G1_DISK_CAPACITY','STOP_G1_DISK_LOW'}
def quarantine(work,key,attempt):
    if not work.exists():return
    safe(work);dest=R/'failed'/digest(key)/f'a{attempt:02}';safe(dest);need(not dest.exists(),'STOP_RECOVERY_NAMESPACE_COLLISION')
    inventory={str(f.relative_to(work)):{'sha256':sha(f),'bytes':f.stat().st_size} for f in work.rglob('*') if f.is_file()}
    dest.parent.mkdir(parents=True,exist_ok=True);write(dest.parent/f'a{attempt:02}.inventory.json',inventory)
    os.rename(work,dest);readonly(dest);event(event='PARTIAL_OUTPUT_PRESERVED',key=key,path=str(dest),files=len(inventory))
def retry(fn,key,work):
    while True:
        native_adapter.check_deadline()
        try:return fn()
        except BaseException as exc:
            if not operational(exc):raise
            signature=(key,type(exc).__name__,str(exc));RETRY_COUNTS[signature]=RETRY_COUNTS.get(signature,0)+1;n=RETRY_COUNTS[signature]
            event(event='OPS_FAILURE',key=key,error_type=type(exc).__name__,error=str(exc),count=n)
            need(n<3,'STOP_SAME_TASK_FAILED_THREE_TIMES')
            # The native adapter has reaped the whole owned Job Object before
            # returning an error. No still-active job is quarantined/restarted.
            quarantine(work,key,n)
            event(event='RETRY',key=key,attempt=n+1)
def done(path):
    if not path.exists():return False
    d=read(path)
    for n,h in d.get('hashes',{}).items():need(sha(path.parent/n)==h,'STOP_COMPLETED_OUTPUT_CHANGED')
    return True
def analyze_once(b):
    winner_committed=[False];original_put=b.analysis.put
    def put(path,data):
        if not winner_committed[0]:native_adapter.check_deadline()
        original_put(path,data)
        if Path(path).name=='WINNER_SELECTION_RECORD.json':
            native_adapter.check_deadline();winner_committed[0]=True
            event(event='T5_COMMITTED',record=str(path),sha256=sha(path))
    def clock_guard(frame,kind,arg):
        if kind=='call' and not winner_committed[0]:native_adapter.check_deadline()
    b.analysis.put=put;sys.setprofile(clock_guard)
    try:b.analysis.main()
    finally:sys.setprofile(None);b.analysis.put=original_put

def recovery_paths(record_path,history):
    record=read(safe(record_path))
    need(record['status']=='PASS' and record['authorization']=='USER_PATH_PROTECTION_REPAIR','STOP_RESUME_BINDING')
    for n,h in record['evidence_hashes'].items():need(sha(safe(n))==h,'STOP_RESUME_EVIDENCE_HASH')
    reviewed=record['recovered_stop']
    need(record['evidence_hashes'].get(reviewed['path'])==reviewed['sha256'],'STOP_RESUME_STOP_BINDING')
    found=False
    for x in history:
        if x.get('phase')!='MAIN' or x['event']!='STOP' or x.get('operational') is True:continue
        need(x['stop']==reviewed['path'] and sha(safe(x['stop']))==reviewed['sha256'] and x['code']=='STOP_PROTECTED_WRITE_PATH','STOP_UNREVIEWED_FAILURE')
        found=True
    need(found,'STOP_REVIEWED_STOP_NOT_FOUND')
    return safe(record['plan_path']),safe(record['ready_path'])

def main(recovery_record=None):
    global PHASE
    install();lockpath=R/'controller.lock'
    if not lockpath.exists():
        with lockpath.open('xb') as f:f.write(b'0')
    lock=lockpath.open('r+b')
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:print('CONTROLLER_ALREADY_RUNNING');lock.close();return
    root=R/'main'
    try:
        history=events();progress.EVENT_SEQ=len(history)
        pending={}
        for x in history:
            identity=x.get('identity') or {};key=(identity.get('pid'),identity.get('creation_filetime'))
            if x['event']=='CHILD_REGISTERED_SUSPENDED':pending[key]=x
            elif x['event'] in ('CHILD_EXITED','CHILD_ABORTED'):pending.pop(key,None)
            elif x['event']=='CHILD_WRITE_CAPABILITY_REVOKED':
                need(sha(safe(x['proof']))==x['proof_sha256'],'STOP_CHILD_RECOVERY_PROOF_CHANGED')
                cp=read(x['proof']);need(cp['status']=='NO_LONGER_CAPABLE_OF_WRITE' and x['identity'] in [v['identity'] for v in cp['children']] and x.get('normal_exit_proven') is False,'STOP_CHILD_RECOVERY_CLASSIFICATION');pending.pop(key,None)
            if x.get('phase')=='MAIN' and x['event']=='OPS_FAILURE':RETRY_COUNTS[x['key'],x['error_type'],x['error']]=x['count']
        shutdown=None
        if recovery_record and read(safe(recovery_record)).get('authorization')=='USER_WINDOWS_SHUTDOWN_RECOVERY':
            from shutdown_support import validate_shutdown_record
            shutdown,observations=validate_shutdown_record(recovery_record,pending,history)
            for x in list(pending.values()):
                event(event='CHILD_WRITE_CAPABILITY_REVOKED',identity=x['identity'],proof=shutdown['no_write_proof'],proof_sha256=sha(shutdown['no_write_proof']),reason='SYSTEM_SHUTDOWN_USER_SESSION_CLOSED',normal_exit_proven=False)
            pending.clear()
            block_writes([x['original'] for x in shutdown['measurement_map']]+shutdown['preserved_units'])
        need(not pending,'STOP_UNVERIFIED_PREVIOUS_CHILD')
        previous=[x for x in history if x.get('phase')=='MAIN']
        if previous and previous[-1]['event']=='COMPLETE':
            need(sha(previous[-1]['result'])==previous[-1]['sha256'],'STOP_FINAL_RESULT_CHANGED');print('ALREADY_COMPLETE');return
        if any(x['event']=='T5_COMMITTED' for x in previous) and datetime.datetime.now(native_adapter.DEADLINE.tzinfo)>=native_adapter.DEADLINE:
            raise RuntimeError('STOP_POST_T5_FINALIZATION_REQUIRES_RECOVERY')
        plan_path,ready_path=R/'RUN_PLAN.json',R/'LAUNCH_READY.json'
        if shutdown is not None:
            recovery_paths(shutdown['previous_recovery'],history)
            plan_path,ready_path=safe(shutdown['plan_path']),safe(shutdown['ready_path'])
        elif recovery_record is not None:
            plan_path,ready_path=recovery_paths(recovery_record,history)
        elif previous and previous[-1]['event']=='STOP':
            need(previous[-1].get('operational') is True,'STOP_UNRESOLVED_SCIENTIFIC_FAILURE')
        native_adapter.check_deadline()
        ready=read(ready_path);need(ready['status']=='PASS','STOP_LAUNCH_NOT_READY')
        need(sha(plan_path)==ready['run_plan_sha256'],'STOP_RUN_PLAN_CHANGED')
        plan=read(plan_path)
        for n,h in plan['code_hashes'].items():need(sha(R/n)==h,'STOP_OPERATIONAL_CODE_CHANGED_REVALIDATION_REQUIRED')
        need(sha(ready['thin_record']['path'])==ready['thin_record']['sha256'],'STOP_THIN_RECORD_CHANGED')
        need(read(ready['thin_record']['path'])['status']=='PASS','STOP_THIN_REQUIRED')
        disk=read(P/'G1_DISK_PREFLIGHT.json');need(shutil.disk_usage(R).free>=disk['required_free_bytes_1_5x'],'STOP_G1_DISK_INSUFFICIENT')
        b=Binding(root,event,measurement_map=shutdown['measurement_map'] if shutdown else None);c=b.controller;root.mkdir(exist_ok=True)
        event(event='MAIN_START',identity=native_adapter.process_identity(),command=sys.orig_argv,plan_sha256=ready['run_plan_sha256'])
        original_execute=b.execute
        def dispatch(cfg):
            work=Path(b.invocation(cfg)['cwd']);key=f"{cfg['execution_id']}/{cfg['r']}/{cfg['prefix']}/{cfg['t']}/{cfg['stage']}"
            # Decoder retry must restart its family-trial coherently; handled by
            # decode_one below, not at the individual native stage.
            return retry(lambda:original_execute(cfg),key,work) if cfg['stage']=='encoder' else original_execute(cfg)
        b.modules['runner'].execute=dispatch
        times={}
        for role in ROLES:
            for n in range(1,17):
                marker=root/'encoding_batches'/f'{role}_{n:02}.json'
                if marker.exists():
                    d=read(marker)
                    for path,h in d['records'].items():need(sha(path)==h,'STOP_ENCODING_BATCH_CHANGED')
                    times[role,n]=d['elapsed_seconds'];continue
                elapsed,_=c.scheduled(c.encode_one,[(role,r,g) for r in range(4*n-3,4*n+1) for g in b.original.binding()['prefixes']]);times[role,n]=elapsed
                records={str(root/'encoding'/role/f'r{r:02}'/g/'logs/encoder.json'):sha(root/'encoding'/role/f'r{r:02}'/g/'logs/encoder.json') for r in range(4*n-3,4*n+1) for g in b.original.binding()['prefixes']}
                write(marker,{'status':'COMPLETE','elapsed_seconds':elapsed,'records':records});event(event='ENCODING_BATCH_COMPLETE',role=role,batch=n,pairs=128,record=str(marker),sha256=sha(marker))
            for r in range(1,65):b.pool(role,r)
        comparison=root/'PRIOR_384_BYTE_COMPARISON.json'
        if not comparison.exists():
            matched=[]
            for item in read(R/'PRIOR_384_COMPARISON_PLAN.json'):
                key=item['logical_key'];work=root/'encoding'/key['role']/f"r{key['r']:02}"/key['prefix']
                for f in item['files']:
                    a=Path(f['path']);z=work/Path(f['relative_path']).name
                    need(sha(a)==f['sha256'] and a.read_bytes()==z.read_bytes(),'STOP_G1_384_NONDETERMINISM')
                matched.append(key)
            need(len(matched)==384,'STOP_G1_384_COMPARISON_COUNT');write(comparison,{'status':'PASS','matched':matched,'files_per_pair':3})
        if not (R/'checks/main_encoding_after.json').exists():checkpoint('main_encoding_after')
        if not (root/'G1_ENCODING_INTEGRITY.json').exists():b.audits.encoding_integrity()
        need(read(root/'G1_ENCODING_INTEGRITY.json')['status']=='PASS','STOP_G1_INTEGRITY')
        event(event='FULL_ENCODING_AND_INTEGRITY_COMPLETE',pairs=4096,prior_identical=384)
        for n in range(1,17):
            marker=root/f'batch_gates/batch{n:02}.json'
            if marker.exists():
                d=read(marker);need(d['status']=='PASS','STOP_G1_BATCH_INCOMPLETE')
                for name,h in d['persistent_hashes'].items():need(sha(root/name)==h,'STOP_COMPLETED_BATCH_CHANGED')
                continue
            need(shutil.disk_usage(R).free>=disk['batch_free_threshold_2x_bytes'],'STOP_G1_DISK_LOW');timings={}
            for role in ROLES:
                def one(role,r,t):
                    work=b.support.measured(role,r,t)
                    if done(work/'COMPLETE.json'):return
                    retry(lambda:c.decode_one(role,r,t),f'decode/{role}/{r}/{t}',work)
                elapsed,_=c.scheduled(one,[(role,r,t) for r in range(4*n-3,4*n+1) for t in range(1,14)])
                timings[role+'_encoding_seconds']=times[role,n];timings[role+'_decoding_seconds']=elapsed
                if n==1:
                    if not (root/'audits'/role/'COMPLETE.json').exists():retry(lambda:b.audits.subset_audit(role),'subset/'+role,root/'audits'/role)
                    if not (root/'deterministic_replay'/role/'PASS.json').exists():retry(lambda:c.determinism(role),'determinism/'+role,root/'deterministic_replay'/role)
            # Only frozen-policy temporary read files lose readonly to allow
            # the unchanged finish_batch cleanup AFTER its hash Gate succeeds.
            for role in ROLES:
                for r in range(4*n-3,4*n+1):
                    for t in range(1,14):
                        if (r==1 and t<=3) or (shutdown and str(b.support.measured(role,r,t)) in shutdown['preserved_units']):continue
                        for path in (b.support.measured(role,r,t)/'samples').rglob('*.txt'):safe(path).chmod(stat.S_IREAD|stat.S_IWRITE)
            if shutdown:
                from shutdown_support import finish_batch_preserving
                finish_batch_preserving(c,n,timings,shutdown['preserved_units'],root)
            else:c.finish_batch(n,timings)
            for role in ROLES:
                for r in range(4*n-3,4*n+1):
                    for t in range(1,14):
                        if not shutdown or str(b.support.measured(role,r,t)) not in shutdown['preserved_units']:readonly(b.support.measured(role,r,t))
            event(event='DECODE_BATCH_COMPLETE',batch=n,family_trials=104,record=str(marker),sha256=sha(marker))
        if shutdown is not None and not (root/'FINAL_MEASUREMENT_SELECTION.json').exists():
            selected=[]
            for role in ROLES:
                for r in range(1,65):
                    for t in range(1,14):
                        unit=b.support.measured(role,r,t);need((unit/'COMPLETE.json').exists(),'STOP_SELECTION_INCOMPLETE')
                        selected.append({'role':role,'r':r,'t':t,'path':str(unit),'record_sha256':sha(unit/'COMPLETE.json')})
            need(len(selected)==len({x['path'] for x in selected})==1664,'STOP_SELECTION_DUPLICATE')
            write(root/'FINAL_MEASUREMENT_SELECTION.json',{'status':'PASS','entries':selected,'recovery_binding_sha256':sha(recovery_record),'excluded_original_partials':[x['original'] for x in shutdown['measurement_map']]})
        if not (R/'checks/main_decode_after.json').exists():checkpoint('main_decode_after')
        t3=root/'T3_ALL_CHECKS.json'
        if not t3.exists():write(t3,{'status':'PASS','encoding_integrity_sha256':sha(root/'G1_ENCODING_INTEGRITY.json'),'subset_and_determinism_hashes':{str(p.relative_to(root)):sha(p) for role in ROLES for p in (root/'audits'/role/'COMPLETE.json',root/'deterministic_replay'/role/'PASS.json')},'batches':{str(n):sha(root/f'batch_gates/batch{n:02}.json') for n in range(1,17)},'heldout_execution':False})
        native_adapter.check_deadline();event(event='T3_COMPLETE',sha256=sha(t3))
        result=root/'G1_TUNING_RESULT_RECORD.json'
        if not result.exists():
            need(not (root/'ANALYSIS_STARTED.json').exists(),'STOP_ANALYSIS_ALREADY_STARTED_REVIEW_REQUIRED')
            event(event='T4_SINGLE_ANALYSIS_START');analyze_once(b)
        need((root/'WINNER_SELECTION_RECORD.json').exists(),'STOP_T5_RECORD_MISSING')
        final_hashes('final_major_hashes');checkpoint('final_metadata')
        excluded=tuple(Path(x) for x in shutdown['preserved_units']+[v['original'] for v in shutdown['measurement_map']]) if shutdown else ()
        for file in root.rglob('*'):
            if file.is_file() and not any(file.is_relative_to(unit) for unit in excluded):safe(file).chmod(stat.S_IREAD)
        event(event='COMPLETE',status='READY_FOR_WINNER_DECLARATION_APPROVAL',result=str(result),sha256=sha(result))
    except BaseException as exc:
        code=str(exc);stop=R/'stops'/f'{time.time_ns()}.json'
        write(stop,{'status':code,'at':now(),'traceback':traceback.format_exc(),'operational':operational(exc),'performance_values_included':False})
        if code=='G1_NOT_EVALUATED_OPERATIONAL':
            write(R/'SCHEDULE_FALLBACK_APPLIED.json',{'status':code,'at':now(),'schedule_record_sha256':sha(R/'SCHEDULE_FALLBACK_DECISION_RECORD.json'),'winner':'RB1/G0','reason':'deadline without complete T5','partial_results_used':False,'heldout_started':False,'omega_opt_new_declaration':False})
        event(event='STOP',stop=str(stop),code=code,operational=operational(exc));raise
    finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--recovery-record');main(ap.parse_args().recovery_record)
