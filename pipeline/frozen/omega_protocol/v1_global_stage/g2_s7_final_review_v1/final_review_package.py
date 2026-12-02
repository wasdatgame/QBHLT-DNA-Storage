"""Seal the approved preparation evidence. This module cannot start production."""
from scope import *
import zipfile

def final():
    f=pins()
    a=jd(OUT/'H20_PUBLIC_G0_WINDOWS_VERIFICATION.json')
    s=jd(OUT/'H20_SYNTHETIC_BOUNDARY_VERIFICATION.json')
    d=jd(OUT/'DISK_AND_WORKER_FINAL_REVIEW.json')
    c=jd(OUT/'RETENTION_MEASUREMENTS.json')
    ob=jd(OUT/'STAGE2_READ_STREAM_OBSERVER.json')
    verified_inputs=[info(x['path'],x['sha256']) for x in jd(PRE/'REVIEW_UPLOAD_INDEX.json')['files']]
    stop(len(verified_inputs)==65 and not (PRE/'m').exists(),'STOP_FROZEN_ARCHIVE_OR_OUTPUT_SCOPE')
    stop(a['status']==s['status']==c['status']==ob['status']=='PASS','STOP_FINAL_CHECK_RESULT')
    v=a['new_check']
    stop(v['stage2_direct_observed_file_count']==ob['matched_barcodes'],'STOP_FINAL_OBSERVER_LINK')
    freeze=dict(at_kst=kt(),status='NORMALIZER_V3_FROZEN_BEFORE_WHOLE_TUNING_G2_RESULT_ACCESS',
        original=info(OUT/'section7_normalize_v2_original.py',f['normalizer']['sha256']),
        updated=info(OUT/'section7_normalize_v3.py'),dependency=info(OUT/'h20_common.py'),
        original_common=info(PRE/'prelaunch_common.py'),diff=info(OUT/'NORMALIZER_V2_TO_V3.diff'),
        rule=info(RULE),analysis=f['analysis'],unchanged_production_cell_commands=f['command'],
        verifier=info(OUT/'verify_h20.py'),native_windows_evidence=info(OUT/'H20_PUBLIC_G0_WINDOWS_VERIFICATION.json'),
        synthetic_evidence=info(OUT/'H20_SYNTHETIC_BOUNDARY_VERIFICATION.json'),
        test_observer_used_as_production=False,whole_tuning_executed=False,old_or_new_heldout_accessed=False)
    record('NORMALIZER_FINAL_FREEZE.json',freeze)
    final_status='READY_FOR_FINAL_LAUNCH_REVIEW' if d['status']=='MEASURED_PLAN_FITS_CURRENT_VOLUME' else d['status']
    record('FINAL_LAUNCH_REVIEW_STATUS.json',dict(status=final_status,at_kst=kt(),full_tuning_execution_authorized=False,
        whole_tuning_read_crc_peeling_executed=False,old_or_new_heldout_accessed=False,immutable_output_deleted=False,
        immutable_encodings_and_reference_archive_hashes_verified=verified_inputs,command_unchanged=f['command'],
        normalizer_freeze=info(OUT/'NORMALIZER_FINAL_FREEZE.json'),observed_native_check=v,
        retention=info(OUT/'DISK_AND_WORKER_FINAL_REVIEW.json'),
        op_requirements_pending=['Separate team execution approval','Activate and verify proposed live disk guard in production',
           'Full approved G0 79872/79872 tau regression before G2 analysis',
           'Conditional H20 actual receipts before accepting extension output']))
    st=d['storage_estimate']; pr=d['operational_proposal']
    gb=lambda b:f'{b/1e9:.2f} GB'
    mb=lambda b:f'{b/1e6:.2f} MB'
    table='\n'.join(f"| {x['workers']} | {x['throughput_cell_minute']:.2f} | {x['max_host_cpu_pct']:.1f}% | "
        f"{gb(x['peak_native_descendant_ws_bytes'])} | {gb(x['min_host_available_ram'])} | "
        f"{gb(x['actual_logical_peak_with_8_retained'])} | {mb(x['sampled_tmp_logical_peak'])} |" for x in d['resources'])
    raw15=st['compressed']['H15']; raw20=st['compressed']['H20']
    report=f"""# QBHLT G2 §7 최종 실행 전 검수

상태는 **{final_status}**이다. 공개 G0 r02 trial 1의 Windows 시험과 합성 시험을 수행했다. 전체 TUNING Read·CRC·Peeling과 HELDOUT에는 접근하지 않았다. 기존 인코딩 검수 ZIP 65개와 실행 명령의 SHA-256을 재확인했다.

## H20 공통 구간

정상 H20에서 해시 테이블 예약 크기가 달라지면서 equation_order의 나열 순서가 바뀌었다. v2는 공통 계측 CSV의 전체 바이트를 대조해 이를 거부했다. v3는 공통 fallback_per_trial.csv의 바이트를 대조하고, 채택 File/Folder ID, 복구 수, 불일치, 성공 플래그를 포함한 계측 CSV의 다른 필드와 원본 행 순서를 유지한다. equation_order는 중복 없는 동일 ID 집합 안에서의 순열만 허용한다. τ는 H20의 15,000 초과 성공을 H15의 INF로 접어 대조한다.

- Stage 1 원본 Read와 CRC consensus 각각 {v['stage1_read_files']}개, 공통 체크포인트 {v['checkpoints_equal']:,}행, τ {v['tau_common_matches']}개가 일치했다.
- Windows 격리 관찰용 바이너리로 {ob['matched_barcodes']}개 barcode의 순서 있는 공통 Stage 2 Read {ob['framed_read_records']:,}개를 각각 양쪽에서 비교했다. 각 H15·H20의 계측, 체크포인트, 요약과 프로필은 동결 바이너리 출력과도 바이트 일치했다. 동결 바이너리는 Stage 2 Read 문자열을 직접 저장하지 않는다. 본실험의 증거는 동일 풀·Stage 1 원자료·RNG·바이너리·공통 체크포인트 연결이다. 관찰용 바이너리는 검증 범위에만 사용했다.
- Windows 변조 시험 {len(a['negative_cases'])}개와 합성 경계 시험 {len(s['tests'])}개를 통과했다. v2, v3, 변경 diff와 의존성 해시는 NORMALIZER_FINAL_FREEZE.json에 있다.

## 저장공간

C: 가용 공간은 {gb(d['current_free_bytes'])}였다. H15 과거 18개 Cell 영수증과 공개 G0의 H15·H20 실측을 사용했다. H20 동결 명령은 H15의 Stage 1 Read·consensus를 재사용하므로 별도로 저장하는 H20 증분만 계산했다.

| 항목 | 값 |
| --- | ---: |
| 관측 H15 Cell 비-ceiling 보존량 중앙값 | {mb(d['observed_sample_sizes']['archived_H15_non_ceiling_median'])} |
| 관측 H15 Cell 비-ceiling 보존량 최대 | {mb(d['observed_sample_sizes']['archived_H15_non_ceiling_max'])} |
| 관측 H20 추가 할당 추정, Cell당 | {mb(d['observed_sample_sizes']['observed_H20_additional_per_cell'])} |
| H15 원본 총 보존량 추정 | {gb(st['H15_retained_orig_bytes'])} |
| 조건부 H20 추가 원본 보존량 추정 | {gb(st['H20_further_retained_orig_bytes'])} |
| 공개 H15 원본 → tar.xz | {mb(raw15['source_bytes'])} → {mb(raw15['archive_bytes'])} |
| 공개 H20 증분 원본 → tar.xz | {mb(raw20['source_bytes'])} → {mb(raw20['archive_bytes'])} |
| H15 시작 권장 여유 | {gb(st['H15_minimum_recommended_start_free_bytes'])} |
| H20 포함 시작 권장 여유 | {gb(st['H15_plus_H20_minimum_recommended_start_free_bytes'])} |

권장 여유는 원본과 검수 아카이브를 함께 보존하는 안이다. tar.xz 복원 결과 {c['total_restore_sha256_matches']:,}개 파일의 크기와 SHA-256이 원본과 일치했다. 파일별·분류별 수치는 CELL_STORAGE_MEASUREMENTS.csv 및 COMPRESSION_MEASUREMENTS.csv에 있다. NTFS 파일 할당은 클러스터 반올림 추정이며 디렉터리 메타데이터와 전체 G2의 최대 점유량이 미검증이다. 기존 동결 자료는 삭제·이동하지 않았다.

## 병렬 운영

동일한 공개 Cell 8개를 설정별로 서로 다른 경로에 재현했다. 각 native 내부 worker는 1이었다. 각 설정에서 동일성 검사를 통과했다.

| 워커 | Cell/분 | 호스트 CPU 최고 | 하위 프로세스 WS 최고 | 호스트 가용 RAM 최저 | 8개 보존 트리 peak | tmp 관측 peak |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{table}

**4-worker 권장.** 6·8은 격리 벤치마크이며 기존 실행 준비의 생산 상한은 4다. 약 1초 간격의 표본에서 관측한 최고치로 전체 실행의 순간 peak를 보증할 수 없다.

작업당 예약 {gb(pr['per_worker_reservation_bytes'])}, 4개 동시 예약 {gb(pr['active_four_worker_reserve_bytes'])}, 아카이브 버퍼 {gb(pr['archive_assembly_buffer_bytes'])}, 복구 여유 목표 {gb(pr['persistent_emergency_free_space_target_bytes'])}를 제안한다. 가용 공간 {gb(pr['active_work_dynamic_stop_floor_bytes'])} 미만에서 새 투입을 차단하고, 작업 예약 초과·복구 여유 침범 예상·감시 불명 시 Job Object STOP과 영수증 보존으로 전환한다. 압축을 이유로 원본을 삭제하지 않는다. 다음 phase의 남은 공간을 재대조한다. 생산 가드 결합, 별도 팀 실행 승인과 실행 단계의 G0 τ 79,872/79,872 관문이 남아 있다.

패키지에는 두 원본 trace와 fallback_per_trial.csv를 포함했다. 모든 원본 Read와 복원 기록은 지역 감사 폴더에 보존했다. RETENTION_MEASUREMENTS.json에 경로와 원본·복원 해시를 연결했다.
"""
    with (OUT/'FINAL_LAUNCH_REVIEW_REPORT.md').open('x',encoding='utf8',newline='\n') as stream:stream.write(report)
    bundle=OUT/'SECTION7_FINAL_LAUNCH_REVIEW.zip'
    assets={p.name:p for p in OUT.iterdir() if p.is_file() and p.suffix in ('.json','.md','.txt','.py','.diff','.csv')}
    assets.update({'frozen/prelaunch_common.py':PRE/'prelaunch_common.py','frozen/section7_analysis.py':P/'section7_analysis.py',
       'frozen/immutable_rules.md':RULE,'frozen/independent_encoding_verdict.md':DL/'G2_전체TUNING_인코딩_독립검산_판정문_2026-11-25.md',
       'frozen/claude_previous_review.md':DL/'G2_전체TUNING_실행직전_검수의견_2026-11-25.md',
       'ob/isolated_trace_observer.cpp':OUT/'ob/isolated_trace_observer.cpp'})
    for phase in ('H15','H20'):
        for path in ('r02_t01.csv','fallback/fallback_per_trial.csv','logs/trace_COMMAND.json','logs/trace_EXIT.json'):
            key='native/'+phase+'/'+path;assets[key]=OUT/key
    assets['native/H15/stage1.csv']=OUT/'native/H15/local/decode_results_all.csv'
    assets['native/H15/ceiling.csv']=OUT/'native/H15/ceiling/ceiling.csv'
    for w in (4,6,8):
        for name in ('RESOURCES.csv','RESULT.json'):
            key=f'bench/{w}/{name}';assets[key]=OUT/key
    checksum={p:sha(x) for p,x in assets.items()}
    with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as file:
        for name,p in sorted(assets.items()):file.write(p,name)
        file.writestr('MEMBER_SHA256SUMS.txt',''.join(f'{x}  {n}\n' for n,x in sorted(checksum.items())))
    with zipfile.ZipFile(bundle) as file:
        stop(set(file.namelist())==set(checksum)|{'MEMBER_SHA256SUMS.txt'},'STOP_PACKAGE_MEMBER_LIST')
        for path,want in checksum.items():
            with file.open(path) as f2:
                stop(hashlib.file_digest(f2,'sha256').hexdigest()==want,'STOP_PACKAGE_MEMBER_HASH '+path)
    receipt=info(bundle)
    record('FINAL_LAUNCH_REVIEW_PACKAGE_RECEIPT.json',dict(status='BYTE_VERIFIED',members=len(assets)+1,package=receipt))
    with (OUT/'SHA256SUMS.txt').open('x',encoding='utf8',newline='\n') as sums:
        sums.writelines(f'{dig}  {name}\n' for name,dig in sorted({**checksum,bundle.name:receipt['sha256']}.items()))
    print(json.dumps(dict(status=final_status,package=receipt,freeze=freeze['updated']),ensure_ascii=False))
if __name__=='__main__':
    final()
