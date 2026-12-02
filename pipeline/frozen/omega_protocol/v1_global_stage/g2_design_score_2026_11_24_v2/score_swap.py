from common import *
from score_audit import audited_trace, hfile, ids, key

def swap(gate_path):
    held=sha(gate_path)
    dest=OUT/'post_gate_global_swap'
    dest.mkdir()
    sys.path.insert(0,str(HIST))
    try:
        from stage2_analysis import context, ordered_peel
    finally:
        sys.path.pop(0)
    observed={x['arm']:{ } for x in rows(OUT/'ALL_ARM_TAU_1728.csv')}
    for x in rows(OUT/'ALL_ARM_TAU_1728.csv'):
        observed[x['arm']][key(x)]=x['tau']
    result=[]
    checkpoint_results=[]
    for r in FAMILIES:
        g0,_,early=audited_trace('G0',r)
        for p in plan()['prefixes']:
            def ctx(arm):
                d=source_root(arm,r)/p
                return context(*(str(x) for x in
                    (hfile(arm,r,p),d/f'encoded_oligos_{p}.txt',*(d/f'source_{p}{b}.txt' for b in 'ATC'))))
            eqs,sources=ctx('G0')
            candidates={a:ctx(a)[0] for a in ARMS[1:]}
            for b in 'ATC':
                barcode=p+b
                k=r,p,barcode,1
                by_arm={a:[] for a in candidates}
                if (barcode,1) not in early:
                    for h in DEPTHS:
                        orig=g0[barcode,1,h]
                        order=ids(orig,'equation_order')
                        metrics,*_=ordered_peel(order,eqs,b,sources[b])
                        need(all(str(value)==orig[name] for name,value in metrics.items()),
                             f'G0 independent peeling reference {k}, H={h}','STOP_GLOBAL_SWAP_DIAGNOSTIC')
                        for a,alt in candidates.items():
                            answer,*_=ordered_peel(order,eqs,b,sources[b],alternate=alt)
                            if answer['fallback_success']: by_arm[a].append(h//1000)
                            checkpoint_results.append(dict(arm=a,r=r,prefix=p,barcode=barcode,trial=1,folder_rsn=h,**answer))
                for a,successes in by_arm.items():
                    tau='0' if (barcode,1) in early else str(min(successes)) if successes else 'INF'
                    result.append(dict(arm=a,r=r,prefix=p,barcode=barcode,trial=1,
                                  g0_tau=observed['G0'][k],actual_candidate_tau=observed[a][k],
                                  g0_rows_with_candidate_global_tau=tau))
            context.cache_clear()
    writecsv(dest/'GLOBAL_SWAP_DIAGNOSTIC_1152.csv',result)
    writecsv(dest/'GLOBAL_SWAP_CHECKPOINTS.csv',checkpoint_results)
    need(sha(gate_path)==held,'gate changed during diagnostic','STOP_GLOBAL_SWAP_DIAGNOSTIC')
    writej(dest/'GLOBAL_SWAP_RECORD.json',dict(status='PASS',gate_sha256=held,used_for_selection=False,
           semantics='G0 admitted row IDs/order and local RHS kept; candidate H/RHS used only for global rows',
           unit_sha256=sha(dest/'GLOBAL_SWAP_DIAGNOSTIC_1152.csv'),
           checkpoint_sha256=sha(dest/'GLOBAL_SWAP_CHECKPOINTS.csv')))
