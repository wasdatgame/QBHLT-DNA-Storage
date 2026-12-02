# 후속 연구용 사전 준비 절차

`FUTURE_RESEARCH/RESEARCH_CONFIG_TEMPLATE.json`은 후속 연구 계획 양식이다. 현재 동결 Controller의 입력 스키마가 아니므로 파일을 작성하는 것만으로 명령이 생성되거나 실험이 시작되지 않는다. 항목별 지원 여부는 `PARAMETER_SUPPORT.json`, 단계별 재사용 연결은 `PRELAUNCH_STAGE_MAP.json`에 있다.

| 단계 | 입력·작업 | 확인할 증거 |
| --- | --- | --- |
| 1 | Local·Global PMF와 기준선의 후보 ID 등록 | 역할, 로더, 파일 SHA-256, 미승인 평가 금지 상태 |
| 2 | 기존 분포 도구로 PMF/CDF 검사 | 유한·음이 아닌 값, 합·지원·단조 CDF, 끝값 및 실제 loader representation |
| 3 | Phase 2 방식으로 수학 사전검토 | 모멘트, 이상화 Coverage, 잔여 Degree와 적용 한계. 구 HELDOUT을 후보 설계에 사용하지 않음 |
| 4 | 실험 모집단·검열·판정 확정 | family, prefix, file, trial, 실패 처리, 멈춤·확장·독립검수 규칙 |
| 5 | 새 Seed namespace 계획과 충돌 점검 | 이전 등록부, 명세의 생성 함수, 파생 seed 역할별 충돌표 |
| 6 | CRN·paired 대응 검증 | source/local/global/sampling/channel seed, 고정 키, 순서, prefix 기반 유효 seed |
| 7 | 승인된 인코딩 실행 준비 | 실제 바이너리·DLL·입력·PMF·명령의 동결 목록 |
| 8 | DNA 제약과 payload 확인 | GC·Homopolymer 및 XOR 표현 검사, 성공·실패·부분 출력 분리 |
| 9 | 동일 Local 및 Global 적용 확인 | H·oligo Local 동일성, Global degree, degree가 동일한 행의 neighbor, 난수 대응 |
| 10 | Pool 조립 | 순서·커버리지·의도된 누락·입력 해시. 미완성 가닥은 포함하지 않음 |
| 11 | 실제 명령 생성 | 명령별 argv/env/cwd/Evidence의 결합, Cell 전체의 누락과 중복 검사 |
| 12 | Controller 연결 확인 | 동결 해시·명령 ledger·승인 스키마·출력 루트·분석 관문의 실제 연결 |
| 13 | 용량·메모리 확인 | 작업별 NTFS 할당량, 최대 동시 예약, 압축 중 중복 점유, 전체 H15/H20 planning budget와 STOP 조건 |
| 14 | 독립 사전검수 묶음 | 검수 가능한 작은 묶음, 원본 경로·크기·SHA-256, 큰 파일의 제자리 목록 |
| 15 | 승인 대기 | 분석·정규화·Bootstrap·명령을 먼저 동결하고 정확한 검수와 별도 승인 기록 |

## 실험 구성에서 바꿀 수 있는 범위

검증된 PMF 로더는 기존 지원도와 파싱 형식에 맞춘 새 PMF를 읽는다. 기존 자료에는 degree와 binary64 값을 표현하는 16자리 16진수 쌍 형식이 있다. 대상 loader별 형식과 플래그를 실제 build·명령에서 확인한다. 등록부에 seed namespace를 적기만 하면 seed가 자동 생성된다고 가정하지 않는다.

동결 실행에서 쓴 원본 심볼·Local·Global 가닥 구조, 32-prefix, 평가군과 정책 B, 64 family×13 trial, H 그리드, worker 상한과 분석 계약은 기존 검수 범위다. 네이티브 소스 일부가 인자를 받아도 Controller·Pool·정규화·분석의 일관 지원을 의미하지 않는다. `PARAMETER_SUPPORT.json`에는 현재 그대로 사용 가능한 배치 설정과 신규 바인딩·코드·검수가 필요한 값을 항목별로 표시했다. §7 공개 G0 회귀와 §8 신규 확증 검증은 동일 목적의 단계가 아니므로 섞지 않는다.

## 실험 규모별 준비 예

소규모 탐색은 공개되거나 설계에 승인된 표본으로 준비한다. 입력·출력 보호를 유지하면서 후보와 표본이 이후 확인용과 교차하지 않도록 한다. 전체 TUNING은 모집단을 고정하고 §7의 명령 결합 및 전수 G0 회귀 관문 패턴을 이용한다. 확증 준비는 새 namespace와 입력·후보 동결, 신규 인코딩 검수, 독립 사전검수, 별도 성능 실행 승인 순서로 진행한다. 이미 완료한 결과에서 후보·평가 기준을 다시 결정하지 않는다.

과거 준비기 `preflight_b.py`에는 구 HELDOUT의 분석 동결 manifest에 대한 절대 프로젝트 참조가 있다. 소스는 보존했다. 제한 자료 없이 재사용하려면 별도 승인한 fixture 또는 대체 참조가 있어야 한다.
