"""Future §8 runner. No live launch authority is created by preparation."""
from types import SimpleNamespace
import argparse
import json
from confirm_common import *

PAIR_SHA='1faeabde76be54fb70ee7c463390d6a32194c441b32e0f3e5faea8854bdc7a1d'
PROGRAM=R/'section8_confirmation.py'
PROGRAM_SHA='edd7de88ef11a744530ad8db024de41211ad451f0dbcb5180e530561423d7388'
OUTPUT=HERE/'m'
FINAL_FREEZE=HERE/'CONFIRM_PRODUCTION_FREEZE.json'

def authorized(path, expected):
    need(path and expected,'STOP_SECTION8_PERFORMANCE_APPROVAL_REQUIRED')
    proof(path,expected)
    approval=load(path)
    need(approval.get('status')=='TEAM_APPROVED_G2CONFIRM1_PERFORMANCE' and
         approval.get('team')=='팀 [NAME REMOVED]' and approval.get('independent_prelaunch_review_pass') is True,
         'STOP_SECTION8_PERFORMANCE_APPROVAL_REQUIRED')
    proof(FINAL_FREEZE,approval['section8_freeze_sha256'])
    for member in ('independent_review_evidence','team_authorization_evidence'):
        rec=approval[member]; proof(rec['path'],rec['sha256'])

def verified_corpus(p):
    assets=inputs()
    frozen=load(FINAL_FREEZE)
    for item in (*frozen['implementation'],*frozen['files'],*frozen['runtime_toolchain']):proof(item['path'],item['sha256'])
    ledger=HERE/'CONFIRM_CELL_COMMANDS_1664.jsonl'
    pool_records=load(HERE/'CONFIRM_POOL_BINDINGS_128.json')
    local_index=load(HERE/'ENCODING_INDEX.json')
    pairs={}
    for row in local_index['receipts']:
        receipt=load(proof(row['path'],row['sha256'])['path'])
        job=receipt['job'];k=job['family'],job['prefix']; o=receipt['observations']
        need(k not in pairs and o['status'] in ('COMPLETE_PAIRED','BOTH_FAILED'),'STOP_SECTION8_LOCAL_RECEIPT',k)
        need(o['status']=='BOTH_FAILED' or o['local_H_and_oligo_identical'] is True,'STOP_SECTION8_LOCAL_PAIR',k)
        pairs[k]=(o,row)
    need(len(pairs)==2048,'STOP_SECTION8_ENCODING_ROSTER')
    fails={k for k,(o,_) in pairs.items() if o['status']=='BOTH_FAILED'}
    pools=pool_records['pool_records']
    meta=load(A/'CONFIRM_BOOTSTRAP_INDICES.json')
    order=meta['prefix_order']
    need(len(pools)==128,'STOP_SECTION8_POOL_ROSTER')
    for r in range(1,65):
        present=[a for a in order if (r,a) not in fails]
        for arm in ('G0','G2a'):
            record=pools[f'{arm}/{r}']
            need(record['active_prefixes']==present and [j['prefix'] for j in record['encoding_files']]==present,
                 'STOP_SECTION8_POOL_PREFIX', (arm,r))
            proof(record['pool']['path'],record['pool']['sha256'])
            for group in record['encoding_files']:
                key=r,group['prefix'];o,bound=pairs[key]
                need(group['input_receipt']['sha256']==bound['sha256'] and
                    [x['sha256'] for x in group['files'][:2]]==[o[arm][k]['sha256'] for k in ('H','oligo')],
                    'STOP_SECTION8_POOL_ENCODE_BINDING', (arm,key))
                for item in group['files']:proof(item['path'],item['sha256'])
    with ledger.open(encoding='utf8') as f:rows=[json.loads(line) for line in f]
    need(len(rows)==1664 and {(c['arm'],c['family'],c['trial']) for c in rows}==
         {(a,r,t) for a in ('G0','G2a') for r in range(1,65) for t in range(1,14)},'STOP_SECTION8_CELL_ROSTER')
    p.bootstrap_order(meta,rows)
    for c in rows:
        p.plan_cell(c,OUTPUT)
        pool=pools[c['pool_ref']]
        need(c['reuse'] is None and c['barcode_order']==pool['barcodes'] and c['pool_sha256']==pool['pool']['sha256'] and
             all(call['controlled_environment']['OMEGA_area']=='G2CONFIRM1' for call in c['calls'].values()),
             'STOP_SECTION8_COMMAND_POOL_BINDING',c['key'])
    draws=Path(assets['frozen_inputs']['CONFIRM_BOOTSTRAP_INDICES.jsonl']['path']).read_bytes()
    return SimpleNamespace(rows=rows,pools=pools,key_order=order,boot=draws,plan=sha(ledger),failed=fails)

def run(p, engine, corpus):
    pair_module=p.verified_import('paired_audit_confirm',HERE/'paired_audit_confirm.py',PAIR_SHA)
    cells=sorted(corpus.rows,key=lambda x:(x['arm'],x['family'],x['trial']))
    phases=engine.state/'phase'
    p.stable_stamp(phases/'PREFLIGHT.json',{'area':'G2CONFIRM1','plan':corpus.plan,'cells':1664})
    engine.restore(cells)
    remaining=max(p.ADMISSION_FLOOR,p.H15_GUIDE-engine.guard.retained_total)
    need(engine.guard.check_volume(new=True)>=remaining,'STOP_H15_PHASE_CAPACITY')
    def pair_and_normalize(h,cert=None):
        try:
            pair=pair_module.audit(engine,corpus,cells,h,corpus.failed)
            pair['completion_receipts_sha256']=p.freeze_id([
                [phase,c['key'],p.freeze_id(engine.result[phase,c['key']])]
                for phase in sorted({15,h}) for c in cells])
            receipts=[p.stage_rows(engine,corpus,c,engine.result[h,c['key']],h) for c in cells]
            normal=p.normalize(receipts,p.masks_from(corpus,p.roster(corpus.key_order)),corpus.key_order,h,corpus.plan,cert)
            pair_module.verify_known_inf(normal,corpus.failed)
        except pair_module.PairMismatch as exc:
            fault=exc.evidence | {'plan':corpus.plan,'horizon':h,'status':'FAIL'}
            p.stable_stamp(phases/f'PAIRING_FAILURE_H{h}_{p.freeze_id(fault)[:16]}.json',fault)
            raise
        p.stable_stamp(phases/f'PAIRING_H{h}.json',pair)
        return pair,normal
    pending=engine.state/'ANALYSIS_INTENT.json'
    result=engine.state/'ANALYSIS.json'
    need(not pending.exists() or result.exists(),'STOP_INTERRUPTED_ANALYSIS_REVIEW')
    for arm in ('G0','G2a'):
        done=engine.run_phase([c for c in cells if c['arm']==arm],15,reuse=False)
        p.stable_stamp(phases/(arm+'_H15_COMPLETE.json'),dict(cells=len(done),plan=corpus.plan,record_sha256=p.freeze_id(done)))
    pair,normal=pair_and_normalize(15)
    horizon=20 if p.extend_needed(normal) else 15
    p.stable_stamp(phases/'EXTENSION_DECISION.json',dict(plan=corpus.plan,horizon=horizon))
    if horizon==20:
        retained=sum(engine.guard.retained.get((20,c['key']),0) for c in cells)
        required=max(p.ADMISSION_FLOOR,p.ADMISSION_FLOOR+p.H20_INCREMENT_GUIDE-retained)
        need(engine.guard.check_volume(new=True)>=required,'STOP_H20_PHASE_CAPACITY')
        engine.run_phase(cells,20,reuse=False)
        pair20,normal=pair_and_normalize(20,dict(rule_trigger_verified=True,nested_rng_verified=True,plan_sha256=corpus.plan))
        need(pair20['status']=='PASS','STOP_SECTION8_H20_PAIR')
    paired=pair['status']=='PASS'
    need(paired and engine.guard.check_volume(new=True)>=p.ADMISSION_FLOOR,'STOP_SECTION8_ANALYSIS_ADMISSION')
    proofs={str(h):sha(phases/f'PAIRING_H{h}.json') for h in sorted({15,horizon})}
    terminal=engine.state/'ANALYSIS_COMPLETE.json'
    if result.exists():
        need(p.read(terminal)==dict(sha256=sha(result),plan=corpus.plan,paired_audit=proofs),'STOP_SECTION8_ANALYSIS_RECEIPT')
    else:
        analysis=p.verified_import('pinned_section8_analysis',PROGRAM,PROGRAM_SHA)
        p.immutable(pending,dict(plan=corpus.plan,h=horizon,paired_audit=proofs))
        obs,enc,ceil,_=normal
        outcome=analysis.analyze_confirmation(obs,enc,ceil,corpus.boot,horizon,paired_audit_pass=paired,
                  local_identity_pass=True,extension_trigger_and_common_prefix_pass=horizon==20)
        p.immutable(result,outcome)
        p.immutable(terminal,dict(sha256=sha(result),plan=corpus.plan,paired_audit=proofs))
    entries=[]
    for (h,k),r in sorted(engine.result.items()):
        relative='review/raw.tar.xz'
        need(relative in r['files'],'STOP_SECTION8_ARCHIVE_MANIFEST',k)
        entries.append(dict(phase=h,key=k,archive=str(engine.out/f'H{h}'/k/relative),
                            sha256=r['files'][relative],receipt_sha256=p.freeze_id(r)))
    p.stable_stamp(engine.state/'INDEPENDENT_REVIEW_INDEX.json',dict(plan=corpus.plan,analysis_sha256=sha(result),
            paired_audit=proofs,retained_originals=True,items=entries))
    return p.read(result)['gate']

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--approval',type=Path)
    cli.add_argument('--approval-sha256')
    args=cli.parse_args()
    authorized(args.approval,args.approval_sha256)
    p=production()
    corpus=verified_corpus(p)
    engine=p.Scheduler(HERE/'live_state',OUTPUT)
    try:print(json.dumps({'status':engine.locked(lambda:run(p,engine,corpus)),'area':'G2CONFIRM1'}))
    except BaseException as error:
        engine.event('STOP_PRODUCTION',{'reason':str(error)})
        raise

if __name__=='__main__':
    main()

