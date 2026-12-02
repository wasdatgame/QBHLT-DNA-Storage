"""QBHLT Section 7 production entrypoint. Requires a separately approved launch receipt."""
from pathlib import Path
import argparse, csv, hashlib, importlib.util, sys

binding_path=Path(__file__).resolve().with_name('frozen_inputs.py')
if 'frozen_inputs' in sys.modules or binding_path.resolve(strict=True)!=binding_path:
    raise RuntimeError('STOP_IMPORT_PATH frozen_inputs')
binding_payload=binding_path.read_bytes()
if hashlib.sha256(binding_payload).hexdigest()!='4d337008d215027da88e477dcfbcf026cccac3721e755203bdd454082a5839d1':
    raise RuntimeError('STOP_IMPORT_HASH frozen_inputs')
binding_spec=importlib.util.spec_from_file_location('frozen_inputs',binding_path)
binding_module=importlib.util.module_from_spec(binding_spec)
sys.modules['frozen_inputs']=binding_module
try:
    exec(compile(binding_payload,str(binding_path),'exec'),binding_module.__dict__)
except BaseException:
    del sys.modules['frozen_inputs']
    raise
from frozen_inputs import *
runtime_dependencies()
from dispatch import *
from paired_audit import PairMismatch, audit as audit_pairs, verify_known_inf
from section7_normalize_v3 import normalize,one_trial,one_ceiling,roster,historical_tau,guard_g0_tau

def csvrows(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as s:return list(csv.DictReader(s))

def material(path,committed,base):
    path=Path(path)
    key=path.relative_to(base).as_posix()
    need(key in committed['files'],'STOP_SCOPED_ARTIFACT_MISSING',key)
    return {'path':str(path),'sha256':committed['files'][key]}

def stage_rows(engine,corpus,cell,selected,h):
    path15=engine.outputs(cell,15)
    path=engine.outputs(cell,h)
    old=engine.result[15,cell['key']]
    uid=cell['key'].split('/')[1]
    s1=material(path15/'local/decode_results_all.csv',old,path15)
    out=dict(arm=cell['arm'],family=cell['family'],trial=cell['trial'],status='COMPLETE',plan_sha256=corpus.plan,
        stage1=s1,trace=material(path/(uid+'.csv'),selected,path))
    if cell['trial']==1:out['ceiling']=material(path15/'ceiling/ceiling.csv',old,path15)
    if h==20:
        out['trace_H15']=material(path15/(uid+'.csv'),old,path15)
        out['checkpoint_H15']=material(path15/'fallback/fallback_per_trial.csv',old,path15)
        out['checkpoint_H20']=material(path/'fallback/fallback_per_trial.csv',selected,path)
        pool=corpus.pools[cell['pool_ref']]
        def reads(stage):
            command=cell['calls'][stage]
            decoder=cygpath(command['argv'][0])
            tags=cell['barcode_order']
            return dict(arm=cell['arm'],logical_cell=uid,
                decoder={'path':str(decoder),'sha256':digest(decoder)},pool=pool['pool'],
                stage1_table=s1,encoding_binding_sha256=freeze_id(pool['encoding_files']),
                stage2={'argv':command['argv'],'environment':command['controlled_environment']},
                stage1_raw={b:material(path15/'samples'/b/'sampling_5000/sample_001.txt',old,path15) for b in tags},
                stage1_consensus={b:material(path15/'clustered'/b/'sampling_5000/sample_001_crc_passed_consensus.txt',old,path15) for b in tags})
        out['reads_H15']=reads('trace')
        out['reads_H20']=reads('extend_trace')
    return out

def extract_g0(g0,pools,order):
    ceiling={}
    ledger={}
    for x in g0:
        r,t=x['family'],x['trial']
        pool=pools['G0/'+str(r)]
        comp=[p+b for p in order for b in 'ATC']
        mask={p:int(p in pool['active_prefixes']) for p in order}
        if t==1:
            f=x['ceiling'];ceiling[r]=one_ceiling(csvrows(bind(f['path'],f['sha256'])),comp,mask)
        need(r in ceiling,'STOP_G0_CEILING_BEFORE_TRIALS')
        f=x['stage1'];q=x['trace']
        v=one_trial(csvrows(bind(f['path'],f['sha256'])),csvrows(bind(q['path'],q['sha256'])),comp,mask,ceiling[r],
                    tuple(range(1000,15001,1000)))
        for b,tau in v.items():
            k=r,b[:3],b,t
            need(k not in ledger,'STOP_G0_DUPLICATE_TAU',k)
            ledger[k]=tau
    return ledger

def masks_from(corpus,logical):
    data={a:{} for a in ('G0','G2a')}
    for a in data:
        for r,p,_,_ in logical:
            data[a][r,p]=int(p in corpus.pools[a+'/'+str(r)]['active_prefixes'])
    return data

def extend_needed(normal):
    obs,enc,ceil,keys=normal
    # Frozen §7 decision only. The analysis function and Bootstrap run exactly once at terminal H.
    if any(v==1 and enc['G2a'][k]==0 for k,v in enc['G0'].items()):return False
    if any(v==1 and ceil['G2a'][k]==0 for k,v in ceil['G0'].items()):return False
    return any(10*sum(v is not None for v in obs[a].values())<9*len(keys) and
               10*sum(ceil[a].values())>=9*len(ceil[a]) for a in obs)

def stable_stamp(path,body):
    if path.exists():
        need(read(path)==body,'STOP_PHASE_RECEIPT_MISMATCH',path)
    else:immutable(path,body)

def pairing_gate(engine,corpus,cells,h,eligibility):
    try:
        proof=audit_pairs(engine,corpus,cells,h)
    except PairMismatch as exc:
        fault=exc.evidence | {'plan':corpus.plan,'horizon':h,'status':'FAIL'}
        stable_stamp(eligibility/f'PAIRING_FAILURE_H{h}_{freeze_id(fault)[:16]}.json',fault)
        raise
    proof['completion_receipts_sha256']=freeze_id([
        [phase,c['key'],freeze_id(engine.result[phase,c['key']])]
        for phase in sorted({15,h}) for c in cells])
    return proof

def load_analysis(corpus):
    need(corpus.analysis==P/'section7_analysis.py','STOP_IMPORT_PATH',corpus.analysis)
    return verified_import('pinned_s7_analysis',corpus.analysis,ANALYSIS_SHA)

def run_science(engine,corpus,*,pack=True):
    """Same dispatcher/receipt reader for production and isolated contract tests."""
    ordered=sorted(corpus.rows,key=lambda x:(x['arm'],x['family'],x['trial']))
    parts={a:[x for x in ordered if x['arm']==a] for a in ('G0','G2a')}
    keys=roster(corpus.key_order)
    missing={k for k in keys if k[:2] in {(21,'TCG'),(49,'GAG')}}
    eligibility=engine.state/'phase'
    stable_stamp(eligibility/'PREFLIGHT.json',dict(plan=corpus.plan,cells=1664,pools=128))
    engine.restore(ordered)
    # Measurements already committed to this volume count once. Subtract only verified retained H15 bytes on resume.
    h15_remaining=max(ADMISSION_FLOOR,H15_GUIDE-engine.guard.retained_total)
    need(engine.guard.check_volume(new=True)>=h15_remaining,'STOP_H15_PHASE_CAPACITY')
    normalized=[]
    for arm in ('G0','G2a'):
        if arm=='G2a':
            gate=eligibility/'G0_TAU_GATE.json'
            need(gate.is_file() and read(gate)=={'plan':corpus.plan,'matches':79872},
                 'STOP_G0_GATE_BEFORE_G2A')
        done=engine.run_phase(parts[arm],15,pack=pack)
        stable_stamp(eligibility/(arm+'_H15_COMPLETE.json'),
                     dict(cells=len(done),record_sha256=freeze_id(done),plan=corpus.plan))
        if arm=='G0':
            converted=[stage_rows(engine,corpus,c,r,15) for c,r in zip(parts[arm],done,strict=True)]
            expected=historical_tau(csvrows(corpus.historical_tau),keys,'G0',missing)
            observed=extract_g0(converted,corpus.pools,corpus.key_order)
            guard_g0_tau(expected,observed,keys)
            stable_stamp(eligibility/'G0_TAU_GATE.json',dict(plan=corpus.plan,matches=79872))
            normalized.extend(converted)
    pairing=pairing_gate(engine,corpus,ordered,15,eligibility)
    normalized.extend(stage_rows(engine,corpus,c,engine.result[15,c['key']],15) for c in parts['G2a'])
    masks=masks_from(corpus,keys)
    normal=normalize(normalized,masks,corpus.key_order,15,corpus.plan)
    horizon=20 if extend_needed(normal) else 15
    stable_stamp(eligibility/'EXTENSION_DECISION.json',dict(plan=corpus.plan,horizon=horizon))
    if horizon==20:
        h20_retained=sum(engine.guard.retained.get((20,x['key']),0) for x in ordered)
        required=max(ADMISSION_FLOOR,ADMISSION_FLOOR+H20_INCREMENT_GUIDE-h20_retained)
        need(engine.guard.check_volume(new=True)>=required,'STOP_H20_PHASE_CAPACITY')
        done=engine.run_phase(ordered,20,pack=pack)
        pairing20=pairing_gate(engine,corpus,ordered,20,eligibility)
        cert=dict(rule_trigger_verified=True,nested_rng_verified=True,plan_sha256=corpus.plan)
        h20=[stage_rows(engine,corpus,c,engine.result[20,c['key']],20) for c in ordered]
        normal=normalize(h20,masks,corpus.key_order,20,corpus.plan,cert)
        stable_stamp(eligibility/'H20_COMMON_VERIFIED.json',dict(cells=len(done),plan=corpus.plan))
    try:
        verify_known_inf(normal)
    except PairMismatch as exc:
        fault=exc.evidence | {'plan':corpus.plan,'horizon':horizon,'status':'FAIL'}
        stable_stamp(eligibility/f'PAIRING_FAILURE_H{horizon}_{freeze_id(fault)[:16]}.json',fault)
        raise
    stable_stamp(eligibility/'PAIRING_H15.json',pairing)
    if horizon==20:
        stable_stamp(eligibility/'PAIRING_H20.json',pairing20)
    paired=(pairing['status']=='PASS' and (horizon==15 or pairing20['status']=='PASS'))
    need(paired,'STOP_PAIRED_AUDIT_NOT_PASSED')
    pairing_hashes={str(h):digest(eligibility/f'PAIRING_H{h}.json') for h in sorted({15,horizon})}
    need(engine.guard.check_volume(new=True)>=ADMISSION_FLOOR,'STOP_ANALYSIS_FREE_SPACE')
    result=engine.state/'ANALYSIS.json'
    latch=engine.state/'ANALYSIS_INTENT.json'
    if result.exists():
        done=engine.state/'ANALYSIS_COMPLETE.json'
        need(done.is_file() and read(done)==dict(sha256=digest(result),plan=corpus.plan,paired_audit=pairing_hashes),
             'STOP_ANALYSIS_RECEIPT_HASH')
    else:
        need(not latch.exists(),'STOP_INTERRUPTED_ANALYSIS_REVIEW')
        a=load_analysis(corpus)
        immutable(latch,dict(plan=corpus.plan,h=horizon,paired_audit=pairing_hashes))
        obs,enc,ceil,keys=normal
        analysis=a.analyze(obs,enc,ceil,keys,corpus.key_order,corpus.boot,horizon,paired,horizon==20)
        need(len(analysis['family_diagnostics'])==64,'STOP_FAMILY_OUTPUT_COVERAGE')
        immutable(result,analysis)
        immutable(engine.state/'ANALYSIS_COMPLETE.json',
                  dict(sha256=digest(result),plan=corpus.plan,paired_audit=pairing_hashes))
    review=engine.state/'INDEPENDENT_REVIEW_INDEX.json'
    entries=[]
    for (h,k),r in sorted(engine.result.items()):
        archive_path=engine.out/f'H{h}'/k/'review/raw.tar.xz'
        if pack:need('review/raw.tar.xz' in r['files'],'STOP_ARCHIVE_MANIFEST_MISSING',k)
        entries.append(dict(phase=h,key=k,archive=str(archive_path),sha256=r['files'].get('review/raw.tar.xz'),
                            receipt_sha256=freeze_id(r)))
    stable_stamp(review,dict(plan=corpus.plan,analysis_sha256=digest(result),paired_audit=pairing_hashes,retained_originals=True,items=entries))
    return dict(plan=corpus.plan,h=horizon,analysis_once=True,scientific_gate=read(result)['gate'])

def approval(path,expected):
    need(path is not None and expected is not None,'STOP_SECTION7_TEAM_LAUNCH_APPROVAL_REQUIRED')
    r=read(bind(path,expected))
    need(r.get('status')=='TEAM_APPROVED_SECTION7_PRODUCTION_LAUNCH' and
         r.get('team')=='팀 [NAME REMOVED]' and r.get('independent_review_pass') is True,
         'STOP_SECTION7_TEAM_LAUNCH_APPROVAL_REQUIRED')
    need(r['plan_sha256']=='7d743c769c5e54d669cdcb2f87a780fd335fd1d413cceb5293652f2db0de1666' and
         r['controller_sha256']==digest(HERE/'production.py') and
         r['dispatch_sha256']==digest(HERE/'dispatch.py') and r['capacity_sha256']==digest(HERE/'capacity.py') and
         r['binding_code_sha256']==digest(HERE/'frozen_inputs.py') and
         r.get('pairing_code_sha256')==digest(HERE/'paired_audit.py'),
         'STOP_CONTROLLER_APPROVAL_BINDING')
    for name in ('team_authorization_evidence','independent_review_evidence'):
        f=r[name];bind(f['path'],f['sha256'])
    return r

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--approval',type=Path)
    p.add_argument('--approval-sha256')
    args=p.parse_args()
    approval(args.approval,args.approval_sha256)
    c=production_inputs()
    engine=Scheduler(HERE/'live_state',c.output)
    try:
        status=engine.locked(lambda:run_science(engine,c))
        print(json.dumps(status,ensure_ascii=False))
    except BaseException as e:
        engine.event('STOP_PRODUCTION',{'reason':str(e)})
        raise
if __name__=='__main__':main()
