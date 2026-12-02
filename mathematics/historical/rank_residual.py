"""Rank and degree-one closure on recorded accepted equations, with no simulation."""
from collections import Counter, defaultdict, deque
from functools import lru_cache
import hashlib
import lzma
import tarfile
from evidence import *

RANK=GLOBAL/"posthoc_rank_peeling_288"
TRACE=GLOBAL/"posthoc_stage2_trace_288"
TRACE2=GLOBAL/"posthoc_stage2_trace_g2_design_v1_2"
DES=GLOBAL/"g2_design_score_2026_11_24_v2"
OFFSET={b:i*288 for i,b in enumerate("ATC")}
DNA=str.maketrans({"A":"00","C":"01","G":"10","T":"11"})
ALGEBRA=[]

@lru_cache(maxsize=64)
def h(path, expected=None):
    return h_masks(read(path,"source H map for rank/closure",expected))

@lru_cache(maxsize=64)
def strings(path,role,expected=None):
    return decoded(read(path,role,expected)).splitlines()

def to_rhs(seq):
    x=seq[20:200].upper().translate(DNA)
    require(len(x)==360 and set(x)<=set("01"),"invalid accepted oligo payload")
    return int(x[::-1],2)

def bits(x):
    while x:
        b=x&-x
        yield b.bit_length()-1
        x^=b

def closure(masks,right=None):
    pending=list(masks)
    values=None if right is None else list(right)
    rows=defaultdict(list)
    queue=deque(i for i,d in enumerate(pending) if d.bit_count()==1)
    ripple_initial=len(queue)
    ripple_initial_symbols=len(set(pending[j] for j in queue))
    for j,x in enumerate(pending):
        for i in bits(x):rows[i].append(j)
    recovered={}
    known=0
    inconsistent=0
    while queue:
        j=queue.popleft()
        mask=pending[j]
        if mask.bit_count()!=1:continue
        idx=mask.bit_length()-1
        v=0 if values is None else values[j]
        known|=mask
        recovered[idx]=v
        for i in rows[idx]:
            if pending[i]&mask:
                pending[i]^=mask
                if values is not None:values[i]^=v
                if pending[i].bit_count()==1:queue.append(i)
                if pending[i]==0 and values is not None and values[i]!=0:inconsistent+=1
    return known,recovered,pending,ripple_initial,ripple_initial_symbols,inconsistent

def rref(masks,right=None):
    piv={}
    rr=right is not None
    inconsist=0
    for j,m in enumerate(masks):
        value=right[j] if rr else 0
        while m:
            i=m.bit_length()-1
            if i not in piv:
                piv[i]=(m,value);break
            p,r=piv[i]
            m^=p;value^=r
        if m==0 and value:inconsist+=1
    for i in sorted(piv):
        p,r=piv[i]
        for j in range(i+1,max(piv,default=i)+1):
            if j in piv:
                m,value=piv[j]
                if (m>>i)&1:piv[j]=(m^p,value^r)
    ident={i:v for i,(p,v) in piv.items() if p.bit_count()==1} if not inconsist else {}
    return len(piv),ident,inconsist

def case(masks,right,K,target,truth=None):
    known,vals,remaining,ripple,ripple_vars,inconsistent=closure(masks,right)
    rank,ids,ge_bad=rref(masks,right)
    residue=Counter(x.bit_count() for x in remaining)
    covered=0
    for x in remaining:covered|=x
    if truth is not None:
        wrong_peel=sum(vals[j]!=truth[j-target.start] for j in target if j in vals)
        wrong_ge=sum(ids[j]!=truth[j-target.start] for j in target if j in ids)
    else:wrong_ge=wrong_peel=""
    code=lambda arr:json.dumps(dict(sorted(arr.items())),separators=(",",":"))
    return dict(equations=len(masks),K=K,rank=rank,rank_deficit=K-rank,
                ge_determined_all=len(ids),ge_determined_target=sum(j in ids for j in target),ge_wrong_target=wrong_ge,
                ge_inconsistent_rows=ge_bad,peeled_all=known.bit_count(),peeled_target=sum(j in vals for j in target),
                peel_wrong_target=wrong_peel,peeling_inconsistent=inconsistent,
                initial_degree1_rows=ripple,initial_distinct_ripple_symbols=ripple_vars,terminal_degree1_rows=residue[1],
                terminal_nonzero_rows=sum(v for k,v in residue.items() if k>0),
                terminal_unpeeled_symbols=K-known.bit_count(),terminal_uncovered_unknown=K-known.bit_count()-covered.bit_count(),
                terminal_residual_degree_count=code(residue),terminal_covered_unpeeled=covered.bit_count(),
                terminal_residual_rank=rank-known.bit_count())

def stage1(binding, ref):
    edges=h(binding["h"])
    source=strings(binding["source"],"Stage1 true source for RHS check")
    oligos=strings(binding["oligos"],"Stage1 mapping oligo -> H row")
    c=strings(binding["consensus"],"Stage1 accepted CRC consensus")
    require(len(oligos)==1500 and len(source)==288,"Stage1 mapping roster")
    seen=Counter(oligos)
    lookup={s:i for i,s in enumerate(oligos,1) if seen[s]==1}
    offset=OFFSET[binding["barcode"][-1]]
    admitted={}
    unmatched=duplicate=0
    for s in c:
        idx=lookup.get(s.upper())
        if idx is None:unmatched+=1;continue
        if idx in admitted:duplicate+=1;continue
        admitted[idx]=s
    masks=[];payload=[]
    for idx,s in admitted.items():
        m=edges[idx]>>offset
        if (m<<offset)!=edges[idx] or m>>288:unmatched+=1;continue
        masks.append(m);payload.append(to_rhs(s))
    ans=case(masks,payload,288,range(288),[int(s[::-1],2) for s in source])
    for out,col in (("equations","equations_used"),("rank","rank"),("ge_determined_target","ge_determined"),
                    ("ge_wrong_target","ge_wrong"),("peeled_target","peel_recovered"),
                    ("ge_inconsistent_rows","ge_inconsistent"),("peeling_inconsistent","peel_inconsistent")):
        if col in ref and ref[col]!="":require(ans[out]==int(ref[col]),f"Historical Stage1 mismatch {binding['barcode']} {out}: {ans[out]}/{ref[col]}")
    require(unmatched==int(ref["unmatched"]) and duplicate==int(ref["duplicate_row"]) and len(c)==int(ref["crc_pass_consensus"]),
            "Stage1 input count mismatch")
    if ref.get("six_case_status"):
        label={k:binding[k] for k in ("arm","r","prefix","barcode","t")}
        ALGEBRA.append(dict(scope="S1_REPRESENTATIVES",case_label=label,K=288,target_start=0,target_length=288,
                            coeff_hex=[format(x,"x") for x in masks],rhs_hex=[format(x,"x") for x in payload],
                            expected_rank=ans["rank"],expected_peeled_target=ans["peeled_target"]))
    return ans

def binding_key(r):return tuple(r[k] for k in ("arm","r","prefix","barcode","t"))

def recompute_stage1():
    out=[]
    for scope,bfile,rfile,n in [("S1_288_PAIRED","OBSERVATION_BINDINGS.csv","UNIT_RESULTS.csv",576),
                                ("S1_REPRESENTATIVES","SIX_CASE_BINDINGS.csv","SIX_CASE_REPRODUCTION.csv",6)]:
        bs=rows(RANK/bfile,"S1 frozen observation bindings")
        refs={binding_key(x):x for x in rows(RANK/rfile,"S1 historical proof")}
        require(len(bs)==len(refs)==n,"bad Stage1 scope")
        for b in bs:
            k=binding_key(b)
            out.append(dict(scope=scope,arm=k[0],family=k[1],prefix=k[2],barcode=k[3],trial=k[4],historical_match=True)|stage1(b,refs[k]))
    return out

def trace_number(s):return [int(x) for x in s.split()]

def selected_rows(row,masks):
    order=trace_number(row["equation_order"])
    fs=set(trace_number(row["file_rows"]));ls=set(trace_number(row["folder_rows"]))
    require(all(1<=x<=1500 for x in order) and len(set(order))==len(order) and set(order)==fs|ls,
            "Trace equation provenance mismatch")
    return order,fs,ls

def archived_trace(base,arm,r,t):
    cell=f"r{r:02}_t{t:02}"
    rpath=base/"m/H15"/arm/cell/"review"
    f=rpath/"raw.tar.xz"
    restore=load(rpath/"RESTORE_SHA256.json","authorized trace archive restoration manifest")
    record_large(f,"trace archive sampled for one selected member",restore["archive"])
    nm=cell+".csv"
    expected=restore["contents"][nm]
    with tarfile.open(f,"r|xz") as arc:
        for mem in arc:
            if mem.name==nm:
                raw=arc.extractfile(mem).read()
                require(hashlib.sha256(raw).hexdigest()==expected,"trace member hash mismatch")
                return raw,expected,f
    raise ValueError(f"Missing trace member {f}::{nm}")

def s8_refs(case_keys):
    ix=load(S8/"ENCODING_INDEX.json","S8 H/oligo provenance for failure cases")
    out={}
    for ref in ix["receipts"]:
        fname=Path(ref["path"])
        if fname.parent.name not in case_keys:continue
        j=load(fname,"S8 selected case encoding proof",ref["sha256"])
        out[j["job"]["key"].replace("_","/",1)]=j["observations"]
    return out

def stage2_targets():
    out=[]
    out_src=[]
    expect={(int(x["family"]),x["barcode"],int(x["trial"])) for x in rows(S8/"independent_review_01/G0_ONLY_RECOVERIES.csv","official S8 G0-only failure cases")}
    require(len(expect)==8,"S8 selected failure roster mismatch")
    s8=s8_refs({f"r{r:02}_{b[:3]}" for r,b,t in expect})
    S7ENC=GLOBAL/"g2_s7_prelaunch_v1"
    i7=load(S7ENC/"G2A_ENCODING_INDEX.json","§7 selected encoding receipts")
    e7=next(a for a in i7["receipts"] if Path(a["path"]).parent.name=="r56_TAC")
    b7=load(e7["path"],"§7 r56/TAC encoding receipt",e7["sha256"])["observations"]
    for base,scope,caseset in [(S7ENC,"S7",[(56,"TACC",1)]),(S8,"S8",sorted(expect))]:
        for family,file,trial in caseset:
            key=f"r{family:02}/{file[:3]}"
            for arm in ("G0","G2a"):
                if scope=="S8":
                    item=s8[key][arm]; p,q=item["H"],item["oligo"]
                else:
                    p,q=(b7["G0_H"],b7["G0_oligo"]) if arm=="G0" else (b7["H"],b7["oligo"])
                matrix=h(p["path"],p["sha256"])
                ref=strings(q["path"],"selected Stage2 oligo RHS mapping",q["sha256"])
                payload=[0]+[to_rhs(x) for x in ref]
                raw,digest,archive=archived_trace(base,arm,family,trial)
                out_src.append(dict(scope=scope,arm=arm,family=family,trial=trial,archive=archive.as_posix(),member=f"r{family:02}_t{trial:02}.csv",member_sha256=digest))
                checks=[x for x in parse_csv(raw) if x["barcode"]==file and int(x["folder_rsn"]) in (1000,7000,15000)]
                require(len(checks)==3,"missing Stage2 representative checkpoints")
                offset=OFFSET[file[-1]]
                for row in checks:
                    order,fs,ls=selected_rows(row,matrix)
                    ans=case([matrix[x] for x in order],[payload[x] for x in order],864,range(offset,offset+288))
                    require(ans["peeled_target"]==int(row["recovered_target_symbols"]) and ans["peeled_all"]==int(row["recovered_all_symbols"]) and
                            ans["peeling_inconsistent"]==int(row["inconsistent_equations"]),f"Stage2 differs {scope}/{arm}/{family}/{file}/{trial}/{row['folder_rsn']}")
                    local_rank=rref([matrix[x] for x in order if x<=1296])[0]
                    ans["local_rows_only_rank"]=local_rank
                    ans["additional_global_rank"]=ans["rank"]-local_rank
                    require(0<=ans["additional_global_rank"]<=sum(x>1296 for x in order),"global rank gain bound")
                    if row["folder_rsn"]=="15000":
                        ALGEBRA.append(dict(scope=scope,case_label=dict(arm=arm,family=family,barcode=file,trial=trial,H=15000),
                            K=864,target_start=offset,target_length=288,accepted_row_ids=order,trace_sha256=digest,
                            coeff_hex=[format(matrix[x],"x") for x in order],rhs_hex=[format(payload[x],"x") for x in order],
                            expected_rank=ans["rank"],expected_peeled_target=ans["peeled_target"]))
                    if scope=="S8" and arm=="G2a" and row["folder_rsn"]=="15000":
                        require(ans["rank"]==864 and ans["peeled_target"]<288,"G2a rank counterexample mismatch")
                    out.append(dict(scope=scope,arm=arm,family=family,barcode=file,trial=trial,H=int(row["folder_rsn"]),
                                    recorded_success=int(row["fallback_success"]),recorded_target_mismatches=int(row["target_value_mismatches"]),
                                    structural_calculation_agrees=True,trace_sha256=digest)|ans)
    return out,out_src

def hist_or_zero(c,index):return c.get(index,0)

def residual_results():
    tags=("zero","one","two","three","four_or_more")
    results=defaultdict(Counter); hist=Counter()
    for scope,base in [("G0_G1_INITIAL",TRACE),("G0_G1_DESIGN_EXPANSION",TRACE2)]:
        for a in rows(base/"CHECKPOINT_RESULTS.csv","verified Stage2 residual and coverage checkpoint table"):
            i=(scope,a["arm"],int(a["folder_rsn"]))
            v=[int(a["g_res_"+s]) for s in ("0","1","2","3","4plus")]
            require(sum(v)==int(a["n_global"]),"invalid historic global residual inventory")
            results[i].update(dict(zip(tags,v)))
            results[i].update(checkpoints=1,n_global=sum(v),target_recovered=int(a["rec_target"]),global_release=int(a["global_release"]),
                              global_target_release=int(a["target_by_global"]),fallback_recovered=int(a["fallback_success"]))
    staged=rows(DES/"ENCODING_STAGING_MANIFEST.csv","G2 design encodings and binding")
    mapping={(a["arm"],int(a["r"]),a["prefix"]):a for a in staged if Path(a["staged"]).name.startswith("H_")}
    for a in ("G0","G2a","G2b"):
        group=DES/"score_traces"/a
        for f in sorted(group.glob("r??_t01.csv")):
            r=int(f.name[1:3])
            cache={}
            hm={}
            area=f"G2_DESIGN_RECONSTRUCTED"
            for row in parse_csv(read(f,"recorded Stage2 accepted row IDs and checkpoint measurements")):
                barcode=row["barcode"];p=barcode[:3]
                if p not in hm:
                    j=mapping[a,r,p];hm[p]=h(j["staged"],j["sha256"])
                matrix=hm[p]
                order,fs,ls=selected_rows(row,matrix)
                if barcode not in cache:cache[barcode]=(fs,closure([matrix[x] for x in sorted(fs)])[0])
                f0,known=cache[barcode]
                require(f0==fs,"fixed Stage1 row identities change by checkpoint")
                g=[matrix[x] for x in order if x>1296]
                c=Counter((m&~known).bit_count() for m in g)
                v=[c[0],c[1],c[2],c[3],sum(count for k,count in c.items() if k>=4)]
                i=area,a,int(row["folder_rsn"])
                results[i].update(dict(zip(tags,v)))
                results[i].update(checkpoints=1,n_global=len(g),target_recovered=int(row["recovered_target_symbols"]),
                                  fallback_recovered=int(row["fallback_success"]))
    final=[]
    for (s,a,H),z in sorted(results.items()):
        row=dict(scope=s,arm=a,H=H,**z)
        for tag in tags:row["P_R_"+tag]=z[tag]/z["n_global"] if z["n_global"] else ""
        row["E_R1_per_checkpoint"]=z["one"]/z["checkpoints"]
        final.append(row)
    require(sum(x["checkpoints"] for x in final if x["scope"]=="G2_DESIGN_RECONSTRUCTED")==25560,"bad G2 design checkpoint roster")
    return final

def self_test():
    # Full-rank system with no degree-one row.
    data=[3,5,7]
    ans=case(data,[3,5,7],3,range(3))
    require(ans["rank"]==3 and ans["peeled_target"]==0 and ans["ge_determined_target"]==3,"full-rank stop fixture")
    deficient=case([1,6],[4,7],3,range(3))
    require(deficient["rank"]==2 and deficient["ge_determined_target"]==1 and deficient["peeled_target"]==1,"partial identifiability fixture")
    bad=case([1,1],[1,2],1,range(1))
    require(bad["ge_inconsistent_rows"] and not bad["ge_determined_target"],"augmented system contradiction fixture")

def main():
    self_test()
    s1=recompute_stage1()
    t,src=stage2_targets()
    res=residual_results()
    csv_out("STAGE1_RANK_RECOMPUTED.csv",s1)
    csv_out("STAGE2_RANK_CASES.csv",t)
    csv_out("STAGE2_ARCHIVE_MEMBER_HASHES.csv",src)
    csv_out("RESIDUAL_OBSERVATIONS.csv",res)
    summary=[]
    for s,a in sorted({(a["scope"],a["arm"]) for a in s1}):
        group=[x for x in s1 if (x["scope"],x["arm"])==(s,a)]
        summary.append(dict(scope=s,arm=a,units=len(group),full_rank=sum(x["rank"]==288 for x in group),
                            full_rank_peeling_incomplete=sum(x["rank"]==288 and x["peeled_target"]<288 for x in group),
                            GE_full_identifiable=sum(x["ge_determined_target"]==288 for x in group),
                            peeling_full=sum(x["peeled_target"]==288 for x in group),
                            mean_rank=sum(x["rank"] for x in group)/len(group),
                            mean_target_identifiable=sum(x["ge_determined_target"] for x in group)/len(group),
                            mean_peeling_recovered=sum(x["peeled_target"] for x in group)/len(group),
                            augmented_inconsistent=sum(x["ge_inconsistent_rows"]>0 for x in group)))
    csv_out("STAGE1_RANK_SUMMARY.csv",summary)
    require(len(ALGEBRA)==24,"missing compact algebra cases")
    with lzma.open(TABLES/"RANK_CASE_INPUTS.jsonl.xz","wt",encoding="utf-8",newline="\n",preset=3) as fp:
        for a in ALGEBRA:fp.write(json.dumps(a,separators=(",",":"))+"\n")
    finish_sources("RANK")

if __name__=="__main__":
    main()
