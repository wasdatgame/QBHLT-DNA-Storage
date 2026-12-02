from common import *
from score_driver import prepare, run_group, cli
from score_audit import check_stage1, audit_g0, audit_repeats, audit_pairing, normalize_trace, gate
from score_swap import swap
import traceback

def mark(stage):
    log(OUT/'PROGRESS.jsonl',dict(at_kst=now(),stage=stage))
    print(stage,flush=True)

def g0_evidence():
    target=OUT/'G0_REGRESSION_EVIDENCE.zip'
    # Raw Stage1 samples/consensus are preserved verbatim in the master package.
    # The signed-by-digest G0 evidence contains all their paths and hashes and
    # the full native checkpoint/per-trial/ceiling records.
    names=['G2_FIRST_SCORE_FREEZE_RECORD.json','G2_FIRST_SCORE_FREEZE_RECORD.sha256','DRIVER_PLAN.json',
           'G0_TAU_576.csv','G0_TAU_GATE.json','G0_REGRESSION.json',
           'EXECUTED_COMMANDS.jsonl','input_packet/DESIGN_UNIT_KEYS_576.csv','input_packet/G0_REFERENCE_TAU_576.csv']
    for r in FAMILIES:
        home=raw('G0',r)
        for p in (home/'STAGE1_IDENTITY.csv',home/'clustered/summary_all.csv',home/'local/decode_results_all.csv',
                  tracefile('G0',r),home/'fallback/fallback_per_trial.csv',
                  home/'fallback/fallback_decoding_results.csv',home/'fallback/oligo_abundance_profile.csv',
                  home/'samples/oligo_abundance_profile.csv',home/'ceiling/ceiling.csv'):
            names.append(p.relative_to(OUT).as_posix())
        names.extend(p.relative_to(OUT).as_posix() for p in sorted((home/'ceiling/local_positive').glob('*.txt')))
    bindings={n:sha(OUT/n) for n in names}
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for name in names: z.write(OUT/name,name)
        z.writestr('MEMBER_SHA256.json',json.dumps(bindings,indent=2,ensure_ascii=False))
    with zipfile.ZipFile(target) as z:
        for name,expected in bindings.items():
            with z.open(name) as f:
                need(hashlib.file_digest(f,'sha256').hexdigest()==expected,'G0 zip digest '+name)
    writej(OUT/'G0_REGRESSION_EVIDENCE_RECEIPT.json',dict(status='PASS',sha256=sha(target),
           archive=target.name,bytes=target.stat().st_size,files=len(bindings)+1))

def main():
    stage='P0_FREEZE'
    fallback='STOP_SCORE_EXECUTION_FREEZE_INCOMPLETE'
    status=None
    g0_started=g2_started=False
    try:
        mark(stage)
        prepare()
        frozen()
        stage='P1_FROZEN_CODE_SELF_TEST'
        mark(stage)
        cli('P1_GATE_SELF_TEST','test_g2_design_gate.py',[])
        stage='P2_REAL_G0_REGRESSION'
        fallback='STOP_G0_REGRESSION_MISMATCH'
        mark(stage)
        g0_started=True
        run_group([('G0',r,False) for r in FAMILIES],check_stage1)
        audit_g0()
        g0_evidence()
        frozen()
        writej(OUT/'G2_SCORE_EXECUTION_APPROVAL.json',dict(status='AUTHORIZED_DESIGN_ONLY',
               team_approval_sha256=sha(OUT/'TEAM_PRE_SCORE_OUTPUT_CONTRACT_APPROVAL.json'),
               g0_evidence_sha256=sha(OUT/'G0_REGRESSION_EVIDENCE.zip'),
               first_score_freeze_sha256=sha(OUT/'G2_FIRST_SCORE_FREEZE_RECORD.json'),
               recorded_at_kst=now(),candidate_scores_created=False))
        stage='P3_REAL_G2_DESIGN_REPLAY'
        fallback='STOP_INCOMPLETE_SCORE_INPUT'
        mark(stage)
        g2_started=True
        run_group([(a,r,False) for a in ARMS[1:] for r in FAMILIES],check_stage1)
        stage='P3_R02_REPEAT'
        mark(stage)
        run_group([(a,2,True) for a in ARMS[1:]],check_stage1)
        audit_repeats()
        stage='P3_PAIRING'
        mark(stage)
        audit_pairing()
        stage='P4_FROZEN_SCORE_GATE'
        mark(stage)
        frozen()
        tau=[x for arm in ARMS for x in rows(OUT/'G0_TAU_576.csv' if arm=='G0' else normalize_trace(arm))]
        need(len(tau)==1728,'tau coverage')
        writecsv(OUT/'ALL_ARM_TAU_1728.csv',tau)
        gate_file=gate('design',OUT/'G0_TAU_576.csv')
        status=rd(gate_file)['status']
        stage='P4_POST_GATE_SWAP'
        fallback='STOP_GLOBAL_SWAP_DIAGNOSTIC'
        mark(stage)
        swap(gate_file)
        stage='FINAL_INTEGRITY'
        mark(stage)
        frozen()
        writej(OUT/'G2_DESIGN_SCORE_RESULT_RECORD.json',dict(
             status=status,gate_sha256=sha(gate_file),recorded_at_kst=now(),
             first_score_freeze_sha256=sha(OUT/'G2_FIRST_SCORE_FREEZE_RECORD.json'),
             g0_sha256=sha(OUT/'G0_REGRESSION_EVIDENCE.zip'),
             accepted_row_summary_sha256=sha(OUT/'G2_ROW_SET_PAIRING_SUMMARY.json'),
             repeat_audit_sha256=sha(OUT/'G2_R02_REPLAY_BYTE_AUDIT.json'),
             swap_record_sha256=sha(OUT/'post_gate_global_swap/GLOBAL_SWAP_RECORD.json'),
             same_binary_replay='PASS',independent_peeling_and_score='PENDING_EXTERNAL_REVIEW',
             independent_stage2_read_crc_audit='NOT_VERIFIED',
             raw_stage2_reads_retained=False,raw_stage2_consensus_retained=False,
             heldout_accessed=False,reserved_families_accessed=False))
    except Exception as e:
        status=e.code if isinstance(e,Stop) else fallback
        writej(OUT/'STOP_RECORD.json',dict(status=status,at_kst=now(),phase=stage,
             exception=type(e).__name__,message=str(e),traceback=traceback.format_exc(),
             g0_actual_regression_started=g0_started,g2_replay_started=g2_started,
             g2_score_gate_created=(OUT/'G2_SCORE_GATE.json').is_file(),
             heldout_accessed=False,reserved_families_accessed=False))
        print(status, e, flush=True)
    mark('PACKAGING_'+status)
    if (OUT/'P0_STOP_EVIDENCE'/OLD_STOP).is_file():
        bundle(status)
    print('FINAL',status,flush=True)
    return 2 if (OUT/'STOP_RECORD.json').exists() else 0

if __name__=='__main__':
    sys.exit(main())
