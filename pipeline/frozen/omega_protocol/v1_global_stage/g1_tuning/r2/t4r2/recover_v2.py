"""One authorized T4 diagnostic continuation. No primary/Gate recomputation."""
import ast, csv, gzip, hashlib, itertools, json, math, os, subprocess, sys, time, traceback, types
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
sys.dont_write_bytecode=True
from protection import R,P,sha,read,write,need,now,install,block_writes
from binding_adapter import Binding,load
import native_adapter
from diagnostic_adapter_v1 import install as install_diagnostic
from test_adapter_v1 import tests

MAIN=R/'main';D=HERE;PRIOR=R/'t4r1';OUT=D/'d';ROLES=('RSD_G1_B','RB1_G1_B')
STOP=R/'stops/1794853624517902900.json'
STOP_HASH='785e0485f22672360001079f87671b44ffac8ecea0b8313487b1b09294329aec'
ANALYSIS_HASH='f3d14b6d2ca5a79a857fbe754c8665a981c3df74dd5e049adb831b811e1c9e2e'
DIAG_HASH='3d64a6e7bfa70dfb3825f545f1ba137ca11d55316c910891673ea651c2764ed0'
CACHE={}
COMMITTED=False

def emit(**x):
    if not COMMITTED:native_adapter.check_deadline()
    x={'at':now(),**x}
    with (D/'EVENTS.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps(x,ensure_ascii=False,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno())

def boundary(event,args):
    if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
        q=os.fsdecode(args[0])
        need('heldout' not in q.lower(),'STOP_HELDOUT_ACCESS_FORBIDDEN')
        mode,flags=args[1:3]
        writing=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
        paths=[q] if writing else []
    elif event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.utime'):paths=[args[0]]
    elif event in ('os.rename','os.link','os.symlink'):paths=list(args[:2])
    else:paths=[]
    for p in paths:
        if os.fspath(p).casefold()==os.devnull.casefold():continue
        need(Path(os.path.abspath(p)).is_relative_to(D),'STOP_RECOVERY_WRITE_OUTSIDE_VERSIONED_ROOT')

def verify(path,expected):
    path=Path(path);key=str(path)
    need('heldout' not in key.lower(),'STOP_HELDOUT_INPUT_REFERENCE')
    if key not in CACHE:CACHE[key]=sha(path)
    need(CACHE[key]==expected,'STOP_RECOVERY_HASH_MISMATCH '+key)

def metadata():
    return {str(p.relative_to(MAIN)):{'size':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns,'mode':p.stat().st_mode}
            for p in MAIN.rglob('*') if p.is_file()}

def processes():
    cmd="$p=Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python|qblt|bash|decoder|encoder' }; $p | Select-Object ProcessId,ParentProcessId,Name,CreationDate,CommandLine | ConvertTo-Json -Depth 3"
    q=subprocess.run(['powershell.exe','-NoProfile','-Command',cmd],capture_output=True)
    need(q.returncode==0,'STOP_PROCESS_QUERY_FAILED')
    text=q.stdout.decode('utf-8-sig',errors='replace').strip();items=json.loads(text) if text else []
    if isinstance(items,dict):items=[items]
    other=[x for x in items if x['ProcessId']!=os.getpid()]
    write(D/'PROCESS_PREFLIGHT.json',{'at':now(),'own_pid':os.getpid(),'observations':items,'other_count':len(other)})
    need(not other,'STOP_OTHER_SCIENTIFIC_PROCESS_UNVERIFIED')

def old_history():
    verify(STOP,STOP_HASH)
    data=(R/'RUN_EVENTS.jsonl').read_bytes();need(data.endswith(b'\n'),'STOP_PARTIAL_EVENT_LINE')
    history=[json.loads(x) for x in data.splitlines()]
    need(history[-1].get('event')=='STOP' and history[-1]['stop']==str(STOP),'STOP_UNREVIEWED_LATEST_EVENT')
    pending={}
    for x in history:
        ident=x.get('identity') or {};key=(ident.get('pid'),ident.get('creation_filetime'))
        if x['event']=='CHILD_REGISTERED_SUSPENDED':pending[key]=x
        elif x['event'] in ('CHILD_EXITED','CHILD_ABORTED'):pending.pop(key,None)
        elif x['event']=='CHILD_WRITE_CAPABILITY_REVOKED':
            verify(x['proof'],x['proof_sha256']);proof=read(x['proof'])
            need(x.get('normal_exit_proven') is False and ident in [c['identity'] for c in proof['children']],'STOP_CHILD_PROOF_INVALID')
            pending.pop(key,None)
    need(not pending,'STOP_UNVERIFIED_PREVIOUS_CHILD')
    write(D/'PRIOR_HISTORY.json',{'status':'VERIFIED','prior_events_sha256':hashlib.sha256(data).hexdigest(),
       'prior_stop_sha256':STOP_HASH,'pending_children':0,'original_stop_retained':True,
       'windows_shutdown_recovery':{'record':str(R/'shutdown_repair01/RECOVERY_COMPLETE.json'),
       'sha256':sha(R/'shutdown_repair01/RECOVERY_COMPLETE.json'),'normal_exit_was_not_fabricated':True}})

def pin_analysis():
    files=[p for p in (MAIN/'analysis').rglob('*') if p.is_file()]
    files += [MAIN/n for n in ['ANALYSIS_STARTED.json','EXPANSION_DECISION.json','G1_METRICS_GATES_COMPARISONS.json']]
    inventory={str(p):{'sha256':sha(p),'bytes':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns} for p in files}
    write(D/'T4_BEFORE.json',inventory)
    need(not (MAIN/'WINNER_SELECTION_RECORD.json').exists() and not (MAIN/'G1_TUNING_RESULT_RECORD.json').exists(),'STOP_ALREADY_SELECTED')
    emit(event='T4_OUTPUTS_PINNED',files=len(inventory),manifest_sha256=sha(D/'T4_BEFORE.json'))

def schema_check(prefixes):
    previous=read(PRIOR/'T4_REUSE_VALIDATION.json')
    need(previous['status']=='PASS','STOP_PRIOR_REUSE_VALIDATION')
    need(read(D/'T4_BEFORE.json')==read(PRIOR/'T4_BEFORE.json'),'STOP_PRIOR_T4_SNAPSHOT_CHANGED')
    write(D/'T4_REUSE_VALIDATION.json',{**previous,'reused_from':str(PRIOR/'T4_REUSE_VALIDATION.json'),
         'reused_record_sha256':sha(PRIOR/'T4_REUSE_VALIDATION.json'),'all_original_T4_hashes_rechecked':True})


def originals():
    need(read(D/'MAIN_METADATA_BEFORE.json')==read(PRIOR/'MAIN_METADATA_BEFORE.json'),'STOP_PRIOR_MAIN_METADATA_CHANGED')
    previous=read(PRIOR/'ORIGINAL_HASHES_VERIFIED.json');need(previous['status']=='PASS','STOP_PRIOR_ORIGINAL_HASH_PROOF')
    prior_hashes=previous['file_hashes']
    for p,h in read(R/'MAJOR_PROTECTED_HASHES.json').items():verify(p,h)
    for p,h in read(P/'INPUT_BINDING.json')['protected_input_hashes'].items():verify(p,h)
    for n,h in read(P/'G1_ANALYSIS_CODE_FREEZE.json')['code_hashes'].items():verify(P/n,h)
    for n,h in read(R/'shutdown_repair01/RECOVERY_COMPLETE.json')['code_hashes'].items():verify(R/n,h)
    for item in read(PRIOR/'V8_CODE_RECHECK.json')['checks']:verify(item['path'],item['sha256'])
    verify(MAIN/'T3_ALL_CHECKS.json','56bd25f8401c0704c6c8770d61e7bd3c7145dcb2767853a8cd455b004f56a20a')
    t3=read(MAIN/'T3_ALL_CHECKS.json');need(t3['status']=='PASS','STOP_T3_NOT_PASS')
    verify(MAIN/'G1_ENCODING_INTEGRITY.json',t3['encoding_integrity_sha256'])
    for n,h in t3['subset_and_determinism_hashes'].items():verify(MAIN/n,h)
    encoding_count=0
    for role in ROLES:
        for batch in range(1,17):
            d=read(MAIN/f'encoding_batches/{role}_{batch:02}.json');need(d['status']=='COMPLETE','STOP_ENCODING_BATCH')
            for p,h in d['records'].items():verify(p,h);encoding_count+=1
    need(encoding_count==4096,'STOP_ENCODING_COUNT')
    selected=read(MAIN/'FINAL_MEASUREMENT_SELECTION.json');entries=selected['entries']
    expected={(role,r,t) for role in ROLES for r in range(1,65) for t in range(1,14)}
    need(selected['status']=='PASS' and len(entries)==1664 and {(x['role'],x['r'],x['t']) for x in entries}==expected and len({x['path'] for x in entries})==1664,'STOP_FINAL_SELECTION_KEYS')
    for x in entries:verify(Path(x['path'])/'COMPLETE.json',x['record_sha256'])
    for batch in range(1,17):
        marker=MAIN/f'batch_gates/batch{batch:02}.json';verify(marker,t3['batches'][str(batch)])
        record=read(marker);need(record['status']=='PASS','STOP_BATCH_GATE')
        for n,h in record['persistent_hashes'].items():need(prior_hashes[str(MAIN/n)]==h,'STOP_PRIOR_HASH_BINDING_MISMATCH')
        emit(event='ORIGINAL_BATCH_HASH_EVIDENCE_REUSED',batch=batch,persistent_files=len(record['persistent_hashes']))
    write(D/'ORIGINAL_HASHES_VERIFIED.json',{'status':'PASS','at':now(),'file_hashes':CACHE,
         'reused_full_hash_proof':str(PRIOR/'ORIGINAL_HASHES_VERIFIED.json'),'reused_full_hash_proof_sha256':sha(PRIOR/'ORIGINAL_HASHES_VERIFIED.json'),
         'previous_fully_hashed_files':len(prior_hashes),'original_main_file_set_size_mtime_mode':'IDENTICAL',
         'prior_attempt_native_launches':0,'prior_write_boundary':'t4r1 only; denied mkdir did not execute',
         'encoding_pairs':encoding_count,'measurement_keys':len(entries),'T3':'PASS','scientific_reexecution':False})


class DiagnosticRoot:
    def __init__(self,original):self.original=original
    def __fspath__(self):return str(OUT)
    def __truediv__(self,name):
        rel=Path(name)
        need(not rel.is_absolute() and '..' not in rel.parts,'STOP_DIAGNOSTIC_PATH_TRAVERSAL')
        return OUT/rel if rel.parts and rel.parts[0]=='analysis' else self.original/name

def validate_diagnostics():
    expected={'D1.csv':18432,'D2.csv.gz':3538944,'D3.csv':6144,'D4.csv':18432,
              'D5.csv':6144,'D6.csv':6144,'D7.csv':6144,'D13.csv':6144}
    checked=[]
    for role in ROLES:
        base=OUT/'analysis'/role
        for name,count in expected.items():
            p=base/'local_diagnostics'/name
            opener=gzip.open if name.endswith('.gz') else open
            with opener(p,'rt',encoding='utf8',newline='') as f:
                reader=csv.DictReader(f);need({'role','r','file'}.issubset(reader.fieldnames),'STOP_DIAGNOSTIC_SCHEMA')
                n=0
                for row in reader:
                    need(None not in row and all(v is not None for v in row.values()) and row['role']==role,'STOP_DIAGNOSTIC_ROW_SCHEMA');n+=1
            need(n==count,'STOP_DIAGNOSTIC_POPULATION_COUNT')
            checked.append(str(p))
        need(read(base/'local_diagnostics/COMPARISON.json')['status']=='PASS','STOP_LOCAL_REFERENCE_COMPARISON')
        for name,fields in [('GD1.json',{'realized','nominal','histogram_0_864'}),('GD2.json',{'histogram_0_864','units_with_observed_local_state','mask_semantics'})]:
            need(fields.issubset(read(base/name)),'STOP_GLOBAL_DIAGNOSTIC_SCHEMA');checked.append(str(base/name))
        for name in ['GD3.csv','GD4.csv']:
            with (base/name).open(encoding='utf8',newline='') as f:
                reader=csv.DictReader(f);keys=[(int(x['r']),x['prefix']) for x in reader]
            need(len(keys)==len(set(keys))==2048,'STOP_GLOBAL_DIAGNOSTIC_KEYS');checked.append(str(base/name))
        for name in ['UNITS.csv','SYMBOLS.csv']:
            p=base/'D12'/name
            with p.open(encoding='utf8',newline='') as f:
                reader=csv.DictReader(f);need({'role','r','file','t'}.issubset(reader.fieldnames),'STOP_D12_SCHEMA')
                for row in reader:need(None not in row and all(v is not None for v in row.values()),'STOP_D12_ROW_SCHEMA')
            checked.append(str(p))
    with (OUT/'analysis/D11_RUNTIME.csv').open(encoding='utf8',newline='') as f:
        rows=list(csv.DictReader(f))
    need([int(x['batch']) for x in rows]==list(range(1,17)),'STOP_RUNTIME_COVERAGE')
    write(D/'DIAGNOSTIC_VALIDATION.json',{'status':'PASS','required_outputs_checked':checked,
         'D12_coverage_and_native_identity':'enforced by unchanged frozen failure_diagnostics',
         'local_reference_comparison':'PASS','metrics_not_recomputed':True,'performance_values_exposed':False})

def unchanged():
    before=read(D/'T4_BEFORE.json')
    for p,x in before.items():
        need(sha(p)==x['sha256'] and Path(p).stat().st_mtime_ns==x['mtime_ns'],'STOP_PRIOR_T4_CHANGED')
    old=read(D/'MAIN_METADATA_BEFORE.json');current=metadata()
    need(old==current,'STOP_ORIGINAL_MAIN_METADATA_CHANGED')
    # All original bytes are protected by the write boundary; major inputs and
    # every pre-existing T4 output are additionally rehashed after diagnostics.
    for p,h in read(R/'MAJOR_PROTECTED_HASHES.json').items():need(sha(p)==h,'STOP_FROZEN_ORIGINAL_CHANGED')
    for n,h in read(R/'shutdown_repair01/RECOVERY_COMPLETE.json')['code_hashes'].items():need(sha(R/n)==h,'STOP_OPERATIONAL_CODE_CHANGED')
    verify(STOP,STOP_HASH)
    write(D/'PRESERVATION_AFTER.json',{'status':'PASS','at':now(),'original_main_files':len(old),
         'T4_output_hashes_unchanged':len(before),'major_original_hashes':len(read(R/'MAJOR_PROTECTED_HASHES.json')),
         'original_main_metadata_and_file_set':'IDENTICAL','write_boundary':'recovery folder only',
         'original_STOP_preserved':True,'HELDOUT_accessed':False})

def main():
    global COMMITTED
    import msvcrt
    # Lock the existing controller byte without changing its contents.
    lock=(R/'controller.lock').open('r+b')
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:lock.close();raise RuntimeError('STOP_CONTROLLER_LOCK_BUSY')
    install();sys.addaudithook(boundary)
    try:
        native_adapter.check_deadline();processes();old_history()
        for path,h in read(D/'PRIOR_EVIDENCE_BINDING.json').items():verify(path,h)
        need(read(PRIOR/'PROCESS_EXIT.json')['exit_code']==1,'STOP_PRIOR_ATTEMPT_EXIT')
        need(read(PRIOR/'STOP.json')['status']=='STOP_RECOVERY_WRITE_OUTSIDE_VERSIONED_ROOT','STOP_UNREVIEWED_RECOVERY_STOP')
        prior_events=[json.loads(x) for x in (PRIOR/'EVENTS.jsonl').read_text().splitlines()]
        need(not any(x['event'].startswith('CHILD_') for x in prior_events),'STOP_PRIOR_NATIVE_CHILD_REVIEW_REQUIRED')
        need([x['batch'] for x in prior_events if x['event']=='ORIGINAL_BATCH_HASH_PASS']==list(range(1,17)),'STOP_PRIOR_HASH_GROUP_COVERAGE')
        emit(event='RECOVERY_STARTED',pid=os.getpid(),identity=native_adapter.process_identity())
        write(D/'CODE_FREEZE.json',{p.name:sha(p) for p in D.glob('*.py')})
        write(D/'USER_APPROVAL.json',{'at':now(),'approved_by':'USER','scope':'T4 diagnostic semantic correction, reuse completed primary/Gates, finish frozen diagnostics and T5',
             'original_STOP_sha256':STOP_HASH,'prior_operational_STOP_sha256':sha(PRIOR/'STOP.json'),'operational_repair':'route every analysis path by first path component; reuse immutable verified preflight evidence','primary_reexecution_authorized':False,'frozen_code_changes_authorized':False,
             'HELDOUT_access_authorized':False,'deadline':'2026-11-18T23:59:00+09:00','original_failed_attempt_preserved':True})
        verify(P/'scientific_analysis.py',ANALYSIS_HASH);verify(P/'scientific_diagnostics.py',DIAG_HASH)
        pin_analysis();write(D/'MAIN_METADATA_BEFORE.json',metadata())
        original=read(R/'shutdown_repair01/RESUME_BINDING.json')
        b=Binding(MAIN,emit,measurement_map=original['measurement_map'])
        schema_check(b.original.binding()['prefixes'])
        result=tests(P.parent.parent/'v1_rb1_tuning/diagnostics.py')
        original_root=b.modules['scientific_diagnostics'].P
        root=DiagnosticRoot(original_root);path_cases=['analysis','analysis/RSD_G1_B','analysis/RSD_G1_B/D2_missing_reference','analysis/D11_RUNTIME.csv',Path('analysis')/'RB1_G1_B'/'D12',r'analysis\RSD_G1_B\D2_missing_reference']
        for name in path_cases:
            need(root/name==OUT/Path(name),'STOP_PATH_FIXTURE_MAPPING')
            result.append({'test':'analysis_mapping_'+str(name),'status':'PASS'})
        for name in ['DIAGNOSTIC_BINDING.json','batch_gates/batch01.json']:
            need(root/name==original_root/name,'STOP_PATH_FIXTURE_INPUT_CHANGED')
            result.append({'test':'input_mapping_'+name,'status':'PASS'})
        for name in ['../analysis','analysis/../encoding',str(MAIN/'analysis')]:
            try:root/name
            except RuntimeError:result.append({'test':'reject_path_'+name,'status':'PASS'})
            else:raise RuntimeError('STOP_PATH_FIXTURE_ESCAPE')
        need(root/'analysis/RSD_G1_B/D2_missing_reference'/'r21'/'TCG'==OUT/'analysis/RSD_G1_B/D2_missing_reference/r21/TCG','STOP_EXACT_FAILED_EXPRESSION')
        result.append({'test':'exact_failed_r21_TCG_expression','status':'PASS'})
        write(D/'ADAPTER_TESTS.json',{'status':'PASS','tests':result,'real_scientific_processes_used':False})
        emit(event='ADAPTER_TESTS_PASS',tests=len(result))
        originals()
        OUT.mkdir();(OUT/'analysis').mkdir()
        import shutil
        for role in ROLES:
            target=OUT/'analysis'/role;target.mkdir()
            shutil.copyfile(MAIN/'analysis'/role/'TAU.csv',target/'TAU.csv')
            need(sha(target/'TAU.csv')==sha(MAIN/'analysis'/role/'TAU.csv'),'STOP_TAU_BINDING_COPY')
        diag=b.modules['scientific_diagnostics'];diag.P=DiagnosticRoot(diag.P)
        table_globals={**b.support.table.__globals__,'P':OUT}
        diag.table=types.FunctionType(b.support.table.__code__,table_globals,b.support.table.__name__,b.support.table.__defaults__)
        install_diagnostic(diag,emit)
        write(D/'DIAGNOSTIC_BINDING.json',{'input_root':str(MAIN),'output_root':str(OUT),'TAU':'byte-identical read-only input copies',
          'samples_correction_scope':'local_diagnostics only; exact G/is_local=0/blank rows excluded',
          'fallback_profiles':'original function, all G rows retained','frozen_diagnostic_sha256':DIAG_HASH,
          'adapter_sha256':sha(D/'diagnostic_adapter_v1.py'),'tests_sha256':sha(D/'ADAPTER_TESTS.json'),
          'primary_and_gate_inputs':'reused immutable T4 outputs','scientific_rules_unchanged':True})
        # The frozen diagnostics() orchestration is expanded into exactly its
        # three calls per arm, so phase checkpoints reveal no scientific values.
        for role in ROLES:
            for name in ['local_diagnostics','global_diagnostics','failure_diagnostics']:
                native_adapter.check_deadline();emit(event='DIAGNOSTIC_BEGIN',role=role,stage=name)
                getattr(diag,name)(role)
                emit(event='DIAGNOSTIC_COMPLETE',role=role,stage=name)
        diag.table(OUT/'analysis/D11_RUNTIME.csv',[dict(batch=n,**read(MAIN/f'batch_gates/batch{n:02}.json')['timings']) for n in range(1,17)])
        validate_diagnostics();unchanged()
        write(D/'T4_RECOVERY_COMPLETE.json',{'status':'PASS','at':now(),'original_attempt':'FAILED_DIAGNOSTICS_PRESERVED',
          'reused':['primary RSD/G1','primary RB1/G1','expansion','Gate A-D','comparisons'],
          'executed':['local_diagnostics with scoped adapter','global_diagnostics unchanged','failure_diagnostics unchanged','D11_RUNTIME unchanged'],
          'T4_main_called_again':False,'primary_or_Gates_recomputed':False,
          'before_sha256':sha(D/'T4_BEFORE.json'),'reuse_validation_sha256':sha(D/'T4_REUSE_VALIDATION.json'),
          'diagnostic_validation_sha256':sha(D/'DIAGNOSTIC_VALIDATION.json'),'preservation_sha256':sha(D/'PRESERVATION_AFTER.json')})
        emit(event='T4_RECOVERY_COMPLETE',sha256=sha(D/'T4_RECOVERY_COMPLETE.json'))
        native_adapter.check_deadline()
        # Execute the exact frozen selection/registry AST, not primary(), gates()
        # or scientific_analysis.main(). Context is restored from committed JSON.
        source=(P/'scientific_analysis.py').read_text('utf-8-sig');tree=ast.parse(source)
        fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='main')
        def assignment(node,name):return isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in node.targets)
        first=next(i for i,n in enumerate(fn.body) if assignment(n,'winnerfile'))
        end=next(i for i,n in enumerate(fn.body) if assignment(n,'heldout'))
        selected=ast.Module(body=fn.body[first:end],type_ignores=[])
        write(D/'T5_CODE_BINDING.json',{'frozen_source_sha256':ANALYSIS_HASH,'ast_sha256':hashlib.sha256(ast.dump(selected).encode()).hexdigest(),
             'start_line':fn.body[first].lineno,'end_line':fn.body[end-1].end_lineno,'heldout_statement_excluded':True,
             'selection_rule_changed':False,'input_metrics_sha256':sha(MAIN/'G1_METRICS_GATES_COMPARISONS.json')})
        metrics=read(MAIN/'G1_METRICS_GATES_COMPARISONS.json');m=metrics['metrics']
        ctx={**b.analysis.__dict__,'P':OUT,'put':write,
             'table':types.FunctionType(b.support.table.__code__,table_globals,b.support.table.__name__,b.support.table.__defaults__),
             'base':{'RB1_B':m['RB1/G0']},'new':{role:(m[label],) for role,label in zip(ROLES,['RSD/G1','RB1/G1'])},
             'decisions':metrics['gates'],'compare':metrics['comparisons']}
        exec(compile(selected,str(P/'scientific_analysis.py'),'exec'),ctx)
        native_adapter.check_deadline()
        winner=read(OUT/'WINNER_SELECTION_RECORD.json')
        COMMITTED=True
        emit(event='T5_COMMITTED',record=str(OUT/'WINNER_SELECTION_RECORD.json'),sha256=sha(OUT/'WINNER_SELECTION_RECORD.json'))
        artifact_hashes={str(p.relative_to(D)):sha(p) for p in OUT.rglob('*') if p.is_file()}
        # Numerical scientific values remain in disk artifacts, never stdout.
        final={'status':'READY_FOR_GLOBAL_FINALIST_PREPARATION_APPROVAL','at':now(),
          'metrics':m,'gates':metrics['gates'],'comparisons':metrics['comparisons'],
          'winner_record_sha256':sha(OUT/'WINNER_SELECTION_RECORD.json'),'artifact_hashes':artifact_hashes,
          'reused_T4_outputs_manifest':str(D/'T4_BEFORE.json'),'reused_T4_outputs_manifest_sha256':sha(D/'T4_BEFORE.json'),
          'T4_recovery_record_sha256':sha(D/'T4_RECOVERY_COMPLETE.json'),'original_failed_attempt_and_STOP_preserved':True,
          'T3_record':str(MAIN/'T3_ALL_CHECKS.json'),'T3_sha256':sha(MAIN/'T3_ALL_CHECKS.json'),
          'measurement_selection_sha256':sha(MAIN/'FINAL_MEASUREMENT_SELECTION.json'),
          'heldout_accessed':False,'heldout_decoding_started':False,'finalist_prep_started':False,'omega_opt_declared':False}
        write(D/'G1_TUNING_RESULT_RECORD.json',final)
        write(D/'PUBLIC_SUMMARY.json',{'status':final['status'],'at':now(),'winner':winner['winner'],
          'G1_gate_decisions':{role:metrics['gates'][role]['gates'] for role in ROLES},
          'adapter_tests_passed':len(result),'original_T4_hashes_unchanged':True,'HELDOUT_accessed':False,
          'result_record':str(D/'G1_TUNING_RESULT_RECORD.json'),'result_sha256':sha(D/'G1_TUNING_RESULT_RECORD.json'),
          'adapter_sha256':sha(D/'diagnostic_adapter_v1.py'),'recovery_code_sha256':sha(Path(__file__))})
        emit(event='COMPLETE',status=final['status'],result_sha256=sha(D/'G1_TUNING_RESULT_RECORD.json'))
        return 0
    except BaseException as exc:
        write(D/'STOP.json',{'at':now(),'status':str(exc),'traceback':traceback.format_exc(),'originals_preserved':True,'performance_values_exposed':False})
        if str(exc)=='G1_NOT_EVALUATED_OPERATIONAL':
            write(D/'SCHEDULE_FALLBACK_APPLIED.json',{'status':'G1_NOT_EVALUATED_OPERATIONAL','at':now(),'winner':'RB1/G0',
                 'schedule_record_sha256':sha(R/'SCHEDULE_FALLBACK_DECISION_RECORD.json'),'reason':'deadline before complete T5','partial_results_used':False})
        emit_failure={'at':now(),'event':'STOP','record':str(D/'STOP.json')}
        with (D/'EVENTS.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(emit_failure)+'\n')
        return 1
    finally:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()

if __name__=='__main__':
    code=main()
    write(D/'PROCESS_EXIT.json',{'at':now(),'pid':os.getpid(),'exit_code':code,'complete_record_exists':(D/'G1_TUNING_RESULT_RECORD.json').exists()})
    sys.exit(code)
