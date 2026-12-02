# 기존 실험과 검산 증거의 복원

## 무엇을 재현하는지 먼저 고정한다

| 재현 목표 | 최소 증거 | 빠졌을 때의 한계 |
| --- | --- | --- |
| 전체 τ와 Bootstrap | Cell별 원본 local·fallback·clustered 결과, 대상 ceiling, 원본 완료 영수증, Unit key, bootstrap index, 동결 분석·정규화 | τ만으로는 채널 Raw·Consensus·방정식 채택을 원본 대조할 수 없음 |
| 공식 결과표 대조 | Phase 3의 핵심 결과, Unit별 τ, 공식 결과·독립 판정문, 실행 승인·동결·버전 기록 | 원본 Cell 결과표가 없으면 동일 수치가 원본 계산에 연결되는지 전수 확인할 수 없음 |
| Rank·Peeling 대표 검산 | 정확한 GF(2) 계수행렬과 RHS, row·symbol ID, 상태와 순서 또는 검증된 대표 입력 | row ID와 연결 그래프만 있으면 RHS 모순·실제 종료 상태를 모두 판단할 수 없음 |
| 인코딩 재생 | 원본·전처리, 후보 PMF/CDF, seed, build·바이너리·DLL, 명령과 원본 H 및 oligo hash 앵커 | 바이트 기준표 없이 재생성 결과가 과거 출력과 일치하는지 입증할 수 없음 |
| 채널·복호 재생 | 인코딩 증거, Pool 순서, sampling·channel seed, 채널·CRC 설정, Raw·Consensus·채택 행 및 checkpoint hash | 당시 저장하지 않은 Stage 2 raw 문자열·CRC 통과 consensus 원문은 당시 증거로 확인할 수 없음 |
| 승인·감사 이력 | 모든 단계의 freeze와 승인, 완료·STOP·부분 attempt 영수증, 시간·버전 연결 | 최종 report만으로 실제 입력과 실행 승인 시점 확인 불가 |

Phase 3의 `ANALYSIS_DATA`와 `REVIEW_RECORDS`를 그대로 재사용한다. 대표 대수 검산 입력과 τ, Bootstrap 증거를 이 폴더로 다시 복제하지 않는다. 콘텐츠 해시와 연결 목록을 보존한다. Cell 단위 최소 원자료 ZIP은 독립 해제가 가능해야 하고, 영수증은 원본 바이트 그대로 사용한다. 파일 중복을 줄이더라도 소스 경로와 SHA-256을 명시한다.

## Phase 5 복원 시험 순서

1. `verify_vault.py`로 보존본의 해시를 읽고, manifest에서 정확한 버전과 기존 승인 경로를 선택한다. 문제 파일을 정상 포인터처럼 해석하지 않는다.
2. 승인된 공개 fixture에 필요한 원본만 빈 시험 루트에 준비한다. 절대 경로 binding, Windows path canonicalization, DLL 의존 모듈 실제 파일 및 SHA를 대조한다.
3. Phase 3의 공식 해시 또는 확인된 공개 fixture로 인코딩·복호의 선별 바이트 재생을 확인한다. 동적 로딩과 하드웨어·OS 차이, 컴파일 차이를 별도로 기록한다.
4. 결정론적 출력과 운영 메타데이터를 구분한다. 영수증·고정 식별자·시간·폴더에 허용된 차이는 데이터 파일의 바이트 동일성 여부와 섞지 않는다.
5. 압축 후보마다 복원 후 원본 해시를 확인하고 최소 결과표×Bootstrap·대표 GF(2) 검산이 가능한지 확인한다. 검증 결과와 원래 경로 복원표가 있어야 삭제 심사에 넘긴다.

## 선택한 Vault 객체를 별도 루트에 준비

Phase 5에서 manifest의 원래 경로를 한 줄씩 적은 UTF-8 목록을 공급한다. 복사 전에는 기본 모드로 경로와 용량만 확인하고, 시험 승인을 받은 뒤 같은 명령에 `--copy`를 추가한다. 결과는 새 루트 아래 `C/원래 경로` 형식으로 배치된다. 기존 경로와 실행 명령은 바뀌지 않는다. 구 HELDOUT과 해시 충돌·미해결 상태는 내보낼 수 없다.

```powershell
& $python -B (Join-Path $archive 'TOOLS\stage_environment.py') `
    --allowlist $fixturePaths --destination $freshFixtureRoot
```

## 연구 종료 인계

실험 승인·완료를 freeze SHA, 명령 ledger, 통계 규칙, 결과 package로 연결한다. 기존 연구 숫자의 공식성과 사후 분석의 설명 범위를 구분한다. 신규 후속 후보는 기존 동결 기록의 복사로 승인하지 않는다. 구 HELDOUT을 후보 선택이나 신규 최적화에 사용하지 않으며, 데이터 복원과 경량화에도 별도 접근 승인이 필요하다.
