# Global Stage Ω_opt 선언 기록 — (RB1, G0)

**팀 [NAME REMOVED] (손[NAME REMOVED], 이연재) · 2026-11-18 작성, 2026-11-19 검수 결과 반영 · 사용자가 승인하면 확정**

이 문서는 Global Stage의 사전 선택 규칙(r3 §12)이 낸 결과에 따라 (RB1, G0)를 Ω_opt로 선언하는 결정을 기록한다. 다음 문서와 결과는 바꾸지 않는다.

- Ω Baseline Evaluation Protocol v1, Candidate Stage Pre-Rules v1
- Global Stage Pre-Rules r3, ERRATUM 01
- RB1과 G1의 PMF·CDF, TUNING 결과

---

## 0. 승인 전 확인 (완료)

- [x] **Claude가 원자료 독립 검수를 마쳤다 (2026-11-19).**
  - 검수 패키지: `G1_TUNING_RAW_REVIEW_v1.zip` (`bdc25580067865f3415cafd651df96137a3a9db5ada5559bd5b284fd25de9d07`)
  - 범위: SOURCE_MANIFEST 무결성(44개 파일), T3 감사, 인코딩 무결성, 성능·Gate 기록, TAU·CEILING 재계산(2,048쌍 전체), T5 winner 선택
  - 판정문: `G1_TUNING_원자료_독립검수_판정문_2026-11-19.md` (`3ff49af7093574d90e46f414ad035a12cc37f312e3419896e43a15b405ed1c53`)
- [x] **Gate 판정이나 winner가 달라지는 불일치는 없었다.** 재계산한 148개 지표 항목이 기록과 모두 일치했다.
- 이 초안의 DRAFT판 hash는 `0c7436b118e53c4939522345e4042c86ce36da478ecb4a8737f2060ccc2d6802`다. 이 문서는 §0과 제목 줄만 바뀌었고 §1–6은 DRAFT판과 같다.

## 1. 결정

1. **(RB1, G0)를 Ω_opt로 선언한다.** local 분포는 RB1, global 분포는 기존 G0다.
2. **Global Stage 후보 탐색을 끝낸다.** 새 global 후보는 G1 하나였고, G1의 재조정이나 G2는 이 protocol 안에서 만들지 않는다(r3 §12, §16).
3. finalist 평가는 HELDOUT에서 {(RSD, G0), (RB1, G0)} × {A, B}로 한다. **이 문서는 HELDOUT 실행을 승인하지 않는다.** HELDOUT은 준비 단계 결과를 검수한 뒤 따로 승인한다.

## 2. 이전 선언과의 관계

- 2026-11-05에 RB1을 Ω_opt로 선언하고 승인했다(`65e2e5be071197ee58d706dcc97de85f9125415b58a09ba5438ab1957c4235de`).
- 2026-11-09에 Global Stage를 추가하면서 그 선언의 finalist 효력을 보류했다(보류 정정 v2 `1a91572406ed9a8e4cf48e7933544315e2e314e5cc266501a57b186d95bfd2cc`).
  - 보류 정정 v2는 새 Ω_opt를 r3의 사전 선택 규칙으로 정하고 별도 선언 기록을 쓰도록 했다. 이 문서가 그 기록이다.
- 결과적으로 local 후보는 11/5 선언과 같다.
- **HELDOUT 규칙은 11/5 선언 §6의 3번과 다르다.** 그때는 global feasibility로 쌍을 제외했다. 지금은 r3 §13에 따라 2,048쌍 전체를 쓰고 global 실패를 결과로 센다.

## 3. 근거

| 항목 | SHA-256 |
|---|---|
| Global Stage Pre-Rules r3 | `4f9a9d786ac6fa5cd1533c34ab4c139b587bf57899407570781a41b2d8c67ec2` |
| ERRATUM 01 | `c81990891b4b63ffc9728474bff47160c1e7d14e75d6c322bb83e7075f4fe1b6` |
| 일정 대안 사전 결정 v1 | `751f47b72782d5509158daf3d0e07e24d96aa355b2f06a43fc5e88ba18aec6e5` |
| G1 TUNING 최종 결과 기록 | `675ab9e9b7fd1f83808836779e01f0b86670715937a5cb3233dddddc1b7f0991` |
| 성능·Gate 원본 | `15b3b0246d0091942b6bc21576758855ab7735f80f4a395333243c64ca8fcc53` |
| winner 선택 기록 (T5) | `20b3f022ca7b0f19c24062074e278ba7de6b7380950ed77bd3b46f92a572f3ff` |
| 후보 등록표 경로 정정 기록 | `ae5aae1f1e090a012baf87372a1b7ca5a47bbdb70589b1099836cfc776bb8eef` |

**TUNING 결과** (arm B, primary 모집단 2,048쌍, 선택 단계 추정치)

| 후보 | H_0.90 | E[R \| H_0.90] | Gate A/B/C/D |
|---|---:|---:|---|
| RSD/G0 (기준선) | 9000 | 9,385.4542 | — |
| RB1/G0 | 7000 | 8,603.8787 | PASS/PASS/PASS/PASS |
| RSD/G1 | 10000 | 9,625.3005 | PASS/FAIL/PASS/PASS |
| RB1/G1 | 7000 | 8,704.4020 | PASS/FAIL/PASS/PASS |

- eligible 후보는 RB1/G0 하나였다. 동률 규칙은 쓰이지 않았다.
- G1 TUNING은 2026-11-17 18:33:59 KST에 끝났다. 기한(11/18 23:59) 전이므로 일정 대안 문서의 대안 규칙은 적용되지 않았다.
- 확장 조건은 걸리지 않았다.

## 4. 탐색 이력 공개

HELDOUT 결과를 보고할 때 아래를 함께 적는다.

- **평가한 후보.** TUNING에서 local 후보 1개(RB1)와 global 후보 1개(G1, 두 arm)를 평가했다.
- **결정 순서.**
  - RB1 선언(11/5)은 RB1 결과를 본 뒤 탐색을 끝낸 결정이다.
  - Global Stage 추가(11/9)도 RB1 결과를 본 뒤의 결정이다. 다만 규칙은 G1 결과를 보기 전에 동결했다.
- **TUNING 값의 지위.** TUNING의 Δ는 선택 단계 추정치다. 독립적인 확증 근거로 쓰지 않는다.
- **G1에 대해 쓸 수 있는 것과 없는 것.**
  - 쓸 수 있는 것: 사전에 동결한 G1은 기대 read를 줄이지 못했다.
  - 사전에 정한 전제 점검(G-D2)에서 설계 전제가 맞지 않았다. local read 5,000 뒤 미복구 심볼은 설계 가정이 738개, 실측이 RSD 819.12개와 RB1 798.01개다.
  - 쓸 수 없는 것: "잔여 정합 원칙은 효과가 없다."
- **실행 이력.**
  - 운영 STOP 15건, 실행 경로 전환, 4,096쌍 전량 재인코딩
  - T4 진단 단계 실패와 복구. 성능·Gate는 다시 계산하지 않았다.
  - 후보 등록표 경로 정정
- **HELDOUT 노출.**
  - G0의 global feasibility(2,047/2,048, 실패 r59/TAG)는 이미 노출됐다.
  - 그 밖의 과거 노출은 `UNKNOWN/UNVERIFIED`다.
  - HELDOUT 복호와 성능 계산은 시작하지 않았다.

## 5. HELDOUT에 적용할 규칙 (HELDOUT 결과를 보기 전에 고정)

1. **arm과 모집단** (r3 §13)
   - arm: {(RSD, G0), (RB1, G0)} × {A, B}
   - 모집단: HELDOUT 2,048쌍 전체. global feasibility mask로 쌍을 제외하지 않는다.
   - 어떤 arm에서든 global 인코딩 실패는 결과로 센다(r3 §8). 두 arm 모두 G0라서 같은 쌍에서 함께 실패한다.
2. **primary**
   - 대상: RB1/G0/B − RSD/G0/B의 E[R | H_0.90] 차이
   - 방법: 32-prefix paired cluster bootstrap(10,000회, `OMEGA-BOOT-001`)
   - 판정: 95% CI 상한이 0보다 작을 때만 우월성을 주장한다.
3. **secondary (기술 통계)**
   - RB1/G0/B − RSD/G0/A
   - RSD/G0/A − RSD/G0/B
   - RB1/G0/A − RB1/G0/B
   - selector gap 감소율
   - A의 H_0.90 경계 메모를 함께 적는다.
4. **복구 가능성** (Candidate Pre-Rules §14)
   - 조건: RSD/G0/B가 ceiling을 통과한 key 가운데 RB1/G0/B가 실패한 key가 1개 이상일 때
   - 그 경우 "recoverability loss"를 명시한다.
   - 손실 없는 설계라고 주장하지 않는다.
   - 최종 채택을 보류한다.
5. **미도달과 확장.** protocol §5–6과 r3 §11을 따른다.
6. **HELDOUT 결과를 본 뒤에는 다음을 수정하지 않는다:** 후보, PMF, 판정 기준, 분석 방법, 표본.
7. **HELDOUT은 이 확인 검정에 한 번만 쓴다.**
   - G2 같은 새 global 후보는 별도 후속 연구다.
   - 그 연구는 이 HELDOUT을 설계에도 확증에도 쓰지 않는다. 새 seed로 만든 검증 세트와 판정 규칙을 설계 전에 따로 정한다.

## 6. 후보 등록부 갱신

| tuple | status | 기록 |
|---|---|---|
| (RB1, G0) | **Ω_opt** | r3 §12의 winner. eligible 후보가 하나였다 |
| (RSD, G1) | `EVALUATED_TUNING` / Gate B FAIL | 확증 검정 대상이 아니다 |
| (RB1, G1) | `EVALUATED_TUNING` / Gate B FAIL | 확증 검정 대상이 아니다 |
