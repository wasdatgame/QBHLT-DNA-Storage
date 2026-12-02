# 핵심 연구 결과 독립 재계산

**PASS · 원래 시험 출력 폴더에 의존하지 않는 retained-only 검증 완료**

§7 최소 원자료 ZIP 3개와 §8 15개를 STATISTICAL에 별도로 보존했다. 3,328 Cell의 수정되지 않은 완료 영수증을 Phase 4 Vault의 원본 바이트와 대조했다. §8 앵커 1,664건도 원래 영수증과 대조했다. local·fallback·clustered 표와 trial 1 ceiling 표는 완료 영수증 및 ZIP 구성원 hash에 모두 일치했다.

| 단계 | τ 일치 | H₀.₉₀ G0 / G2a (Read) | 기대 Read G0 / G2a | Δ Read | Bootstrap 95% CI |
| --- | ---: | --- | --- | ---: | --- |
| §7 | 159,744 | 7,000 / 6,000 | 8,603.8787 / 8,407.1890 | −196.6897 | [−211.2755, −87.2271] |
| §8 | 159,744 | 7,000 / 6,000 | 8,602.7769 / 8,404.9229 | −197.8541 | [−212.8781, −88.8797] |

복원 Windows CPython에서 두 번째 검사는 STATISTICAL의 보존 ZIP·수치 입력과 Vault 영수증만 읽었다. 결과표에서 Stage 1 성공을 τ=0으로, 이후 최초 성공 격자점을 τ로, 미복구 및 공통 물리 누락을 INF로 복원했다. 각 단계 32개 arm/격자 P(H)와 10,000회 32-prefix 짝 Bootstrap의 분수값과 분위수 경계를 원래 결과에 대조했다.

- §7 공통 인코딩 실패 2쌍, 조건당 INF 78개. Ceiling은 두 조건 각각 6,138/6,144.
- §8 공통 인코딩 실패 4쌍, 조건당 INF 156개. Ceiling은 두 조건 각각 6,132/6,144.
- 대표 GF(2) Rank·Peeling 24건을 계수행렬과 RHS에서 독립 소거 및 singleton 복호로 재계산했다. Stage 1 6건, §7 2건, §8 16건 일치.
- PMF/CDF 8종의 유효성·평균·분산·Shannon 엔트로피를 재계산했다. 균등 이웃 Coverage 모형 8행 및 Hypergeometric 잔여 Degree 68행도 일치했다.
- Ceiling은 원본 표와 공통 실패를 대조한 범위다. 전체 그래프·실제 통과 Read의 재측정은 이 검증에 포함하지 않았다.

계산 근거는 STATISTICAL/RECALCULATION.json과 TOOLS/reproduce_tables.py에 있다. 기존 동결 코드를 호출하거나 수정하지 않았다.
