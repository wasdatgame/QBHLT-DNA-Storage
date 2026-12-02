# QBHLT DNA 저장 연구

QBHLT는 모의 DNA 저장 시스템에서 복구에 필요한 Read를 줄이는 연구입니다. Quad-Block은 파일별 Local LT 블록 3개와 세 파일을 연결하는 Global LT 블록으로 구성합니다. Abundance 및 삽입·삭제·치환 오류를 적용한 Read는 Consensus와 CRC를 거쳐 Local peeling으로 전달됩니다. Local 복구 실패 시 Global 방정식을 추가합니다.

- **Local 독립 확증**에서 RB1은 기대 Read를 **8.54%** 줄였습니다.
- **Global 독립 확증**에서 RB1 Local과 정책 B를 고정했을 때 G2a는 G0 대비 기대 Read를 **2.30%** 더 줄였습니다.
- **탐색적 TUNING**에서 공통 모집단을 기준으로 누적 **10.42%**가 관측됐습니다. 두 독립 확증의 수치는 서로 다른 연구에서 얻었으므로 합산하지 않습니다.

Global G1은 Gate B에서 실패했습니다. 후속 분석에서는 계수행렬이 Full rank여도 잔여 Degree 1 방정식이 부족하면 peeling이 멈출 수 있음을 확인했습니다. G2a의 개선 주장은 RB1 Local, 정책 B 및 검증된 시뮬레이션 조건에 한정합니다. 실제 DNA 합성과 전체 시스템의 전역 최적성은 검증 범위 밖입니다. 후속 연구는 별도 데이터에서 stopping set, abundance, fallback 알고리즘의 영향을 확인할 수 있습니다.

## 시작 방법

1. [연구 통합 보고서](docs/research_reports/00_QBHLT_RESEARCH_ARCHIVE_COMPLETE.pdf), [최종 연구 인계](verification/reviews/FREEZES_AND_HANDOFF/FINAL_RESEARCH_HANDOFF_ORIGINAL.md)를 읽으세요.
2. Python 3.12에서 `python -B tests/verify_checkout.py`를 실행하면 전체 파일 해시, τ에서 계산한 공식 곡선·H₀.₉₀·기대 Read, Bootstrap 20,000회와 구조적 Rank·Peeling 24건을 검증합니다.
3. 네이티브 r02/t01 재현은 [환경과 로컬 바인딩 절차](environment/NATIVE_RESTORE.md)를 따릅니다. Vault와 64개 보충 기록을 사용한 공개 Cell 복원은 Phase 5에 기록했습니다. 전체 Cygwin 재설치, 완전한 생산 Controller 실행과 원자료부터의 전수 채널 재생은 미검증입니다.
4. 신규 후보는 [설정 양식](configs/RESEARCH_CONFIG_TEMPLATE.json)과 [사전 준비 절차](docs/pipeline/PRELAUNCH_WORKFLOW.md)로 시작합니다. PMF 지원도 확인, 새 Seed namespace 및 짝 비교 고정, Pool과 명령 연결, 독립 사전검수 및 별도 실행 승인 순으로 진행합니다.

기존 바이트를 유지한 코드는 `pipeline/frozen`, 개인정보를 치환한 참고본은 `pipeline/reference`에 있습니다. 참고본은 재바인딩과 재검증이 필요합니다. 대표 Rank 자료는 계수만 제공합니다. 실제 RHS, 전체 Cell 원본 표, 권한 미확인 네이티브 코드 및 데이터는 [로컬 보존 목록](archive_manifest/EXCLUSIONS.csv)에서 위치와 해시를 확인할 수 있습니다.

네이티브 로더만 확인하려면 `python -B tests/verify_native_pmf.py --gcc <gcc 경로>`를 실행하세요. 임시 폴더에서 추적된 헤더를 컴파일하고 RB1·G2a의 기존 CDF 바이트와 대조합니다.
