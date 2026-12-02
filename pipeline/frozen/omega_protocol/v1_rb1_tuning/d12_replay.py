"""D12 deterministic diagnostic replay, restricted to final-failure files."""
from diagnostics import *
from functools import lru_cache


@lru_cache(maxsize=4)
def folder_profiles(role, r):
    base = E if role == "RB1" else B
    arm = "RB1" if role == "RB1" else "B"
    profile = base / f"units/H15000/{arm}/r{r:02}_t01/scratch/fallback/oligo_abundance_profile.csv"
    by_prefix = defaultdict(list)
    with profile.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            by_prefix[row["barcode"][:3]].append((row["sequence"], float(row["raw_abundance_weight"])))
    return by_prefix


@lru_cache(maxsize=16)
def graph_support(role, r, g):
    encoding = encode_root("RB1", r) if role == "RB1" else B/f"units/encode/B/r{r:02}"
    hfile, = (encoding/g).glob("H_*.txt")
    graph = [[] for _ in range(1500)]
    for line in read(hfile).splitlines():
        row, col = map(int,line.split())
        if col <= 864:
            graph[row-1].append(col-1)
    records = folder_profiles(role, r)[g]
    weights = [weight for _, weight in records]
    require(len(weights)==1500,"D12 folder row mapping")
    oligos = (encoding/g/f"encoded_oligos_{g}.txt").read_text("ascii").splitlines()
    require([sequence for sequence, _ in records] == oligos,"D12 sequence/weight mapping")
    return graph,weights


def failed_replay(job):
    role,r,t,h,bars = job
    work=E/"D12_replays"/role/f"r{r:02}_t{t:02}"
    if (work/"COMPLETE.json").exists():
        verify_complete(work)
        return rows(work/"symbols.csv"),rows(work/"units.csv")
    work.mkdir(parents=True,exist_ok=False)
    encoding=encode_root("RB1",r) if role=="RB1" else B/f"units/encode/B/r{r:02}"
    old=E/f"units/H{h}/RB1/r{r:02}_t{t:02}/scratch" if role=="RB1" else B/f"units/H{h}/B/r{r:02}_t{t:02}/scratch"
    wanted=set(bars)
    local_input=work/"failed_local_oligos.txt"
    with local_input.open("xb") as handle:
        for g in groups(r):
            if not any(bar[:3] == g for bar in wanted):
                continue
            for line in (encoding/g/f"encoded_oligos_{g}.txt").read_bytes().splitlines(keepends=True):
                if line[:4].decode("ascii") in wanted:
                    handle.write(line)
    out=work/"scratch"
    for stage in ("sample","cluster","local","fallback"):
        args,exe=decode_arguments(stage,r,t,h,encoding,out,groups(r))
        cfg=profile("RB1" if role=="RB1" else "RSD_B_FAILURE_DIAGNOSTIC",r,bars[0][:3],t,h)
        if stage=="sample":
            call.setarg(args,"--input-file",pos(local_input))
            call.setarg(args,"--expected-total",432*len(wanted))
            call.setarg(args,"--expected-local-barcodes",len(wanted))
        if stage=="fallback":
            exe=B.parent/"v1_diagnostics/instrumentation/fallback_observe.exe"
            require(sha(exe)=="4d738f2f4370007c94a04210ad71708fbd0db35b0cd370099f18a944af683de4","D12 instrument identity")
            args[0]=pos(exe)
        require(call.invoke(cfg,stage,args,exe,work/"logs")==0,"D12 replay failed")
    for name in ("local/decode_results_all.csv","fallback/fallback_per_trial.csv"):
        actual=cleaned_rows(out/name)
        expected=[x for x in cleaned_rows(old/name) if x["barcode"] in wanted]
        order=lambda x:(x["barcode"],int(x.get("folder_rsn",0)))
        require(sorted(actual,key=order)==sorted(expected,key=order),"STOP_D12_REPLAY_MISMATCH")
    final={x["barcode"]:x for x in rows(out/"fallback/fallback_per_trial.csv") if int(x["folder_rsn"])==h}
    symbols=[]
    units=[]
    for bar in bars:
        require(final[bar]["fallback_success"]=="0","D12 scope violation")
        state_path=out/f"fallback/{bar}_1.recovered"
        depth,state=state_path.read_text("ascii").splitlines()[-1].split("\t")
        require(int(depth)==h,"D12 horizon")
        state=state.rstrip(";").split(";")
        require(len(state)==864,"D12 state length")
        low="ATC".index(bar[-1])*288
        unresolved=[v for v in range(low,low+288) if state[v]=="0:"]
        require(len(unresolved)==288-int(final[bar]["recovered_target_symbols"]),"D12 state/native count")
        graph,weights=graph_support(role,r,bar[:3])
        for v in unresolved:
            support=[i for i,row in enumerate(graph) if v in row]
            symbols.append(dict(candidate=role,arm="B",r=r,prefix=bar[:3],file=bar,t=t,H_final=h,
                symbol_zero_based=v-low,global_symbol_zero_based=v,
                full_strand_degree=len(support),positive_folder_strand_degree=sum(weights[i]>0 for i in support),
                folder_weight_sum=math.fsum(weights[i] for i in support),
                covering_rows_1based=json.dumps([i+1 for i in support],separators=(",",":")),
                covering_row_degrees=json.dumps([len(graph[i]) for i in support],separators=(",",":")),
                covering_folder_weights=json.dumps([weights[i] for i in support],separators=(",",":")),
                covering_unresolved_row_degrees=json.dumps([sum(state[j]=="0:" for j in graph[i]) for i in support],separators=(",",":"))))
        units.append(dict(candidate=role,arm="B",r=r,prefix=bar[:3],file=bar,t=t,H_final=h,
                          unrecovered_symbols=len(unresolved),native_recovered_target=final[bar]["recovered_target_symbols"],
                          replay_status="IDENTICAL",recovered_state_sha256=sha(state_path)))
    symbol_fields="candidate arm r prefix file t H_final symbol_zero_based global_symbol_zero_based full_strand_degree positive_folder_strand_degree folder_weight_sum covering_rows_1based covering_row_degrees covering_folder_weights covering_unresolved_row_degrees".split()
    with (work/"symbols.csv").open("x",encoding="utf8",newline="") as stream:
        output=csv.DictWriter(stream,fieldnames=symbol_fields,lineterminator="\n")
        output.writeheader()
        output.writerows(symbols)
    table(work/"units.csv",units)
    complete(work,status="COMPLETE")
    return symbols,units


def run_d12(h):
    require_batches()
    jobs=[]
    for role in ("RB1","RSD_B"):
        for r in range(1,65):
            for t in range(1,14):
                root=E/f"units/H{h}/RB1/r{r:02}_t{t:02}/scratch" if role=="RB1" else B/f"units/H{h}/B/r{r:02}_t{t:02}/scratch"
                checkpoints=rows(root/"fallback/fallback_per_trial.csv")
                recovered={x["barcode"] for x in checkpoints if x["fallback_success"]=="1"}
                last=[x for x in checkpoints if int(x["folder_rsn"])==h]
                failures=sorted(x["barcode"] for x in last if x["barcode"] not in recovered)
                if failures:
                    jobs.append((role,r,t,h,failures))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(failed_replay,jobs))
    table(D/"D12_SYMBOLS.csv",[x for symbols,_ in results for x in symbols])
    table(D/"D12_UNITS.csv",[x for _,units in results for x in units])


if __name__=="__main__":
    run_d12(15000)

