# QBHLT 연구 보존 기술보고서 · 마스터 인덱스

버전 1.0 · 2026-11-28 KST

초기 LT·Quad-Block부터 G2CONFIRM1까지의 성과·기전·실패·운영을 보존한다. 개별 PDF와 통합본은 같은 표·그림 번호를 사용한다.

## PDF와 장별 편집본

| 권 | 제목 | PDF | 쪽 | 바이트 | 통합본 시작 쪽 | 편집본 |
|---|---|---|---:|---:|---:|---|
| 01 | 연구 총괄 보고서 | [PDF](PDF_REPORTS/01_RESEARCH_OVERVIEW.pdf) | 5 | 67,401 | 3 | [편집본](EDITABLE_REPORTS/01_RESEARCH_OVERVIEW.md) |
| 02 | QBHLT 시스템 구조 및 설계 보고서 | [PDF](PDF_REPORTS/02_SYSTEM_ARCHITECTURE.pdf) | 4 | 66,230 | 6 | [편집본](EDITABLE_REPORTS/02_SYSTEM_ARCHITECTURE.md) |
| 03 | Local Degree Distribution 최적화 보고서 | [PDF](PDF_REPORTS/03_LOCAL_DISTRIBUTION.pdf) | 6 | 67,199 | 8 | [편집본](EDITABLE_REPORTS/03_LOCAL_DISTRIBUTION.md) |
| 04 | Global Degree Distribution 최적화 보고서 | [PDF](PDF_REPORTS/04_GLOBAL_DISTRIBUTION.pdf) | 7 | 73,369 | 12 | [편집본](EDITABLE_REPORTS/04_GLOBAL_DISTRIBUTION.md) |
| 05 | 수학적 심층 분석 보고서 | [PDF](PDF_REPORTS/05_MATHEMATICAL_ANALYSIS.pdf) | 7 | 102,926 | 17 | [편집본](EDITABLE_REPORTS/05_MATHEMATICAL_ANALYSIS.md) |
| 06 | 통계적 심층 분석 보고서 | [PDF](PDF_REPORTS/06_STATISTICAL_ANALYSIS.pdf) | 6 | 69,305 | 22 | [편집본](EDITABLE_REPORTS/06_STATISTICAL_ANALYSIS.md) |
| 07 | 실패 사례 및 연구 한계 보고서 | [PDF](PDF_REPORTS/07_FAILURES_AND_LIMITS.pdf) | 5 | 67,283 | 26 | [편집본](EDITABLE_REPORTS/07_FAILURES_AND_LIMITS.md) |
| 08 | 수학적 근사 최적성과 후속 연구 방향 | [PDF](PDF_REPORTS/08_PROXY_OPTIMALITY_AND_FUTURE.pdf) | 4 | 67,206 | 29 | [편집본](EDITABLE_REPORTS/08_PROXY_OPTIMALITY_AND_FUTURE.md) |
| 09 | 전체 연구 규모 및 독립 검증 기록 | [PDF](PDF_REPORTS/09_SCALE_AND_INDEPENDENT_AUDIT.pdf) | 5 | 68,323 | 31 | [편집본](EDITABLE_REPORTS/09_SCALE_AND_INDEPENDENT_AUDIT.md) |
| 00 | 통합 기술보고서 | [PDF](PDF_REPORTS/00_QBHLT_RESEARCH_ARCHIVE_COMPLETE.pdf) | 33 | 229,583 | — | [편집 정본](EDITABLE_REPORTS/report_content.json) |

## 기계 판독 자료

- [Phase 1 연구 이력](ANALYSIS_DATA/PHASE1/EXPERIMENT_HISTORY.csv) · [후보별 결과](ANALYSIS_DATA/PHASE1/ALL_CANDIDATE_RESULTS.csv) · [자산 인벤토리](ANALYSIS_DATA/PHASE1/ARTIFACT_INVENTORY.csv)
- [Degree별 PMF와 CDF](ANALYSIS_DATA/PHASE2/results/DISTRIBUTION_ANALYSIS.csv) · [native 분포와 설정](ANALYSIS_DATA/DISTRIBUTIONS_NATIVE)
- [확보된 전 격자의 복구·비용 곡선](ANALYSIS_DATA/PHASE2/results/RECOVERY_AND_COST_CURVES.csv) · [보존 τ 원표](ANALYSIS_DATA/UNIT) · [§8 짝 τ의 Phase 2 파생본](ANALYSIS_DATA/PHASE2/results/S8_DERIVED_PAIRED_TAU.csv) · [§7·§8 동결 Bootstrap](ANALYSIS_DATA/BOOTSTRAP)
- [수학·통계 분석 표](ANALYSIS_DATA/PHASE2/results) · [대표 GF(2) 계수 및 RHS](ANALYSIS_DATA/PHASE2/results/RANK_CASE_INPUTS.jsonl.xz) · [Phase 2 원본 코드](ANALYSIS_DATA/PHASE2)
- [PDF용 벡터 그림](FIGURES/PUBLICATION) · [Phase 2 원본 SVG](FIGURES/PHASE2_ORIGINAL) · [독립 판정 및 승인 기록](REVIEW_RECORDS)
- [문구 정정 v1.1](EDITABLE_REPORTS/OPTIMALITY_AND_SENSITIVITY_ANALYSIS_v1_1.md) · [정정 기록](REVIEW_RECORDS/PHASE2_CORRECTION_RECORD.md)
- [최소 증거 보존 계획](ANALYSIS_DATA/PHASE2/MINIMUM_EVIDENCE_RETENTION_PLAN.md) · [원본·사본 SHA 대조](ANALYSIS_DATA/SOURCE_COPY_MANIFEST.csv)
- [문서별 페이지·크기·출처](DOCUMENT_MANIFEST.csv) · [SHA-256](SHA256SUMS.txt) · [완료 및 Phase 4 인계](PHASE3_COMPLETION_REPORT.md)

## PDF 내 출처 ID

| ID | 출처 | 설명 |
|---|---|---|
| P1 | [연구 이력·후보·자산 인덱스](<ANALYSIS_DATA/PHASE1/EXPERIMENT_HISTORY.csv>) | Phase 1의 날짜·범위·프로젝트 원출처 식별자. 후보 전수 표는 같은 디렉터리. |
| SYS | [QBHLT 구현과 파이프라인 지도](<ANALYSIS_DATA/PHASE1/PIPELINE_DEPENDENCY_MAP.md>) | 초기 코드, 입력 및 운영 단계의 의존성. 초기 인코더는 DISTRIBUTIONS_NATIVE에도 포함. |
| BASE | [기준군의 모집단 및 H90 비교](<ANALYSIS_DATA/PHASE2/results/BASELINE_ROSTER_DEMONSTRATION.csv>) | 실패 포함 전후 PT, 재검산 분모의 차이. |
| LPM | [Local PMF/CDF 정확 값과 RSD/RB1](<ANALYSIS_DATA/PHASE2/results/DISTRIBUTION_ANALYSIS.csv>) | K=288의 degree별 nominal 및 효과적 CDF 증분·binary64. Local c-grid의 덤프 상태 구분. |
| GPM | [Global 동결 정의 및 native PMF/CDF](<REVIEW_RECORDS/FREEZES_AND_HANDOFF/G2_CANDIDATE_REGISTRY.csv>) | G0·G1·G2a/b의 개별 파일은 ANALYSIS_DATA/DISTRIBUTIONS_NATIVE. |
| OL | [구 HELDOUT 공개 독립 판정과 공개 결과](<REVIEW_RECORDS/LEGACY_PUBLIC/HELDOUT_원자료_독립검수_판정문_2026-11-22.md>) | 동일 폴더의 Result Note. 8.54%, 전체 사전 지정 비교 및 주장 범위. |
| G1 | [G1 TUNING 독립 감사 및 공식 선언](<REVIEW_RECORDS/LEGACY_PUBLIC/G1_TUNING_원자료_독립검수_판정문_2026-11-19.md>) | 공식 후보 판정·44개 입력의 감사·384쌍 결정론 비교. 최종 선언은 동일 폴더. |
| TRACE | [Stage 2 설계용 확대 검산](<REVIEW_RECORDS/DESIGN_RESERVED/Stage2_Trace_설계용확대_독립검산_판정문_2026-11-24.md>) | 보관된 34,170 rows와 phase2 residual 관측을 연결. |
| DES | [G2 설계용 576의 독립 검산](<REVIEW_RECORDS/DESIGN_RESERVED/G2_설계용576_독립검산_판정문_2026-11-24.md>) | G0·G2a·G2b 설계비교. 짝의 원래 표는 ANALYSIS_DATA/UNIT/DESIGN. |
| RES | [G2 예약 점검 독립 검산](<REVIEW_RECORDS/DESIGN_RESERVED/G2_점검용288_독립검산_판정문_2026-11-24.md>) | r56/TACC t1 포함 288쌍의 관문. |
| S7 | [§7 전체 TUNING 독립 판정문](<REVIEW_RECORDS/S7/G2_전체TUNING_최종성능_독립검산_판정문_2026-11-27.md>) | 탐색적 지표, seed 묶음, H15, 129 native 표본. |
| S8 | [§8 G2CONFIRM1 공식 결과와 판정](<REVIEW_RECORDS/S8/Result_Note_G2_Section8_G2CONFIRM1_2026-11-28.md>) | 같은 폴더에 원본 독립 판정과 closure 및 최종 채택 기록. |
| RULE | [사전 선택·검증 규칙 v1.0 원본](<REVIEW_RECORDS/FREEZES_AND_HANDOFF/RULES_V1_IMMUTABLE.md>) | 준비 chronology의 절차 이탈 기록은 같은 폴더. |
| P2 | [Phase 2 결과 및 재계산 지도](<ANALYSIS_DATA/PHASE2/ANALYSIS_DATA_DEPENDENCY_MAP.md>) | 원천·기계판독 데이터 및 계산 코드. 원본 문서는 보존함. |
| RANK | [GF(2) 대표 계수/RHS와 결과](<ANALYSIS_DATA/PHASE2/results/RANK_CASE_INPUTS.jsonl.xz>) | 24건. 동반 STAGE1_RANK_RECOMPUTED, STAGE2_RANK_CASES 및 trace 해시. |
| BOOT | [§7·§8 공식 Bootstrap 데이터](<ANALYSIS_DATA/BOOTSTRAP/S8/BOOTSTRAP_REPLICATES.csv>) | S7/S8 양 폴더의 원본 인덱스, prefix 순서, 반복, 공식 결과. |
| MATH | [Phase 2 최종 검토 및 문구 정정](<REVIEW_RECORDS/PHASE2_FINAL_REVIEW_SUMMARY.md>) | 현 대화에서 수행한 독립 계산의 요약, 두 정정 및 해시. |
| OPS | [종료 인계 및 운영 원증거](<REVIEW_RECORDS/FREEZES_AND_HANDOFF/FINAL_RESEARCH_HANDOFF_ORIGINAL.md>) | §7 이탈 결정, §8 최초 STOP 및 재개 기록을 같은 폴더에 보존. |
| SCALE | [확인된 연구 규모와 범위](<ANALYSIS_DATA/PHASE1/RESEARCH_COMPUTATION_SCALE.md>) | 논리 단위와 native 실행 집계, 추정·미확인 항목. |

## 편집과 재생성

정본 원고는 EDITABLE_REPORTS/report_content.json이다. Markdown 장별 원고는 사람이 검토할 수 있도록 같은 내용으로 출력했다. 새 PDF를 만들 때는 정본을 수정하고 Python 3.12·ReportLab·Noto Sans KR Regular/Bold TrueType 환경에서 build_reports.py를 실행한다. Plot과 수치표는 이 패키지의 CSV와 JSON에서 읽는다. Poppler·Pillow·pypdf·pdfplumber가 있으면 check_pdf_quality.py로 읽기 및 렌더 점검을 재현할 수 있다.

ANALYSIS_DATA/PHASE2의 코드는 이전 단계의 원본 사본이다. 원자료 기반 전체 재계산에는 프로젝트 원본이 필요하다. PDF 생성 과정에서는 실험을 실행하지 않는다.
