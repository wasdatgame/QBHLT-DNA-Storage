"""Full selected-encoding coverage analysis, independent from any decoder."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
import math

import numpy as np
from evidence import *
from distribution import residual_kernel

G1RUN=GLOBAL/"g1_tuning/r2/main"
S7ENC=GLOBAL/"g2_s7_prelaunch_v1"
DESIGN=GLOBAL/"g2_design_score_2026_11_24_v2"
NOTE3=PROJECT/"note03_freeze/cond2"
EARLY=PROJECT/"encoding/50%_qblt_encoded_96_0.025_0.1_0.01_0.001_random_random"
COMPLETE_SIZES={}
MISSING=[]

def add(job, scope, arm, key, local, glob, path, expected=None):
    job.append((scope,arm,key,local,glob,Path(path),expected))

def collect():
    jobs=[]
    ix=load(S8/"ENCODING_INDEX.json","all selected confirm encodings")
    require(len(ix["receipts"])==2048,"S8 encoding roster")
    seen=set()
    for ref in ix["receipts"]:
        j=load(ref["path"],"selected S8 encoding receipt",ref["sha256"])
        key=j["job"]["key"]
        require(key not in seen,"S8 duplicate pair"); seen.add(key)
        for a in ["G0","G2a"]:
            o=j["observations"][a]
            if o["status"]=="COMPLETE":
                h=o["H"];add(jobs,"S8",a,key,"RB1",a,h["path"],h["sha256"])
            else:
                MISSING.append(dict(scope="S8",arm=a,key=key,status="FROZEN_ENCODING_FAILURE"))
    ix=load(S7ENC/"G2A_ENCODING_INDEX.json","all selected §7 encodings")
    require(len(ix["receipts"])==2046,"S7 complete encoding count")
    seen=set()
    for ref in ix["receipts"]:
        j=load(ref["path"],"selected S7 encoding receipt",ref["sha256"])
        o=j["observations"];key=o["key"]
        require(key not in seen,"S7 duplicate pair"); seen.add(key)
        for a,field in [("G0","G0_H"),("G2a","H")]:
            h=o[field];add(jobs,"S7",a,key,"RB1",a,h["path"],h["sha256"])
    for r in ix["confirmed_failures"]:
        for a in ["G0","G2a"]:
            MISSING.append(dict(scope="S7",arm=a,key=f"r{r['r']:02}_{r['prefix']}",status="FROZEN_ENCODING_FAILURE"))
    for batch in sorted((G1RUN/"encoding_batches").glob("*.json")):
        b=load(batch,"selected G1 encoding batch")
        require(b["status"]=="COMPLETE","uncommitted G1 batch")
        for log,sha in b["records"].items():
            j=load(log,"selected G1 encoder receipt",sha)
            ls=Path(log).parent.parent
            arm=ls.parents[1].name
            local="RB1" if arm.startswith("RB1") else "RSD"
            hs=[(name,digest) for name,digest in j["output_hashes"].items() if name.startswith("H_")]
            require(len(hs)==1 and j["status"]=="COMPLETE","G1 H reference shape")
            name,digest=hs[0]
            add(jobs,"G1_TUNING",arm,ls.parent.name+"/"+ls.name,local,"GLOBAL_G1",ls/name,digest)
    for a in ["A","B"]:
        directory=OMEGA/"v1_baseline"/"units"/"encode"/a
        for file in sorted(directory.glob("r[0-9][0-9]/*/COMPLETE.json")):
            j=load(file,"selected historical baseline encoding receipt")
            fs=[v for v in j["persistent"] if v["path"].startswith("H_")]
            require(len(fs)==1 and j["status"]=="COMPLETE","RSD baseline H roster")
            h=fs[0];add(jobs,"BASELINE",a,file.parent.parent.name+"/"+file.parent.name,"RSD","G0",file.parent/h["path"],h["sha256"])
    for h in sorted(EARLY.glob("*/H_*.txt")):
        add(jobs,"EARLY_POOL","shipped",h.parent.name,"RSD","G0",h)
    for grid,local in (("baseline","RSD"),("G1","LOCAL_G1"),("G2","LOCAL_G2")):
        for arm in ("A","B","C"):
            parent=NOTE3/"runs"/grid/arm
            for h in sorted(parent.glob("Q/*/H_*.txt")):
                add(jobs,"NOTE03_Q_"+grid,arm,h.parent.name,local,"G0",h)
    for item in rows(DESIGN/"ENCODING_STAGING_MANIFEST.csv","design preflight bindings"):
        path=Path(item["staged"])
        if path.name.startswith("H_"):
            add(jobs,"G2_DESIGN",item["arm"],item["r"]+"/"+item["prefix"],"RB1",item["arm"],path,item["sha256"])
    keys=[j[:3] for j in jobs]
    require(len(keys)==len(set(keys)),"duplicate realized H graph key")
    return jobs

LAYERS=("LOCAL_A","LOCAL_T","LOCAL_C","GLOBAL","COMBINED")
BOUNDS=((1,432,0,288),(433,864,288,576),(865,1296,576,864),(1297,1500,0,864),(1,1500,0,864))

def analyse(job):
    scope,arm,key,local,glob,path,expected=job
    blob=read(path,"selected H coordinate matrix",expected)
    coords=np.fromstring(blob.decode("ascii"),dtype=np.int32,sep=" ").reshape(-1,2)
    coords=coords[coords[:,1]<=864]
    er=coords[:,0];ec=coords[:,1]-1
    require(er.min()>=1 and er.max()<=1500 and ec.min()>=0,f"invalid coordinates {path}")
    pairs=er.astype(np.int64)*864+ec
    require(len(pairs)==np.unique(pairs).size,f"duplicate source-coordinate edge {path}")
    degree=np.bincount(er,minlength=1501)
    require(np.all(degree[1:] > 0),f"empty H row {path}")
    output=[]
    for layer,(i,j,c1,c2) in zip(LAYERS,BOUNDS):
        co=ec[(er>=i)&(er<=j)]
        require(co.min()>=c1 and co.max()<c2,f"cross-block local coordinate {path}")
        col=np.bincount(co-c1,minlength=c2-c1)
        rd=degree[i:j+1]
        k=c2-c1
        p0=float(np.prod(1-rd/k)) if layer!="COMBINED" else None
        output.append((layer,np.bincount(col).tolist(),np.bincount(rd).tolist(),int(col.min()),p0,col))
    return scope,arm,key,local,glob,path,output

def summary_metrics(cnt):
    n=sum(cnt.values())
    sum1=sum(d*f for d,f in cnt.items())
    sum2=sum(d*d*f for d,f in cnt.items())
    return dict(mean=sum1/n,sd_pop=math.sqrt(max(0,sum2/n-(sum1/n)**2)),p_zero=cnt[0]/n,
                p_one=cnt[1]/n,min=min(d for d,f in cnt.items() if f),max=max(d for d,f in cnt.items() if f))

def main():
    start=perf_counter()
    jobs=collect()
    groups={}
    by_graph=[]
    positions=[]
    vectors=np.empty((len(jobs),2,864),dtype=np.uint16)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for n,(scope,arm,key,local,glob,path,z) in enumerate(pool.map(analyse,jobs)):
            local_counts=np.concatenate([block[-1] for block in z[:3]])
            global_counts=z[3][-1]
            require(np.array_equal(local_counts+global_counts,z[4][-1]),"local/global column sums do not match whole H")
            vectors[n,0]=local_counts
            vectors[n,1]=global_counts
            positions.append(dict(offset=n,scope=scope,arm=arm,graph_key=key,H_path=path.as_posix()))
            for layer,hits,degrees,minimum,p0,col in z:
                k=(scope,arm,layer,local,glob)
                if k not in groups:
                    groups[k]=dict(n=0,hit=Counter(),degree=Counter(),minimum=Counter(),p0_sum=0.)
                a=groups[k]
                a["n"]+=1
                a["hit"].update({d:c for d,c in enumerate(hits) if c})
                a["degree"].update({d:c for d,c in enumerate(degrees) if c})
                a["minimum"][minimum]+=1
                a["p0_sum"]+=0 if p0 is None else p0
                by_graph.append(dict(scope=scope,arm=arm,graph_key=key,layer=layer,source=path.as_posix(),
                                     symbols=sum(hits),equations=sum(degrees),total_edges=sum(d*c for d,c in enumerate(hits)),
                                     zero_symbols=hits[0],min_hits=minimum,max_hits=len(hits)-1,
                                     predicted_p_zero_conditioned_on_degrees=p0 if p0 is not None else ""))
    agg=[]; hist=[]; real_res=[]
    nominal={}
    for v in rows(TABLES/"DISTRIBUTION_ANALYSIS.csv","Phase 2 computed PMF reference"):
        nominal.setdefault(v["candidate"],[]).append(float(v["effective_cdf_increment"]))
    for (scope,arm,layer,local,glob),a in sorted(groups.items()):
        hh=a["hit"]; dd=a["degree"]; metrics=summary_metrics(hh)
        m=sum(d*c for d,c in dd.items()); nrows=sum(dd.values())
        name=local if layer.startswith("LOCAL") else glob if layer=="GLOBAL" else None
        tv=js=pred=mean_deg=emp_ripple=''
        prefix=dict(scope=scope,arm=arm,layer=layer,nominal_candidate=name or "",graphs=a["n"])
        if name is not None:
            p=nominal[name]; weight=[dd[d]/nrows for d in range(len(p))]
            target_k=len(p)-1
            tv=sum(abs(x-y) for x,y in zip(weight,p))/2
            def entropy(prob):return -sum(x*math.log2(x) for x in prob if x>0)
            js=max(0.,entropy([(u+v)/2 for u,v in zip(p,weight)])-(entropy(p)+entropy(weight))/2)
            mean_deg=sum(d*q for d,q in enumerate(p))
            pred=(1-mean_deg/target_k)**(nrows/a["n"])
            for u in sorted({round(target_k*.9),target_k//2,round(target_k*.1),*([738] if target_k==864 else [])}):
                kernel=residual_kernel(target_k,u)
                for source,v in (("ACCEPTED_H_DEGREES",weight),("NOMINAL_CDF",p)):
                    q0=sum(w*q[0] for w,q in zip(v,kernel));q1=sum(w*q[1] for w,q in zip(v,kernel))
                    real_res.append(prefix|dict(degree_source=source,K=target_k,unknown_symbols=u,P_R0=q0,P_R1=q1,P_R_ge2=1-q0-q1,
                                               E_R0=(nrows/a["n"])*q0,E_R1=(nrows/a["n"])*q1,E_R_ge2=(nrows/a["n"])*(1-q0-q1)))
        agg.append(prefix|dict(symbol_observations=sum(hh.values()),equations=nrows,mean_symbol_hits=metrics["mean"],
                               sd_symbol_hits=metrics["sd_pop"],minimum_symbol_hits=metrics["min"],maximum_symbol_hits=metrics["max"],
                               zero_symbol_observations=hh[0],p_uncovered=metrics["p_zero"],p_exactly_one=metrics["p_one"],
                               coverage=1-metrics["p_zero"],graphs_with_zero_minimum=a["minimum"][0],
                               empirical_equation_mean_degree=m/nrows,nominal_mean_degree=mean_deg,
                               p_degree_1=dd[1]/nrows,p_degree_2=dd[2]/nrows,p_degree_gt10=sum(c for d,c in dd.items() if d>10)/nrows,
                               edge_fraction_from_degree_gt10=sum(d*c for d,c in dd.items() if d>10)/m,
                               edge_fraction_from_degree_gt64=sum(d*c for d,c in dd.items() if d>64)/m,
                               TVD_accepted_vs_nominal=tv,JSD_bits_accepted_vs_nominal=js,nominal_iid_P_uncovered=pred,
                               degree_conditioned_uniform_P_uncovered=a["p0_sum"]/a["n"] if name else ""))
        for label,dist in (("symbol_hits",hh),("accepted_degree",dd),("graph_minimum_hits",a["minimum"])):
            for d,f in sorted(dist.items()):
                hist.append(prefix|dict(metric=label,value=d,count=f))
    rows_count=Counter((scope,arm) for scope,arm,*_ in jobs)
    for expected,group in [(2044,"S8"),(2046,"S7"),(2048,"G1_TUNING"),(2046,"BASELINE"),(192,"G2_DESIGN")]:
        counts=[n for (name,_),n in rows_count.items() if name==group]
        require(counts and all(n==expected for n in counts),f"H count {group}: {counts}")
    csv_out("COVERAGE_ANALYSIS.csv",agg)
    csv_out("COVERAGE_HISTOGRAMS.csv",hist)
    csv_out("COVERAGE_BY_GRAPH.csv",by_graph)
    csv_out("COVERAGE_SYMBOL_INDEX.csv",positions)
    np.savez_compressed(TABLES/"COVERAGE_SYMBOL_DEGREES.npz",degree_counts=vectors)
    csv_out("COVERAGE_MISSING_ENCODING.csv",MISSING)
    csv_out("RESIDUAL_FROM_ACCEPTED_DEGREES.csv",real_res)
    csv_out("NOTE03_ACCEPTANCE_COMPARISON.csv",rows(NOTE3/"nominal_realized_d1.csv","historical attempt/constraint/selected comparison"))
    json_out("COVERAGE_SCOPE.json",dict(total_graph_instances=len(jobs),sets={scope+"/"+arm:n for (scope,arm),n in rows_count.items()},
                                      elapsed_seconds=round(perf_counter()-start,3),numpy_version=np.__version__))
    finish_sources("COVERAGE")

if __name__=="__main__":
    main()
