"""Authorized G1 TUNING controller; one final analysis, no HELDOUT/extension."""
from support import *
import runner,runtime_audits,threading,msvcrt,traceback
from concurrent.futures import ThreadPoolExecutor
STOP=threading.Event()

def status(state,**fields):
    p=P/'G1_TUNING_STATUS.json'
    if p.exists():
        archive=P/'status_history'/f'{time.time_ns()}.json';archive.parent.mkdir(exist_ok=True);shutil.copyfile(p,archive)
    temp=P/'status.tmp';temp.write_text(json.dumps(dict(status=state,at=now(),heldout_started=False,**fields),ensure_ascii=False,indent=2)+'\n',encoding='utf8');os.replace(temp,p)

def scheduled(fn,jobs):
    def guarded(job):
        require(not STOP.is_set(),'STOP_CANCELLED_AFTER_FAILURE');return fn(*job)
    before=time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(guarded,j) for j in jobs]
        try:result=[f.result() for f in futures]
        except BaseException:
            STOP.set()
            for f in futures:f.cancel()
            raise
    return time.perf_counter()-before,result

def encode_one(role,r,g):
    cfg=runner.profile(role,r,g,1,'encoder',runner.binding()['prefixes'])
    return runner.execute(cfg)

def decode_one(role,r,t):
    enc=encoded(role,r);active=obj(enc/'POOL_COMPLETE.json')['active_prefixes'] if (enc/'POOL_COMPLETE.json').exists() else []
    root=measured(role,r,t)
    if not active:
        root.mkdir(parents=True,exist_ok=False);put(root/'COMPLETE.json',dict(status='ALL_PREFIXES_FAILED',role=role,r=r,t=t,hashes={}));return
    for stage in ['sample','cluster','local','fallback']:
        require(not STOP.is_set(),'STOP_CANCELLED_AFTER_FAILURE')
        runner.execute(runner.profile(role,r,active[0],t,stage,active))
    local=rows(root/'local/decode_results_all.csv');fb=rows(root/'fallback/fallback_per_trial.csv')
    require(len(local)==3*len(active) and {x['barcode'] for x in local}=={g+s for g in active for s in 'ATC'} and all(x['trial']=='1' for x in local+fb),'STOP_G1_REQUIRED_UNIT_MISSING')
    expected={(x['barcode'],h) for x in local if x['success']=='0' for h in range(1000,15001,1000)}
    require(len(fb)==len(expected) and {(x['barcode'],int(x['folder_rsn'])) for x in fb}==expected,'STOP_G1_REQUIRED_CHECKPOINT_MISSING')
    require(len(list((root/'diagnostic_state').glob('*.json')))==len(local),'STOP_G1_DEFF_MASK_MISSING')
    put(root/'COMPLETE.json',completion(root,status='COMPLETE',role=role,r=r,t=t))

def determinism(role):
    active=obj(encoded(role,1)/'POOL_COMPLETE.json')['active_prefixes'] if (encoded(role,1)/'POOL_COMPLETE.json').exists() else []
    dest=P/'deterministic_replay'/role;encdest=dest/'encoding/ACA';cfg=runner.profile(role,1,'ACA',1,'encoder',runner.binding()['prefixes']);spec=runner.invocation(cfg)
    rc=run_aux([pos(spec['executable']['path']),*spec['argv'][1:]],encdest,Path(spec['executable']['path']),spec['executable']['sha256'],spec['controlled_environment'],runner.encoding_timeout(cfg),accepted_codes=(0,1))
    orig=encoded(role,1)/'ACA'
    expected_status=obj(orig/'logs/encoder.json')['status']
    require(runner.classify_encoder(rc,read(encdest/'stderr'))==expected_status,'STOP_G1_NONDETERMINISM')
    patterns=['H_*.txt','droplets.txt','encoded_oligos.txt'] if expected_status=='COMPLETE' else ['H_*.txt','droplets.pending.txt','encoded_oligos.pending.txt']
    for pattern in patterns:
        a=list(orig.glob(pattern));b=list(encdest.glob(pattern));require(len(a)==len(b)==1 and sha(a[0])==sha(b[0]),'STOP_G1_NONDETERMINISM')
    if not active:
        put(dest/'PASS.json',dict(status='PASS',primary_unit='r1/ACAA/t1',encoding_disposition=expected_status,scientific_decoding='NOT_APPLICABLE_ALL_PREFIXES_FAILED',hashes=completion(dest)['hashes']));return
    actual=dest/'decode';primary=measured(role,1,1)
    for stage in ['sample','cluster','local','fallback']:
        c=runner.profile(role,1,active[0],1,stage,active);sp=runner.invocation(c);args=[a.replace(pos(primary),pos(actual)) for a in sp['argv']];env=dict(sp['controlled_environment'])
        if stage=='local':env['GLOBAL_STAGE_DEFF_STATE_DIR']=pos(actual/'diagnostic_state')
        run_aux(args,dest/'logs'/stage,Path(sp['executable']['path']),sp['executable']['sha256'],env)
    for name in ['local/decode_results_all.csv','fallback/fallback_per_trial.csv']:
        def canonical(p):return [{k:v for k,v in x.items() if k!='input_file'} for x in rows(p)]
        require(canonical(actual/name)==canonical(primary/name),'STOP_G1_NONDETERMINISM')
    for name in ['samples/ACAA/sampling_5000/sample_001.txt','clustered/ACAA/sampling_5000/sample_001_crc_passed_consensus.txt']:
        if 'ACA' in active:require(sha(actual/name)==sha(primary/name),'STOP_G1_NONDETERMINISM')
    put(dest/'PASS.json',dict(status='PASS',primary_unit='r1/ACAA/t1',supporting_context='Full r1/t1 family, excluded from analysis',encoding='BYTE_IDENTICAL',sampling='BYTE_IDENTICAL',checkpoints='IDENTICAL_EXCEPT_OUTPUT_ROOT_METADATA',hashes=completion(dest)['hashes']))

def finish_batch(n,timings):
    persistent={};replayable=[]
    for role in ROLES:
        for r in range(4*n-3,4*n+1):
            for t in range(1,14):
                root=measured(role,r,t);rec=obj(root/'COMPLETE.json')
                require(rec['status'] in ['COMPLETE','ALL_PREFIXES_FAILED'],'STOP_G1_BATCH_INCOMPLETE')
                for p in root.rglob('*'):
                    if not p.is_file():continue
                    h=sha(p);rel=p.relative_to(root)
                    # Keep all clustered consensus as a record input for D12.
                    discard=len(rel.parts)>=4 and rel.parts[0]=='samples' and p.suffix=='.txt' and not (r==1 and t<=3)
                    if discard:replayable.append(dict(path=str(p.relative_to(P)),sha256=h,bytes=p.stat().st_size,category='REPLAYABLE_READ_FILE'))
                    else:persistent[str(p.relative_to(P))]=h
    put(P/f'batch_gates/batch{n:02}.json',dict(status='PASS',both_G1_arms_complete=True,first_batch_determinism='PASS',batch=n,timings=timings,persistent_hashes=persistent,replayable_hashes=replayable,at=now()))
    manifest=P/f'batch_gates/batch{n:02}.json';manifesth=sha(manifest)
    for x in replayable:
        p=(P/x['path']).resolve();require(p.is_relative_to(P/'measurement'),'STOP_CLEANUP_NAMESPACE')
        verified(p,x['sha256'])
        with (P/'G1_CLEANUP_LOG.csv').open('a',encoding='utf8',newline='') as f:
            w=csv.writer(f)
            if f.tell()==0:w.writerow(['category','count','bytes','path','sha256','batch_manifest_sha256','timestamp'])
            w.writerow([x['category'],1,x['bytes'],x['path'],x['sha256'],manifesth,now()]);f.flush();os.fsync(f.fileno())
        p.unlink()

def main():
    ready=obj(P/'EXECUTION_READY.json');require(ready['status']=='PASS','STOP_G1_PREFLIGHT_INCOMPLETE')
    for p,h in ready['code_hashes'].items():verified(P/p,h)
    require(not list(P.glob('STOP_*.json')),'STOP_EXISTING_FAILURE_REQUIRES_REVIEW')
    require(not (P/'EXECUTION_STARTED.json').exists(),'STOP_RESUME_REQUIRES_BATCH_INVENTORY')
    disk=obj(P/'G1_DISK_PREFLIGHT.json');require(shutil.disk_usage(P).free>=disk['required_free_bytes_1_5x'],'STOP_G1_DISK_INSUFFICIENT')
    put(P/'EXECUTION_STARTED.json',dict(at=now(),ready_sha256=sha(P/'EXECUTION_READY.json'),scientific_scope=list(ROLES),H_final=15000))
    encode_times={}
    for role in ROLES:
        for n in range(1,17):
            status('ENCODING',role=role,batch=n,scientific_execution_started=True)
            elapsed,_=scheduled(encode_one,[(role,r,g) for r in range(4*n-3,4*n+1) for g in runner.binding()['prefixes']])
            encode_times[role,n]=elapsed
            print(json.dumps(dict(stage='ENCODING_BATCH_COMPLETE',role=role,batch=n,completed_pairs=128)),flush=True)
        for r in range(1,65):runner.prepare_family_pool(role,r)
    status('ENCODING_INTEGRITY_CHECK')
    runtime_audits.encoding_integrity()
    for n in range(1,17):
        require(shutil.disk_usage(P).free>=disk['batch_free_threshold_2x_bytes'],'STOP_G1_DISK_LOW')
        timings={}
        for role in ROLES:
            status('DECODING',role=role,batch=n)
            elapsed,_=scheduled(decode_one,[(role,r,t) for r in range(4*n-3,4*n+1) for t in range(1,14)])
            timings[role+'_encoding_seconds']=encode_times[role,n];timings[role+'_decoding_seconds']=elapsed
            if n==1:
                status('FIRST_BATCH_AUDITS',role=role)
                runtime_audits.subset_audit(role);determinism(role)
        finish_batch(n,timings)
        print(json.dumps(dict(stage='BATCH_COMPLETE',batch=n,completed_family_trials=104)),flush=True)
    put(P/'T3_ALL_CHECKS.json',dict(status='PASS',encoding_integrity_sha256=sha(P/'G1_ENCODING_INTEGRITY.json'),subset_and_determinism_hashes={str(p.relative_to(P)):sha(p) for role in ROLES for p in [P/'audits'/role/'COMPLETE.json',P/'deterministic_replay'/role/'PASS.json']},batches={str(n):sha(P/f'batch_gates/batch{n:02}.json') for n in range(1,17)},heldout_execution=False))
    status('SINGLE_FINAL_ANALYSIS')
    import scientific_analysis
    scientific_analysis.main()
    status('READY_FOR_GLOBAL_FINALIST_PREPARATION_APPROVAL',result_record_sha256=sha(P/'G1_TUNING_RESULT_RECORD.json'))

if __name__=='__main__':
    lock=(P/'controller.lock').open('a+b');lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    try:main()
    except BaseException as exc:
        STOP.set();code='STOP_G1_DISK_WRITE_ERROR' if isinstance(exc,OSError) and (exc.errno in [28,5] or getattr(exc,'winerror',None) in [39,112]) else str(exc)
        evidence=P/f'STOP_{time.time_ns()}.json'
        put(evidence,dict(code=code,at=now(),traceback=traceback.format_exc(),analysis_started=(P/'ANALYSIS_STARTED.json').exists(),scientific_started=(P/'EXECUTION_STARTED.json').exists(),heldout_started=False))
        status(code,stop_evidence=str(evidence));print(code,flush=True);raise
    finally:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()
