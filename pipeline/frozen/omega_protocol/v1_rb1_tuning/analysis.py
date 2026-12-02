"""Single final descriptive analysis, gated by completed measurements and diagnostics."""
from diagnostics import *
from collections import Counter, defaultdict


def rows_at(r,t,h):
    root=E/f"units/H{h}/RB1/r{r:02}_t{t:02}/scratch"
    local=rows(root/"local/decode_results_all.csv")
    fallback=rows(root/"fallback/fallback_per_trial.csv")
    return local,{(x["barcode"],int(x["folder_rsn"])):x for x in fallback}


def extension_decision():
    require_batches()
    require((D/"D10_CURRENT_REALIZATION_CEILING.csv").is_file(),"ceiling missing")
    target=E/"EXTENSION_DECISION.json"
    if target.exists():
        return obj(target)
    total=0
    final_success=0
    for r in range(1,65):
        for t in range(1,14):
            local,fallback=rows_at(r,t,15000)
            for x in local:
                final_success+=int(x["success"]=="1" or any(fallback.get((x["barcode"],depth),{}).get("fallback_success")=="1" for depth in range(1000,15001,1000)))
            total+=3*len(groups(r))
    require(total==79794,"extension denominator")
    ceilings=rows(D/"D10_CURRENT_REALIZATION_CEILING.csv")
    require(len(ceilings)==6138,"ceiling denominator")
    ceiling=sum(int(x["BP_possible"]) for x in ceilings)
    native=obj(B/"baseline_record.json")
    extend=(final_success/total<.90 and ceiling/6138>=.90) or (native["P_B_15000"]<.90 and native["ceiling_B"]>=.90)
    result=dict(extend_both=extend,candidate_successes=final_success,units=total,
                candidate_ceiling_successes=ceiling,graphs=6138,
                baseline_P15000=native["P_B_15000"],baseline_ceiling=native["ceiling_B"],
                H_final=20000 if extend else 15000,rule="Any P15000<.90 with its ceiling>=.90; both arms extend.",
                at=now())
    put(target,result)
    return result


def write_units(h):
    tau=[]
    secondary=defaultdict(Counter)
    fields="candidate arm r prefix file t trial checkpoint success recovered_target recovered_all equations_used CRC_pass decoder_status".split()
    with (E/"RB1_CHECKPOINTS.csv").open("x",encoding="utf8",newline="") as handle:
        output=csv.DictWriter(handle,fieldnames=fields,lineterminator="\n")
        output.writeheader()
        for r in range(1,65):
            for t in range(1,14):
                local,fb=rows_at(r,t,h)
                bybar={x["barcode"]:x for x in local}
                for g in groups(r):
                    failed=obj(encode_root("RB1",r)/g/"COMPLETE.json")["status"]=="PREFIX_FAILURE"
                    for suffix in "ATC":
                        bar=g+suffix
                        key=dict(candidate="RB1",arm="B",r=r,prefix=g,file=bar,t=t,trial=t)
                        first=None
                        local_success=0 if failed else int(bybar[bar]["success"])
                        for depth in range(0,h+1,1000):
                            if failed:
                                success=0
                                recovered=equations=crc=0
                                recovered_all=""
                                status="PREFIX_ENCODING_FAILURE"
                            elif local_success or depth==0:
                                row=bybar[bar]
                                success=local_success
                                recovered=int(row["recovered_symbols"])
                                equations=int(row["equations_used"])
                                crc=int(row["crc_pass_consensus"])
                                recovered_all=""
                                status="STAGE1" if depth==0 else "ABSORBED_LOCAL_SUCCESS"
                            else:
                                row=fb[bar,depth]
                                success=int(row["fallback_success"])
                                recovered=int(row["recovered_target_symbols"])
                                equations=int(row["equations_used"])
                                crc=int(row["crc_pass_clusters"])
                                recovered_all=int(row["recovered_all_symbols"])
                                status="NATIVE_FALLBACK"
                            if first is None and success:
                                first=depth//1000
                            output.writerow(dict(**key,checkpoint=depth,success=success,recovered_target=recovered,
                                                 recovered_all=recovered_all,equations_used=equations,CRC_pass=crc,decoder_status=status))
                            agg=secondary[depth]
                            agg.update(units=1,native_checkpoint_success=success,recovered_target_sum=recovered,
                                       equations_sum=equations,CRC_pass_sum=crc,fallback_executed=int(status=="NATIVE_FALLBACK"),
                                       recovered_all_sum=int(recovered_all or 0),recovered_all_available=int(recovered_all!=""))
                        tau.append(dict(**key,local_success=local_success,first_success_checkpoint=first if first is not None else "INF",
                                        tau=first if first is not None else "INF",H_final=h,final_success=int(first is not None),
                                        native_success_at_H_final=success))
    require(len(tau)==79794,"primary units")
    table(E/"RB1_TAU.csv",tau)
    table(E/"RB1_SECONDARY.csv",[dict(candidate="RB1",arm="B",H=depth,stage="LOCAL" if depth==0 else "FOLDER_OR_ABSORBED",**counts)
                               for depth,counts in sorted(secondary.items())])
    return tau


def numeric_mean(data,key):
    values=[float(x[key]) for x in data if x[key] not in ("NA","")]
    return math.fsum(values)/len(values) if values else None


def mechanism(role):
    root=D/role if role!="RSD_B" else Q/"diagnostics"
    d1=[x for x in rows(root/"D1.csv") if x["population"]=="full"]
    d3=rows(root/"D3.csv")
    d5=rows(root/"D5.csv")
    d6=rows(root/"D6.csv")
    quantity=numeric_mean(d1,"P1")
    m=numeric_mean(d3,"m")
    unique=numeric_mean(d3,"unique_symbols")
    redundancy=math.fsum(1-float(x["unique_symbols"])/float(x["m"]) for x in d3 if float(x["m"])>0)/sum(float(x["m"])>0 for x in d3)
    return dict(arm=role,realized_P1=quantity,m=m,unique_U=unique,
                redundancy_graph_mean=redundancy,redundancy_pooled=1-unique/m,
                weighted_null_z=numeric_mean(d3,"weighted_null_z"),
                initial_ripple=numeric_mean(d6,"initial_ripple"),min_ripple=numeric_mean(d6,"min_ripple"),
                avg_ripple=numeric_mean(d6,"avg_ripple"),max_ripple=numeric_mean(d6,"max_ripple"),
                first_graph_BP_success=numeric_mean(d5,"first_graph_BP_success"),
                graph_attempts_mean=numeric_mean(d5,"generated_graphs_including_success"))


def finalize():
    require_batches()
    require(obj(E/"PRE_ANALYSIS_AUDIT.json")["status"]=="PASS","pre-analysis audit missing")
    decision=obj(E/"EXTENSION_DECISION.json")
    h=decision["H_final"]
    require(not decision["extend_both"] or (E/"EXTENSION_COMPLETE.json").exists(),"extension incomplete")
    require((D/"D12_UNITS.csv").exists() and (D/"D12_SYMBOLS.csv").exists(),"D12 incomplete")
    for role in ("RB1","RSD_A_TUNING_REFERENCE"):
        record=obj(D/role/"COMPLETE.json")
        for name,digest_value in record["hashes"].items():
            require(sha(D/role/name)==digest_value,"diagnostic identity")
    marker=E/"analysis_started.json"
    require(not marker.exists(),"final analysis already started; use saved checkpoint")
    put(marker,dict(at=now(),analysis="single final descriptive TUNING pass"))
    tau=write_units(h)
    d12=rows(D/"D12_UNITS.csv")
    failure_key=lambda x:(int(x["r"]),x["file"],int(x["t"]))
    rb1_failures={failure_key(x) for x in tau if x["tau"]=="INF"}
    baseline_failures={failure_key(x) for x in rows(B/"BASELINE_TAU.csv") if x["arm"]=="B" and x["tau"]=="INF"}
    require({failure_key(x) for x in d12 if x["candidate"]=="RB1"}==rb1_failures,"D12 candidate coverage")
    require({failure_key(x) for x in d12 if x["candidate"]=="RSD_B"}==baseline_failures,"D12 baseline coverage")
    require(len(d12)==len(rb1_failures)+len(baseline_failures),"D12 duplicates")
    numbers=[int(x["tau"]) if x["tau"]!="INF" else math.inf for x in tau]
    curve=[]
    for depth in range(0,h+1,1000):
        index=depth//1000
        success=sum(x<=index for x in numbers)
        cost=5000+1000*sum(min(x,index) for x in numbers)/len(numbers)
        curve.append(dict(H=depth,P=success/len(numbers),successes=success,units=len(numbers),E_R=cost))
    reached=next((row for row in curve if row["P"]>=.90),None)
    baseline=9380.943429330526
    delta=None if reached is None else reached["E_R"]-baseline
    gap=None if delta is None else -delta/(baseline-8131.526179913277)
    failure_count=sum(obj(encode_root("RB1",r)/g/"COMPLETE.json")["status"]=="PREFIX_FAILURE"
                      for r in range(1,65) for g in groups(r))
    ceiling_rows=rows(D/"D10_CURRENT_REALIZATION_CEILING.csv")
    ceiling=sum(int(x["BP_possible"]) for x in ceiling_rows)
    gates=dict(A="PASS" if reached else "FAIL",B="PASS" if delta is not None and delta<0 else "FAIL",
               C="PASS" if failure_count==0 else "FAIL",D="PASS" if ceiling==6138 else "FAIL")
    mech=[mechanism(role) for role in ("RSD_B","RB1","RSD_A_TUNING_REFERENCE")]
    rb1=mech[1]
    prediction=[
        dict(metric="realized full P1",prediction=.0224,observed=rb1["realized_P1"],difference=rb1["realized_P1"]-.0224),
        dict(metric="d1 rows m",prediction=9.72,observed=rb1["m"],difference=rb1["m"]-9.72),
        dict(metric="unique U",prediction=7.84,observed=rb1["unique_U"],difference=rb1["unique_U"]-7.84),
        dict(metric="d1 redundancy graph mean",prediction=.193,observed=rb1["redundancy_graph_mean"],difference=rb1["redundancy_graph_mean"]-.193),
        dict(metric="first graph BP success",prediction="baseline보다 나빠지지 않거나 좋아진다. 정량 하한 없음",
             observed=rb1["first_graph_BP_success"],difference=rb1["first_graph_BP_success"]-mech[0]["first_graph_BP_success"]),
        dict(metric="Gate C failures",prediction=0,observed=failure_count,difference=failure_count),
        dict(metric="Gate D",prediction="no prior prediction",observed=gates["D"],difference="NA")]
    table(E/"RB1_METRICS.csv",curve)
    table(E/"MECHANISM_COMPARISON.csv",mech)
    table(E/"PREDICTION_COMPARISON.csv",prediction)
    batches=[obj(E/"batches"/(b["id"]+".json")) for b in PLAN["batches"]]
    resume_records=sorted((E/"INCOMPLETE").glob("*/RESUME_RECORD.json"))
    resumed_batches={obj(path)["stage"].split("/")[0] for path in resume_records}
    runtime=[]
    for batch in batches:
        runtime.append(dict(batch=batch["batch"],first_r=batch["families"][0],last_r=batch["families"][-1],
                            candidate_encoding_seconds=batch["elapsed_seconds"]["RB1_encoding"],
                            reference_A_encoding_seconds=batch["elapsed_seconds"]["RSD_A_TUNING_REFERENCE_encoding"],
                            candidate_decoding_seconds=batch["elapsed_seconds"]["RB1_decoding"],
                            failures=batch["failures"],resume=batch["batch"] in resumed_batches))
    table(D/"D11_RUNTIME.csv",runtime)
    artifacts={str(p.relative_to(E)):sha(p) for p in [E/"RB1_TAU.csv",E/"RB1_CHECKPOINTS.csv",E/"RB1_SECONDARY.csv",
                 E/"RB1_METRICS.csv",E/"MECHANISM_COMPARISON.csv",E/"PREDICTION_COMPARISON.csv",*sorted(D.rglob("*.csv")),*sorted(D.rglob("*.csv.gz"))]}
    record=dict(candidate="RB1",arm="B",identity="PASS",input_identity=obj(E/"IDENTITY.json"),
                execution_start_sha256=sha(E/"EXECUTION_START.json"),pre_analysis_audit=obj(E/"PRE_ANALYSIS_AUDIT.json"),
                runner_code_hashes={p.name:sha(p) for p in E.glob("*.py")},
                frozen_predictions=obj(FREEZE/"CANDIDATE_RB1_FREEZE_RECORD.json")["frozen_predictions"],
                execution_config=call.fixed,S=64,T=13,available_pairs=2046,scientific_units=len(tau),
                CRN_audit="PASS",global_invariance="PASS",encoding_failure_count=failure_count,
                ceiling_successes=ceiling,ceiling_denominator=6138,H_final=h,curve=curve,
                H090=reached["H"] if reached else "NOT_REACHED",R090=reached["H"]+5000 if reached else "NOT_REACHED",
                E_R_H090=reached["E_R"] if reached else "NOT_REACHED",baseline_E_R_H090=baseline,
                Delta_TUNING=delta,selector_gap_reduction_percent=100*gap if gap is not None else None,
                gates=gates,overall="QUALIFIES_FOR_OMEGA_OPT_CONSIDERATION" if all(x=="PASS" for x in gates.values()) else "CANDIDATE_REJECT",
                nominal_source=str(FREEZE/"RB1_EFFECTIVE_PMF_FROM_CDF.csv"),mechanism_comparison=mech,
                frozen_prediction_comparison=prediction,artifact_hashes=artifacts,
                RSD_B_D1_D6_reference_hashes=obj(Q/"CANDIDATE_PREREQUISITE_VALIDATION_RECORD.json")["D1_D6_artifacts"],
                RSD_A_reference_hashes=obj(D/"RSD_A_TUNING_REFERENCE/COMPLETE.json")["hashes"],
                actual_runtime=runtime,scientific_result_seen=True,scientific_evaluation_started=True,heldout_used=False,
                interrupted_stage_records={str(path.relative_to(E)):sha(path) for path in resume_records},
                interrupted_stage_runtime="Completed-batch times only. The interrupted batch14 RSD+A attempt did not record a full stage elapsed time.",
                deterministic_replay=obj(E/"deterministic_replay/PASS.json"),
                status="RB1_TUNING_COMPLETE",created_at_kst=now(),
                limitations=["TUNING 선택용 기술 추정치", "Gate D는 bias seed 20260819 abundance 실현에 조건부",
                             "기전 비교는 기술적 연관", "배치 wall 시간에는 호출·해시 검증 시간이 포함됨",
                             "사전 고정 CRN 목록은 72 arm-labelled 단위, 즉 36 paired key"])
    put(E/"RB1_TUNING_RESULT_RECORD.json",record)
    (E/"RB1_TUNING_RESULT_RECORD.sha256").write_text(sha(E/"RB1_TUNING_RESULT_RECORD.json")+"\n","ascii")
    registry=FREEZE/"CANDIDATE_REGISTRY.csv"
    old=rows(registry)
    require(len(old)==1 and old[0]["candidate_id"]=="RB1","registry identity")
    old[0].update(evaluation_status="TUNING_COMPLETE",TUNING_result_status=record["overall"],
                  accepted="ACCEPTED" if record["overall"].startswith("QUALIFIES") else "REJECTED",
                  rejection_reason=",".join(k for k,v in gates.items() if v=="FAIL"),
                  scientific_result_seen="true",**{"Gate_"+k:v for k,v in gates.items()})
    tmp=registry.with_suffix(".updating")
    table(tmp,old)
    os.replace(tmp,registry)
    print(json.dumps(dict(record_sha256=sha(E/"RB1_TUNING_RESULT_RECORD.json"),status=record["status"]),indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["extension","final"])
    args=parser.parse_args()
    if args.stage=="extension":
        extension_decision()
    else:
        finalize()

