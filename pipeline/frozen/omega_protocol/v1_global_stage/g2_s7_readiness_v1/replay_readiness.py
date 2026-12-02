"""Readiness-only replay of existing trial-1 cells, plus isolated lifecycle probes."""
from pathlib import Path
from threading import Event, Thread
import csv, json, shlex, sys, os, hashlib, importlib.util, subprocess, time
from datetime import datetime, timezone, timedelta
from readiness_controller import Controller, run_child, sha, rd, record, must

OUT=Path(__file__).resolve().parent
G=OUT.parent
P=G/'g2_tuning_section7_prep_v1'
D=G/'g2_design_score_2026_11_24_v2'
R=G/'g2_reserved_read_v1'
M=G/'g2_check_preflight_v2'
REPLAY={(r,t,a) for r in (2,9,13,23,26,31,44,56,57) for t in (1,) for a in ('G0','G2a')}
ORDERS=('sample','cluster','local','trace','ceiling')

def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def load(p,name):
    s=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def pos(p):
    p=Path(p).resolve();return '/cygdrive/'+p.drive[0].lower()+'/'+p.as_posix()[3:]
def now():return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
def put(p,b):
    with p.open('xb') as f:f.write(b)
def host_env(controlled,executable):
    e={k:v for k,v in os.environ.items() if not k.upper().startswith(('OMEGA_','PREREQ_','GLOBAL_STAGE_'))}
    e.update(controlled);e['PATH']=str(Path(executable).parent)+os.pathsep+e.get('PATH','')
    return e
def tree_module():
    p=G/'g1_tuning/windows_process_tree_v8.py'
    must(sha(p)==TREE_SHA,
         'existing Windows process containment identity')
    return load(p,'existing_job_tree_v8')

# Filled from existing bytes at preparation time, recorded in the readiness freeze.
TREE_SHA='6241a249be5349b630b06872b79d5785d7fcb90431edc9f7c898534da9dfedf7'

def operational_fixture(tree):
    root=OUT/'control_fixture'
    ctrl=Controller(root,4)
    base_job={'key':'complete','mode':'dummy','cmd':'success'}
    interrupted={'key':'interrupted','mode':'dummy','cmd':'controlled_stop_fixture'}
    def run(job,cwd,stop):
        value=job['cmd']
        sleeping=value!='success' and not (cwd.parent.parent/'resume_enabled').exists()
        code="from pathlib import Path; import time; Path('dummy.txt').write_text('fixture'); "
        if sleeping: code+="time.sleep(30)"
        with (cwd/'cmd.stdout').open('xb') as so,(cwd/'cmd.stderr').open('xb') as se:
            result=run_child(tree,[sys.executable,'-B','-c',code],cwd,os.environ.copy(),so,se,15,stop)
        record(cwd/'NATIVE.json',result)
        if result['reason']=='CONTROLLED_STOP':raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
        must(result['returncode']==0,'dummy result')
        return result
    ctrl.run([base_job],run)
    saved=sha(root/'complete/COMPLETE.json')
    signal=Event()
    def stop_later():
        until=time.monotonic()+8
        while time.monotonic()<until:
            hit=list((root/'interrupted').glob('*/payload/dummy.txt'))
            if hit:
                signal.set();return
            time.sleep(.05)
    t=Thread(target=stop_later,daemon=True);t.start()
    try:
        ctrl.run([interrupted],run,signal)
        raise AssertionError('no controlled stop')
    except RuntimeError as e:
        must(str(e)=='CONTROLLED_STOP_TREE_EMPTY','unexpected stop '+str(e))
    t.join()
    failed=list((root/'interrupted').glob('*/FAILURE.json'))
    must(len(failed)==1 and rd(failed[0])['safe_to_resume'],'resume-stage proof')
    stopped_native=rd(failed[0].parent/'payload/NATIVE.json')
    must(stopped_native['tree']['active_processes']==0,'tree emptiness')
    must(not (root/'interrupted/COMPLETE.json').exists(),'uncommitted attempt preserved')
    put(root/'interrupted/resume_enabled',b'explicit isolated test continuation')
    seen=ctrl.run([base_job,interrupted],run)
    must({(x['key'],x['disposition']) for x in seen}=={('complete','REUSED'),('interrupted','EXECUTED')}
         and sha(root/'complete/COMPLETE.json')==saved,'resume idempotence')
    try:
        ctrl.run([base_job,base_job],run)
        raise AssertionError('duplicate job allowed')
    except RuntimeError as e: must(str(e)=='STOP_DUPLICATE_PLAN_KEY','duplicate test')
    child_code=("from pathlib import Path; import sys; from readiness_controller import Controller; "
                "c=Controller(Path(sys.argv[1])); "
                "c.run([{'key':'outside','mode':'dummy'}],lambda *x:{})")
    duplicate=[]
    def hold(job,cwd,stop):
        probe=subprocess.run([sys.executable,'-B','-c',child_code,str(root)],cwd=OUT,
                             capture_output=True,timeout=15)
        must(probe.returncode!=0 and b'STOP_DUPLICATE_CONTROLLER' in probe.stderr,'independent OS controller lock')
        duplicate.append(probe.stderr.decode('utf-8',errors='replace'))
        return {'child_duplicate_controller_blocked':True}
    ctrl.run([{'key':'lock_test','mode':'dummy'}],hold)
    record(OUT/'CONTROLLER_LIFECYCLE_FIXTURE.json',dict(
           status='PASS',tests=['Windows native child containment','cooperative stop and tree-empty evidence',
           'partial attempt preserved','verified completed work reused','retry in new isolated attempt',
           'duplicate job key blocked','independent controller lock blocked'],
           cause_injection='Dedicated synthetic Python process; no production autorun',stopped_native=stopped_native,
           failed_attempt_receipt_sha256=sha(failed[0]),duplicate_controller=duplicate[0]))

def static_full_plan():
    prev=P/'TUNING_MEASUREMENT_JOBS_1664.csv'
    must(sha(prev)=='60155743df4557d7ee092baebf0aa2ab2994e89a49e876f70c8136d93e28eb3e','existing 1664 index')
    old=rd(M/'RESERVED_READ_INVOCATION_PLAN_NOT_AUTHORIZED.json')
    base=[x for x in old['command_plan'] if x['arm']=='G0' and x['r']==9]
    must([x['stage'] for x in base]==list(ORDERS),'frozen invocation order')
    counts={}; binding=[]
    seed_input=G.parent/'v1_baseline/TUNING_SEED_SUBSET.csv'
    must(sha(seed_input)=='373201738c604372df4a6df989d022cc046ec5a0411067b35cb4f243783611c9','seed input')
    seeds={(int(x['r']),int(x['t'])):int(x['uint32']) for x in rows(seed_input) if x['namespace']=='SAMPLING'}
    data=rows(prev)
    for row in data:
        arm,r,t=row['arm'],int(row['r']),int(row['trial'])
        must(arm in ('G0','G2a') and 1<=r<=64 and 1<=t<=13 and int(row['sampling_seed'])==seeds[r,t],'full indexed seed')
        k=(arm,r,t)
        must(k not in counts,'duplicate key')
        counts[k]=1
        scope=f'{arm}/r{r:02d}_t{t:02d}'
        binding.append(dict(key=scope,plan=row,initial_H=15000,extension_H=20000,
              physical_target_scope='full_production_NewOutputRootRequired',
              stages=[{**x,'arguments_require_physical_pool_and_output_path_binding':True} for x in base if x['stage']!='ceiling' or t==1],
              per_pool_expected_total=46500 if arm=='G0' and r in (21,49) else
                   'VERIFY_APPROVED_ENCODING_AVAILABILITY' if r in (21,49) else 48000))
    must(len(binding)==1664,'whole plan')
    record(OUT/'CONTROLLER_FULL_SCOPE_PLAN_1664.json',
           dict(scope='RB1/G0/B and RB1/G2a/B',launch_authorized=False,
             exact_full_key_seed_index=sha(prev),production_authority_required=True,
             invocation_template_sha256=sha(M/'RESERVED_READ_INVOCATION_PLAN_NOT_AUTHORIZED.json'),
             staged_production_bindings_verified=False,G0_replay_required_before_G2=True,
             G0_tau_regression=dict(must_match=79872,data_access='after G0 full replay only',
                                    stop='STOP_SECTION7_G0_TAU_79872_MISMATCH'),
             H20_common_prefix='Both arms if triggered, H15 common observation hashes must match',
             intended_stop_codes=['STOP_UNVERIFIED_PREVIOUS_CHILD','STOP_COMPLETE_HASH_OR_CONTRACT_MISMATCH',
                                  'STOP_DISK_ALLOCATION_UNVERIFIED','STOP_H20_PREFIX_MISMATCH'],jobs=binding))

def ceiling_inputs(folder):
    records=rows(folder/'samples/oligo_abundance_profile.csv')
    out={}
    for x in records:
        if x['is_local']=='1':
            out.setdefault(x['barcode'],[])
            if float(x['raw_abundance_weight'])>0:out[x['barcode']].append(x['sequence'])
    dest=folder/'ceiling/local_positive';dest.mkdir(parents=True)
    for key,seq in out.items():put(dest/(key+'.txt'),''.join(s+'\n' for s in seq).encode('ascii'))

def replay_plan():
    design=rd(D/'DRIVER_PLAN.json')['commands']
    reserved=rd(R/'EXACT_NATIVE_COMMANDS.json')
    dmanifest={x['path']:x for x in rows(D/'REVIEW_PACKAGE_SHA256SUMS.csv')}
    rmanifest={x['path']:x for x in rows(R/'REVIEW_MEMBERS_SHA256.csv')}
    must(sha(D/'REVIEW_PACKAGE_SHA256SUMS.csv')=='9f3581da240cd401f8bdee4181d31899ba78e32fae5e34befe58dff62f320937'
         and sha(R/'REVIEW_MEMBERS_SHA256.csv')=='81ec2ffc49100e2e39ae2a132d1968f8145ca91d8ff867afa2c5fd2b0c4aac42'
         and sha(R/'EXACT_NATIVE_COMMANDS.json')=='46132d61a538ca48bb8f50fa15545783488512377f5ea133747dd0eca3f5ec28',
         'old replay inventories and command identity')
    freeze=rd(D/'G2_FIRST_SCORE_FREEZE_RECORD.json')
    must(sha(D/'DRIVER_PLAN.json')==freeze['paths_and_sha256'][str(D/'DRIVER_PLAN.json')],'fixed design commands')
    jobs=[]
    for r,t,arm in sorted(REPLAY):
        prior=R if r in (9,26,56) else D
        records=rmanifest if prior==R else dmanifest
        base=prior/('future_read' if prior==R else 'raw')/arm/f'r{r:02d}_t01'
        relbase=base.relative_to(prior).as_posix()+'/'
        input_rel=('future_input' if prior==R else 'frozen_inputs')+f'/{arm}/r{r:02d}/'
        actual=[x for x in reserved if x['arm']==arm and x['r']==r] if prior==R else design[f'{arm}/r{r:02d}_t01']
        must([x['stage'] for x in actual]==list(ORDERS),'replay stage plan')
        under={k[len(relbase):]:v['sha256'] for k,v in records.items() if k.startswith(relbase)}
        inputs={k:v['sha256'] for k,v in records.items() if k.startswith(input_rel)}
        must(len(inputs)==161,'replay source and pool')
        for name,h in inputs.items():must(sha(prior/name)==h,'replay encoded input hash')
        for c in actual:
            must(c['command'][-1]=='exec '+shlex.join(c['argv']),'recorded prior invocation')
        jobs.append(dict(key=f'{arm}_r{r:02d}_t01',r=r,arm=arm,trial=1,scope='PREVIOUS_TRIAL1_BYTE_REPLAY_NO_SCORE',
                         reference=str(base),calls=actual,old_receipt_sha256=sha(prior/('REVIEW_MEMBERS_SHA256.csv' if prior==R else 'REVIEW_PACKAGE_SHA256SUMS.csv')),
                         comparison_hashes=under))
    return jobs

def native_replay(tree,jobs):
    record(OUT/'TRIAL1_REPLAY_APPROVED_INDEX.json',jobs)
    ctrl=Controller(OUT/'trial1_replay')
    def work(job,cwd,stop):
        base=Path(job['reference'])
        logroot=cwd/'native_logs';logroot.mkdir()
        for call in job['calls']:
            name=call['stage']
            if name=='ceiling':ceiling_inputs(cwd)
            tmp=cwd/'tmp'/name;tmp.mkdir(parents=True)
            def rebind(s):
                if s.startswith(pos(base)+'/'):return pos(cwd)+s[len(pos(base)):]
                if s.startswith(str(base)+'\\'):return str(cwd)+s[len(str(base)):]
                return s
            argv=[rebind(x) for x in call['argv']]
            controlled={k:rebind(x) for k,x in call['controlled_environment'].items()}
            controlled.update(TEMP=str(tmp),TMP=str(tmp),TMPDIR=pos(tmp))
            command=call['command'][:4]+['exec '+shlex.join(argv)]
            record(logroot/(name+'_COMMAND.json'),dict(argv=argv,command=command,cwd=str(cwd),env=controlled))
            with (logroot/(name+'.stdout')).open('xb') as so,(logroot/(name+'.stderr')).open('xb') as se:
                result=run_child(tree,command,cwd,host_env(controlled,command[0]),so,se,call['timeout'],stop)
            record(logroot/(name+'_EXIT.json'),result)
            if result['reason']=='CONTROLLED_STOP':raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
            must(result['reason'] is None and result['returncode']==0,f"STOP_TRIAL1_NATIVE {job['key']} {name}")
        refs=job['comparison_hashes']
        # Exclude only path/time-bearing tables. Compare full accepted raw bytes, not the reserved score.
        suffixes=('/sample_001.txt','_crc_passed_consensus.txt')
        fixed=(f"r{job['r']:02d}_t01.csv",'fallback/fallback_per_trial.csv','fallback/fallback_decoding_results.csv',
               'fallback/folder_bias_summary.csv','fallback/oligo_abundance_profile.csv','ceiling/ceiling.csv',
               'samples/oligo_abundance_profile.csv')
        selected=[n for n in refs if n in fixed or n.endswith(suffixes) or n.startswith('ceiling/local_positive/')]
        must(len(selected)==len(fixed)+288,'trial1 expected original raw coverage')
        for n in selected:
            must((cwd/n).is_file() and sha(cwd/n)==refs[n]==sha(base/n),f"STOP_TRIAL1_BYTE_MISMATCH {job['key']} {n}")
        for n,drop in (('local/decode_results_all.csv',{'input_file'}),
                         ('clustered/summary_all.csv',{'input_file','crc_pass_consensus_file','clusters_file'})):
            left=[{k:v for k,v in x.items() if k not in drop} for x in rows(base/n)]
            right=[{k:v for k,v in x.items() if k not in drop} for x in rows(cwd/n)]
            must(len(left)==96 and left==right,f"STOP_TRIAL1_PORTABLE_OUTPUT_MISMATCH {job['key']} {n}")
        return dict(byte_matches=len(selected),path_columns_checked_separately=True,score_recomputed=False)
    seen=ctrl.run(jobs,work)
    verified=[]
    for job in jobs:
        path=OUT/'trial1_replay'/job['key']/'COMPLETE.json'
        verified.append(dict(key=job['key'],receipt_sha256=sha(path),**rd(path)['observations']))
    record(OUT/'CONTROLLER_REPLAY_AUDIT.json',dict(status='PASS_18_TRIAL1_REPLAY_AND_FIXTURE',
         trial1_replay_cells=len(seen),checks=verified,whole_controller_1664_geometry='STATIC_PLAN_ONLY',
         archived_acceptance_files_unchanged=True,new_G2_score=False,whole_TUNING_started=False))
    print('R3 Windows replay 18/18 PASS',flush=True)

if __name__=='__main__':
    try:
        static_full_plan()
        tree=tree_module()
        operational_fixture(tree)
        print('Windows lifecycle fixture PASS',flush=True)
        native_replay(tree,replay_plan())
    except Exception as e:
        import traceback
        record(OUT/'CONTROLLER_STOP.json',dict(status='SECTION7_LAUNCH_BLOCKED',error=str(e),traceback=traceback.format_exc()))
        print('STOP',str(e),flush=True)
        sys.exit(2)

