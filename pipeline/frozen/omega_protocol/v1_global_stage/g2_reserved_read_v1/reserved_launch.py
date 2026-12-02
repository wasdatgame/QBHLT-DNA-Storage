"""One approved reserved comparison. The original reserved contract supplies tau and gate."""
import csv, hashlib, importlib.util, json, os, re, shlex, subprocess, sys, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, Event
from zipfile import ZipFile, ZIP_DEFLATED
import reserved_audit as audit

OUT=Path(__file__).resolve().parent
G=OUT.parent
P=G/'g2_check_preflight_v2'
D=G/'g2_design_score_2026_11_24_v2'
RB=G.parent/'v1_rb1_tuning'
DL=Path('$USER_PROFILE/Downloads')
PRE=G/'g2_reserved_read_precheck_01/STOP_RECORD.json'
ARMS=('G0','G2a')
FAMS=(9,26,56)
FREEZE='de225ac52332df6318cbe1689af1bcd2ef5024bb0f15e386d68201cdab41e0dd'
CONTRACT='37ddbd74c7da547e3c69e20848ce09a2992baf911dce3fcf41725cc1d3fb4f40'
SUP='4254d1217a85b44f458af9339ab32813659fe59d66ce5cb55accdf66fee9c05d'
FIRST='de2ca3d6707daa3130b0b25b813204acc491cb2a138c02f20e1342c11e15eede'
STAGES=('sample','cluster','local','trace','ceiling')
LOCK=Lock()
HALT=Event()
STATE={'phase':'PRELAUNCH','G0_started':False,'old_reserved_TAU_opened':False,'G2a_started':False,'gate_calls':0}
BOUND={}

class Stop(ValueError):
    def __init__(self,code,message):
        super().__init__(message)
        self.code=code

def need(ok,msg,code='STOP_G2_RESERVED_EXECUTION_INTEGRITY'):
    if not ok: raise Stop(code,str(msg))

def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def digest(b): return hashlib.sha256(b).hexdigest()
def rd(p): return Path(p).read_bytes()
def jsonread(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def csvread(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def put(p,data):
    with Path(p).open('xb') as f: f.write(data)
def writej(p,data): put(p,(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode())
def writec(p,rows,fields=None):
    with Path(p).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fields or list(rows[0]),lineterminator='\n')
        w.writeheader(); w.writerows(rows)
def now(): return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
def event(ev,**data):
    with LOCK,(OUT/'RUN_EVENTS.jsonl').open('a',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(dict(time_kst=now(),event=ev,**data),ensure_ascii=False)+'\n')
def phase(p):
    STATE['phase']=p; event(p); print(now(),p,flush=True)
def checked(p,h):
    p=Path(p).resolve()
    need(not any(x.casefold().startswith('heldout') or x.casefold() in ('measurement','h15000','h20000') for x in p.parts),
         'outside encoded or operational input scope '+str(p))
    need(sha(p)==h and BOUND.get(p,h)==h,'SHA-256 binding '+str(p))
    BOUND[p]=h
    return p
def scope(k):
    return f'r{k:02d}_t01'
def home(arm,r):
    return OUT/'future_read'/arm/scope(r)

def bind_docs():
    d=OUT/'APPROVAL_EVIDENCE';d.mkdir()
    primary=checked(DL/'G2_점검용_인코딩_사전검증_독립검산_판정문_2026-11-24.md',FIRST)
    supplement=checked(DL/'G2_점검용_인코딩_G0원본대조_추가판정문_2026-11-24.md',SUP)
    s=supplement.read_text(encoding='utf-8-sig')
    need(FIRST in s and '작성: Claude' in s and '남아 있던 두 항목 모두 PASS' in s
         and '요청 항목 9개가 모두 PASS' in s,'supplement scope','STOP_G2_RESERVED_REVIEW_SUPPLEMENT_MISMATCH')
    for src,name,h in ((primary,'CLAUDE_INITIAL_ENCODING_REVIEW.md',FIRST),(supplement,'CLAUDE_ENCODING_REVIEW_SUPPLEMENT.md',SUP)):
        target=d/name; put(target,rd(src)); checked(target,h)

def contract_module():
    p=checked(P/'reserved_contract.py',CONTRACT)
    i=importlib.util.spec_from_file_location('existing_frozen_reserved_contract',p)
    contract=importlib.util.module_from_spec(i); i.loader.exec_module(contract)
    need(contract.ARMS==ARMS and contract.FAMILIES==FAMS,'frozen scope')
    return contract

def bind(contract):
    checked(P/'G2_CHECK_CANDIDATE_FREEZE.json',FREEZE)
    checked(PRE,'76b4e1dde950ffa6d858838ba5c28ca24f6f9fd33a4c7c2fdc4c9be77356aa61')
    f=jsonread(P/'G2_CHECK_CANDIDATE_FREEZE.json')
    need(f['candidate']['id']=='G2a' and not f['reserved_read_execution_authorized'] and f['sample']['units']==288,
         'original freeze scope')
    checked(f['candidate']['pmf_path'],f['candidate']['pmf_sha256'])
    checked(Path(f['candidate']['pmf_path']).with_name('G2a_CDF_WITH_ZERO.f64le'), f['candidate']['cdf_sha256'])
    for kind in ('encoding_implementation','preserved_stage_code_and_runtime'):
        for x in f[kind].values(): checked(x['path'],x['sha256'])
    inv=checked(P/'FROZEN_INPUT_SHA256.csv',f['input_hash_inventory_sha256'])
    for row in csvread(inv): checked(row['path'],row['sha256'])
    enc_status=jsonread(checked(P/'G2_RESERVED_ENCODING_PREFLIGHT_STATUS.json',
                                'dd2f5ab53177140cc4bb6af5c6c59d1609a4112c7963228595185c7490b4bde0'))
    need(enc_status['completed_candidate_quad_blocks']==96 and enc_status['new_encoding_losses']==0 and
         enc_status['freeze_sha256']==FREEZE,'encoding preflight evidence')
    manifest=checked(P/'G2_ENCODING_FILE_MANIFEST.csv',enc_status['encoding_manifest_sha256'])
    put(OUT/'ENCODING_SOURCE_MANIFEST.csv',rd(manifest))
    keys_src=checked(f['sample']['path'],f['sample']['sha256'])
    put(OUT/'CHECK_RESERVED_288.csv',rd(keys_src))
    keys=audit.keyset(csvread(keys_src))
    prefixes=f['sample']['prefix_order']
    need(len(prefixes)==len(set(prefixes))==32 and keys=={(r,p,p+b,1) for r in FAMS for p in prefixes for b in 'ATC'},
         'exact population')
    ep=jsonread(checked(P/'RESERVED_ENCODING_PLAN.json',f['encoding_plan_sha256']))
    encs=audit.unique(ep['cells'],lambda v:(v['r'],v['prefix']),{k[:2] for k in keys},'bound encoding plan')
    candidate=audit.unique([x for x in csvread(manifest) if x['attempt']=='primary'],
                           lambda x:(int(x['r']),x['prefix'],x['kind']),
                           {(r,p,kind) for r,p in encs for kind in ('H','oligo')},'primary manifested output')
    for row in csvread(manifest):
        p=(P/row['path']).resolve()
        need(p.is_relative_to(P/'encode') or p.is_relative_to(P/'repeat'),'G2a encoding source guard')
        checked(p,row['sha256'])
    cp=checked(f['replay_binding']['plan'],f['replay_binding']['plan_sha256'])
    calls=jsonread(cp)
    need(calls['authority']=='NOT_AUTHORIZED' and calls['prefix_order']==prefixes,'prior planning receipt')
    by=audit.unique(calls['command_plan'],lambda v:(v['arm'],v['r'],v['stage']),
                    {(a,r,s) for a in ARMS for r in FAMS for s in STAGES},'plan')
    mapped={}
    for k,x in by.items():
        old_win=str(P); old_pos=contract.pos(P)
        def remap(s):
            if s.startswith(old_pos+'/future_'): return contract.pos(OUT)+s[len(old_pos):]
            if s.startswith(old_win+'\\future_'): return str(OUT)+s[len(old_win):]
            return s
        argv=[remap(y) for y in x['argv']]
        env={name:remap(v) for name,v in x['controlled_environment'].items()}
        y={**x,'argv':argv,'command':x['command'][:4]+['exec '+shlex.join(argv)],
           'cwd':remap(x['cwd']),'controlled_environment':env}
        need(x['command'][-1]=='exec '+shlex.join(x['argv']) and Path(y['cwd'])==home(k[0],k[1]),'frozen command derivation')
        need(all(str(P)+'\\future_' not in val and old_pos+'/future_' not in val for val in [*argv,*env.values(),y['cwd']]),
             'protected namespace')
        mapped[k]=y
    return f,keys,prefixes,encs,candidate,mapped

def stage_inputs(prefixes,encs,cand):
    records=[]
    for arm in ARMS:
        for r in FAMS:
            parent=OUT/'future_input'/arm/f'r{r:02d}'
            parent.mkdir(parents=True)
            pool=[]
            for p in prefixes:
                item=encs[r,p]
                dst=parent/p; dst.mkdir()
                if arm=='G0':
                    h,o=Path(item['ref_h']),Path(item['ref_oligo'])
                else:
                    h,o=(P/cand[r,p,k]['path'] for k in ('H','oligo'))
                old=Path(item['ref_h']).parent
                for src,name in ((h,h.name),(o,f'encoded_oligos_{p}.txt'),*
                                 ((old/f'source_{p}{b}.txt',f'source_{p}{b}.txt') for b in 'ATC')):
                    expected=BOUND[src.resolve()]
                    data=rd(src); need(digest(data)==expected,'input copy '+str(src))
                    target=dst/name; put(target,data); checked(target,expected)
                    records.append(dict(arm=arm,r=r,prefix=p,path=target.relative_to(OUT).as_posix(),source=str(src),sha256=expected,bytes=len(data)))
                    if src==o:
                        lines=data.splitlines()
                        need(len(lines)==1500 and all(len(seq)==208 and seq[:4]==(p+('ATC'[i//432] if i<1296 else 'G')).encode()
                             for i,seq in enumerate(lines)),'pool slot map')
                        pool.append(data)
            target=parent/'encoded_oligos_all_32_groups.txt'
            data=b''.join(pool); need(len(data.splitlines())==48000,'family pool coverage')
            put(target,data); val=sha(target); checked(target,val)
            if arm=='G0':
                original=RB/'units/encode/RB1'/f'r{r:02d}'/target.name
                checked(original,val)
            records.append(dict(arm=arm,r=r,prefix='ALL',path=target.relative_to(OUT).as_posix(),
                                source='frozen prefix order',sha256=val,bytes=len(data)))
    writec(OUT/'STAGED_INPUT_SHA256.csv',records)

def ceiling_input(folder,barcodes):
    keep={b:[] for b in barcodes}
    for x in csvread(folder/'samples/oligo_abundance_profile.csv'):
        if x['is_local']=='1':
            need(x['barcode'] in keep,'ceiling local scope')
            if float(x['raw_abundance_weight'])>0: keep[x['barcode']].append(x['sequence'])
    positives=folder/'ceiling/local_positive';positives.mkdir(parents=True)
    for b,seq in keep.items(): put(positives/(b+'.txt'),''.join(x+'\n' for x in seq).encode('ascii'))

def run_cell(arm,r,calls,barcodes,after_local):
    folder=home(arm,r)
    folder.mkdir(parents=True)
    logs=folder/'logs';logs.mkdir()
    try:
        for stage in STAGES:
            need(not HALT.is_set(),'another family failed','STOP_G2_RESERVED_BATCH_ABORTED')
            call=calls[arm,r,stage]
            controlled=call['controlled_environment']
            tmp=Path(controlled['TEMP'])
            need(tmp.is_relative_to(folder),'temp scope')
            tmp.mkdir(parents=True)
            if stage=='ceiling': ceiling_input(folder,barcodes)
            e={k:v for k,v in os.environ.items() if not k.upper().startswith(('OMEGA_','PREREQ_','GLOBAL_STAGE_'))}
            e.update(controlled)
            e['PATH']=str(Path(call['command'][0]).parent)+os.pathsep+e.get('PATH','')
            event('NATIVE_START',**call)
            with (logs/(stage+'.stdout')).open('xb') as so,(logs/(stage+'.stderr')).open('xb') as se:
                result=subprocess.run(call['command'],cwd=folder,env=e,stdout=so,stderr=se,timeout=call['timeout'])
            event('NATIVE_END',arm=arm,r=r,stage=stage,exit_code=result.returncode)
            need(result.returncode==0,f'{arm}/{r}/{stage} exit {result.returncode}: {logs}',
                 'STOP_G2_RESERVED_NATIVE_EXECUTION')
            if stage=='local' and after_local is not None:
                after_local(folder,r)
        print('NATIVE COMPLETE',arm,scope(r),flush=True)
    except Exception:
        HALT.set();raise

def run_arm(arm,calls,keys,after_local=None):
    with ThreadPoolExecutor(max_workers=3) as ex:
        pending=[ex.submit(run_cell,arm,r,calls,{b for n,_,b,_ in keys if n==r},after_local) for r in FAMS]
        errors=[]
        for task in as_completed(pending):
            try: task.result()
            except Exception as e: errors.append(e)
        if errors:
            raise next((e for e in errors if getattr(e,'code','')!='STOP_G2_RESERVED_BATCH_ABORTED'),errors[0])

def old_tau(g0,keys):
    # This is the only function that opens historical reserved outcome data.
    need((OUT/'G0_NATIVE_REPLAY_RECEIPT.json').is_file() and STATE['G0_started'] and not STATE['G2a_started'],
         'G0 replay must precede opening TUNING tau')
    STATE['old_reserved_TAU_opened']=True
    event('FIRST_RESERVED_TUNING_TAU_ACCESS',path=str(RB/'RB1_TAU.csv'))
    rec=RB/'RB1_TUNING_RESULT_RECORD.json'
    need(sha(rec)==(RB/'RB1_TUNING_RESULT_RECORD.sha256').read_text(encoding='utf-8-sig').split()[0],
         'historical result receipt')
    ref=RB/'RB1_TAU.csv'
    refhash=sha(ref)
    need(refhash==jsonread(rec)['artifact_hashes']['RB1_TAU.csv'],'historical tau SHA-256')
    old={}
    with ref.open(encoding='utf-8-sig',newline='') as f:
        for x in csv.DictReader(f):
            k=(int(x['r']),x['prefix'],x['file'],int(x['trial']))
            if k not in keys: continue
            need(k not in old and x['candidate']=='RB1' and x['arm']=='B' and int(x['H_final'])==15000,'historical key or incompatible H')
            tau=None if x['tau']=='INF' else int(x['tau'])
            need(tau is None or 0<=tau<=15,'historical tau outside frozen range')
            old[k]=tau
    need(set(old)==keys,'historical reserved key coverage','STOP_G2_RESERVED_G0_REGRESSION_MISMATCH')
    table=[dict(r=r,prefix=p,barcode=b,trial=t,old_tau=audit.label(old[k]),replay_tau=audit.label(g0[k][0]),
                same=int(old[k]==g0[k][0])) for k in sorted(keys) for r,p,b,t in (k,)]
    writec(OUT/'G0_TUNING_TAU_REGRESSION_288.csv',table)
    matched=sum(x['same'] for x in table)
    writej(OUT/'G0_TUNING_TAU_REGRESSION.json',dict(status='PASS' if matched==288 else 'FAIL',matching=matched,
            source_file=str(ref),source_sha256=refhash,source_record_sha256=sha(rec),
            table_sha256=sha(OUT/'G0_TUNING_TAU_REGRESSION_288.csv')))
    need(matched==288,f'G0 tau {matched}/288','STOP_G2_RESERVED_G0_REGRESSION_MISMATCH')
    print('G0 TUNING τ 288/288 PASS',flush=True)

def common_frozen():
    for p,h in BOUND.items():
        need(sha(p)==h,'changed frozen file '+str(p))

def packages(status):
    manifest=OUT/'REVIEW_MEMBERS_SHA256.csv'
    oldzip=OUT/'G2_RESERVED_READ_REVIEW.zip'
    files=sorted(p for p in OUT.rglob('*') if p.is_file() and p.name not in
                 {manifest.name,oldzip.name,'PACKAGE_RECEIPT.json'} and 'review_parts' not in p.relative_to(OUT).parts)
    table=[dict(path=p.relative_to(OUT).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in files]
    writec(manifest,table)
    with ZipFile(oldzip,'x',compression=ZIP_DEFLATED,compresslevel=1) as z:
        for x in table: z.write(OUT/x['path'],x['path'])
        z.write(manifest,manifest.name)
    proof=sha(oldzip)
    with ZipFile(oldzip) as z:
        for x in table:
            with z.open(x['path']) as f:
                need(hashlib.file_digest(f,'sha256').hexdigest()==x['sha256'],'package bytes '+x['path'])
        need(z.read(manifest.name)==rd(manifest),'master manifest')
    writej(OUT/'PACKAGE_RECEIPT.json',dict(status=status,path=str(oldzip),sha256=proof,
            bytes=oldzip.stat().st_size,members=len(table)+1,manifest_sha256=sha(manifest)))
    print('MASTER ZIP',proof,flush=True)

def main():
    audit.bind_io(sha,csvread,writec,writej,need)
    try:
        contract=contract_module()
        bind_docs()
        f,keys,prefixes,encs,candidate,calls=bind(contract)
        for n in ('reserved_launch.py','reserved_audit.py'):
            checked(OUT/n,sha(OUT/n))
        stage_inputs(prefixes,encs,candidate)
        writej(OUT/'EXACT_NATIVE_COMMANDS.json',list(calls.values()))
        approval=OUT/'RESERVED_READ_APPROVAL_BINDING.json'
        writej(approval,dict(status='APPROVED_ONE_RESERVED_RUN',recorded_at_kst=now(),approved_in_user_message=True,
             both_external_reviews_pass_in_combination=True,supplement_sha256=SUP,first_judgment_sha256=FIRST,
             original_freeze_sha256=FREEZE,contract_sha256=CONTRACT,
             launcher_sha256=sha(OUT/'reserved_launch.py'),audit_sha256=sha(OUT/'reserved_audit.py'),
             commands_sha256=sha(OUT/'EXACT_NATIVE_COMMANDS.json'),staged_inputs_sha256=sha(OUT/'STAGED_INPUT_SHA256.csv'),
             preceding_stop_sha256=sha(PRE),approved_population=288,approved_candidate='G2a',
             heldout_authorized=False,precondition='G0 real replay then 288/288 original reserved tau',
             expected_gate='unchanged frozen reserved_contract.evaluate; no new thresholds'))
        print('EXECUTION APPROVAL BINDING',sha(approval),flush=True)
        common_frozen()
        phase('G0_NATIVE_REPLAY')
        STATE['G0_started']=True
        run_arm('G0',calls,keys)
        g0,baseline=audit.gather('G0',OUT,keys,contract)
        audit.save_tau('G0',OUT,g0,baseline)
        writej(OUT/'G0_NATIVE_REPLAY_RECEIPT.json',dict(status='COMPLETE',count=len(g0),
               tau_sha256=sha(OUT/'G0_TAU_288.csv'),raw_trace_sha256={str(r):sha(home('G0',r)/(scope(r)+'.csv')) for r in FAMS}))
        phase('G0_TUNING_TAU_COMPARISON')
        old_tau(g0,keys)
        common_frozen()
        phase('G2a_NATIVE_REPLAY')
        STATE['G2a_started']=True
        def stage1(folder,r):
            audit.stage1_pair(home('G0',r),folder,r,keys)
        run_arm('G2a',calls,keys,stage1)
        g2,candidate=audit.gather('G2a',OUT,keys,contract)
        audit.save_tau('G2a',OUT,g2,candidate)
        phase('PAIRING_AND_FROZEN_GATE')
        flags=audit.pair(OUT,keys,prefixes,baseline,candidate)
        common_frozen()
        STATE['gate_calls']+=1
        result=contract.evaluate({'G0':g0,'G2a':g2},{a:{k[:2]:1 for k in keys} for a in ARMS},flags,
                                 sorted(keys),f['metric_implementation']['original_M7_M15_function']['path'])
        result.update(pairing_status='PASS',G0_tau_regression_288='PASS',candidate='G2a',independent_review='PENDING',
                      input_sha256={n:sha(OUT/n) for n in ('G0_TAU_288.csv','G2a_TAU_288.csv','PAIRING_SUMMARY.json',
                                      'G0_TUNING_TAU_REGRESSION.json','RESERVED_READ_APPROVAL_BINDING.json')},
                      reserved_contract_sha256=CONTRACT,heldout_opened=False)
        writej(OUT/'G2_RESERVED_SCORE_GATE.json',result)
        audit.summaries(OUT,keys,g0,g2)
        status='READY_FOR_INDEPENDENT_RESERVED_REVIEW' if result['status']=='PASS' else 'FAIL_RESERVED_DIRECTION_CHECK'
        writej(OUT/'RESULT_RECORD.json',dict(status=status,gate=result['status'],
            gate_sha256=sha(OUT/'G2_RESERVED_SCORE_GATE.json'),state=STATE,
            raw_stage2_reads_and_consensus_audit='NOT_VERIFIED_NOT_RETAINED',
            performance_scope='reserved direction check only; whole TUNING or HELDOUT not authorized',
            independent_reserved_review='PENDING'))
        exit_code=0
    except Exception as e:
        status=e.code if isinstance(e,Stop) else 'STOP_G2_RESERVED_'+STATE['phase']+'_UNVERIFIED'
        writej(OUT/'STOP_RECORD.json',dict(status=status,time_kst=now(),state=STATE,message=str(e),traceback=traceback.format_exc(),heldout_opened=False))
        print(status,str(e),flush=True)
        exit_code=2
    event('RUN_FINAL',status=status)
    packages(status)
    print('FINAL',status,flush=True)
    return exit_code

if __name__=='__main__':
    sys.exit(main())
