import hashlib, json, sys, zipfile
from datetime import datetime,timedelta,timezone
from pathlib import Path

from readiness_controller import rd,record,sha

OUT=Path(__file__).resolve().parent
G=OUT.parent
P=G/'g2_tuning_section7_prep_v1'
Q=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
KST=timezone(timedelta(hours=9))
R=G/'g2_design_score_2026_11_24_v2'/'input_packet'/'G2_RULES_v1_0_IMMUTABLE.md'

def info(p):
    return {'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
def newly_written(file, contents):
    with file.open('x',encoding='utf8',newline='\n') as f:
        f.write(contents)
def zip_items(target, items):
    digests={name:sha(path) for name,path in items.items()}
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,path in sorted(items.items()):
            z.write(path,name)
        z.writestr('PACKAGE_CONTENT_SHA256SUMS.txt',''.join(f'{h}  {name}\n' for name,h in sorted(digests.items())))
    with zipfile.ZipFile(target) as z:
        assert len(z.namelist())==len(digests)+1 and set(z.namelist())-{'PACKAGE_CONTENT_SHA256SUMS.txt'}==set(digests)
        for name,want in digests.items():
            with z.open(name) as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==want,name
    return dict(**info(target),members=len(digests)+1)
def main():
    keyfiles=('NINE_ORIGINALS_MANIFEST.csv','SECTION7_NINE_ORIGINALS_REVIEW.zip','SECTION7_ANALYSIS_CHRONOLOGY_DEVIATION.json',
       'REGRESSION_G0_G1_BASELINE.json','LEGACY_G0_G1_BOOTSTRAP_REPLICATES.csv','CONTROLLER_REPLAY_AUDIT.json',
       'CONTROLLER_LIFECYCLE_FIXTURE.json','CONTROLLER_FULL_SCOPE_PLAN_1664.json','TRIAL1_REPLAY_APPROVED_INDEX.json',
       'FAILED_PAIR_WINDOWS_CRN_AUDIT.json','DISK_RETENTION_SAFETY.json','WINDOWS_VOLUME_OBSERVATIONS.csv',
       'SECTION7_READINESS_REPORT.md','CONFIRM_ANALYSIS_PREPARATION_FREEZE.json','CLAUDE_SECTION8_REVIEW_REQUEST.md',
       'SECTION7_INPUT_BINDINGS_AND_FAILURE_EVIDENCE.json','STATIC_BINDING_CHECK_INITIAL_OBSERVATION.txt')
    read=rd(OUT/'REGRESSION_G0_G1_BASELINE.json')
    disk=rd(OUT/'DISK_RETENTION_SAFETY.json')
    rep=rd(OUT/'CONTROLLER_REPLAY_AUDIT.json')
    partial=rd(OUT/'FAILED_PAIR_WINDOWS_CRN_AUDIT.json')
    chronology=rd(OUT/'SECTION7_ANALYSIS_CHRONOLOGY_DEVIATION.json')
    original_review=rd(P/'G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json')
    review_path=Path(original_review['review_path'])
    assert sha(review_path)==original_review['review_sha256']
    assert read['status']=='PASS' and rep['trial1_replay_cells']==18 and len(partial['records'])==2
    record(OUT/'SECTION7_READINESS_STATUS.json',dict(
        status='SECTION7_LAUNCH_BLOCKED', recorded_at_kst=datetime.now(KST).isoformat(timespec='seconds'),
        launch_authorized=False, whole_tuning_read_decode_or_scoring_started=False, old_heldout_accessed=False,
        reserved_scoring_repeated=False, historical_rules_modified=False, team_decision=chronology['status'],
        R1_nine_byte_exact_originals='PASS', R2_prior_public_G0_G1_regression='PASS',
        R3_Windows_operational_lifecycle='PASS_ISOLATED_FIXTURE', R3_prior_trial1_cells_replayed=18,
        R3_prior_trial1_binary_content_comparisons=sum(x['byte_matches'] for x in rep['checks']),
        R3_full_logical_geometry='PASS_STATIC_1664_CELL_AND_79872_UNIT_KEYS',
        R3_full_native_controller='NOT_VERIFIED_PHYSICAL_POOL_OUTPUT_BINDING_AND_PRODUCTION_ADMISSION',
        R3_historic_failed_pairs='BOTH_HAVE_DOCUMENTED_G2a_GLOBAL_ENCODING_FAILURE_AND_1296_LOCAL_OLIGOS_AND_H_EDGE_LIST_MATCH_G0',
        R3_stage1_CRN='PASS_CONTROLLED_31_PREFIX_REPEAT_93_FILES_PER_PAIR',
        R3_stage2_CRN='PASS_COMMON_KEYS_AND_SEED_FORMULA_STATIC; FULL_NATIVE_31_PREFIX_NOT_VERIFIED',
        R3_G0_guard='REQUIRED_TAU_REGRESSION_79872_OF_79872_AFTER_G0_FULL_MEASUREMENT; NOT_RUN',
        R4_disk=dict(current_bytes=disk['current_free_bytes'], estimates=disk['prior_logical_estimates'],
                     observed_fixture_NOT_production=True, peak='NOT_VERIFIED'),
        section8='ARITHMETIC_AND_BOOTSTRAP_INPUTS_FROZEN; CLAUDE_REVIEW_AND_PRODUCTION_NORMALIZER_PENDING',
        retained_reserved_independent_verdict=info(review_path),
        prerequisites=['Team’s protocol-deviation disposition with no retroactive freeze',
                       'Independent Claude review of the readiness and separate §8 analysis',
                       'Resolve full runtime bindings, native asymmetric-pool evidence as applicable, nested H20 prefix check and actual disk admission/retention',
                       'Explicit separate team approval before any full TUNING run'],
        evidence={name:info(OUT/name) for name in keyfiles}))
    evidence={name:OUT/name for name in keyfiles+('SECTION7_READINESS_STATUS.json',)}
    for path in sorted(OUT.glob('*.py')):
        evidence[path.name]=path
    for folder in ('nine_originals','bindings'):
        for path in sorted((OUT/folder).rglob('*')):
            if path.is_file():
                evidence[path.relative_to(OUT).as_posix()]=path
    evidence['frozen_refs/G2_RULES_v1_0_IMMUTABLE.md']=R
    evidence['frozen_refs/G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json']=P/'G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json'
    evidence['frozen_refs/prior_reserved_independent_verdict.md']=review_path
    evidence['frozen_refs/TUNING_BOOTSTRAP_INDICES.jsonl']=Q/'TUNING_BOOTSTRAP_INDICES.jsonl'
    evidence['frozen_refs/CONFIRM_BOOTSTRAP_INDICES.jsonl']=Q/'CONFIRM_BOOTSTRAP_INDICES.jsonl'
    evidence['frozen_refs/PREFLIGHT_B_STATUS.json']=Q/'PREFLIGHT_B_STATUS.json'
    for root in ('trial1_replay','partial_fixture'):
        for receipt in sorted((OUT/root).glob('*/COMPLETE.json')):
            evidence[receipt.relative_to(OUT).as_posix()]=receipt
    focused=rd(OUT/'SECTION7_INPUT_BINDINGS_AND_FAILURE_EVIDENCE.json')
    for key in focused['historical_G0_failures']:
        for name,path in key['evidence'].items():
            file=Path(path['path'])
            assert sha(file)==path['sha256']
            evidence[name]=file
    target=OUT/'SECTION7_READINESS_REVIEW.zip'
    receipt=zip_items(target,evidence)
    assert receipt['bytes']<25000000,receipt
    receipt_path=OUT/'SECTION7_READINESS_REVIEW_RECEIPT.json'
    record(receipt_path,dict(**receipt, status='BYTE_VERIFIED',external_delivery=False,
                             excluded_large_native_payloads='Local retained artifact directories and receipt evidence; review covers the supplied byte comparisons.'))
    local=dict(evidence)
    local[target.name]=target
    local[receipt_path.name]=receipt_path
    newly_written(OUT/'SHA256SUMS.txt',''.join(f'{sha(path)}  {path.relative_to(OUT).as_posix() if path.is_relative_to(OUT) else path}\n' for name,path in sorted(local.items())))
    print(json.dumps(receipt,ensure_ascii=False))
if __name__=='__main__':
    main()
