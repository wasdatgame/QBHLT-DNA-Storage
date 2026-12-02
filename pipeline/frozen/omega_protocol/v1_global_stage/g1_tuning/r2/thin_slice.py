"""Approved operational thin slice. Never calls full T3/T4/Gates/winner."""
from binding_adapter import *
import csv,msvcrt,traceback
EVENT_LOCK=threading.Lock();EVENT_SEQ=0
def event(**d):
    global EVENT_SEQ
    with EVENT_LOCK:
        EVENT_SEQ+=1;d={'seq':EVENT_SEQ,'at':now(),'writer_pid':os.getpid(),**d}
        error=None
        for attempt in range(3):
            try:
                with (R/'RUN_EVENTS.jsonl').open('ab') as f:f.write((json.dumps(d,ensure_ascii=False)+'\n').encode());f.flush();os.fsync(f.fileno())
                error=None;break
            except OSError as exc:error=exc;time.sleep(.2)
        if error:raise RuntimeError('STOP_REQUIRED_EVENT_WRITE_FAILED') from error
        state={'phase':d.get('phase','THIN_SLICE'),'last_event':d['event'],'pid':os.getpid(),'creation_identity':native_adapter.process_identity(),'command':sys.orig_argv,'scientific_main_started':False,'stop':d.get('stop'),'events_seq':EVENT_SEQ}
        try:
            temp=R/'RUN_STATE.tmp';temp.write_text(json.dumps(state,ensure_ascii=False),encoding='utf8');os.replace(temp,R/'RUN_STATE.json')
        except OSError:pass # RUN_EVENTS is authoritative.
def csvrows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def main(attempt,contract_attempt,survival_seconds):
    global EVENT_SEQ
    install();native_adapter.check_deadline()
    if (R/'RUN_EVENTS.jsonl').exists():
        data=(R/'RUN_EVENTS.jsonl').read_bytes();need(not data or data.endswith(b'\n'),'STOP_PARTIAL_EVENT_LINE_REVIEW_REQUIRED')
        EVENT_SEQ=sum(1 for line in data.splitlines() if line)
    lockpath=R/'controller.lock'
    if not lockpath.exists():
        with lockpath.open('xb') as f:f.write(b'0')
    lock=lockpath.open('r+b');msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    root=R/'thin'/attempt
    try:
        need(not root.exists(),'STOP_THIN_ATTEMPT_ALREADY_EXISTS');root.mkdir(parents=True)
        event(event='THIN_START',attempt=attempt,identity=native_adapter.process_identity(),command=sys.orig_argv)
        record=read(R/'contracts'/contract_attempt/'PASS.json');need(record['status']=='PASS' and record['count']==10752 and record['differences']==0,'STOP_CONTRACT_CHECK_REQUIRED')
        for n in ('binding_adapter.py','native_adapter.py','protection.py'):need(sha(R/n)==record['code_hashes'][n],'STOP_CONTRACT_CODE_CHANGED')
        need(read(R/'PREPARATION_COMPLETE.json')['status']=='PASS','STOP_PROTECTION_BASELINE_REQUIRED')
        free=shutil.disk_usage(R).free;need(free>=read(P/'G1_DISK_PREFLIGHT.json')['required_free_bytes_1_5x'],'STOP_G1_DISK_INSUFFICIENT')
        event(event='SURVIVAL_PROBE_BEGIN',seconds=survival_seconds)
        start=time.monotonic()
        while time.monotonic()-start<survival_seconds:time.sleep(min(10,survival_seconds-(time.monotonic()-start)));native_adapter.check_deadline()
        event(event='SURVIVAL_PROBE_WAIT_COMPLETE',elapsed=time.monotonic()-start)
        b=Binding(root,event,thin=True);prefix='ACA';prefixes=b.original.binding()['prefixes']
        analysis_paths={str(P/'scientific_analysis.py'),str(P/'analysis_core.py')}
        def deny_analysis(frame,what,arg):
            if what=='call' and frame.f_code.co_filename in analysis_paths and frame.f_code.co_name!='<module>':raise RuntimeError('STOP_THIN_ANALYSIS_FORBIDDEN')
        sys.setprofile(deny_analysis)
        for role in ROLES:
            event(event='THIN_ENCODING_BEGIN',role=role)
            cfg=b.original.profile(role,1,prefix,1,'encoder',prefixes);b.execute(cfg)
            b.pool(role,1,[prefix]);event(event='THIN_POOL_COMPLETE',role=role)
            b.controller.decode_one(role,1,1);event(event='THIN_DECODE_COMPLETE',role=role)
        # Compare global scientific bytes between the two actual G1 encodings.
        need(b.support.global_parts(b.support.encoded(ROLES[0],1)/prefix)==b.support.global_parts(b.support.encoded(ROLES[1],1)/prefix),'STOP_G1_GLOBAL_INVARIANCE_BROKEN')
        primary_diag=root/'encoding/RB1_G1_B/r01/ACA/diagnostic.csv';before=sha(primary_diag)
        b.controller.determinism('RB1_G1_B')
        need(sha(primary_diag)==before,'STOP_PRIMARY_DIAGNOSTIC_CHANGED');event(event='THIN_RB1_DETERMINISM_COMPLETE')
        onoff=[];crn=[]
        for role in ROLES:
            primary=b.support.measured(role,1,1);aux=root/'native'/role
            cfg=b.original.profile(role,1,prefix,1,'local',[prefix]);args=b.invocation(cfg)['argv'].copy()
            native=b.original.binding()['decoder_templates']['local'];args[1]=pos(native['path']);b.support.setarg(args,'--output-dir',pos(aux/'local'))
            b.run_aux(args,aux/'local_run',Path(native['path']),native['sha256'])
            for name in ('decode_results_all.csv','decode_summary.csv','decode_summary_by_sampling.csv'):
                if (primary/'local'/name).exists():need(sha(primary/'local'/name)==sha(aux/'local'/name),'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
            onoff.append({'role':role,'status':'BYTE_IDENTICAL','target':'ACAA/t1','support_context':'ACA prefix contains native ATC files'})
            old=b.support.old_measure(role,1,1)
            for name,fields in [('samples/oligo_abundance_profile.csv',['barcode','file_bias_sigma','raw_abundance_weight','within_local_sampling_probability']),('fallback/oligo_abundance_profile.csv',['barcode','folder_oligo_index','file_bias_sigma','raw_abundance_weight','within_folder_sampling_probability']),('samples/manifest_all.csv',['barcode','trial','seed','source_pool_oligos','read_count','unique_source_oligos','substitutions','deletions','insertions'])]:
                def canonical(path):return [[x[k] for k in fields] for x in csvrows(path) if x['barcode'][:3]==prefix]
                need(canonical(primary/name)==canonical(old/'scratch'/name),'STOP_G1_CRN_BROKEN '+name)
            # Same frozen instrument and reference comparison as T3, one prefix/trial only.
            exe=P.parent.parent/'v1_diagnostics/instrumentation/fallback_observe.exe';eh='4d738f2f4370007c94a04210ad71708fbd0db35b0cd370099f18a944af683de4'
            cfg=b.original.profile(role,1,prefix,1,'fallback',[prefix]);args=b.invocation(cfg)['argv'].copy();args[0]=pos(exe)
            b.support.setarg(args,'--input-file',pos(b.support.encoded(role,1)/prefix/f'encoded_oligos_{prefix}.txt'))
            b.support.setarg(args,'--output-dir',pos(aux/'order'))
            b.run_aux(args,aux/'order_run',exe,eh)
            need(csvrows(aux/'order/fallback_per_trial.csv')==csvrows(primary/'fallback/fallback_per_trial.csv'),'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
            ref=old/'audit'/prefix/('index_hashes.csv' if role==ROLES[0] else 'comparison.csv');refs={(x['file'],int(x['H'])):x for x in csvrows(ref)}
            for suffix in 'ATC':
                bar=prefix+suffix;stream=aux/'order'/f'{bar}_1.indices';data=stream.read_bytes().splitlines(keepends=True) if stream.exists() else []
                for h in range(1000,15001,1000):need(len(data[:h])==int(refs[bar,h]['sampled_count']) and hashlib.sha256(b''.join(data[:h])).hexdigest()==refs[bar,h]['index_order_sha256'],'STOP_G1_CRN_BROKEN READ_ORDER')
                a=aux/'order'/f'{bar}_1.states';z=old/'audit'/prefix/'sidecar'/f'{bar}_1.states'
                if a.exists() or z.exists():need(a.exists() and z.exists() and sha(a)==sha(z),'STOP_G1_CRN_BROKEN RNG_FLOW')
                else:need(not data,'STOP_G1_CRN_RNG_EVIDENCE_MISSING')
            crn.append({'role':role,'prefix':prefix,'trial':1,'status':'PASS'})
        # Check frozen analysis input schema only. Never call metric or main.
        schema=[]
        for role in ROLES:
            work=b.support.measured(role,1,1)
            required={'local/decode_results_all.csv':{'barcode','trial','success','recovered_symbols','equations_used','crc_pass_consensus'},'fallback/fallback_per_trial.csv':{'barcode','trial','folder_rsn','fallback_success','recovered_target_symbols','recovered_all_symbols','equations_used','crc_pass_clusters'}}
            for name,fields in required.items():
                with (work/name).open(encoding='utf-8-sig',newline='') as f:header=next(csv.reader(f))
                need(fields<=set(header),'STOP_ANALYSIS_INPUT_SCHEMA')
                schema.append({'role':role,'relative_path':name,'sha256':sha(work/name),'required_columns':sorted(fields),'status':'PASS'})
        sys.setprofile(None)
        checkpoint('thin_'+attempt+'_after')
        write(root/'PASS.json',{'status':'PASS','at':now(),'onoff':onoff,'crn_subset':crn,'analysis_input_schema':schema,'full_T3':'NOT_RUN','T4':'NOT_RUN','Gate_A_D':'NOT_RUN','winner':'NOT_RUN','primary_diagnostic_sha256':before,'main_sample_inclusion':False,'outside_root_changes':0,'native_source_sha256':sha(R/'native_adapter.py'),'binding_source_sha256':sha(R/'binding_adapter.py')})
        readonly(root);event(event='THIN_COMPLETE',attempt=attempt,record=str(root/'PASS.json'),sha256=sha(root/'PASS.json'))
    except BaseException as exc:
        sys.setprofile(None);root.mkdir(parents=True,exist_ok=True)
        stop=root/'STOP.json'
        write(stop,{'status':str(exc),'type':type(exc).__name__,'traceback':traceback.format_exc(),'at':now(),'T4_executed':False,'attempt':attempt})
        event(event='STOP',stop=str(stop),code=str(exc));raise
    finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',required=True);parser.add_argument('--contract-attempt',required=True);parser.add_argument('--survival-seconds',type=int,default=150);a=parser.parse_args();main(a.attempt,a.contract_attempt,a.survival_seconds)
