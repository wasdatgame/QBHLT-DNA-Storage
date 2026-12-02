"""Prospective §7 statistical implementation. Importable only; no default experiment or analysis command."""
from collections import Counter
from fractions import Fraction

ARMS=('G0','G2a')
UNIT_COUNT=79872
CLUSTERS=32
REPLICATES=10000

def check(ok,message):
    if not ok:
        raise ValueError(message)

def grid_statistics(hist,h_last):
    """Counts indexed by tau in kreads; None retains censored and failed units."""
    n=sum(hist.values())
    check(n>0,'population missing')
    reached=0
    h090=None
    curve=[]
    for k in range(h_last+1):
        reached+=hist.get(k,0)
        curve.append({'H':1000*k,'recovered':reached,'units':n,'P':reached/n})
        if h090 is None and 10*reached>=9*n:
            h090=k
    extra=sum(count*min(h090,t if t is not None else h090) for t,count in hist.items()) if h090 is not None else None
    return curve,h090,None if extra is None else Fraction(5000*n+1000*extra,n)

def bootstrap_expectation(hist,h_last):
    """Use counts but the same exact threshold and cap as point estimates."""
    n=sum(hist.values())
    reached=0
    for i in range(h_last+1):
        reached+=hist.get(i,0)
        if 10*reached>=9*n:
            failures_left=n-reached
            observed_sum=sum(k*hist.get(k,0) for k in range(i+1))
            return Fraction(5000*n+1000*(observed_sum+i*failures_left),n)
    return None

def delta_against_G0(g0,g2):
    if g0 is None:
        return 'INDETERMINATE' if g2 is None else '-INF'
    return '+INF' if g2 is None else g2-g0

def nearest_bounds(values):
    """Indeterminate counts at the lower tail for the lower bound and the upper tail for the upper bound."""
    def numeric(v,low):
        if v=='INDETERMINATE':
            return float('-inf') if low else float('inf')
        if v=='-INF': return float('-inf')
        if v=='+INF': return float('inf')
        return v
    n=len(values)
    check(n==REPLICATES,'exact bootstrap replicate count')
    return sorted(numeric(v,True) for v in values)[249],sorted(numeric(v,False) for v in values)[9749]

def number(v):
    if isinstance(v,Fraction):
        return {'numerator':v.numerator,'denominator':v.denominator,'read':float(v)}
    if v in (float('inf'),float('-inf')):
        return '+INF' if v>0 else '-INF'
    return v

def bootstrap(prefix_hist,draws,h_last):
    check(len(draws)==REPLICATES,'exact bootstrap index-file coverage')
    values=[]
    transcript=[]
    for i,draw in enumerate(draws,1):
        check(len(draw)==CLUSTERS and all(type(x) is int and 0<=x<CLUSTERS for x in draw),'invalid prefix index')
        weights=Counter(draw)
        reads=[]
        for arm in ARMS:
            distribution=Counter()
            for ix,mul in weights.items():
                for k,count in prefix_hist[arm][ix].items():
                    distribution[k]+=mul*count
            check(sum(distribution.values())==UNIT_COUNT,'resample population')
            reads.append(bootstrap_expectation(distribution,h_last))
        delta=delta_against_G0(*reads)
        values.append(delta)
        transcript.append(dict(replicate=i,E_G0=number(reads[0]),E_G2a=number(reads[1]),delta=number(delta)))
    a,b=nearest_bounds(values)
    return dict(replicates=transcript,nearest_rank_95_lower=number(a),nearest_rank_95_upper=number(b),
                upper_strictly_below_zero=b<0,negative_infinite=values.count('-INF'),
                positive_infinite=values.count('+INF'),indeterminate=values.count('INDETERMINATE'),
                indeterminate_fraction=values.count('INDETERMINATE')/REPLICATES)

def analyze(observations, encoding, ceilings, keys, prefix_order, indices, h_last,
            paired_audit_pass, extension_trigger_and_common_prefix_pass=False):
    """Call only after full replay/normalization and its separate scientific authorization.

    Keys are (family, prefix, barcode, trial). Tau is first success in thousands of
    additional reads or None. Encode status is keyed by family/prefix, ceiling
    by family/prefix/barcode. No incomplete records may enter the denominator.
    """
    check(set(observations)==set(encoding)==set(ceilings)==set(ARMS) and paired_audit_pass,'arm or pairing evidence')
    check(h_last in (15,20) and (h_last==15 or extension_trigger_and_common_prefix_pass is True),'budget/extension evidence')
    check(len(prefix_order)==len(set(prefix_order))==CLUSTERS,'prefix mapping')
    keyset={(r,p,p+b,t) for r in range(1,65) for p in prefix_order for b in 'ATC' for t in range(1,14)}
    check(len(keys)==len(keyset)==UNIT_COUNT and set(keys)==keyset,'full 79,872-key population')
    quad={k[:2] for k in keys}; files={k[:3] for k in keys}
    cluster_hist={a:[Counter() for _ in prefix_order] for a in ARMS}
    family_hist={a:{r:Counter() for r in range(1,65)} for a in ARMS}
    point={}; curve={}; extra={}
    position={p:i for i,p in enumerate(prefix_order)}
    for a in ARMS:
        check(set(observations[a])==keyset and set(encoding[a])==quad and set(ceilings[a])==files,'incomplete arm table')
        check(set(encoding[a].values())<={0,1} and set(ceilings[a].values())<={0,1},'invalid encoding/ceiling flag')
        histogram=Counter()
        for k,tau in observations[a].items():
            check(tau is None or (type(tau) is int and 0<=tau<=h_last),'invalid tau')
            encoded=encoding[a][k[:2]]
            ceil=ceilings[a][k[:3]]
            check(encoded or (tau is None and ceil==0),'failed encoding must count as INF and ceiling zero')
            check(tau is None or ceil==1,'finite tau but zero ceiling')
            histogram[tau]+=1
            cluster_hist[a][position[k[1]]][tau]+=1
            family_hist[a][k[0]][tau]+=1
        curve[a],h,extra[a]=grid_statistics(histogram,h_last)
        point[a]=dict(H090=None if h is None else h*1000,E_read=number(extra[a]),
                      INF_units=histogram[None],ceiling_success=sum(ceilings[a].values()),ceiling_denominator=len(files))
    lost_encode=sum(encoding['G0'][k]==1 and encoding['G2a'][k]==0 for k in quad)
    lost_ceiling=sum(ceilings['G0'][k]==1 and ceilings['G2a'][k]==0 for k in files)
    tail=[]
    for r in range(1,65):
        family_curves={}
        for a in ARMS:
            hist=family_hist[a][r]
            family_curves[a],_,_=grid_statistics(hist,h_last)
        tail.append(dict(family=r,units_per_arm=sum(family_hist['G0'][r].values()),curves=family_curves,
             curve_differences=[dict(H=u['H'],G2a_minus_G0_recovered=v['recovered']-u['recovered'])
                                for u,v in zip(family_curves['G0'],family_curves['G2a'],strict=True)],
             INF_at_H_final={a:family_hist[a][r][None] for a in ARMS}))
    lost_recovery=[dict(family=k[0],prefix=k[1],barcode=k[2],trial=k[3],G0_tau=observations['G0'][k],G2a_tau='INF')
                   for k in sorted(keys) if observations['G0'][k] is not None and observations['G2a'][k] is None]
    result=dict(arms=point,recovery_curves=curve,new_encoding_loss=lost_encode,new_ceiling_loss=lost_ceiling,
                family_diagnostics=tail,paired_recoverability_losses=lost_recovery,
                H_final=1000*h_last,bootstrap=None)
    if lost_encode or lost_ceiling:
        return dict(**result,gate='STOP_TUNING_NEW_ENCODING_OR_CEILING_LOSS')
    if h_last==15 and any(point[a]['H090'] is None and
                  10*point[a]['ceiling_success']>=9*point[a]['ceiling_denominator'] for a in ARMS):
        return dict(**result,gate='EXPANSION_REQUIRED_FOR_BOTH_ARMS')
    if any(x is None for x in extra.values()):
        return dict(**result,gate='STOP_TUNING_NOT_BOTH_REACHED')
    summary=bootstrap(cluster_hist,indices,h_last)
    result['bootstrap']=summary
    result['delta_TUNING']=number(extra['G2a']-extra['G0'])
    result['gate']='PASS_TUNING_EXPLORATORY_FILTER' if summary['upper_strictly_below_zero'] else 'STOP_TUNING_CI_UPPER_NOT_NEGATIVE'
    return result
