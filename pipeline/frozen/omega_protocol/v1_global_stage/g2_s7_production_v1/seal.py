"""Bind the completed audit to the exact launch source and package it for independent review."""
from production import *
import zipfile,shutil,hashlib
from datetime import datetime,timedelta,timezone

def info(p):
    p=Path(p)
    return dict(path=str(p),sha256=digest(p),bytes=p.stat().st_size)
def main():
    audit=['PRODUCTION_SCHEDULER_REGRESSION.json','PRODUCTION_FULL_DAG_AUDIT.json',
           'PRODUCTION_PUBLIC_WINDOWS_AUDIT.json','PRODUCTION_BOUNDARY_FINAL.json']
    saved={name:read(HERE/name) for name in audit}
    need(all(x['status']=='PASS' for x in saved.values()),'STOP_FINAL_TEST_NOT_PASS')
    need(not (HERE/'live_state').exists() and not (PRE/'m').exists(),'STOP_PRODUCTION_FILES_CREATED')
    b=saved['PRODUCTION_SCHEDULER_REGRESSION.json']['tests']
    dag=saved['PRODUCTION_FULL_DAG_AUDIT.json']
    win=saved['PRODUCTION_PUBLIC_WINDOWS_AUDIT.json']
    f=read(FINAL/'NORMALIZER_FINAL_FREEZE.json')
    files={name:info(HERE/name) for name in ('production.py','dispatch.py','capacity.py','frozen_inputs.py')}
    for key in ('updated','dependency','analysis','unchanged_production_cell_commands'):
        dt=f[key];bind(dt['path'],dt['sha256'])
    reviewer=bind(Path('$USER_PROFILE/Downloads/G2_전체TUNING_최종실행전_검수의견_2026-11-25.md'),
                  '6bc227ebb888a2973dcb541b3699eb2fe98c0773550519049d7f0bac42d817a3')
    need(len(win['tree_empty_receipts'])==11 and b['force_stop']['four_job_objects_empty'] and
         dag['g2_not_dispatched_on_mismatch'],'STOP_AUDIT_SCOPE_BINDING')
    prior=read(OLD/'REGRESSION_MATRIX.json')
    historical=[r for r in prior['cases'] if r.get('HELDOUT_incident') and r['HELDOUT_incident']!='v8.2 RAM']
    need(len(historical)==7 and all(r['result']=='PASS' for r in historical),'STOP_HISTORICAL_EVIDENCE_COVERAGE')
    now=datetime.now(timezone(timedelta(hours=9))).isoformat()
    freeze=immutable(HERE/'PRODUCTION_CONTROLLER_FREEZE.json',dict(at_kst=now,code=files,
        dependencies={str(p):h for p,h in runtime_dependencies().items()},
        frozen_science={k:f[k] for k in ('updated','dependency','analysis','unchanged_production_cell_commands')},
        reviewer_doc=info(reviewer),launch_authority='LAUNCH_BLOCKED_PENDING_INDEPENDENT_REVIEW_AND_TEAM_APPROVAL'))
    immutable(HERE/'HELDOUT_REGRESSION_BINDING.json',dict(without_heldout_performance_access=True,
        source_prior_matrix=info(OLD/'REGRESSION_MATRIX.json'),disk_failures=historical,
        actual_production_binding=dict(shared_volume='thresholds.external, independent NTFS scope; applies to v4, v8.1, v8.2 cleanup',
         v5_and_v6_temp_publication='rename_and_rebase[0:3] in actual scheduler',
         v7_stale_cumulative='four_and_resume + rename_and_rebase; new ledger schedules a reservation once and converts to current allocated receipt',
         unsafe_conditions=['floor_minus_one','actual task overrun','monitor unreadable','hash corruption','low RAM stays low'])))
    free=shutil.disk_usage(HERE).free
    need(free>=388_000_000_000,'STOP_FINAL_VOLUME_BELOW_REVIEW_GUIDE',free)
    immutable(HERE/'FINAL_CONTROLLER_STATUS.json',dict(status='READY_FOR_INDEPENDENT_LAUNCH_AUDIT',
        launch_gate='LAUNCH_BLOCKED',at_kst=now,free_C_bytes=free,freeze=info(freeze),test_evidence={n:info(HERE/n) for n in audit},
        unfrozen_changes_to_science=False,full_tuning_ran=False,old_heldout_performance_access=False,new_heldout_ran=False,
        policy={'per_active_owner':TASK,'maximum_workers':MAX_WORKERS,'process_threads':1,
                'new_admission_floor':ADMISSION_FLOOR,'emergency_floor_actual_drain_policy':EMERGENCY_FLOOR,
                'H15_start_guide':H15_GUIDE,'H20_increment_guide':H20_INCREMENT_GUIDE},
        not_verified=['Full-duration production throughput, absolute per-cell temporary allocation, and maximum post-signal write are not bounded by the fixture.',
                      'Production full G0 79,872-unit scientific replay has not run.',
                      'Synthetic stage gate exercises all H15 keys; raw H20 normalization exercised on a real public G0 cell, not all production raw H20 cells.'],
        no_production_process_started=True))
    s=b['force_stop'];alloc=max(x['bytes'] for x in win['allocation_per_selected_phase'])
    report=f"""# G2 §7 Production Controller 독립 실행 검수

**READY_FOR_INDEPENDENT_LAUNCH_AUDIT · LAUNCH_BLOCKED**

Production 진입점은 production.py이다. 별도 팀 승인 기록과 독립 검수 증거 SHA-256을 요구한다. 승인 없이 호출한 시험은 새 측정 폴더나 live_state를 만들기 전에 차단됐다.

동결 명령 1,664개와 128개 pool 및 물리 입력을 해시로 대조했다. 명령의 command, cwd와 과학·경로 환경을 읽어 Job Object에 직접 전달한다. 실측 시험에서는 공개 G0 r02 및 r21의 출력 루트만 격리 경로로 옮겼다. Production 명령 파일은 바뀌지 않았다. H15의 G0 832 Cell 완료 → 동결 τ 관문 79,872/79,872 → G2a 832 Cell 허용 순서를 코드와 전체 크기 합성 시험으로 확인했다. G0의 1건 차이는 G2a 투입과 분석을 모두 차단했다. 동결 지표 계산은 결과 확정 시 한 번만 수행한다.

## 용량, 정산과 실패 분리

작업당 **0.40 GB**, 동시 **1.60 GB**, 4-worker, native 1-thread. 새 투입은 실제 C: 여유 **22.60 GB 이상** 및 활성 슬롯·가용 RAM 검사를 거친다. 진행 중에는 공용 가용 공간을 복구 여유와 남은 예약에 대조하고, 작업 한도에는 그 작업의 NTFS AllocationSize와 소유 영수증만 사용한다. 작업 종료 시 현재 할당량으로 정산한다. 전체 볼륨 감소를 작업에 귀속하지 않는다. 일시적인 유휴 RAM 부족은 제한적으로 재측정하고 지속 부족은 차단한다.

- 공개 native Cell의 해당 단계 최대 최종 할당량은 {alloc/1e6:.2f} MB였다. 합성 writer의 실제 할당량 {b['task_limit']['actual_ntfs']/1e6:.2f} MB는 작업 한도에서 차단됐다.
- 22.60 GB 경계와 그보다 1바이트 작은 값의 투입 여부를 각각 확인했다. 외부 여유 감소 주입 600 MB는 자기 작업 한도에 귀속되지 않았다.
- 실파일을 쓰는 네 Job Object에서 부족 감지 후 추가 논리 쓰기 {s['additional_logical_bytes_after_pressure']/1e6:.2f} MB, 네 트리 완전 종료 판정까지 {s['drain_wall_seconds']:.3f}초를 관측했다. 이 시험에서 NTFS 예약은 닫힐 때 반환되므로 논리 증가량과 최종 할당 차이를 별도 보고한다. 공간 신호는 주입했으며 쓰기와 Windows 트리 종료는 실제였다.
- 임시 영수증 및 droplets 정상 이름 변경 3건, 기존 예약이 남지 않는 경계, 실제 관측 실패·파일 손상 및 잔여 RAM 실패의 차단을 시험했다. 부하 시험의 초기 NTFS 순증가 가정은 잘못되었고 초기 기록을 보존했다.
- 실제 Windows 작업 중단에서 부분 파일 4건을 해시로 보존하고, 동일 명령으로 네 작업을 재개했다. 정상 완료한 별도 네 작업은 재사용됐으며 파일·Seed 계약 이상을 차단했다. 중복 프로세스와 미승인 실행도 차단됐다.

## H20, 진단과 보존

개별 공개 G0 두 Cell에서 192개 τ가 기존과 일치했다. r21 물리 barcode 93개와 논리 96개를 유지했다. G0 r02에서는 Production 영수증 변환이 동결 v3에 H15/H20 원본 Read 입력, 공통 체크포인트와 방정식 정보를 정확히 전달했다. 정상 확장은 통과했고 공통 결과 변조는 거부했다. 해당 공개 native 11개 호출의 Job Object 트리는 모두 비어 있었다. 합성 전체 모집단 시험에서 분석 결과와 영수증이 재시작 후에도 그대로였다. 압축은 원본을 남긴 채 별도 아카이브를 만들고 구성원 해시를 복원 기준으로 확인한다. 패키지에 공개 H20 아카이브와 영수증을 포함했다.

## 용량과 검증 범위
재측정 C: 가용 {free/1e9:.2f} GB. 기존 실측 가이드 H15 330 GB, H20 포함 388 GB를 유지했다. 확장이 발생할 때는 기존 H15를 다시 예약하지 않고 H20 증분과 가용 공간을 따로 확인한다. 0.40 GB와 22.60 GB 기준은 격리에서 검증됐으며 샘플 밖의 전체 본실험 최대 쓰기량을 증명하는 수치는 아니다. 실제 전체 G0 τ 관문은 별도 승인 후 실행 시 충족해야 한다. 이번에 G2 전체 TUNING과 신규 HELDOUT은 실행하지 않았으며 기존 HELDOUT 성능 파일도 열지 않았다.
"""
    (HERE/'PRODUCTION_LAUNCH_AUDIT_REPORT.md').write_text(report,encoding='utf8',newline='\n')
    items={p.name:p for p in HERE.iterdir() if p.is_file() and p.suffix in ('.py','.json','.md','.txt')}
    items.update({
        'frozen/claude_review.md':reviewer,
        'frozen/cell_commands_1664.jsonl':Path(f['unchanged_production_cell_commands']['path']),
        'frozen/section7_normalize_v3.py':Path(f['updated']['path']),
        'frozen/h20_common.py':Path(f['dependency']['path']),
        'frozen/section7_analysis.py':Path(f['analysis']['path']),
        'runtime/operating_guard.py':OLD/'operating_guard.py',
        'runtime/readiness_controller.py':G/'g2_s7_readiness_v1/readiness_controller.py',
        'historical/previous_regression_matrix.json':OLD/'REGRESSION_MATRIX.json',
        'public/H20_raw.tar.xz':bind(win['archives'][-1]['path'],win['archives'][-1]['sha256'])
    })
    for p in ('native/control/events.jsonl','scheduler/burst_pressure/control/events.jsonl',
              'scheduler_initial/burst_pressure/control/events.jsonl'):
        items['fixtures/'+p]=HERE/'fixtures'/p
    for loc in win['tree_empty_receipts']:
        p=Path(loc)
        items['public/'+p.relative_to(HERE/'fixtures/native/control').as_posix()]=p
    dictionary={k:digest(v) for k,v in items.items()}
    target=HERE/'SECTION7_PRODUCTION_CONTROLLER_REVIEW.zip'
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for n,p in sorted(items.items()):z.write(p,n)
        z.writestr('MEMBER_SHA256SUMS.txt',''.join(f'{h}  {n}\n' for n,h in sorted(dictionary.items())))
    with zipfile.ZipFile(target) as z:
        need(set(z.namelist())==set(items)|{'MEMBER_SHA256SUMS.txt'},'STOP_REVIEW_BUNDLE_CONTENT')
        for n,h in dictionary.items():
            with z.open(n) as f:need(hashlib.file_digest(f,'sha256').hexdigest()==h,'STOP_REVIEW_MEMBER_HASH',n)
    with (HERE/'SHA256SUMS.txt').open('x',encoding='utf8',newline='\n') as index:
        for n,h in sorted({**dictionary,target.name:digest(target)}.items()):index.write(f'{h}  {n}\n')
    print(json.dumps(dict(status='READY_FOR_INDEPENDENT_LAUNCH_AUDIT',zip=info(target),freeze=info(freeze),members=len(items)+1),ensure_ascii=False))
if __name__=='__main__':main()
