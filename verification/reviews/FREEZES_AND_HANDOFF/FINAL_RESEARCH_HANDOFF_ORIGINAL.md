# QBHLT 캡스톤 연구 인계 · 2026-11-28 KST

## 현재 상태와 결정

- **G2 성능 연구 종료.** §8 G2CONFIRM1 최종 판정은 `CONFIRMATION_SUPERIORITY_CRITERIA_MET`, Claude의 최종 독립 검산은 PASS다. 팀이 최종 채택한 후보는 **RB1/G2a**이며, 주장을 입증한 비교는 정책 B의 **RB1/G2a/B 대 RB1/G0/B**다.
- 신규 seed 영역에서 두 조건이 832 Cell씩, 조건당 79,872 Unit을 완료했다. H15에서 종료했고 공식 분석은 1회 실행했다. E[R | H₀.₉₀]은 G0 8,602.777, G2a 8,404.923 Read다. Δ는 −197.854 Read(2.30% 감소), 32-prefix 짝 Bootstrap 10,000회 95% CI는 [−212.878, −88.880]이다.
- H₀.₉₀은 G0 7,000, G2a 6,000이다. H=7,000을 기준으로 동일 H의 개선은 112.317 Read, 격자 경계 이동 효과는 85.537 Read 감소다. H15에서 G0만 복구한 8건과 G2a만 복구한 97건은 각각 보존했다.
- 기존 Global Stage의 Ω_opt=(RB1,G0)와 그 HELDOUT 기록은 당시 평가 및 비교 맥락으로 유지한다. v3 보고서는 별도 승인 전까지 기존 판본을 사용한다. [최종 Result Note와 증거](g2_s8_preparation_v1/section8_final_independent_audit_01/Result_Note_G2_Section8_G2CONFIRM1_2026-11-28.md)

## 연구 경로와 이전 기록

| 단계 | 인계할 결론과 증거 |
|---|---|
| 기존 단계 및 G1 | 이전 인계본의 시스템 구조, local RB1 설계, 이전 G1 탈락과 기존 HELDOUT 검증 기록을 역사 자료로 유지한다. 기존 HELDOUT 성능은 이번 G2의 설계·선택·확증 입력에 재사용하지 않았다. [이전 종합 인계](<$USER_PROFILE/Downloads/인계_현재상태_2026-11-23 (3).md>) |
| Stage 2 계측 및 G2 설계 | 288 Unit rank–peeling 분석과 설계용 확대 계측을 거쳤다. 사전 고정 G2a·G2b의 설계용 576 Unit 평가에서 G2a를 선택했다. 교체 진단은 선택에 반영하지 않았다. [설계 판정](g2_design_score_2026_11_24_v2/G2_SCORE_GATE.json) |
| 예약 점검 §6 | G2a의 288 Unit 독립 검산 PASS. r56/TACC trial 1에서 G0는 H=14,000에 성공했고 G2a는 H15까지 INF였다. 동일 사례를 포함한 peeling 꼬리 위험은 향후 해석 자료다. [예약 점검 판정](g2_reserved_read_v1/G2_RESERVED_SCORE_GATE.json) |
| 전체 TUNING §7 | 양쪽 전체 시뮬레이션과 독립 검산 PASS. 독립 표본 재실행 129 Cell 일치. Δ −196.690 Read는 탐색적 관문 값이다. 동결 시점 이탈, HELDOUT 파일 3개의 과거 해시 조회, r56/TACC 및 G0만 성공한 9건의 증거는 기존 종료 기록에 있다. [§7 종료](g2_s7_production_v2/section7_final_independent_audit_01/SECTION7_CLOSURE.json) |
| 신규 확증 §8 | 159,744 Unit 전수 통계 재계산과 143 Cell 독립 재실행 일치. 실험 종료·최종 채택·주장 범위는 문서와 해시로 연결했다. [§8 종료](g2_s8_preparation_v1/section8_final_independent_audit_01/SECTION8_RESEARCH_CLOSURE.json) · [팀 채택](g2_s8_preparation_v1/section8_final_independent_audit_01/FINAL_ADOPTION_RB1_G2A.json) |

이전 종합 인계본의 SHA-256은 `13b788948e9f97e94fc0cba8ad014fb90c1815316d18859c1712b1874ef70e83`이다. 이 문서는 11월 28일 기준 후속 버전이며, 이전 문서의 미완료 표시는 해당 작성 시점의 상태를 보여준다.

## 재현에 필요한 파일

- 코드와 입력은 [§8 실행 동결](g2_s8_preparation_v1/CONFIRM_PRODUCTION_FREEZE.json), [동결 명령 1,664개](g2_s8_preparation_v1/CONFIRM_CELL_COMMANDS_1664.jsonl), [동결 pool 128개](g2_s8_preparation_v1/CONFIRM_POOL_BINDINGS_128.json), [인코딩 색인](g2_s8_preparation_v1/ENCODING_INDEX.json)으로 연결된다. 현지 원본에는 각 Cell의 작업 경로와 완료 영수증이 있다.
- 측정·분석 기록은 [실행 상태](g2_s8_preparation_v1/live_state), [원본 H15 작업과 per-Cell 보존 아카이브](g2_s8_preparation_v1/m/H15), [짝 검사 영수증](g2_s8_preparation_v1/live_state/phase/PAIRING_H15.json), [최종 검산 색인](g2_s8_preparation_v1/live_state/INDEPENDENT_REVIEW_INDEX.json)에 있다.
- 전달용은 [핵심 검수 ZIP](g2_s8_preparation_v1/independent_review_01/G2CONFIRM1_REVIEW_CORE.zip), [최소 원자료 ZIP 15개 목록](g2_s8_preparation_v1/independent_review_01/MINIMAL_RAW_INDEX.json), [패키지 해시 목록](g2_s8_preparation_v1/independent_review_01/SHA256SUMS.txt)이다. [종료 산출물 해시 목록](g2_s8_preparation_v1/section8_final_independent_audit_01/SHA256SUMS.txt)에서 최종 기록의 바이트를 대조할 수 있다.
- 보존할 중단·제약 기록에는 봉인 분리 조치, Stage 2 원문 저장 계약의 P0 중단 및 승인된 보완, 예약 점검용 seed 바인딩 중단, §7 동결 시점 이탈, §8 초기 인코딩 해시 전사 오류, 실제 실행의 `STOP_PATH_REPARSE`와 별도 승인 수동 복구가 포함된다. [개별 기록 연결](g2_s8_preparation_v1/section8_final_independent_audit_01/SECTION8_RESEARCH_CLOSURE.json)

## 다음 작업 범위

1. 이미 확정된 결과의 심층 해석은 동일 H 차이와 H₀.₉₀ 이동을 분리하고, rank가 충분해도 peeling이 실패한 표본과 Family별 차이를 함께 다룬다. 확인된 비교 범위는 정책 B의 현행 시뮬레이션 한 실현이다.
2. 문서화는 새 Result Note와 독립 검산 원문을 기본 인용 근거로 사용한다. 기존 v3 본문·도표의 개정은 팀 별도 승인 사항이다.
3. 파이프라인 보존은 코드·바이너리·seed·코호트·pool·원자료·영수증·STOP의 경로와 해시를 우선 고정한다. 보호 증거와 재생성 가능한 사본을 구별해 경량화 후보를 조사하고, 실제 삭제·이동·압축은 별도 승인 범위에서 처리한다.
4. 채택과 함께 G2의 성능 실행은 종료됐다. 추가 후보 설계·재실험·최종 분석 재실행·동결 코드 변경은 이 인계의 작업 범위에서 제외한다.
