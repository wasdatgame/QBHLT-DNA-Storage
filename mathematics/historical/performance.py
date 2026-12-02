"""Paired descriptive statistics on stored Tau and receipt-bound result tables."""
from collections import Counter,defaultdict
from fractions import Fraction
import itertools
import math
import statistics

from evidence import *

G1RUN=GLOBAL/"g1_tuning/r2/main/analysis"
OLD=GLOBAL/"derived_baseline_2048"
DES=GLOBAL/"g2_design_score_2026_11_24_v2"
RES=GLOBAL/"g2_reserved_read_v1"

def key(r):
    barcode=by_file(r)
    return int(r.get("r",r.get("family"))),r["prefix"],barcode,int(r.get("t",r.get("trial")))

def file_tau(path, role):
    output={}
    for row in rows(path,role):
        k=key(row)
        require(k[1]==k[2][:3] and k not in output,f"tau key duplicate or invalid: {k}")
        output[k]=tau(row["tau"])
    return output

def archive_s8():
    """Only H15 Stage 1/fallback/ceiling tables; no channel, sampling or decoder."""
    data={}
    h=15; phase="H15"
    roster_by_arm={}
    bad_pairs={(28,"TGA"),(39,"CGT"),(45,"CTC"),(59,"GAG")}
    ix = load(S8/"live_state/INDEPENDENT_REVIEW_INDEX.json","verify S8 final state and receipt index")
    approve=load(S8/"CONFIRM_PRODUCTION_FREEZE.json","frozen S8 inputs",
                 "a0637b219e920c456df518cacbf9cf346972d784e0396259aca40785db74dc61")
    for arm in ("G0","G2a"):
        result={}
        gates={}
        root=S8/"live_state/tasks"/phase/arm
        base=S8/"m"/phase/arm
        tasks=sorted(root.glob("r[0-9][0-9]_t[0-9][0-9]"))
        require(len(tasks)==832,f"wrong number of S8 tasks {arm}")
        prefixes=set()
        for fp in tasks:
            cell=fp.name
            family,trial=int(cell[1:3]),int(cell[5:])
            receipts=list(fp.glob("a*/COMMITTED.json"))
            require(len(receipts)==1,f"duplicate or absent completed Cell {fp}")
            anc=load(S8/"live_state/anchors"/phase/(arm+"_"+cell+".json"),"verify S8 completed Cell anchor")
            d=load(receipts[0],"verify S8 completed Cell receipt",anc["sha256"])
            require(d["key"]==arm+"/"+cell and d["h"]==15,f"S8 receipt key {cell}")
            local_path="local/decode_results_all.csv"
            fallback_path="fallback/fallback_per_trial.csv"
            local={}
            for row in rows(base/cell/local_path,"S8 Stage1 table",d["files"][local_path]):
                b,p=row["barcode"],row["prefix"]
                require(b[:3]==p and b[-1] in "ATC" and b not in local and (family,p) not in bad_pairs and
                        row["sampling_number"]=="5000" and row["trial"]=="1" and row["success"] in ("0","1"),
                        f"invalid S8 local {arm}/{cell}/{b}")
                local[b]=row["success"]=="1"
            observed={b[:3] for b in local}
            prefixes.update(observed)
            require(set(local)=={p+s for p in observed for s in "ATC"},f"S8 local barcode roster {arm}/{cell}")
            bad={p for j,p in bad_pairs if j==family}
            require(len(observed)==32-len(bad),f"S8 local prefix roster {cell}")
            fallback={b:{} for b,value in local.items() if not value}
            for row in rows(base/cell/fallback_path,"S8 Stage2 result table",d["files"][fallback_path]):
                b=row["barcode"]
                H=int(row["folder_rsn"])
                require(b in fallback and H not in fallback[b] and 1000<=H<=15000 and H%1000==0 and
                        row["fallback_success"] in ("0","1") and row["trial"]=="1",f"S8 checkpoint mismatch {arm}/{cell}/{b}/{H}")
                fallback[b][H]=row["fallback_success"]=="1"
            for b,signal in local.items():
                if signal:
                    result[family,b[:3],b,trial]=0
                else:
                    require(len(fallback[b])==15,f"S8 incomplete checkpoints {cell}/{b}")
                    result[family,b[:3],b,trial]=next((H//1000 for H in sorted(fallback[b]) if fallback[b][H]),16)
            for p in bad:
                for s in "ATC":result[family,p,p+s,trial]=16
            if trial==1:
                ceiling_path="ceiling/ceiling.csv"
                c={}
                for row in rows(base/cell/ceiling_path,"S8 trial 1 ceiling table",d["files"][ceiling_path]):
                    b=row["file"]
                    require(row["prefix"]==b[:3] and b in local and b not in c and row["BP_possible"] in ("0","1"),"S8 ceiling graph")
                    c[b]=int(row["BP_possible"])
                require(set(c)==set(local),f"wrong ceiling graph roster {cell}")
                gates.update({(family,b):z for b,z in c.items()})
        expected={(f,p,p+letter,t) for f in range(1,65) for p in prefixes for letter in "ATC" for t in range(1,14)}
        require(len(prefixes)==32 and len(expected)==79872 and set(result)==expected,"wrong S8 logical roster")
        require(sum(gates.values())==6132,"S8 structural ceiling mismatch")
        require(all(v==16 or gates.get((k[0],k[2]))==1 for k,v in result.items()),"finite tau with ceiling loss")
        data[arm]=result
    require(set(data["G0"])==set(data["G2a"]),"S8 unpaired")
    return data

def section7():
    t=S7/"section7_final_independent_audit_01/G2_S7_TAU_G0_G2a_claude.csv"
    a,b={},{}
    for row in rows(t,"independent S7 full Tau",
                    "d9c15533af21f8e0724bc7d845647c09cc6b6232d2acd698723dbbb14b840a83"):
        k=key(row)
        require(k not in a and k[2][:3]==k[1],"S7 duplicate/bad key")
        a[k]=tau(row["tau_G0"]); b[k]=tau(row["tau_G2a"])
    require(len(a)==79872,"S7 roster")
    return dict(G0=a,G2a=b)

def populations():
    contexts={"S7":section7(),"S8":archive_s8()}
    contexts["BASELINE_A_TO_B"]={name:file_tau(OLD/("RSD_"+name[-1]+"_TAU.csv"),"historical full-roster policy comparison") for name in ("RSD_A","RSD_B")}
    for l in ("RSD","RB1"):
        base=OLD/(l+"_B_TAU.csv")
        g1=G1RUN/(l+"_G1_B")/"TAU.csv"
        contexts["G1_"+l]={"G0":file_tau(base,"G1 all-roster reference"),
                           "G1":file_tau(g1,"frozen observed G1 Tau")}
    designs=defaultdict(dict)
    for row in rows(DES/"ALL_ARM_TAU_1728.csv","design full Tau by arm"):
        k=key(row);arm=row["arm"]
        require(k not in designs[arm],"design Tau duplicate")
        designs[arm][k]=tau(row["tau"])
    contexts["DESIGN_G2a"]={"G0":designs["G0"],"G2a":designs["G2a"]}
    contexts["DESIGN_G2b"]={"G0":designs["G0"],"G2b":designs["G2b"]}
    contexts["RESERVED"]={a:file_tau(RES/(a+"_TAU_288.csv"),"reserved full Tau by arm") for a in ("G0","G2a")}
    return contexts

def expect(t,h):
    return 5000+1000*min(t,h)

def q(values,p):
    return values[max(0,math.ceil(p*len(values))-1)]

def label(t):return "INF" if t==16 else t

def histogram_metric(xx, grid):
    n=len(xx)
    counts=Counter(xx)
    totals=[sum(v for t,v in counts.items() if t<=k) for k in range(16)]
    h=next((k for k in range(16) if totals[k]*10>=n*9),None)
    ordered=sorted(xx);finite=[t for t in ordered if t<16]
    capped=[expect(t,grid) for t in xx]
    row=dict(units=n,INF_H15=counts[16],P_H15=totals[15]/n,stage1_success=counts[0],
             H090=1000*h if h is not None else "UNREACHED",
             E_at_H090=float(Fraction(sum(expect(x,h) for x in xx),n)) if h is not None else "",
             H_for_capped_variance=1000*grid,capped_mean_read=statistics.fmean(capped),
             capped_variance_read2=statistics.pvariance(capped),capped_sd_read=statistics.pstdev(capped))
    for pp in (.25,.50,.75,.90,.95,.99,.999):
        row["Q"+str(pp)+"_tau_grid"]=label(q(ordered,pp))
        row["Q"+str(pp)+"_finite_tau_grid"]=q(finite,pp) if finite else ""
    return row,totals,counts

def comp(xx,yy):
    n=len(xx); require(n==len(yy),"bad pairing length")
    dd=[expect(b,15)-expect(a,15) for a,b in zip(xx,yy)]
    c=Counter((a,b) for a,b in zip(xx,yy))
    faster=sum(n0 for (a,b),n0 in c.items() if b<a)
    slower=sum(n0 for (a,b),n0 in c.items() if b>a)
    d=dict(paired_n=n,faster=faster,same=n-faster-slower,slower=slower,
           faster_fraction=faster/n,same_fraction=(n-faster-slower)/n,slower_fraction=slower/n,
           slower_both_finite=sum(n0 for (a,b),n0 in c.items() if a<b<16),
           faster_both_finite=sum(n0 for (a,b),n0 in c.items() if b<a<16),
           reference_only=sum(n0 for (a,b),n0 in c.items() if a<16 and b==16),
           candidate_only=sum(n0 for (a,b),n0 in c.items() if b<16 and a==16),
           both_unrecovered=c[16,16],both_recovered=sum(n0 for (a,b),n0 in c.items() if max(a,b)<16),
           delta_H15=statistics.fmean(dd),sd_paired_delta_H15=statistics.pstdev(dd))
    return d,c

def decomp_by_factors(keys,a,b,context):
    # Orthogonal SS decomposition of a balanced full family x barcode x trial table.
    n=len(keys)
    ds=[expect(b[k],15)-expect(a[k],15) for k in keys]
    origin=sum(ds)**2/n
    total=sum(x*x for x in ds)-origin
    factors={"family":lambda z:z[0],"barcode":lambda z:z[2],"trial":lambda z:z[3]}
    components={}
    for sz in range(1,4):
        for combo in itertools.combinations(factors,sz):
            tags=[tuple(factors[v](k) for v in combo) for k in keys]
            sums=Counter()
            for tag,d in zip(tags,ds): sums[tag]+=d
            require(n%len(sums)==0,"unbalanced factors")
            repeats=n//len(sums)
            raw=sum(s*s/repeats for s in sums.values())-origin
            sub=sum(value for fields,value in components.items() if set(fields)<set(combo))
            components[combo]=max(0.,raw-sub)
    require(abs(sum(components.values())-total)<max(1e-6,total*1e-12),"SS reconciliation")
    return [dict(context=context, factor=" * ".join(c), SS_read2=v, fraction_of_total_SS=v/total,
                 MS_per_unit_read2=v/n, N=n,
                 interpretation="balanced fixed-factor descriptive decomposition of matched H15 capped cost; triple includes unsplit residual")
            for c,v in components.items()]

def inspect_boot(path,area,official):
    rr=rows(path,f"{area} frozen bootstrap replicates")
    require(len(rr)==10000 and sorted(int(r["replicate"]) for r in rr)==list(range(1,10001)),"bootstrap replicate roster")
    x=sorted(float(r["delta"]) for r in rr if r["delta"] not in ("INF","-INF","INDETERMINATE",""))
    m=official["bootstrap"]
    lo=q(x,.025);hi=q(x,.975)
    require(len(x)==10000 and abs(lo-m["nearest_rank_95_lower"]["read"])<1e-9 and abs(hi-m["nearest_rank_95_upper"]["read"])<1e-9,
            f"bootstrap endpoints of {area}")
    return dict(context=area,replicates=len(rr),finite=len(x),mean=statistics.fmean(x),median=statistics.median(x),SD_pop=statistics.pstdev(x),
                lower95=lo,upper95=hi,negative=sum(v<0 for v in x),zero=sum(v==0 for v in x),positive=sum(v>0 for v in x))

def main():
    contexts=populations()
    main_metrics=[]; transitions=[]; curves=[]; tails=[]; head=[]; groups=[]; anova=[]; decomp=[]; boots=[]; s8_pairs=[]
    for context,d in contexts.items():
        base="RSD_A" if context=="BASELINE_A_TO_B" else "G0"
        other=next(iter(set(d)-{base}))
        a,b=d[base],d[other]
        n=len(a);keys=sorted(a)
        require(set(a)==set(b),f"unmatched {context}")
        require(n=={"S7":79872,"S8":79872,"G1_RSD":79872,"G1_RB1":79872,"BASELINE_A_TO_B":79872,"DESIGN_G2a":576,"DESIGN_G2b":576,"RESERVED":288}[context],"wrong roster size")
        xa,xb=[a[k] for k in keys],[b[k] for k in keys]
        official={}
        if context in ("S7","S8"):
            origin=S7 if context=="S7" else S8
            official=load(origin/"live_state/ANALYSIS.json",f"{context} immutable official analysis")
            boots.append(inspect_boot(origin/"independent_review_01/BOOTSTRAP_REPLICATES.csv",context,official))
            anova.extend(decomp_by_factors(keys,a,b,context))
        cross,c=comp(xa,xb)
        head.append(dict(context=context,base=base,candidate=other,**cross))
        for (x,y),count in sorted(c.items()):
            transitions.append(dict(context=context,base=base,candidate=other,tau_base=label(x),tau_candidate=label(y),count=count))
        for k,x,y in zip(keys,xa,xb):
            family,prefix,file,trial=k
            if x==16 or y==16:
                tails.append(dict(context=context,base=base,candidate=other,family=family,prefix=prefix,barcode=file,trial=trial,
                                  tau_base=label(x),tau_candidate=label(y),
                                  outcome="BOTH_INF" if x==y else "BASE_ONLY" if y==16 else "CANDIDATE_ONLY"))
            if context=="S8":
                s8_pairs.append(dict(family=family,prefix=prefix,barcode=file,trial=trial,tau_G0=label(x),tau_G2a=label(y)))
        arm_stats={}
        E={}
        for arm,z in d.items():
            xs=[z[k] for k in keys]
            m,cnt,hist=histogram_metric(xs,15)
            main_metrics.append(dict(context=context,arm=arm,**m))
            arm_stats[arm]=m
            E[arm]={i:Fraction(sum(expect(x,i) for x in xs),n) for i in range(16)}
            for i,count in enumerate(cnt):
                curves.append(dict(context=context,arm=arm,H=1000*i,units=n,recovered=count,P=count/n,E_read=float(E[arm][i]),first_recovery_count=hist[i],
                                   E_numerator=E[arm][i].numerator,E_denominator=E[arm][i].denominator))
            if official:
                ov=official["arms"][arm];ratio=ov["E_read"]
                require(m["H090"]==ov["H090"] and m["INF_H15"]==ov["INF_units"] and
                        E[arm][m["H090"]//1000]==Fraction(ratio["numerator"],ratio["denominator"]),f"{context}/{arm} official τ mismatch")
                require([z["recovered"] for z in official["recovery_curves"][arm]]==cnt,f"{context}/{arm} exact curve mismatch")
        h0=arm_stats[base]["H090"];h1=arm_stats[other]["H090"]
        if all(isinstance(h,int) for h in (h0,h1)):
            h0,h1=h0//1000,h1//1000
            e0,e1=E[base],E[other]
            for common in sorted({h0,h1}):
                common_effect=e1[common]-e0[common]
                boundary=(e1[h1]-e1[common])-(e0[h0]-e0[common])
                total=e1[h1]-e0[h0]
                require(common_effect+boundary==total,"boundary exact arithmetic")
                decomp.append(dict(context=context,base=base,candidate=other,H090_base=h0*1000,H090_candidate=h1*1000,H_common=common*1000,
                                   same_H_effect=float(common_effect),boundary_effect=float(boundary),delta_at_arm_H090=float(total),
                                   same_H_exact=str(common_effect),boundary_exact=str(boundary),delta_exact=str(total)))
        for attr,fn in (("family",lambda k:k[0]),("prefix",lambda k:k[1]),("barcode",lambda k:k[2]),
                        ("local_file_slot",lambda k:k[2][-1]),("trial",lambda k:k[3])):
            bins=defaultdict(list)
            for k in keys:bins[fn(k)].append(k)
            for val,group in sorted(bins.items()):
                pair1=[a[k] for k in group];pair2=[b[k] for k in group]
                info,_=comp(pair1,pair2)
                for arm,xx in ((base,pair1),(other,pair2)):
                    stats,cc,_=histogram_metric(xx,15)
                    groups.append(dict(context=context,grouping=attr,level=val,arm=arm,**stats,
                                       fixed_E_H6000=statistics.fmean(expect(t,6) for t in xx),
                                       fixed_E_H7000=statistics.fmean(expect(t,7) for t in xx),
                                       **{f"P_H{j*1000}":cc[j]/len(xx) for j in (0,5,6,7,10,15)},**info))
    csv_out("STATISTICAL_SUMMARY.csv",main_metrics)
    csv_out("PAIRED_OUTCOMES.csv",head)
    csv_out("TAU_TRANSITIONS.csv",transitions)
    csv_out("RECOVERY_AND_COST_CURVES.csv",curves)
    csv_out("H090_DECOMPOSITION.csv",decomp)
    csv_out("STRATIFIED_METRICS.csv",groups)
    csv_out("VARIANCE_DECOMPOSITION.csv",anova)
    csv_out("BOOTSTRAP_DESCRIPTIVES.csv",boots)
    csv_out("TAIL_CASES.csv",tails)
    csv_out("S8_DERIVED_PAIRED_TAU.csv",s8_pairs)
    finish_sources("STATISTICS")

if __name__=="__main__":
    main()
