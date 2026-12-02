"""Independent table, bootstrap, rank, and PMF reproduction; never invokes a decoder."""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction
import csv, hashlib, io, json, lzma, os, math, re, shutil, zipfile

ROOT=Path(__file__).resolve().parents[1]
PROJECT=ROOT.parent
G=PROJECT/"RESEARCH_TREE/omega_protocol/v1_global_stage"
P3=PROJECT/"RESEARCH_ARCHIVE_PHASE3_20261128"
P4=PROJECT/"RESEARCH_ARCHIVE_PHASE4_20261128"
OUT=ROOT/"STATISTICAL"
RETAINED_ONLY=os.environ.get("QBHLT_PHASE5_RETAINED_ONLY")=="1"
A=("G0","G2a")
FILES=("local/decode_results_all.csv","fallback/fallback_per_trial.csv","clustered/summary_all.csv")
def require(cond, label):
    if not cond:raise ValueError(label)
def digest(x):
    return hashlib.sha256(x).hexdigest()
def csvbytes(x):
    return list(csv.DictReader(io.StringIO(x.decode("utf-8-sig"),newline="")))
def csvfile(p):return csvbytes(p.read_bytes())
def load(p):return json.loads(p.read_bytes())
def sums(p):
    return {l.split("  ",1)[1]:l.split("  ",1)[0] for l in p.read_text(encoding="utf-8-sig").splitlines() if l}
def retain(p,q,expected):
    if RETAINED_ONLY:
        require(q.is_file() and digest(q.read_bytes())==expected,"retained object SHA "+str(q))
        return q
    content=p.read_bytes()
    require(digest(content)==expected,"source SHA: "+p.name)
    q.parent.mkdir(exist_ok=True,parents=True)
    if q.exists():
        require(digest(q.read_bytes())==expected,"existing statistical copy SHA "+q.name)
    else:
        with q.open("xb") as f:f.write(content)
    return q
def frac(doc):return Fraction(doc["numerator"],doc["denominator"])
def refindex(source, dest):
    if not RETAINED_ONLY:
        dest.parent.mkdir(exist_ok=True,parents=True)
        if not dest.exists():shutil.copyfile(source,dest)
    return sums(dest)
P3INDEX=refindex(P3/"SHA256SUMS.txt",OUT/"PHASE3/SHA256SUMS.txt")
def p3(rel):
    return retain(P3/rel,OUT/"PHASE3"/rel,P3INDEX[rel])
def inf(x):return None if x=="INF" else int(x)
def bit(x):
    require(x in ("0","1"),"nonbinary field")
    return int(x)

def load_s8_members(z):
    return json.loads(z.read("FILE_MANIFEST.json"))["members"]

def archive_cells(code):
    dest=OUT/code
    if code=="S7":
        place=G/"g2_s7_production_v2/independent_review_minimal_01"
        sums7=refindex(place/"SHA256SUMS.txt",dest/"SHA256SUMS.txt")
        paths=[(place/name,sha) for name,sha in sums7.items() if name.endswith(".zip")]
        im=retain(place/"FILE_MANIFEST.jsonl",dest/"FILE_MANIFEST.jsonl",sums7["FILE_MANIFEST.jsonl"])
        retain(place/"PACKAGE_INDEX.json",dest/"PACKAGE_INDEX.json",sums7["PACKAGE_INDEX.json"])
        listed={(x["zip"],x["member"]):(x["sha256"],x["bytes"]) for x in map(json.loads,im.read_text(encoding="utf8").splitlines())}
    else:
        inroot=G/"g2_s8_preparation_v1/independent_review_01"
        ind=retain(inroot/"MINIMAL_RAW_INDEX.json",dest/"MINIMAL_RAW_INDEX.json",refindex(inroot/"SHA256SUMS.txt",dest/"SHA256SUMS.txt")["MINIMAL_RAW_INDEX.json"])
        paths=[(inroot/"minimal_raw"/Path(x["source"]).name,x["sha256"]) for x in load(ind)["parts"]]
        listed={}
    cells={}; n=0; matched=0; anchor_count=0; bytes_sum=0
    for path,expected in paths:
        archive=retain(path,dest/path.name,expected)
        bytes_sum+=archive.stat().st_size
        with zipfile.ZipFile(archive) as z:
            parts=defaultdict(dict)
            s8_index=load_s8_members(z) if code=="S8" else {}
            for x in z.infolist():
                require(not x.is_dir(),"unexpected zip directory")
                if code=="S8" and x.filename=="FILE_MANIFEST.json":continue
                data=z.read(x)
                dig=digest(data); n+=1
                if code=="S7":
                    require(listed.pop((path.name,x.filename))==(dig,len(data)),"member SHA "+x.filename)
                if code=="S8":
                    q=s8_index.pop(x.filename)
                    require((q["sha256"],q["bytes"])==(dig,len(data)),"S8 member SHA "+x.filename)
                mat=re.fullmatch(r"(?:H15/)?(G0|G2a)/r(\d\d)_t(\d\d)/(.+)",x.filename)
                require(mat is not None,"cell member path")
                arm,r,t,rel=mat.groups(); key=arm,int(r),int(t)
                require(rel not in parts[key],"duplicate member")
                parts[key][rel]=(dig,data)
            require(not s8_index,"S8 internal manifest coverage")
            for (a,r,t), members in parts.items():
                key=a,r,t
                require(key not in cells,"cell split/duplicate")
                order=FILES+(("ceiling/ceiling.csv",) if t==1 else ())
                expect_members=set(order)|{"COMMITTED.json"}|({"ANCHOR.json"} if code=="S8" else set())
                require(set(members)==expect_members,"member roles "+str(key))
                rh,rb=members["COMMITTED.json"]
                receipt=json.loads(rb)
                require(receipt["key"].split("/")[-2:]==[a,f"r{r:02d}_t{t:02d}"] and receipt["h"] in (15,15000),"receipt key")
                vault=P4/"VAULT/sha256"/rh[:2]/rh
                require(vault.is_file() and digest(vault.read_bytes())==rh,"original receipt versus vault "+str(key))
                if code=="S8":
                    ah,ab=members["ANCHOR.json"]
                    av=P4/"VAULT/sha256"/ah[:2]/ah
                    require(av.is_file() and digest(av.read_bytes())==ah and rh in ab.decode("utf8"),"anchor versus original receipt")
                    anchor_count+=1
                for rel in order:
                    require(receipt["files"][rel]==members[rel][0],"raw table versus committed SHA "+str(key)+" "+rel)
                    matched+=1
                local={}
                for x in csvbytes(members[FILES[0]][1]):
                    b=x["barcode"]
                    require(b not in local and x["prefix"]==b[:3] and x["trial"]=="1" and x["sampling_number"]=="5000","local key")
                    local[b]=bit(x["success"])
                cluster=set()
                for x in csvbytes(members[FILES[2]][1]):
                    b=x["barcode"]
                    require(b not in cluster and x["trial"]=="1" and x["sampling_number"]=="5000" and x["total_reads"]=="5000","cluster key")
                    cluster.add(b)
                require(cluster==set(local),"cluster/local roster")
                fallback=defaultdict(dict)
                for x in csvbytes(members[FILES[1]][1]):
                    b=x["barcode"]; h=int(x["folder_rsn"])
                    require(b in local and h not in fallback[b] and x["trial"]=="1" and x["prefix"]==b[:3],"fallback row")
                    s=bit(x["fallback_success"])
                    require(not local[b] or not s,"unexpected successful fallback after local")
                    fallback[b][h]=s
                for b,success in local.items():
                    require(success or set(fallback[b])==set(range(1000,15001,1000)),"incomplete Stage 2 grid")
                values={b:(0 if success else next((h//1000 for h in sorted(fallback[b]) if fallback[b][h]),None))
                          for b,success in local.items()}
                cap={}
                if t==1:
                    for x in csvbytes(members["ceiling/ceiling.csv"][1]):
                        b=x["file"]; c=bit(x["BP_possible"])
                        require(b not in cap and x["prefix"]==b[:3] and x["target_count"]=="288","ceiling key")
                        require(not c or (x["inconsistent"],x["value_mismatch"],x["recovered_count"])==("0","0","288"),"ceiling evidence")
                        cap[b]=c
                    require(set(cap)==set(local),"ceiling roster")
                cells[key]=values,cap
    require(not listed and set(cells)=={(a,r,t) for a in A for r in range(1,65) for t in range(1,14)},"overall roster")
    return cells,dict(volumes=len(paths),archive_bytes=bytes_sum,members=n,table_hash_matches=matched,receipt_matches=len(cells),anchor_matches=anchor_count)

def stats(hist):
    n=sum(hist); count=0; h=None; curve=[]
    for k in range(16):
        count+=hist[k]
        curve.append(count)
        if h is None and count*10>=n*9:h=k
    if h is None:return curve,None,None
    excess=sum(min(i,h)*v for i,v in enumerate(hist))
    return curve,h*1000,Fraction(5000*n+1000*excess,n)

def analyze(code):
    cells, report=archive_cells(code)
    base=f"ANALYSIS_DATA/BOOTSTRAP/{code}/"
    meta=load(p3(base+"META.json"))
    order=meta["prefix_order"]
    require(len(set(order))==len(order)==32,"prefix order")
    allb={p+b for p in order for b in "ATC"}
    m={}; hist={a:[[0]*17 for _ in order] for a in A}; failures={a:set() for a in A}; capcounts=Counter()
    positions={p:i for i,p in enumerate(order)}
    for (a,r,t),(values,cap) in sorted(cells.items()):
        head=cells[a,r,1]
        require(set(values)==set(head[0])<=allb,"active pool changed "+str((a,r,t)))
        if t==1:
            capcounts[a]+=sum(cap.values())
            failures[a].update((r,b[:3]) for b in allb-set(values))
        for b in allb:
            tau=values.get(b)
            require(tau is None or head[1][b]==1,"finite tau at ceiling=0")
            m[a,r,b,t]=tau
            hist[a][positions[b[:3]]][16 if tau is None else tau]+=1
    require(failures[A[0]]==failures[A[1]] and len(failures[A[0]])==({"S7":2,"S8":4}[code]),"common encoding failures")
    reference=p3("ANALYSIS_DATA/UNIT/S7/G2_S7_TAU_G0_G2a_claude.csv" if code=="S7"
                 else "ANALYSIS_DATA/PHASE2/results/S8_DERIVED_PAIRED_TAU.csv")
    check=set()
    for row in csvfile(reference):
        r,b,t=(int(row["r"]),row["file"],int(row["t"])) if code=="S7" else (int(row["family"]),row["barcode"],int(row["trial"]))
        require((r,b,t) not in check and row["prefix"]==b[:3],"reference duplicate")
        check.add((r,b,t))
        for a in A:
            require(m[a,r,b,t]==inf(row["tau_"+a]),"TAU mismatch "+str((a,r,b,t)))
    require(len(check)==79872,"reference coverage")
    official=load(p3(base+"ANALYSIS.json"))
    curves={}
    for x in csvfile(p3(base+"RECOVERY_CURVES.csv")):
        curves[x["arm"],int(x["H"])]=int(x["recovered"]),int(x["units"]),float(x["P"])
    punkt={}
    for a in A:
        total=[sum(k) for k in zip(*hist[a])]
        c,h,cost=stats(total)
        require(len(c)==16 and all(curves[a,1000*i]==(v,79872,v/79872) for i,v in enumerate(c)),"P(H)")
        ref=official["arms"][a]
        require((h,cost,total[16],capcounts[a])==(ref["H090"],frac(ref["E_read"]),ref["INF_units"],ref["ceiling_success"]),"point estimates")
        punkt[a]=dict(H090=h,read=float(cost),INF=total[16],ceiling_pass=capcounts[a])
    draws_path=p3(base+"INDICES.jsonl")
    require(digest(draws_path.read_bytes())==meta["sha256"],"statistical draw declaration")
    draws=list(map(json.loads,draws_path.read_text(encoding="utf8").splitlines()))
    require(len(draws)==10000,"draw count")
    verify=official["bootstrap"]["replicates"]
    full=[]
    for i,sample in enumerate(draws):
        require(len(sample)==32 and all(type(x) is int and 0<=x<32 for x in sample),"bootstrap index")
        weights=Counter(sample)
        means=[stats([sum(hist[a][ix][b]*w for ix,w in weights.items()) for b in range(17)])[2] for a in A]
        require(all(x is not None for x in means),"unexpected censored bootstrap")
        delta=means[1]-means[0]
        k=verify[i]
        require(k["replicate"]==i+1 and means==[frac(k["E_G0"]),frac(k["E_G2a"])] and frac(k["delta"])==delta,"bootstrap replicate")
        full.append(delta)
    sr=sorted(full)
    lo,hi=sr[249],sr[9749]
    require(lo==frac(official["bootstrap"]["nearest_rank_95_lower"]) and hi==frac(official["bootstrap"]["nearest_rank_95_upper"]),"nearest-rank CI")
    p3(base+"BOOTSTRAP_REPLICATES.csv")
    report.update(unit_matches=len(m),each_arm_units=79872,bootstrap_matches=len(full),bootstrap_CI=[float(lo),float(hi)],
                  delta=punkt["G2a"]["read"]-punkt["G0"]["read"],curves_match=32,arms=punkt,common_failures=sorted(failures[A[0]]),
                  common_failure_INF_units_per_arm=len(failures[A[0]])*39)
    return report

def rank_peel():
    proof=p3("ANALYSIS_DATA/PHASE2/results/RANK_CASE_INPUTS.jsonl.xz")
    T=Counter()
    with lzma.open(proof,"rt",encoding="utf8") as f:
        for line in f:
            d=json.loads(line)
            coeff=list(map(lambda s:int(s,16),d["coeff_hex"]))
            rhs=list(map(lambda s:int(s,16),d["rhs_hex"]))
            piv={}
            inconsistent=False
            for x,y in zip(coeff,rhs,strict=True):
                while x:
                    k=x.bit_length()-1
                    if k not in piv:
                        piv[k]=x,y
                        break
                    a,b=piv[k]
                    x^=a;y^=b
                if not x and y:inconsistent=True
            rows=list(zip(coeff,rhs)); solved={}
            while True:
                ones=[(x,y) for x,y in rows if x and x&(x-1)==0 and x not in solved]
                if not ones:break
                x,y=ones[0]
                solved[x]=y
                rows=[(a^x,b^y) if a&x else (a,b) for a,b in rows]
            target=sum(d["target_start"]<=x.bit_length()-1<d["target_start"]+d["target_length"] for x in solved)
            require((len(piv),target)==(d["expected_rank"],d["expected_peeled_target"]),"rank proof case")
            T[d["scope"]]+=1
    require(sum(T.values())==24,"case count")
    return dict(T)

def pmf():
    root="ANALYSIS_DATA/PHASE2/results/"
    rows=csvfile(p3(root+"DISTRIBUTION_ANALYSIS.csv"))
    summaries=csvfile(p3(root+"DISTRIBUTION_SUMMARY.csv"))
    group=defaultdict(list)
    for r in rows:
        if r["P_binary64"]:group[r["candidate"]].append((int(r["degree"]),float.fromhex(r["P_binary64"]),float.fromhex(r["CDF_binary64"])))
    done=[]
    for r in summaries:
        if r["status"]=="NOT_VERIFIED_EXACT_PMF":continue
        items=sorted(group[r["candidate"]])
        require(len(items)==int(r["K"])+1,"binary PMF length")
        p=[z[1] for z in items]; c=[z[2] for z in items]
        require(all(x>=0 and math.isfinite(x) for x in p) and 0.99999999999999<=math.fsum(p)<=1.00000000000001 and c[-1]==1 and c==sorted(c),"distribution validity")
        mu=math.fsum(j*x for j,x in enumerate(p)); var=math.fsum(x*(j-mu)**2 for j,x in enumerate(p))
        ent=-math.fsum(x*math.log2(x) for x in p if x)
        for calc,key in [(mu,"mean"),(var,"variance"),(ent,"Shannon_bits")]:
            require(math.isclose(calc,float(r[key]),rel_tol=2e-12,abs_tol=2e-12),"PMF moment or entropy")
        done.append(r["candidate"])
    return done

def model():
    root="ANALYSIS_DATA/PHASE2/results/"
    z=defaultdict(list)
    for r in csvfile(p3(root+"DISTRIBUTION_ANALYSIS.csv")):
        if r["P_binary64"]:z[r["candidate"]].append((int(r["degree"]),float.fromhex(r["P_binary64"])))
    coverage=0
    for r in csvfile(p3(root+"COVERAGE_MODEL.csv")):
        if r["model"]!="iid_degree_and_uniform_neighbors" or r["candidate"] not in z:continue
        k=int(r["K"]); n=int(r["equations"])
        d=math.fsum(i*p for i,p in z[r["candidate"]])/k
        q=(1-d)**n
        for expected,key in [(n*d,"mean_hits"),(q,"P_symbol_uncovered"),(k*q,"E_uncovered"),(math.sqrt(n*d*(1-d)),"symbol_hit_sd")]:
            require(math.isclose(expected,float(r[key]),rel_tol=5e-10,abs_tol=1e-12),"Coverage uniform model")
        coverage+=1
    residual=0
    for r in csvfile(p3(root+"RESIDUAL_DEGREE_ANALYSIS.csv")):
        if r["candidate"] not in z:continue
        k=int(r["K"]); u=int(r["unknown_symbols"]); n=int(r["N"])
        pair=[[],[]]
        for i,p in z[r["candidate"]]:
            if not p:continue
            denom=math.comb(k,i)
            for t,acc in enumerate(pair):
                if t<=u and t<=i and i-t<=k-u:
                    acc.append(p*(math.comb(u,t)*math.comb(k-u,i-t)/denom))
        p0,p1=map(math.fsum,pair)
        p2=1-p0-p1
        mu=math.fsum(i*p for i,p in z[r["candidate"]])*u/k
        for candidate,key in [(p0,"P_R0"),(p1,"P_R1"),(p2,"P_R_ge2"),(n*p0,"E_R0"),(n*p1,"E_R1"),(n*p2,"E_R_ge2"),(mu,"E_residual_degree")]:
            require(math.isclose(candidate,float(r[key]),rel_tol=5e-9,abs_tol=1e-9),"Hypergeometric residual model")
        residual+=1
    return dict(iid_coverage_rows=coverage,residual_grid_rows=residual)

def main():
    result={"mode":"stored result tables only","source_mode":"retained archive only" if RETAINED_ONLY else "copy into retained archive and verify","coverage":{}}
    for code in ("S7","S8"):
        result["coverage"][code]=analyze(code)
        (OUT/"RECALCULATION.json").write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
    result.update(rank_peeling=rank_peel(),pmf=pmf(),analytical_models=model(),status="PASS")
    (OUT/"RECALCULATION.json").write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
    print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":main()
