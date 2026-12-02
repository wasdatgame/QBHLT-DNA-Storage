# Result Note · QBHLT G2 §8 신규 확증

2026-11-28 KST · 팀 [NAME REMOVED] · 확인 영역 G2CONFIRM1

## 최종 결론

**공식 판정은 CONFIRMATION_SUPERIORITY_CRITERIA_MET이며 Claude의 최종 독립 검산은 PASS다. 팀의 최종 채택은 RB1/G2a다.** 정책 B에서 selector를 사용하지 않고 local RB1을 고정한 QBHLT 시뮬레이션에서, global 분포를 G0에서 G2a로 바꾸자 동결된 주 지표의 기대 읽기 수가 **197.854 Read(2.30%) 감소**했다. 32-prefix 짝 cluster bootstrap 10,000회의 95% CI는 **[−212.878, −88.880] Read**였다. 동결 규칙 §8.2의 CI 상한, 인코딩·ceiling 손실, 공통 난수·local 동일성 조건을 모두 충족했다. [독립 검산 판정문](G2_확인실험_S8_최종성능_독립검산_판정문_2026-11-28.md) · [팀 채택 기록](FINAL_ADOPTION_RB1_G2A.json)

## 평가와 결과

신규 seed 영역 G2CONFIRM1에서 기준선 RB1/G0/B와 후보 RB1/G2a/B를 비교했다. 조건당 832 Cell, 2,048 quad-block, 79,872 Unit, 6,144 graph를 평가했다. Stage 1은 5,000 Read이며, Stage 2의 추가 Read 예산 H는 0부터 15,000까지 1,000 단위다. τ는 첫 성공의 추가 Read를 천 단위로 기록한 값이며, Stage 1 성공은 0, 미복구는 INF다. 조건별 H₀.₉₀은 누적 복구율이 90% 이상인 첫 격자점이다. 주 지표 E[R | H₀.₉₀]에는 Stage 1의 5,000 Read와 H₀.₉₀에서 절단한 Stage 2 Read가 들어간다. Bootstrap은 각 반복에서 양쪽 H₀.₉₀을 다시 구했다. ±INF 및 판단 불가 반복은 각각 0건이었다. H15에서 두 조건 모두 90%에 도달해 H20 확장 조건은 발동하지 않았다. [동결 규칙 §8](../../g2_design_score_2026_11_24_v2/input_packet/G2_RULES_v1_0_IMMUTABLE.md) · [완료 분석](../live_state/ANALYSIS.json)

| 지표 | RB1/G0/B | RB1/G2a/B |
|---|---:|---:|
| H₀.₉₀ 추가 Read | 7,000 | 6,000 |
| E[R \| H₀.₉₀] | 8,602.777 | 8,404.923 |
| H=6,000까지 복구 | 71,545 / 79,872 | 73,040 / 79,872 |
| H=15,000까지 복구 | 79,536 / 79,872 (99.5793%) | 79,625 / 79,872 (99.6908%) |
| H15 미복구 INF | 336 | 247 |
| 구조적 ceiling 성공 | 6,132 / 6,144 | 6,132 / 6,144 |

신규 인코딩 손실과 G0 성공→G2a 실패 ceiling 손실은 각각 0건이었다. 공통 인코딩 실패 네 쌍 r28/TGA, r39/CGT, r45/CTC, r59/GAG는 조건당 156 INF Unit과 12개 ceiling 미복구 graph로 분모에 남겼다. H15 복구율과 관측 미복구 수는 보조 결과다. [최종 요약](../independent_review_01/FINAL_REPORT.json) · [전체 복구 곡선](../independent_review_01/RECOVERY_CURVES.csv) · [Bootstrap 반복값](../independent_review_01/BOOTSTRAP_REPLICATES.csv)

## 동일 H의 개선과 H₀.₉₀ 경계 효과

비교 부호는 G2a−G0다. H=6,000에서 G0는 90%에 필요한 71,885 Unit보다 340개 적었고, G2a는 1,155개 많았다. 이에 따라 조건별 H₀.₉₀이 한 격자 칸 달랐다.

| 공통 H | E[R] 차이 |
|---:|---:|
| 5,000 | −70.651 |
| 6,000 | −93.600 |
| 7,000 | −112.317 |
| 10,000 | −150.115 |
| 15,000 | −168.457 |

G0의 기준점 H=7,000을 사용하면 주 지표 차이는 **동일 H에서 −112.317 Read + G2a의 기준점이 7,000에서 6,000으로 이동한 −85.537 Read = −197.854 Read**다. H=6,000을 공통 기준으로 하면 각각 −93.600 및 −104.254 Read로 분해되며 합은 같다. 두 조건의 H₀.₉₀이 같았던 bootstrap 2,789회에서도 Δ는 모두 음수였다. 이 분해와 동일 H 비교는 설명용 보조 분석이다. [동일 H 전체 표](../independent_review_01/SAME_H_EXPECTED_READS.csv) · [독립 검산 §10](G2_확인실험_S8_최종성능_독립검산_판정문_2026-11-28.md#10-같은-h의-차이와-경계-효과)

## 실패 사례와 검산 범위

H15에서 G0만 복구한 Unit은 **8건**, G2a만 복구한 Unit은 **97건**, 양쪽 미복구는 **239건**이었다. G2a가 더 늦어진 Unit도 1,820개 있었다. Family r28과 r35에서는 H15 미복구가 각각 1개 늘었다. 다음 8건은 모두 G2a가 H15에서 INF였고 양쪽 구조적 ceiling은 1이었다. Claude의 사후 검산에서 해당 G2a 방정식의 GF(2) rank는 864였으며, peeling으로 복구한 목표 심볼 수는 22~287/288이었다. 이 사례는 대수적 복구 가능성과 사용한 peeling 복호의 실제 성공을 구분해야 함을 보여준다. [G0만 복구한 원본 목록](../independent_review_01/G0_ONLY_RECOVERIES.csv) · [Family별 곡선](../independent_review_01/FAMILY_CURVES.csv)

| Unit | Trial | G0 최초 성공 H | G2a의 H15 peeling 복구 |
|---|---:|---:|---:|
| r01/AGAA | 3 | 15,000 | 22/288 |
| r02/AGAT | 5 | 14,000 | 46/288 |
| r28/CGAC | 4 | 13,000 | 286/288 |
| r35/AGTT | 4 | 13,000 | 33/288 |
| r43/GATT | 12 | 14,000 | 287/288 |
| r59/ACGT | 12 | 7,000 | 86/288 |
| r63/GCTT | 7 | 14,000 | 287/288 |
| r63/GCTT | 8 | 15,000 | 287/288 |

Claude는 1,664 Cell의 원본 표와 완료 영수증에서 159,744 Unit의 τ·곡선·지표와 bootstrap을 전수 재계산했다. 독립 재실행은 **143 Cell**로, 사전 지정된 양쪽 70 Cell과 초기 중단 영향 확인용 G0 3 Cell을 포함한다. Stage 2 계측·체크포인트 표는 해당 표본에서 바이트 일치했고, Stage 1 원시 Read 및 consensus는 해시 일치했다. Stage 1 결과와 cluster 요약은 경로 열을 제외하고 일치했다. 실행의 짝 검사는 832쌍, 논리 모집단 조건당 79,872 Unit을 유지했다. 실제 Stage 1 대조는 조건당 79,716 Unit에서 통과했다. Stage 2 local 채택 행 차이는 0건이었다. Global 차이 884건 중 70쌍에 속한 57건이 독립 재실행에서 직접 확인됐다. [짝 검사 영수증](../live_state/phase/PAIRING_H15.json) · [독립 검산 §1–9](G2_확인실험_S8_최종성능_독립검산_판정문_2026-11-28.md)

## 절차 이탈, 운영 중단과 한계

- §7.2 분석 코드 해시는 설계용과 예약 점검용 G2 성능을 본 뒤 고정됐다. 팀은 (가) 이탈 공개 후 연구 계속을 채택했다. 사전 고정된 평가·판정·인덱스와 독립 구현의 bootstrap 10,000회 일치는 구현 편향 위험을 제한하는 증거다. §7은 탐색적 필터로 취급하며 이 기록은 동결 시점의 이탈을 소급 해소하지 않는다. [팀 이탈 결정](../../g2_s7_prelaunch_v1/PROTOCOL_DEVIATION_DECISION_FINAL.json)
- §8.1의 사전 고정 시점은 팀 결정에 따라 §7 전체 TUNING G2 결과를 열람하기 전으로 적용했다. 설계용·점검용까지 포함하는 해석에서는 늦었다고 볼 여지가 있다. 실행 프로그램과 명령은 §7 후 준비했고, 공통 인코딩 실패 4쌍은 확증 Read 실행 전에 알려졌다. 과거 §7 감사에서 기존 HELDOUT 파일 3개의 해시를 계산한 접근 이탈은 §7 종료 기록과 해당 감사 판정문에 남아 있다. [§7 종료 기록](../../g2_s7_production_v2/section7_final_independent_audit_01/SECTION7_CLOSURE.json)
- §8 첫 실행은 2026-11-27 13:24:37 KST에 `STOP_PATH_REPARSE`로 중단됐다. 네이티브 시작 영수증과 과학 산출물은 0건이었다. 경로 해석의 Windows 경쟁 조건은 격리 재현됐고 실제 중단의 반환값은 미기록이다. 팀 승인 후 빈 시도 두 폴더를 보존하고 공용 상위 폴더 7개를 먼저 생성했다. 재개 시 경로 관찰 래퍼를 사용했다. 이 방식은 Claude의 사전검수에 포함되지 않았으며 최종 검산에서 래퍼 소스와 영향받은 trial 1–4의 독립 재실행 일치를 확인했다. 동결 실행·분석 코드, 명령 및 seed는 재개 전후 동일하다. [STOP 원본 및 격리 진단](../launch_approval_v1/launch_stop_01/STOP_LAUNCH_RECORD.json) · [수동 복구 이력](../launch_approval_v1/manual_recovery_01/MANUAL_RECOVERY_ACTIONS.json)
- 전수 재계산은 실행 원자료의 통계 재현을 입증한다. Read 추출부터 복호까지의 직접 재현은 G0 73개, G2a 70개 Cell 범위다. Claude는 전체 이벤트 로그 본문과 Windows 실행 바이너리를 받지 않았다. 분석 1회는 완료 영수증과 해당 실행 로그로 확인했다. 실행기 밖에서의 별도 계산 여부와 최초와 재개 사이의 약 3GB 공간 감소 원인은 미확인이다. 기존 native 계측에서 Stage 2 오류 Read·CRC consensus 원문이 저장되지 않는 한계도 유지한다. 실제 §8 H20 분기는 확장 조건이 충족되지 않아 실행되지 않았다. [독립 검산 §12–13](G2_확인실험_S8_최종성능_독립검산_판정문_2026-11-28.md)

## 채택 및 주장 범위

이번 채택은 RB1 local, selector 없는 정책 B, 현행 QBHLT 시뮬레이션의 prefix 구성·abundance 모형 및 단일 실현·채널·Read 격자 안에서 RB1/G2a/B를 RB1/G0/B와 비교한 결과에 한정한다. 정책 A, 다른 abundance 실현, 실제 합성·시퀀싱 성능, 전역 최적성 및 개별 Unit 전수 우월성에 관한 주장은 검증 범위 밖이다. 기존 Global Stage의 Ω_opt=(RB1,G0) 선언과 RB1의 별도 HELDOUT 효과는 각자의 평가 범위에서 보존한다. 두 효과를 합산해 확인된 하나의 수치로 보고하지 않는다. 기존 v3 보고서의 반영은 별도 팀 승인 사항이다. [연구 종료 기록](SECTION8_RESEARCH_CLOSURE.json)
