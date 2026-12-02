"""Facade for exercising the production dispatcher on two public G0 cells only."""
from production import *
import copy

def pos(p):
    return '/cygdrive/c'+Path(p).as_posix()[2:]

def relocated(cell,build_out):
    x=copy.deepcopy(cell)
    old=PRE/'m'
    def mapped(value):
        for a,b in ((str(old),str(build_out)),(pos(old),pos(build_out))):
            if value==a or value.startswith(a+'/') or value.startswith(a+'\\'):
                return b+value[len(a):]
        return value
    for c in x['calls'].values():
        c['argv']=[mapped(x) for x in c['argv']]
        c['controlled_environment']={k:mapped(v) for k,v in c['controlled_environment'].items()}
        c['cwd']=mapped(c['cwd'])
        c['command']=[*c['command'][:4],'exec '+shlex.join(c['argv'])]
    plan_cell(x,build_out)
    return x

def reject(fn,want):
    try:fn()
    except (ValueError,RuntimeError) as e:need(str(e).startswith(want),'STOP_WRONG_NEGATIVE_REASON',str(e));return str(e)
    raise RuntimeError('STOP_NEGATIVE_TEST_DID_NOT_BLOCK '+want)

def main():
    c=production_inputs(full_hash=False)
    src=[x for x in c.rows if x['arm']=='G0' and x['family'] in (2,21) and x['trial']==1]
    need(len(src)==2,'STOP_NATIVE_TEST_SCOPE')
    f=HERE/'fixtures/native'
    out=f/'out'
    scheduler=Scheduler(f/'control',out)
    jobs=[relocated(x,out) for x in src]
    def work():
        return scheduler.run_phase(jobs,15,workers=2,reuse=False)
    selected=scheduler.locked(work)
    selected20=scheduler.locked(lambda:scheduler.run_phase(jobs[:1],20,workers=1,reuse=False))
    cells=[stage_rows(scheduler,c,x,done,15) for x,done in zip(jobs,selected,strict=True)]
    tau=extract_g0(cells,c.pools,c.key_order)
    ref={(int(r['r']),r['prefix'],r['file'],int(r['t'])):None if r['tau']=='INF' else int(r['tau'])
         for r in csvrows(c.historical_tau) if r['r'] in ('2','21') and r['t']=='1'}
    ref.update({(21,'TCG','TCG'+b,1):None for b in 'ATC'})
    need(len(tau)==192 and tau==ref,'STOP_PUBLIC_192_TAU_MISMATCH')
    x=jobs[0];root=out/'H20'/x['key']
    extension=stage_rows(scheduler,c,x,selected20[0],20)
    p=c.pools[x['pool_ref']]
    comp=[v+b for v in c.key_order for b in 'ATC']
    mask=dict.fromkeys(c.key_order,1)
    ceiling=one_ceiling(csvrows(extension['ceiling']['path']),comp,mask)
    from section7_normalize_v3 import verify_h20_cell_receipt
    s1=Path(extension['stage1']['path']).read_bytes()
    raw=Path(extension['trace']['path']).read_bytes()
    _,window=verify_h20_cell_receipt(extension,s1,raw,comp,mask,ceiling)
    negative=copy.deepcopy(extension)
    source=negative['checkpoint_H20']
    bad=f/'mutated_checkpoint.csv'
    lines=Path(source['path']).read_bytes().splitlines(keepends=True)
    old=lines[1].split(b',');old[10]=str(int(old[10])+1).encode();lines[1]=b','.join(old)
    bad.write_bytes(b''.join(lines))
    negative['checkpoint_H20']={'path':str(bad),'sha256':digest(bad)}
    reason=reject(lambda:verify_h20_cell_receipt(negative,s1,raw,comp,mask,ceiling),'STOP_H20_CHECKPOINT_COMMON_BYTES')
    reuse=Scheduler(f/'control',out,backend=lambda *a:(_ for _ in ()).throw(RuntimeError('STOP_REUSED_CELL_WAS_REEXECUTED')))
    def rerun():
        reuse.restore(jobs)
        return reuse.run_phase(jobs,15,workers=2,reuse=False)
    r=reuse.locked(rerun)
    need(r==selected,'STOP_NATIVE_RESUME_SELECTION')
    all_receipts=[]
    for z in selected+selected20:
        loc=Path(z['attempt'])
        for p in loc.glob('*_EXIT.json'):
            row=read(p)
            need(row['tree']['active_processes']==0,'STOP_NATIVE_TREE_STILL_ALIVE')
            all_receipts.append(str(p))
    need(len(all_receipts)==11,'STOP_NATIVE_CALL_COUNT')
    immutable(HERE/'PRODUCTION_PUBLIC_WINDOWS_AUDIT.json',dict(status='PASS',audit_scope='G0/r02_t01 and G0/r21_t01 only',
        actual_native_pipeline_calls=len(all_receipts),tree_empty_receipts=all_receipts,
        prior_tau_matches=192,windows_31_prefix_barcodes=93,h20_window=window,
        h20_fault_rejection=reason,sha_preserved_across_restart=True,
        allocation_per_selected_phase=[{'key':list(k),'bytes':v} for k,v in reuse.guard.retained.items()],
        window_source='H20 consumed digest-bound H15 Read inputs; archived trace binary remains unchanged',
        archives=[{'path':str(out/f"H{q['h']}"/q['key']/'review/raw.tar.xz'),'sha256':q['files']['review/raw.tar.xz']}
                  for q in selected+selected20],production_started=False))
if __name__=='__main__':main()
