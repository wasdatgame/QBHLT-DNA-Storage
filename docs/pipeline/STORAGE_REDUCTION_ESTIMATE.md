# 저장 공간 측정과 경량화 추정

프로젝트에서 접근이 허용된 파일 2,758,189개의 논리 크기 합은 **983,329,703,129 B (983.330 GB)**이다. 확인된 파일 고유 할당량은 **987,246,841,898 B (987.247 GB)**이다. C: 전체 측정값에는 프로젝트 밖 사용량도 포함된다. 스캔 종료 시 C: 실제 여유는 288,274,120,704 B (288.274 GB)이었다.

## 분류별 계측값

| 분류 | 기준 | 파일 수 | 논리 크기(B) | 측정 할당량(B) | 단일 링크 회수 후보(B) |
| --- | --- | ---: | ---: | ---: | ---: |
| A | 영구 보존·미분류 보호 | 1,512,307 | 282,149,792,701 | 285,211,152,970 | 0 |
| B | 보존 및 무손실 경량화 검토 | 861,515 | 249,386,345,005 | 251,016,254,656 | 0 |
| C | 재현 검증 후 삭제 검토 | 383,401 | 451,768,376,583 | 450,992,310,944 | 450,992,310,944 |
| D | 캐시·임시 후보 | 966 | 25,188,840 | 27,123,328 | 27,123,328 |

C·D의 단일 링크 회수 후보 합은 **451,019,434,272 B (451.019 GB)**이다. 이 값은 확인된 후보가 모두 허용될 때의 파일 데이터 할당량 기준 최대치다. Phase 5에서 복원과 의존성을 검증하고 별도 승인하기 전에는 회수 가능한 양을 확정하지 않는다. 이번에 확보한 용량은 **0 B**다. B의 압축 절감량은 **NOT VERIFIED**다. 이미 압축된 자료에 중복 압축 절감률을 적용하지 않았다.

## 할당량이 큰 C·D 범위

| 원래 프로젝트 상대 경로 | 분류 | 논리 크기(B) | 측정 할당량(B) | 단일 링크 회수 후보(B) |
| --- | --- | ---: | ---: | ---: |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g2_s7_prelaunch_v1 | C | 193,853,964,558 | 193,946,542,080 | 193,946,542,080 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g2_s8_preparation_v1 | C | 193,664,420,822 | 193,756,995,584 | 193,756,995,584 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g1_tuning | C | 30,047,533,651 | 30,076,287,248 | 30,076,287,248 |
| RESEARCH_TREE/omega_protocol/v1_baseline | C | 25,528,826,956 | 25,532,182,928 | 25,532,182,928 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g2_design_score_2026_11_24_v2 | C | 2,301,465,724 | 2,302,197,760 | 2,302,197,760 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g2_s7_readiness_v1 | C | 2,071,316,380 | 2,071,977,984 | 2,071,977,984 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g2_s7_final_review_v1 | C | 2,876,836,925 | 1,881,591,808 | 1,881,591,808 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/g2_reserved_read_v1 | C | 690,437,200 | 690,659,328 | 690,659,328 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/posthoc_stage2_trace_288 | C | 345,219,017 | 345,329,664 | 345,329,664 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/posthoc_stage2_trace_g2_design_v1_2 | C | 345,220,573 | 345,329,664 | 345,329,664 |
| RESEARCH_TREE/omega_protocol/v1_global_stage/gg4 | C | 43,134,777 | 43,216,896 | 43,216,896 |
| RESEARCH_TREE/note04 | D | 25,152,030 | 27,078,272 | 27,078,272 |

개별 C·D 후보의 경로, 분류, 크기, 할당량, hardlink 수, 승인 조건은 `RETENTION_DETAILS/C_D_CANDIDATE_MEMBERS.csv.gz`에 있다. `ARCHIVE_RETENTION_CLASSIFICATION.csv`의 `lost_if_removed`를 같은 kind에 연결하면 검증 능력 손실을 볼 수 있다.

## 자료별 남겨야 할 근거

- **Raw Read와 Consensus** — 둘 다 기존 기록에 연결하고, 같은 바이트의 보존본이나 승인된 복원시험을 갖추기 전에는 제거하지 않는다. Stage 1 짝 맞춤의 실제 Raw와 CRC consensus를 잃으면 이미 남은 해시로만 대조할 수 있다. Stage 2 원문이 처음부터 기록되지 않은 범위는 기존 NOT VERIFIED가 유지된다.
- **인코딩 H·oligo와 계측** — B로 보존한다. 전체 계측의 압축·정리 가능성은 행·이웃·시점 근거와 대표 Rank/RHS를 복원 시험한 뒤 판단한다. 개별 파일을 잃으면 해당 고유 graph, DNA 바이트, 선택된 방정식을 직접 대조할 수 없게 된다.
- **Pool 및 중간 작업** — 성공/실패 증거는 보존한다. 재조립 가능한 Pool은 C 후보다. 원본과 복원본이 바이트 단위로 일치하고 참조하는 명령이 실제 경로에 연결되는지 확인한다.
- **원본 결과표·완료 영수증·Bootstrap** — A로 남긴다. τ 독립 재계산에는 local, fallback, clustered, 대상 ceiling, Unit 키와 원래 영수증이 필요하다. Bootstrap에는 동결 인덱스와 분석 규약이 추가로 필요하다.
- **검수 ZIP과 raw.tar.xz** — B로 유지한다. 보존 ZIP은 검수 당시 전달된 증거이므로 내용이 비슷하거나 이름이 같은 것으로 중복 판정하지 않았다. raw.tar.xz 하나에 독립 검산용 구성원이 섞여 있다. 실질적 축소 판단에는 원본 회원 목록·SHA-256·압축본 복원·참조 조사까지 필요하다.
- **구 HELDOUT** — 경계 이름 수준에서 제외했다. 파일 목록, 크기, 내용, 해시는 계산하지 않았다. 수치에 포함하지 않는다.

## 방법 및 제외 범위

논리 크기는 EOF를 사용했다. 할당량 측정 근거는 `FileStandardInfo AllocationSize; compressed/sparse FileCompressionInfo; unique hardlink identity`이다. 발견한 hardlink는 파일 ID로 한 번만 집계했다. 단일 링크 파일만 회수 후보에 포함했다. 파일시스템 메타데이터, 볼륨 공유, 중복 제거 등은 실제 여유 공간 변화에 영향을 줄 수 있다.

확인된 링크 별칭 5개, 할당량을 읽지 못한 파일 0개, 구 HELDOUT 관련 제외 경계 12개, 접근·재분석 제외 항목 4개다. 미확인 할당량을 0으로 추정하지 않았다. Phase 4 폴더는 이 인벤토리에서 제외하고 `PHASE4_SIZE_SNAPSHOT.json`에서 별도 측정했다. 스캔 동안 전역 파일시스템을 동결하지 않았으므로 이 수치는 관측 시점의 합이다.
