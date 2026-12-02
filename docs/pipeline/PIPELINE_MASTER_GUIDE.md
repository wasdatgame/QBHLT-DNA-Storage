# QBHLT 실행 파이프라인 보존 기술서

연구 보존 Phase 4 · 2026-11-28 KST

## 보존 범위와 사용 권한

이 기술서는 QBHLT의 Local·Global 부호화, 두 단계 복호, 통계 판정까지의 실제 실행 환경과 본실험 전 준비 방법을 설명한다. §7 G2 전체 TUNING과 §8 G2CONFIRM1의 현존 동결 기준을 중심으로 정리했다. Phase 3은 보고서·지표·통계·수학 증거의 원본 위치이며, Phase 4는 코드·바이너리·환경·명령·승인·영수증의 보존을 담당한다.

보존 작업은 기존 승인이나 동결 코드에 실행 권한을 추가하지 않는다. 이 단계에서는 실행 파일 기동, 복원 시험, 후보 성능 측정, 원본 삭제·이동을 수행하지 않았다. 구 HELDOUT의 보호 영역은 별도 승인 범위로 두고 Phase 3의 공개된 공식 결과를 인용한다.

## 재사용 경로

| 유지할 기능 | 동결된 기존 기준 | 후속 연구에서 필요한 조치 |
| --- | --- | --- |
| 입력·부호화·Pool | 원본 JPG, 변환된 source symbol, 인코더, PMF Loader, 입력 순서와 Pool binding | 새 규칙·namespace·자원 계획을 먼저 고정하고, 검증된 입력 방식의 범위에서 별도 binding 생성 |
| 사전 계측·정규화 | 공개 G0 회귀, §7 정규화 v3, H15/H20 공통 구간 검증 | 계약이 같은 경우 재사용. 단위 구조를 변경할 경우 별도 호환성 검증 |
| 실행·운영 | §7 Controller v2, §8 wrapper, Windows Job Object, 용량·RAM 보호, 완료 영수증 | 새 명령·출력 루트·동결 manifest·승인을 바인딩하고 검수 |
| 통계·검산 | §7 분석, §8 확증 분석, 10,000회 32-prefix paired bootstrap 및 최소 원자료 검산 | 모집단·검열·추론 규약을 재등록하고, 평가 전에 분석 입력과 승인 근거 고정 |

## 원본 식별과 바이트 보존

`PIPELINE_DEPENDENCY_MANIFEST.csv`가 복원 인벤토리다. 행마다 원래 경로, 역할, 버전 또는 SHA-256 식별자, 근거, 선언·현재 해시, 논리 크기, 보존 객체와 상태를 기록한다. `VAULT/sha256`은 내용이 동일한 바이트를 한 번만 저장한다. 경로가 다른 동일 내용 파일도 manifest에서는 별도 행으로 유지한다. Vault 안의 파일명은 SHA-256이므로 절대 경로, 파일명, 분기 역할은 manifest에서 복원해야 한다.

선언 해시와 대조해 일치한 항목, 현재 읽은 바이트만 검증한 항목, 제자리 참조 및 검증이 필요한 항목을 따로 조회한다. 승인 JSON이나 완료 영수증은 원본 바이트로 보존하되 새 승인 증거로 사용하지 않는다. 해시 대조는 파일 정체성을 검증한다. Windows의 실제 DLL 탐색 순서, 재설치, 컴파일 산출물 동등성, 원래 실행의 환경 동일성은 Phase 5에서 시험한다.

## 기술 안내서 구성

1. 환경 설치와 해시 확인은 `PIPELINE_SETUP_GUIDE.md`.
2. 신규 실험 준비는 `PRELAUNCH_WORKFLOW.md`.
3. 승인된 실험 시작·모니터링·재개는 `PIPELINE_EXECUTION_GUIDE.md`.
4. 증거를 이용한 기존 결과 검산과 환경 복원은 `REPRODUCTION_GUIDE.md`.
5. 오류 분류와 복구 절차는 `TROUBLESHOOTING_GUIDE.md`.
6. 경량화 판단은 `ARCHIVE_RETENTION_CLASSIFICATION.csv` 및 `STORAGE_REDUCTION_ESTIMATE.md`.
