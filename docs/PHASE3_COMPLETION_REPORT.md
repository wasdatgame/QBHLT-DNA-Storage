# Phase 3 완료 및 Phase 4 인계

2026-11-28 KST · 기술보고서 v1.0

개별 PDF 9권·통합본 1권, 편집본, 수학·통계 근거와 벡터 그래프, 검수 원문을 보존했다. 전체 보존량은 **90,444,294 B (90.44 MB)**다. PDF 합계는 878,825 B다. 선별 보존한 원본 사본은 144개·89,069,524 B이며 모두 원본과 해시가 일치했다.

## 분량과 크기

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

파일별 해시와 출처 ID는 [DOCUMENT_MANIFEST.csv](DOCUMENT_MANIFEST.csv)와 [SHA256SUMS.txt](SHA256SUMS.txt)에 기록했다. 원본 실경로와 사본 대조는 [SOURCE_COPY_MANIFEST.csv](ANALYSIS_DATA/SOURCE_COPY_MANIFEST.csv)에 있다.

## 검증 및 정본 보존

- 글꼴 내장, 수식·숫자 읽기 검증, 목차 링크·북마크 및 잘림 검사에 통과했다. Poppler로 PDF 82쪽을 모두 렌더링했고, 페이지 배치와 수식·표·그래프의 대표 페이지를 시각 점검했다.
- 독립 Local 8.54%, 독립 Global 2.30%, 동일 TUNING의 탐색적 누적 10.42%를 각각의 비교군과 분모에 연결했다.
- H₀.₉₀ 정의와 특정 심볼 미연결 확률 상한을 명시한 v1.1 및 변경 diff를 별도로 기록했다. Phase 2 원본·계산 코드·공식 결과와 학교 제출용 v3를 유지했다.
- 새 실험·후보 설계·확증 재실행 또는 기존 원본 삭제·이동을 하지 않았다.

## 미확인과 제외 범위

- 전 연구의 실제 생성 Read 수, CPU 시간과 복호 연산 총수는 NOT VERIFIED다. 일부 초기 실행일, 미등록 후보·철회 ε=.02 두 안의 정확한 PMF 및 초기 Local c-grid 실행 binary64도 미확인이다.
- 구 HELDOUT은 공개 결과와 판정에 한정했다. 원자료 τ와 재추출 인덱스 및 전체 격자 곡선은 이 패키지의 확인·보존 범위 밖이다.
- §8 τ는 Phase 2의 원본 Cell 표 기반 파생본을 보존했다. Claude 독립 τ 원본 바이트는 별도 제공이 확인되지 않았고 판정문에 해시만 인용한다.
- Stage 2 오류 Read·CRC 원문은 당시 계측 미저장이다. 두 실험 전체 rank는 대표 검산 범위 밖이다.

## Phase 4 인계

1. 해시 목록과 원본·사본 연결을 먼저 확인하고, 출력 재생성과 원출처 감사에 각각 필요한 자료를 구분한다.
2. [최소 증거 보존 계획](ANALYSIS_DATA/PHASE2/MINIMUM_EVIDENCE_RETENTION_PLAN.md)과 [동결 의존성 조사](ANALYSIS_DATA/PHASE1/PIPELINE_DEPENDENCY_MAP.md)에서 시작한다. Native binary·DLL·실행 명령·입력·seed·pool, 성공/실패와 운영 영수증을 함께 보존한다.
3. 희소 H나 채택 trace를 잃으면 요약 및 대표 계수 데이터에서 전체 행 연결을 복원할 수 없다. 원본 Cell 표·anchor는 τ 산출을 검증하며, 고정 τ·prefix 인덱스는 Bootstrap을 재생성한다. 실제 경량화 전 별도로 복원 및 무결성 확인 범위를 결정한다.

[마스터 인덱스](MASTER_DOCUMENT_INDEX.md) · [PDF 품질 기록](REVIEW_RECORDS/PDF_QUALITY_CHECK.json) · [정정 기록](REVIEW_RECORDS/PHASE2_CORRECTION_RECORD.md)
