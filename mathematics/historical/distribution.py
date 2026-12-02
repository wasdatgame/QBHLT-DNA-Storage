"""Compute nominal law diagnostics, hypergeometric residuals and surrogate bounds."""
import itertools
import math
import struct

from evidence import *

LOCK = GLOBAL / "g2_definition_lock_windows_preflight_2026_11_24_attempt02" / "lock_packet"
RB1 = OMEGA / "v1_candidate_prereq" / "rb1_freeze"
G1 = GLOBAL / "g1_freeze"
COND2 = PROJECT / "note03_freeze" / "cond2"
LOCAL = ("RSD", "LOCAL_G1", "LOCAL_G2", "RB1")
GLOB = ("G0", "GLOBAL_G1", "G2a", "G2b")

def f64hex(s):
    return struct.unpack(">d", bytes.fromhex(s.removeprefix("0x")))[0]

def p_text(path):
    table = dict((int(a), f64hex(b)) for a,b in (l.split() for l in decoded(read(path,"stored PMF bits")).splitlines() if l.strip() and not l.startswith("#")))
    require(set(table) == set(range(1, max(table)+1)), f"Bad PMF support {path}")
    return [0.] + [table[i] for i in sorted(table)]

def p_csv(path, key):
    table = [f64hex(r[key]) for r in rows(path, "stored IEEE-754 values")]
    return table

def binary(path):
    blob = read(path, "native or frozen CDF bytes")
    return list(struct.unpack("<" + "d"*(len(blob)//8), blob))

def rsd(k,c,delta):
    # Same ordering as build_rsd in the checked-in early encoder.
    s = c*math.sqrt(k)*math.log(k/max(delta,1e-12))
    ks = min(k,max(1,math.floor(k/s)))
    p = [0.] + [1./k] + [1./(d*(d-1)) for d in range(2,k+1)]
    for d in range(1,ks):
        p[d] += s/(k*d)
    p[ks] += max(s*math.log(s/max(delta,1e-12))/k,0.)
    z = sum(p)
    return [x/z for x in p]

def cumul(p):
    from itertools import accumulate
    c = list(accumulate(p))
    c[-1] = 1.
    return c

def diff(c):
    return [c[0]] + [b-a for a,b in zip(c,c[1:])]

def laws():
    local_native = OMEGA/"v1_candidate_prereq"
    native_rsd = p_text(local_native/"native_rsd.pmf")
    native_cdf = binary(local_native/"native_array_verified/native_cdf.bin")
    require(len(native_cdf)==289, "Wrong native local CDF length")
    c0 = binary(GLOBAL/"native_global_array/native_global_cdf.bin")
    read(PROJECT/"encoding/QBLT_encoding_96.c","local RSD reference formula")
    config = load(COND2/"cond2_config.json","historical local c-grid parameters")
    k = int(config["K"])
    freeze = load(LOCK/"WITHDRAWN_0P02_RECORD.json","withdrawn status")
    rb1_p = [0.] + p_csv(RB1/"RB1_PMF_BINARY64.csv","uint64_bits")
    rb1_c = p_csv(RB1/"RB1_CDF_BINARY64.csv","uint64_bits")
    g1_p = p_csv(G1/"CANDIDATE_G1_PMF_BINARY64.csv","binary64_hex")
    g1_c = binary(G1/"CANDIDATE_G1_CDF.f64le")
    require(p_csv(G1/"CANDIDATE_G1_CDF_BINARY64.csv","binary64_hex")==g1_c,"G1 CDF representations")
    q0 = p_text(LOCK/"G0_NATIVE_CANONICAL.pmf")
    g2={name:(p_text(LOCK/(name+"_LOADER_INPUT.pmf")),binary(LOCK/(name+"_CDF_WITH_ZERO.f64le"))) for name in ("G2a","G2b")}
    out = {
        "RSD": (native_rsd,native_cdf,"CAPTURED_NATIVE_CDF"),
        "RB1": (rb1_p,rb1_c,"FROZEN"),
        "G0": (q0,c0,"NATIVE_CDF_CANONICAL_PMF"),
        "GLOBAL_G1":(g1_p,g1_c,"FROZEN"),
        **{a:(p,c,"FROZEN") for a,(p,c) in g2.items()}
    }
    for name,key in (("LOCAL_G1","G1"),("LOCAL_G2","G2")):
        p=rsd(k,config["grids"][key],config["delta_L"])
        out[name]=(p,cumul(p),"ANALYTIC_FROM_HISTORICAL_CONFIG_RUNTIME_BITS_NOT_VERIFIED")
    return out

def entropy(p):return -math.fsum(x*math.log2(x) for x in p if x>0)

def tvd(p,q):return math.fsum(abs(a-b) for a,b in zip(p,q))/2

def jsd(p,q):return max(0.,entropy([(a+b)/2 for a,b in zip(p,q)])-(entropy(p)+entropy(q))/2)

def metrics(p):
    raw=[math.fsum((d**k)*x for d,x in enumerate(p)) for k in range(1,5)]
    mean=raw[0]
    centers=[math.fsum(((d-mean)**k)*x for d,x in enumerate(p)) for k in (2,3,4)]
    sd=math.sqrt(centers[0])
    return dict(mean=mean,variance=centers[0],sd=sd,E_D2=raw[1],E_D3=raw[2],E_D4=raw[3],
                skewness=centers[1]/sd**3,excess_kurtosis=centers[2]/sd**4-3,
                P_1=p[1],P_2=p[2],P_3=p[3],P_1_to_10=math.fsum(p[1:11]),P_gt_10=math.fsum(p[11:]),
                P_gt_32=math.fsum(p[33:]),P_gt_64=math.fsum(p[65:]),P_gt_100=math.fsum(p[101:]),
                Shannon_bits=entropy(p))

def residual_kernel(k,u):
    # P(R=0) = C(K-D,u)/C(K,u); P(R=1) by conditioning on the one included unknown.
    require(0<=u<=k,"invalid residual state")
    p0=1.
    p_one_given=1.
    out=[(1.,0.)]
    for d in range(1,k+1):
        p0*=max(0,k-u-(d-1))/(k-(d-1))
        if d>1:
            p_one_given*=max(0,k-u-(d-2))/(k-1-(d-2))
        out.append((p0,d*u/k*p_one_given))
    return out

def proxy_score(k,states):
    kernels=[residual_kernel(k,u) for u in states]
    return [math.fsum(kernel[d][1] for kernel in kernels)/len(states) for d in range(k+1)]

def upper_envelope(score, floor):
    # An LP on the simplex with a single mean inequality admits an extreme point
    # with a single degree or two degrees spanning the binding lower bound.
    values=[score[d] for d in range(max(1,math.ceil(floor)),len(score))]
    for a in range(1,math.ceil(floor)):
        for b in range(math.ceil(floor),len(score)):
            w=(b-floor)/(b-a)
            values.append(w*score[a]+(1-w)*score[b])
    return max(values)

def main():
    distributions=laws()
    detail=[]; summary=[]; residual=[]; sensitivity=[]; opt={}; cover=[]
    prepared={name:diff(c) for name,(p,c,e) in distributions.items()}
    for name,(p,c,status) in distributions.items():
        eff=prepared[name]; k=len(p)-1
        base="RSD" if name in LOCAL else "G0"
        require(len(p)==len(c) and p[0]==c[0]==0 and c[-1]==1 and min(p)>=0 and min(eff)>=0 and abs(math.fsum(p)-1)<1e-12,
                f"PMF/CDF invalid {name}")
        require(max(abs(a-b) for a,b in zip(p,eff))<1e-12, f"Stored PMF/CDF discrepancy {name}")
        q=distributions[base][0]
        delta=[a-b for a,b in zip(p,q)]
        summary.append(dict(candidate=name,scope=base,status=status,K=k,reference=base,sum_P=math.fsum(p),cdf_end=c[-1],
                            monotonic_cdf=True,support=sum(x>0 for x in p),stored_P_minus_effective_max=max(abs(a-b) for a,b in zip(p,eff)),
                            TVD_to_reference=tvd(p,q),JSD_bits_to_reference=jsd(p,q),**metrics(p)))
        for i in range(k+1):
            detail.append(dict(candidate=name,layer="local" if name in LOCAL else "global",status=status,K=k,degree=i,
                               nominal_p=p[i],cdf=c[i],effective_cdf_increment=eff[i],delta_nominal_vs_reference=delta[i],
                               P_binary64=float(p[i]).hex(),CDF_binary64=float(c[i]).hex(),reference=base))
        h=432 if name in LOCAL else 204
        for u in sorted({0,k,1,k//10,k//4,k//2,3*k//4,round(.9*k),*([738] if k==864 else [])}):
            kern=residual_kernel(k,u)
            a,b=(math.fsum(pp*row[j] for pp,row in zip(eff,kern)) for j in (0,1))
            require(-1e-13<=1-a-b<=1+1e-13,"residual probabilities")
            residual.append(dict(candidate=name,K=k,unknown_symbols=u,unknown_fraction=u/k,N=h,
                                 P_R0=a,P_R1=b,P_R_ge2=max(0.,1-a-b),E_R0=h*a,E_R1=h*b,E_R_ge2=h*max(0.,1-a-b),
                                 E_residual_degree=metrics(eff)["mean"]*u/k,
                                 model="uniform W; uniform neighbors; all nominal equations retained"))
        p_hit=metrics(eff)["mean"]/k
        cover.append(dict(candidate=name,layer="LOCAL" if name in LOCAL else "GLOBAL",K=k,equations=h,model="iid_degree_and_uniform_neighbors",
                          mean_hits=h*p_hit,P_symbol_uncovered=(1-p_hit)**h,E_uncovered=k*(1-p_hit)**h,
                          symbol_hit_sd=math.sqrt(h*p_hit*(1-p_hit))))
    for group,selected,k in ((LOCAL,"RB1",288),(GLOB,"G2a",864)):
        states=[round(k*.9),k//2,round(k*.1)]
        score=proxy_score(k,states)
        p=prepared[selected]
        floor=metrics(p)["mean"]
        selected_score=math.fsum(x*y for x,y in zip(p,score))
        comparisons=[]
        for name in group:
            q=prepared[name]
            mean=metrics(q)["mean"]
            comparisons.append(dict(candidate=name,surrogate=math.fsum(x*y for x,y in zip(q,score)),mean=mean,meets_floor=mean>=floor-1e-12))
        optimum=upper_envelope(score,floor)
        opt[selected]=dict(K=k,states=states,weights=[1/3]*3,expected_degree_floor=floor,candidate_score=selected_score,
                           relaxed_optimum=optimum,absolute_gap=optimum-selected_score,candidate_comparisons=comparisons,
                           coverage_probability_upper_bound=(1-floor/k)**(432 if k==288 else 204))
        for d in range(1,k+1):
            sensitivity.append(dict(layer="LOCAL" if k==288 else "GLOBAL",K=k,degree=d,weight_for_R1=score[d],
                                    shift_1pp_from_d2_delta_score=.01*(score[d]-score[2]),shift_1pp_from_d2_delta_mean=.01*(d-2)))
    for x in ("WITHDRAWN_G2a_0P02", "WITHDRAWN_G2b_0P02", "UNDOCUMENTED_EARLY_VARIANTS"):
        summary.append(dict(candidate=x,status="NOT_VERIFIED_EXACT_PMF"))
    csv_out("DISTRIBUTION_ANALYSIS.csv",detail)
    csv_out("DISTRIBUTION_SUMMARY.csv",summary)
    csv_out("RESIDUAL_DEGREE_ANALYSIS.csv",residual)
    csv_out("COVERAGE_MODEL.csv",cover)
    csv_out("PROXY_SENSITIVITY.csv",sensitivity)
    json_out("PROXY_OPTIMA.json",opt)
    # Validate against exact small hypergeometric enumeration.
    for k in range(2,12):
        for u in range(k+1):
            for d,(a,b) in enumerate(residual_kernel(k,u)):
                def reference(j):
                    if j>u or not 0<=d-j<=k-u:return 0.
                    return math.comb(u,j)*math.comb(k-u,d-j)/math.comb(k,d)
                require(abs(a-reference(0))<1e-12 and abs(b-reference(1))<1e-12,"hypergeometric self-check")
    finish_sources("DISTRIBUTION")

if __name__=="__main__":
    main()
