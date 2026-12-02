"""Seal read-only research inputs and independently reviewable operational evidence."""
from controller import *
from scope import pins,info,kt
import csv,shutil,zipfile

def main():
    initial=pins()
    reports=['REGRESSION_MATRIX.json','COMMAND_BINDING_AUDIT.json','FOUR_WORKER_GUARD_AUDIT.json',
        'ANCHOR_REGRESSION.json','ANALYSIS_CONNECTION_AUDIT.json','PUBLIC_NATIVE_PIPELINE_AUDIT.json']
    passed={name:read(OUT/name) for name in reports}
    verify(all(x['status']=='PASS' for x in passed.values()),'STOP_AUDIT_INCOMPLETE')
    verify(not (PRE/'m').exists(),'STOP_PRODUCTION_OUTPUT_ROOT_EXISTS')
    hist=[x for x in passed['REGRESSION_MATRIX.json']['cases'] if x['HELDOUT_incident']]
    verify(len(hist)==8,'STOP_HISTORICAL_PATTERN_COUNT')
    with (OUT/'HELDOUT_STOP_8_REGRESSION.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['historical_case','safe behavior','status','evidence'])
        for x in hist:
            writer.writerow([x['HELDOUT_incident'],x['case'],x['result'],json.dumps(x['evidence'],ensure_ascii=False)])
    prior_disk=read(FINAL/'DISK_AND_WORKER_FINAL_REVIEW.json')
    preserved=read(FINAL/'RETENTION_MEASUREMENTS.json')
    live=shutil.disk_usage(OUT).free
    old=info(PRE/'controller_contract.py')
    new={p.name:info(p) for p in (OUT/'controller.py',OUT/'controller_v2.py',OUT/'operating_guard.py',
                                  OUT/'public_pipeline.py',OUT/'analysis_pipeline.py')}
    review_status='STOP_SECTION7_PRODUCTION_CONTROLLER_BINDING_UNVERIFIED'
    receipt(OUT/'OPERATIONAL_AUDIT_FREEZE.json',dict(
       status='FROZEN_AUDIT_FIXTURE_BEFORE_G2_PERFORMANCE_ACCESS',at_kst=kt(),before=old,new=new,
       normalizer=initial['normalizer'],unchanged_frozen_command=initial['command'],analysis=initial['analysis'],
       original_immutable_encodings_verified_from_bindings=True,no_heldout_inputs_opened=True,
       research_method_changed=False,preserved_protocol_deviation=info(PRE/'PROTOCOL_DEVIATION_DECISION_FINAL.json')))
    evidence={name:info(OUT/name) for name in reports}
    receipt(OUT/'SECTION7_OPERATIONAL_AUDIT_STATUS.json',dict(status=review_status,at_kst=kt(),evidence=evidence,
      G2_full_read_decode_performance_started=False,heldout_old_access=False,heldout_new_launched=False,
      ready_for_independent_evidence_review=True,ready_for_production_launch_audit=False,
      live_C_available_bytes=live,
      earlier_review_policy_not_overwritten=True,thresholds_exercised_in_isolated_fixture_bytes=
       dict(task=400_000_000,volume_emergency=20_000_000_000,archive_buffer=1_000_000_000,
            cumulative_cap='fixture-only injection; no production cap applied',ram_floor=3_000_000_000,ram_per_active_slot=700_000_000),
      outstanding=['Wire the audited guard and immutable receipts to the fixed production path, full 1664 cell invocation and restart coordinator.',
                   'Bind the actual live disk and RAM operating policy in the production coordinator. Fixture settings are not production authorization.',
                   'Exercise complete production dry-run orchestration, including receipt-driven H20 adoption and r56/TACC tail diagnostics. Public G0 H20 and synthetic two-arm H20 branch are verified separately.',
                   'Retain authenticated external checkpoint roots / in-production process identity evidence. This audit uses full cryptographic re-verification once per resume in fixture scope; no cross-run mtime-only shortcuts.',
                   'After independent review and separate execution approval, pass exact 79872 historical/new G0 tau before any G2 interpretation.'],
       production_decline='No executable production launch path enabled. No run plan or old output mutated.'))
    bare=passed['REGRESSION_MATRIX.json']; runs=passed['PUBLIC_NATIVE_PIPELINE_AUDIT.json']['runs']; cmd=passed['COMMAND_BINDING_AUDIT.json']
    public_txt='\n'.join(f"- {x['key']} · 실제 호출 {x['stage_count']}개 · 기존 τ {x['previous_tau_matches']}개 일치 · 물리 barcode {x['physical_barcodes']}개" for x in runs)
    doc=f"""# G2 전체 TUNING 운영 감사

**{review_status}**

이번 버전은 격리 Controller까지 검증했다. 전체 1,664개 실제 실행 명령·128개 pool과 구성 파일 {cmd['hashes_of_physical_pool_members']:,}개의 동결 해시는 일치한다. 실제 생산 경로에 이 Controller를 연결한 최종 상태와 생산 디스크·RAM 정책은 아직 미검증이다. 기존 HELDOUT 원본을 열거나 신규 HELDOUT, G2 전체 Read·복호·성능 실험을 실행하지 않았다.

## 확인한 범위

- 이전 HELDOUT 중단 8건을 모사한 정상 경로와 별도의 실제 오류 차단을 포함해 회귀 {len(bare['cases'])}/{len(bare['cases'])} PASS. v5 초기 건의 정확한 파일은 과거 기록에 없어서 같은 이름 변경 경쟁을 모사했다.
- 실제 NTFS FileStandardInfo AllocationSize를 파일별로 읽었다. 작업 출력·임시 파일·영수증의 할당량을 별도로 집계했다. C: 전체 여유량은 공용 공간 안전에만 사용했다. 외부 볼륨 변화, 파일 이름 변경, 영수증 검증·예약 해제를 분리했다.
- 실제 Windows 4개 자식 동시 실행, 별도 프로세스의 Controller 중복 진입과 다섯 번째 작업 차단, Job Object 트리 종료를 확인했다. RAM 부족은 안전하게 주입했다. 유휴·종료 검증이 있을 때 최대 3회 측정으로 회복을 확인하고, 지속 또는 종료 미확인은 중단했다.
- 원본 파일의 전체 SHA-256을 재개 시 한 번 검증하고, 확인한 동일 영수증은 해당 세션에서 다시 계산하지 않았다. 독립 영수증 해시 앵커를 추가했다. 영수증 없는 부분 출력, 해시 손상, Seed·입력 변경, 완료 영수증 소실은 차단했다. 영속 NTFS 변경 증거 기반 증분 검증은 미도입이다.

## 공개 G0와 분석 연결

{public_txt}

r02의 Windows H15↔H20 공통 검사에서 정규화 v3가 실제 단계 출력을 소비했다. r21의 물리 31-prefix와 논리 모집단 96개를 확인했다. 공개 G0 첫 재개에서 튜플과 JSON 배열 형식 차이가 STOP을 일으켜 원인을 보존했다. v2는 문자열 직렬화 기준으로 계약을 정규화했고, 기존 두 작업을 새 native 호출 없이 재사용했다. 실제 Windows 호출 영수증에서 트리 종료를 확인했다.

합성 두 arm 각각 79,872개는 정규화 v3에서 §7 분석 입력으로 연결했다. G0 τ 차이 및 입력 누락·중복은 차단했다. H20 조건과 별도 여유 확인, 기존 H15 공통 τ 보존, family 64개 출력, 복원 해시 대조를 확인했다. H20 전체 원시 출력은 공개 Windows Cell에서 따로 검증했다. 생산 규모의 1,664개 H20 원시 입력 일괄 연결, r56/TACC 별도 진단의 실제 오케스트레이션과 생산 재개 경계는 남았다.

## 현재 용량과 보존

실측 C: 가용 공간 {live/1e9:.2f} GB. 원본·검수 압축본을 함께 보존하는 기존 측정 기반 시작 권장치는 H15 {prior_disk['storage_estimate']['H15_minimum_recommended_start_free_bytes']/1e9:.0f} GB, H20 포함 {prior_disk['storage_estimate']['H15_plus_H20_minimum_recommended_start_free_bytes']/1e9:.0f} GB다. 절대 피크 상한은 미검증이다. 지난 공개 압축 검증 {preserved['total_restore_sha256_matches']}/426 파일에 더해 이번 두 공개 trace를 복원해 해시를 대조했다. 기존 동결 원본을 삭제하거나 이동하지 않았다.

0.40 GB 작업 예약과 기존 22.60 GB 보수적 여유는 격리 관측치와 대조했다. 이 검수만으로 운영 설정을 변경하지 않았다. 새 Controller는 활성 작업의 실제 점유와 남은 예약을 분리하며, 실제 생산 경로에서 활성 writer 종료 전의 여유와 H20 진입 기준을 최종 연결해야 한다. 원본 삭제를 전제로 용량을 차감하지 않는다.
"""
    with (OUT/'OPERATIONAL_AUDIT_REPORT.md').open('x',encoding='utf8',newline='\n') as fp:fp.write(doc)
    files={p.name:p for p in OUT.iterdir() if p.is_file() and p.suffix in ('.py','.md','.json','.csv','.txt')}
    files.update({'frozen/prelaunch_controller_contract.py':PRE/'controller_contract.py',
        'frozen/readiness_controller.py':RID/'readiness_controller.py',
        'frozen/full_plan.jsonl':Path(initial['command']['path']),'frozen/pool_bindings.json':PRE/'POOL_BINDINGS_128.json',
        'frozen/section7_normalize_v3.py':Path(initial['normalizer']['path']),'frozen/h20_common.py':FINAL/'h20_common.py',
        'frozen/section7_analysis.py':Path(initial['analysis']['path']),'frozen/disk_measurement.json':FINAL/'DISK_AND_WORKER_FINAL_REVIEW.json',
        'frozen/v3_native_window_audit.json':FINAL/'H20_PUBLIC_G0_WINDOWS_VERIFICATION.json'})
    for x in ('g0_r02','g0_r21'):
        p=OUT/'fixtures/public_native'/x/'COMPLETE.json'
        files['native/'+x+'/COMPLETE.json']=p
        stage=p.parent/read(p)['attempt']/'payload'
        files['native/'+x+'/NORMALIZED_INTAKE.json']=stage/'NORMALIZED_INTAKE.json'
        for r in stage.rglob('*_EXIT.json'):files['native/'+x+'/'+r.relative_to(stage).as_posix()]=r
    dig={n:sha(p) for n,p in files.items()}
    bundle=OUT/'G2_SECTION7_OPERATIONAL_AUDIT_REVIEW.zip'
    with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for n,p in sorted(files.items()):z.write(p,n)
        z.writestr('MEMBER_SHA256SUMS.txt',''.join(f'{v}  {k}\n' for k,v in sorted(dig.items())))
    import hashlib
    with zipfile.ZipFile(bundle) as z:
        verify(set(z.namelist())==set(files)|{'MEMBER_SHA256SUMS.txt'},'STOP_ZIP_MEMBER_LIST')
        for n,want in dig.items():
            with z.open(n) as stream:
                verify(hashlib.file_digest(stream,'sha256').hexdigest()==want,'STOP_ZIP_MEMBER_HASH',n)
    with (OUT/'SHA256SUMS.txt').open('x',encoding='utf8',newline='\n') as f:
        f.writelines(f'{v}  {k}\n' for k,v in sorted({**dig,bundle.name:sha(bundle)}.items()))
    print(json.dumps(dict(status=review_status,package=info(bundle),frozen_materials=len(files)),ensure_ascii=False))
if __name__=='__main__':main()
