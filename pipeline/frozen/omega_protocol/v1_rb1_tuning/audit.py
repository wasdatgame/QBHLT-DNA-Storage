"""Validate the complete execution ledger before a single performance analysis."""
from run_batch import *
from collections import Counter


def audit():
    verify_identity()
    all_rows=[]
    encoding_count=0
    decoded_count=0
    for r in range(1,65):
        for g in groups(r):
            for role in ("RB1","RSD_A_TUNING_REFERENCE"):
                work=encode_root(role,r)/g
                rec=verify_complete(work)
                require(rec["status"] in ("COMPLETE","PREFIX_FAILURE"),"encoding incomplete")
                cfg=obj(work/"encoder.json")["effective_config"]
                call.validate(cfg)
                require((cfg["r"],cfg["prefix"],cfg["local_seed"],cfg["global_seed"])==
                        (r,g,int(call.assign[r,g]["local_seed"]),int(call.assign[r,g]["gseed"])),"seed mapping")
                if role=="RB1":
                    encoding_count+=1
                    if rec["status"]=="COMPLETE":
                        require(rec["global_hashes"]==[GLOBAL[r,g]["native_global_"+x] for x in ("H","droplet","oligo")],"global invariant")
        for t in range(1,14):
            work=E/f"units/H15000/RB1/r{r:02}_t{t:02}"
            rec=verify_complete(work)
            require(rec["status"]=="COMPLETE","decoder incomplete")
            for stage in ("sample","cluster","local","fallback"):
                log=obj(work/f"logs/{stage}.json")
                cfg=log["effective_config"]
                call.validate(cfg)
                require((cfg["r"],cfg["t"],cfg["sampling_seed"],log["exit_code"])==
                        (r,t,call.samp[r,t],0),"decoder configuration")
            decoded_count+=3*len(groups(r))
            require(len(rec["abundance_CRN"])==3,"abundance/stream audit missing")
            if r==1 and t<=3:
                for g in PREFIXES[:4]:
                    reference=B/f"units/H15000/B/r01_t{t:02}/audit/{g}/sidecar"
                    actual=work/f"audit/{g}/sidecar"
                    comparisons=rows(work/f"audit/{g}/comparison.csv")
                    for row in comparisons:
                        if row["comparable"]=="True":
                            require(row["identical"]=="True","STOP_RB1_CRN_READ_ORDER_MISMATCH")
                    for suffix in "ATC":
                        bar=g+suffix
                        left=actual/(bar+"_1.states")
                        right=reference/(bar+"_1.states")
                        joint=left.exists() and right.exists()
                        if joint:
                            require(left.read_bytes()==right.read_bytes(),"STOP_RB1_CHANNEL_RNG_MISMATCH")
                        all_rows.append(dict(r=r,prefix=g,file=bar,t=t,
                            candidate="RB1",reference="RSD+B",joint_added_read_path=joint,
                            read_order_status="IDENTICAL" if joint else "NOT_COMPARABLE_LOCAL_ABSORPTION",
                            RNG_state_status="IDENTICAL" if joint else "NOT_COMPARABLE_LOCAL_ABSORPTION",
                            candidate_state_sha256=sha(left) if left.exists() else "",
                            baseline_state_sha256=sha(right) if right.exists() else ""))
    require(encoding_count==2046 and decoded_count==79794 and len(all_rows)==36,"audit counts")
    table(E/"CRN_PAIRED_READ_ORDER_AUDIT.csv",all_rows)
    put(E/"PRE_ANALYSIS_AUDIT.json",dict(status="PASS",available_pairs=encoding_count,
         scientific_units=decoded_count,all_completed_artifact_hashes_verified=True,
         global_invariance="PASS",CRN_inputs="PASS",CRN_abundance_and_local_stream="PASS",
         frozen_subset_arm_labelled_units=72,paired_subset_keys=36,
         joint_added_read_keys=sum(x["joint_added_read_path"] for x in all_rows),
         paired_read_order_audit_sha256=sha(E/"CRN_PAIRED_READ_ORDER_AUDIT.csv"),at=now()))


if __name__=="__main__":
    audit()

