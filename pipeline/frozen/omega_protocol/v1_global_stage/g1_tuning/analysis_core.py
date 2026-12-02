"""Preregistered descriptive metrics and Gates; no IO or scientific dispatch."""
import math

def metric(tau,ceiling):
    if len(tau)!=79872 or len(ceiling)!=6144:raise ValueError('STOP_ANALYSIS_KEY_COUNT')
    if any(x not in range(16) and x!=math.inf for x in tau):raise ValueError('STOP_ANALYSIS_TAU_RANGE')
    curve=[]
    for i in range(16):
        s=sum(x<=i for x in tau)
        curve.append(dict(H=i*1000,successes=s,units=len(tau),P=s/len(tau),E_R=5000+1000*sum(min(x,i) for x in tau)/len(tau)))
    first=next((x for x in curve if x['P']>=.90),None)
    prior=curve[first['H']//1000-1] if first and first['H']>0 else None
    return dict(curve=curve,H090=first['H'] if first else None,R090=first['H']+5000 if first else None,
                E_R_H090=first['E_R'] if first else None,P15000=curve[-1]['P'],
                failure_units_H15000=len(tau)-curve[-1]['successes'],
                ceiling=sum(ceiling.values())/len(ceiling),ceiling_successes=sum(ceiling.values()),
                previous_grid=prior,previous_grid_shortfall_units=math.ceil(.9*len(tau))-prior['successes'] if prior else None)

def gates(candidate,baselines,candidate_failed,reference_failed,candidate_ceiling,reference_ceilings):
    b=all(candidate['E_R_H090'] is not None and x['E_R_H090'] is not None and candidate['E_R_H090']<x['E_R_H090'] for x in baselines)
    induced=candidate_failed-reference_failed
    losses=[]
    for reference in reference_ceilings:
        if set(reference)!=set(candidate_ceiling):raise ValueError('STOP_ANALYSIS_CEILING_KEY_MISMATCH')
        losses.append(sum(bool(v) and not candidate_ceiling[k] for k,v in reference.items()))
    return dict(gates=dict(A='PASS' if candidate['H090'] is not None else 'FAIL',B='PASS' if b else 'FAIL',C='PASS' if not induced else 'FAIL',D='PASS' if not any(losses) else 'FAIL'),candidate_induced_failure_pairs=sorted(induced),ceiling_losses=losses)

def expansion(all_four):
    if set(all_four)!={'RSD/G0','RB1/G0','RSD/G1','RB1/G1'}:raise ValueError('STOP_EXPANSION_INPUT_SET')
    return any(x['P15000']<.90 and x['ceiling']>=.90 for x in all_four.values())

def comparisons(candidate,rsd,rb1,selector):
    basegap=rsd['E_R_H090']-selector['E_R_H090']
    e=candidate['E_R_H090']
    return dict(delta_vs_RSD_G0=None if e is None else e-rsd['E_R_H090'],delta_vs_RB1_G0=None if e is None else e-rb1['E_R_H090'],selector_gap_reduction_percent=None if e is None or basegap==0 else 100*(rsd['E_R_H090']-e)/basegap,
      Hwise_A_B_gap_recovery=[dict(H=c['H'],A_B_gap=a['P']-b['P'],candidate_gain=c['P']-b['P'],recovery_fraction=(c['P']-b['P'])/(a['P']-b['P']) if a['P']!=b['P'] else None) for c,b,a in zip(candidate['curve'],rsd['curve'],selector['curve'])])
