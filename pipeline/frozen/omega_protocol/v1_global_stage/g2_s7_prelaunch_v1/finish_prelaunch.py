"""Seal completed readiness evidence and record actual outstanding launch blockers."""
from prelaunch_common import *
import zipfile,lzma,io, shutil
from controller_contract import estimate_retention

U=OUT/'review_upload'

def raw_bytes(path):
    with Path(path).open('rb') as stream:return stream.read()

def encoding_table():
    status=read(OUT/'G2A_ENCODING_INDEX.json')
    fail=read(OUT/'REVALIDATED_KNOWN_FAILURES.json')
    result={}
    headers=['r','prefix','status','disposition','local_oligos_or_partial','global_rows_or_partial',
        'same_degree_neighbors_checked','payload_xor_rows','DNA_rows','H_sha256','oligo_sha256','receipt_sha256',
        'logic_INF_count','ceiling_zeros','failed_global_slot']
    for b in status['receipts']:
        info(b['path'],b['sha256'])
        j=read(b['path'])
        o=j['observations']
        k=int(j['job']['sheet']['r']),j['job']['sheet']['prefix']
        check(k not in result,'STOP_ENCODING_TABLE_DUPLICATE')
        result[k]=(*k,o['status'],o['action'],o['local_oligos'],o['degree_rows'],o['same_degree_neighbors'],
                   o['payload_xor_rows'],o['DNA_rows'],o['H']['sha256'],o['oligo']['sha256'],b['sha256'],0,0,'')
    for f in fail['records']:
        k=f['r'],f['prefix']
        by_name={Path(x['path']).name:x['sha256'] for x in f['temporary_native_outputs']}
        result[k]=(*k,'GLOBAL_ENCODING_FAILURE','EXCLUDED_FROM_PHYSICAL_POOL',f['local_oligos_compared'],
                   f['global_oligos_written'],'','','',by_name['H_pending.txt'],
                   by_name['encoded_oligos.pending.txt'],by_name['encode_EXIT.json'],39,3,f['failing_global_slot'])
    check(len(result)==2048,'STOP_ENCODING_TABLE_POPULATION')
    with (OUT/'G2A_ENCODING_VERIFICATION_2048.csv').open('x',encoding='utf8',newline='') as fp:
        wr=csv.writer(fp,lineterminator='\n');wr.writerow(headers);wr.writerows(result[k] for k in sorted(result))

def lossless():
    original=Path(read(R/'TRIAL1_REPLAY_APPROVED_INDEX.json')[0]['reference'])
    # Byte test only, pinned specifically to the historical G0 sample.
    index=next(z for z in read(R/'TRIAL1_REPLAY_APPROVED_INDEX.json') if z['arm']=='G0' and z['r']==2)
    root=Path(index['reference'])
    f=root/'r02_t01.csv'
    att=info(f,index['comparison_hashes'][f.name])
    payload=raw_bytes(f)
    compressed=lzma.compress(payload,preset=3)
    dst=OUT/'LEGACY_G0_TRACE_XZ_FIXTURE.xz'
    with dst.open('xb') as stream:stream.write(compressed)
    check(lzma.decompress(raw_bytes(dst))==payload,'STOP_XZ_BYTE_MISMATCH')
    put(OUT/'LOSSLESS_RETENTION_FIXTURE.json',dict(status='PASS',source=att,compressed=info(dst),
         original_hash_matches_after_unpack=True,archive_test_scoped_to='already executed G0 TUNING r02 trial 1',raw_removed=False,
         production_archive_replacement_authorized=False))

def zip_small(target, files):
    manifest=[]
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for name,p in sorted(files.items()):
            manifest.append((name,info(p)))
            z.write(p,name)
        z.writestr('PACKAGE_SHA256SUMS.txt',''.join(f"{d['sha256']}  {name}\n" for name,d in manifest))
    with zipfile.ZipFile(target) as z:
        check(len(z.namelist())==len(manifest)+1,'STOP_META_ZIP_MEMBER_COVERAGE')
        for name,d in manifest:
            with z.open(name) as f:
                check(hashlib.file_digest(f,'sha256').hexdigest()==d['sha256'],'STOP_META_ZIP_HASH')
    bundle=info(target)
    check(bundle['bytes']<25_000_000,'STOP_META_ZIP_UPLOAD_FILE_SIZE')
    return dict(**bundle,members=len(manifest)+1)

def main():
    encoding_table()
    lossless()
    estimate_retention()
    cmd=read(OUT/'COMMAND_AND_NORMALIZER_FINAL_FREEZE.json')
    nr=read(OUT/'NORMALIZER_REGRESSION.json')
    k=read(OUT/'CONTROLLER_PRELAUNCH_AUDIT.json')
    disk=read(OUT/'DISK_AND_RETENTION_DECISION.json')
    enc=read(OUT/'G2A_ENCODING_INDEX.json')
    report=read(OUT/'REVALIDATED_KNOWN_FAILURES.json')
    archive=read(OUT/'ENCODING_REVIEW_PARTS_MANIFEST.json')
    check(nr['status']=='PASS' and k['status']=='PASS_WINDOWS_NON_SCIENCE_FIXTURE' and archive['status']=='PASS'
        and cmd['normalizer']['sha256']==nr['normalizer']['sha256']==digest(OUT/'section7_normalize_v2.py')
        and cmd['command']['sha256']==digest(OUT/'CELL_COMMANDS_1664.jsonl'),
        'STOP_READINESS_FINAL_INVARIANT')
    risks=dict(
      official_status='STOP_SECTION7_H20_RETENTION_CAPACITY_UNVERIFIED',technical_evidence_ready_for_review=True,
      team_option_a='RECORDED',formal_execution_authorized=False,recorded_at_kst=now(),
      scope='Encoding-only and historical/synthetic verification',
      scientific_matrix=dict(verified_G2a_successes=enc['success'],reused=enc['reused'],new_success=enc['new_success'],
        new_encoder_calls=1760,new_G2a_losses_vs_G0=report['new_losses'],known_both_arm_failures=[['r21','TCG'],['r49','GAG']],
        predicted_logical_INF_per_arm_for_known_encoding_failures=78,known_ceiling_zero_per_arm=6,measurement_cells=1664),
      remaining=dict(require_disk_guard_and_retention_approval='Physical H20 peak and failure/transient space NOT VERIFIED; regulate and approve additional output/retention space.',
        whole_G0_replay_guard='79,872/79,872 exact tau required following separately approved G0 replay and before G2 analysis',
        H20_and_31_prefix_stage2='Native 31-prefix Stage2 and H15 common comparison in actual H20 NOT RUN. Full synthetic H20 validation passed.',
        full_production_controller_lifecycle='Isolated Windows receipt-based stop/resume and archived trial1 verified. Actual production admissions and completed measurement receipts have not run.',
        independent_review='PENDING reviewer',
        team_execution_approval='SEPARATE REQUIRED'),
      prohibited_actions=dict(whole_tuning_read_crc_peeling=False,new_heldout=False,old_heldout_access=False,reserved_evaluation_repeated=False),
      file_hashes={name:info(OUT/name) for name in (
         'PROTOCOL_DEVIATION_DECISION_FINAL.json','CELL_COMMANDS_1664.jsonl','CELL_COMMANDS_AUDIT.json',
         'POOL_BINDINGS_128.json','section7_normalize_v2.py','NORMALIZER_REGRESSION.json','COMMAND_AND_NORMALIZER_FINAL_FREEZE.json',
         'G2A_ENCODING_VERIFICATION_2048.csv','G2A_ENCODING_INDEX.json','REVALIDATED_KNOWN_FAILURES.json',
         'CONTROLLER_PRELAUNCH_AUDIT.json','DISK_AND_RETENTION_DECISION.json','LOSSLESS_RETENTION_FIXTURE.json',
         'ENCODING_REVIEW_PARTS_MANIFEST.json')})
    put(OUT/'SECTION7_PRELAUNCH_STATUS.json',risks)
    detail=f"""# QBHLT G2 §7 실행 전 최종 검수 안내

상태는 **STOP_SECTION7_H20_RETENTION_CAPACITY_UNVERIFIED**입니다. 운영 코드·1,664개 명령·정규화·인코딩의 독립 검산 자료는 준비했습니다. 팀의 (가) 결정과 절차 이탈은 최종 기록에서 확인할 수 있습니다.

- G2a 성공 2,046개. 기존 검증본 288개를 재사용하고 1,758개를 신규 인코딩했습니다. r21/TCG와 r49/GAG의 Global 실패를 올바른 G2a 환경으로 재확인했습니다. 양쪽 pool의 해당 미완성 가닥은 제외하고 각 arm의 논리적 78개 INF 및 6개 ceiling=0을 유지합니다.
- 832 Cell/arm의 실제 native argv, 풀·출력 경로, outer trial과 internal trial, 각 prefix Local/Global seed와 Sampling seed를 동결했습니다. r21·r49의 52개 Cell은 46,500 가닥·93개 Local barcode로 연결했습니다. 18개 기존 trial 1은 동일 입력 및 원본 증거를 검증해 재사용 대상으로 고정했습니다.
- 정규화 계산부는 합성 전체 모집단 79,872 Unit/arm과 H15/H20 예외를 시험했습니다. 기존 G0·G1 TAU 전체를 읽어 논리 키를 대조했고, 기존 비예약 G0 r02 trial 1과 G1 r01 trial 1 원자료에서 조건당 96개 τ를 동일하게 추출했습니다. 기존 문서화된 G0 누락 78개만 INF로 보강했습니다.
- 승인된 실제 실행 시 전체 G0 τ 79,872/79,872가 일치해야 G2 분석으로 넘어갑니다. H20의 H15 공통 구간 검증은 정규화 코드에 고정했고 실제 데이터 검사는 조건부 확장 이후입니다.
- 현재 C: 가용 공간 {disk['current_free_bytes']:,} B. 기존 H15/H20 합산 추정 {disk['unpadded_combined_estimate']:,} B와의 차이는 {disk['headroom_unpadded']:,} B입니다. 25% 여유 시나리오까지는 {disk['shortfall_to_illustrative']:,} B 부족합니다. 파일 할당·실패 attempt·임시 출력이 겹칠 때의 실제 피크는 미검증입니다. 다른 승인된 볼륨에 H20과 검수 출력을 두거나 추가 용량을 확보한 뒤 재측정하고, 작업 단위 예약·조기 STOP을 검증해야 합니다. 승인되지 않은 삭제나 이동은 하지 않았습니다.
- 전체 Read·CRC·Peeling 성능 실행, 예약 점검 재평가, 신규 또는 기존 HELDOUT 접근을 수행하지 않았습니다.

## Claude에 올릴 파일

1. `00_PREREVIEW.zip`은 1,664개 실제 명령과 SHA-256, pool manifest, 정규화 소스와 회귀, Controller 검증, 기존 이탈 원본, 인코딩 검증표 및 각 원자료 ZIP 목록을 담습니다.
2. `ENC_01.zip`–`ENC_64.zip`은 family별 원본 H·oligo와 공용 소스를 포함합니다. 검산자는 필요한 family부터 열 수 있습니다. 두 실패 쌍의 실패 코드와 부분 G0/G2a 출력은 각각 해당 family ZIP에 있습니다.
3. 공용 폴더에 모을 경우 각 ZIP의 `encoding/` 멤버만 공용 폴더에 추출하고, ZIP 루트의 `FILE_MANIFEST.csv`는 각 ZIP에서 읽거나 고유 이름으로 보존하세요. 재결합 작업은 필요하지 않습니다. SHA-256은 각 원본 파일과 모든 ZIP에 대해 제공됩니다.
"""
    with (OUT/'SECTION7_PRELAUNCH_REPORT.md').open('x',encoding='utf8',newline='\n') as f:f.write(detail)
    docs={p.name:p for p in OUT.iterdir() if p.is_file() and p.suffix in ('.md','.csv','.json','.py','.jsonl','.txt','.xz')}
    docs.update({
     'frozen/section7_analysis.py': P/'section7_analysis.py',
     'frozen/rules_v1_0.md':RULE,
     'frozen/TUNING_BOOTSTRAP_INDICES.jsonl':P/'TUNING_BOOTSTRAP_INDICES.jsonl',
     'frozen/TUNING_UNIT_KEYS_79872.csv':P/'TUNING_UNIT_KEYS_79872.csv',
     'frozen/frozen_g0_g1_regression.json':R/'REGRESSION_G0_G1_BASELINE.json',
     'frozen/earlier_controller_trial1_audit.json':R/'CONTROLLER_REPLAY_AUDIT.json',
     'frozen/earlier_controller_lifecycle.json':R/'CONTROLLER_LIFECYCLE_FIXTURE.json',
     'frozen/stage_contract_reference.json':P/'STAGE_CONTRACT_REFERENCE.json',
     'frozen/readiness_controller.py':R/'readiness_controller.py',
     'frozen/windows_process_tree_v8.py':G/'g1_tuning/windows_process_tree_v8.py',
     'frozen/G2a_LOADER_INPUT.pmf':PMF,
     'frozen/G2a.cdf.f64le':CDF,
     'frozen/native_G0_canonical.pmf':G/'global_build/NATIVE_G0_CANONICAL.pmf',
     'frozen/RB1_B_global.c':G/'global_build/RB1_B_global.c',
     'frozen/RB1_B_binary_build_record.json':G/'global_build/build_RB1_B.invocation.json',
     'frozen/ceiling_driver.cpp':G.parent/'v1_diagnostics/instrumentation/ceiling_driver.cpp',
     'frozen/baseline_TUNING_SEED_SUBSET.csv':G.parent/'v1_baseline/TUNING_SEED_SUBSET.csv',
     'frozen/baseline_TUNING_PREFIX_ASSIGNMENTS.csv':G.parent/'v1_baseline/TUNING_PREFIX_ASSIGNMENTS.csv',
    })
    opening=zip_small(U/'00_PREREVIEW.zip',docs)
    products=[opening]+[n['zip'] for n in archive['archives']]
    put(OUT/'REVIEW_UPLOAD_INDEX.json',dict(files=products, total_ZIPs=len(products),
           zip_total_bytes=sum(x['bytes'] for x in products), reassembly_required=False))
    files={**docs,'REVIEW_UPLOAD_INDEX.json':OUT/'REVIEW_UPLOAD_INDEX.json'}
    files.update({f"review_upload/{Path(x['path']).name}":Path(x['path']) for x in products})
    with (OUT/'SHA256SUMS.txt').open('x',encoding='utf8',newline='\n') as f:
        for name,p in sorted(files.items()):
            f.write(f'{digest(p)}  {name}\n')
    print(json.dumps(dict(status=risks['official_status'],upload=opening,free=disk['current_free_bytes']),ensure_ascii=False))
if __name__=='__main__':
    main()
