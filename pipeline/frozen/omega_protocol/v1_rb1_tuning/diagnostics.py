"""Post-batch graph diagnostics. Run only after all 16 scientific batches."""
from run_batch import *
import offline as native
import gzip
from collections import Counter, defaultdict
from contextlib import ExitStack

D = E / "diagnostics"


def require_batches():
    verify_identity()
    for batch in PLAN["batches"]:
        record = obj(E / "batches" / (batch["id"] + ".json"))
        require(record["status"] == "COMPLETE", "required batch missing")
        for name, expected in record["completion_hashes"].items():
            require(sha(E / name) == expected, "completion digest mismatch")
    require(obj(E / "deterministic_replay/PASS.json")["status"] == "PASS", "determinism missing")


def profile_rows(role, r, stage):
    if role == "RSD_A_TUNING_REFERENCE":
        path = B / f"units/H15000/A/r{r:02}_t01/scratch/{stage}/oligo_abundance_profile.csv"
    else:
        path = E / f"units/H15000/RB1/r{r:02}_t01/scratch/{stage}/oligo_abundance_profile.csv"
    result = defaultdict(list)
    for row in rows(path):
        if row["barcode"][-1] != "G":
            result[row["barcode"]].append((row["sequence"], float(row["raw_abundance_weight"])))
    return result


def writer(stack, root, name, fields):
    path = root / (name + (".csv.gz" if name == "D2" else ".csv"))
    opener = gzip.open if name == "D2" else Path.open
    if name == "D2":
        handle = stack.enter_context(gzip.open(path, "xt", encoding="utf8", newline=""))
    else:
        handle = stack.enter_context(path.open("x", encoding="utf8", newline=""))
    output = csv.writer(handle, lineterminator="\n")
    output.writerow(fields.split())
    return output.writerow


def graph_diagnostics(role):
    root = D / role
    root.mkdir(parents=True, exist_ok=False)
    require(sha(Path(native.__file__)) == MANIFEST["sources"]["offline.py"], "offline helper identity")
    pv = native.verify_pv()
    memo = {}
    rb1_nominal = [float(x["round_trip_decimal"]) for x in rows(FREEZE / "RB1_EFFECTIVE_PMF_FROM_CDF.csv")]
    nominal = rb1_nominal if role == "RB1" else None
    with ExitStack() as stack:
        add = {}
        for name, fields in {
            "D1": "r prefix file population n degree_histogram_1_to_288 mean_degree P1 nominal_P1 nominal_mean_degree status",
            "D3": "r prefix file m unique_symbols max_multiplicity max_excess M_payload_eligible payload_eligible_coverage M_eff rho1_M rho1_M_eff null_mean null_sd weighted_null_z redundancy status",
            "D4": "r prefix file population uncovered_symbols status",
            "D5": "r prefix file generated_graphs_before_success generated_graphs_including_success enc_seed_attempt_count first_graph_BP_success ranking_pool_k status",
            "D6": "r prefix file total_score intercept min_ripple_weight min_ripple avg_ripple_weight avg_ripple initial_ripple_weight initial_ripple max_ripple_weight max_ripple status",
            "D7": "r prefix file status failure_type prefix_encoding_seconds",
            "D13": "r prefix file local_zero_count local_n local_zero_fraction folder_zero_count folder_n folder_zero_fraction payload_eligible_count"
        }.items():
            add[name] = writer(stack, root, name, fields)
        if role == "RB1":
            add["D2"] = writer(stack, root, "D2", "r prefix file scope degree attempts constraint_passes final_accepts q_d")
        for r in range(1, 65):
            local, folder = [profile_rows(role, r, stage) for stage in ("samples", "fallback")]
            for g in groups(r):
                work = encode_root(role, r) / g
                record = obj(work / "COMPLETE.json")
                if record["status"] == "PREFIX_FAILURE":
                    for suffix in "ATC":
                        add["D7"]([r, g, g+suffix, "PREFIX_FAILURE", record["failure_type"], record["encoding_seconds"]])
                    continue
                graph = native.acquire_graph(work)
                oligos = read(work / f"encoded_oligos_{g}.txt").splitlines()
                log = read(work / "encoder.stderr").splitlines()
                selected = [dict(re.findall(r"(\w+)=([^, ]+)", line)) for line in log if line.startswith("[local][SELECTED]")]
                counts = defaultdict(Counter)
                attempts = defaultdict(dict)
                if role == "RB1":
                    for line in read(work / "diagnostic.csv").splitlines():
                        scope, offset, seed, gn, degree, at, pa, ac = line.split(",")
                        i, d = int(offset)//288, int(degree)
                        counts[i, scope, d].update(at=int(at), pa=int(pa), ac=int(ac))
                        if scope == "ALL":
                            attempts[i][seed] = int(gn)
                for i, suffix in enumerate("ATC"):
                    file = g + suffix
                    key = [r, g, file]
                    gg = graph[i*432:(i+1)*432]
                    sequences = oligos[i*432:(i+1)*432]
                    require(sequences == [x for x, _ in local[file]] == [x for x, _ in folder[file]], "profile sequence mapping")
                    populations = [[True]*432, [w>0 for _, w in local[file]], [w>0 for _, w in folder[file]]]
                    for label, mask in zip(native.labels, populations):
                        pop = [row for row, present in zip(gg, mask) if present]
                        hist = Counter(map(len, pop))
                        if nominal is None:
                            nominal_stats = obj(FREEZE / "RB1_NOMINAL_STATISTICS.json")["native_effective"]
                            p1, mean = nominal_stats["P_1_1"], nominal_stats["mean_degree"]
                        else:
                            p1, mean = nominal[0], math.fsum((d+1)*p for d, p in enumerate(nominal))
                        add["D1"](key + [label, len(pop), json.dumps([hist[d] for d in range(1,289)],separators=(",",":")),
                                          sum(map(len,pop))/len(pop), hist[1]/len(pop), p1, mean, "COMPLETE"])
                        add["D4"](key + [label, 288-len({v for row in pop for v in row}), "COMPLETE"])
                    hist1 = Counter(row[0] for row in gg if len(row)==1)
                    m, u = sum(hist1.values()), len(hist1)
                    M = sum(x[0] for x in pv[file].values())
                    require(all(pv[file][v][0] for v in hist1), "payload eligibility")
                    if (file,m) not in memo:
                        memo[file,m] = native.occupancy(m,pv[file])
                    me, mu, sd = memo[file,m]
                    maximum = max(hist1.values(),default=0)
                    add["D3"](key+[m,u,maximum,max(0,maximum-1),M,u/M,me,m/M,m/me,mu,sd,
                                    (u-mu)/sd if sd else "NA",1-u/m if m else "NA","COMPLETE"])
                    total,mn,avg,ini,mx = native.score(gg)
                    fields = selected[i]
                    require(int(fields["init_ripple"])==ini and int(fields["max_ripple"])==mx and
                            int(fields["min_ripple"])==mn and abs(float(fields["avg_ripple"])-avg)<=.000501
                            and abs(float(fields["best_score"])-total)<=.000501, "score identity")
                    add["D6"](key+[total,1000000.,100.,mn,10.,avg,2.,ini,.5,mx,"COMPLETE"])
                    if role=="RB1":
                        n=sum(attempts[i].values())
                        add["D5"](key+[n-1,n,len(attempts[i]),int(n==1),1,"COMPLETE"])
                        sh=Counter(map(len,gg))
                        for scope in ("SELECTED","ALL"):
                            for d in range(1,289):
                                v=counts[i,scope,d]
                                at,pa,ac=v["at"],v["pa"],v["ac"]
                                require(0<=ac<=pa<=at and (scope!="SELECTED" or ac==sh[d]),"degree counter")
                                add["D2"](key+[scope,d,at,pa,ac,pa/at if at else "NA"])
                    else:
                        candidates=[dict(re.findall(r"(\w+)=([^, ]+)",line)) for line in log
                                    if line.startswith("[local][CANDIDATE]") and f"offset={i*288} " in line]
                        first=int(candidates[0]["graph_attempt"]) if candidates else None
                        seed_count=sum(line.startswith(f"[local{i+1}][ENC-SEED-TRY]") for line in log)
                        inspected=int(candidates[-1]["graph_attempt"])+1 if len(candidates)==100 else 1000
                        add["D5"](key+[first,inspected,seed_count,int(first==0 and seed_count==1),len(candidates),"COMPLETE"])
                    add["D7"](key+["COMPLETE","",record["encoding_seconds"]])
                    zeros=[sum(w==0 for _,w in weights[file]) for weights in (local,folder)]
                    add["D13"](key+[zeros[0],432,zeros[0]/432,zeros[1],432,zeros[1]/432,M])
    put(root/"COMPLETE.json",dict(role=role,hashes={p.name:sha(p) for p in root.iterdir() if p.is_file()}))


def ceiling_one(r):
    root=E/"ceiling"/f"r{r:02}"
    if (root/"COMPLETE.json").exists():
        verify_complete(root)
        return rows(root/"ceiling.csv")
    root.mkdir(parents=True,exist_ok=False)
    positive=root/"local_positive"
    positive.mkdir()
    local=profile_rows("RB1",r,"samples")
    for barcode, entries in local.items():
        (positive/(barcode+".txt")).write_bytes("".join(seq+"\n" for seq,w in entries if w>0).encode("ascii"))
    enc=encode_root("RB1",r)
    exe=B.parent/"v1_diagnostics/instrumentation/ceiling_driver.exe"
    require(sha(exe)=="e832be41e4808c747658eece87086db769b5c597fa82668b3b1a7b0aa47fc6cc","ceiling executable")
    args=[str(exe),pos(enc/"encoded_oligos_all_32_groups.txt"),pos(enc),pos(positive),"primary",pos(root/"ceiling.csv")]
    with (root/"stdout").open("xb") as stdout,(root/"stderr").open("xb") as stderr:
        rc=subprocess.run(args,cwd=root,env=env,stdout=stdout,stderr=stderr).returncode
    require(rc==0,"ceiling driver failure")
    put(root/"invocation.json",dict(argv=args,executable_sha256=sha(exe),method="Frozen D3 driver; positive local sequences read directly from verified scientific abundance profile.",exit_code=rc))
    complete(root,status="COMPLETE")
    return rows(root/"ceiling.csv")


if __name__=="__main__":
    require_batches()
    require(obj(E/"PRE_ANALYSIS_AUDIT.json")["status"]=="PASS","pre-analysis audit missing")
    D.mkdir(exist_ok=True)
    for role in ("RB1","RSD_A_TUNING_REFERENCE"):
        graph_diagnostics(role)
    with ThreadPoolExecutor(max_workers=4) as pool:
        result=list(pool.map(ceiling_one,range(1,65)))
    table(D/"D10_CURRENT_REALIZATION_CEILING.csv",
          [dict(candidate="RB1",arm="B",r=r,**row) for r,entries in enumerate(result,1) for row in entries])

