# 동결 실험 실행과 운영

## 승인 과정을 통과한 파일만 실행한다

동결된 Controller는 등록한 실제 명령 JSONL을 읽는다. §7은 `g2_s7_production_v2/production.py`, §8은 `g2_s8_preparation_v1/production_confirm.py`가 기준이다. 두 실행 모두 인터페이스에 `--approval`과 `--approval-sha256`이 포함된다. 예전 승인 해시의 일치는 역사적 승인 증거다. 기존 연구가 완료된 경로에서 이 명령을 다시 호출하면 안 된다.

아래 명령은 사용자 승인, 독립 사전검수, 새 출력 루트에서의 경로·입력 검증을 마친 이후에만 사용하는 형식이다. 기록용으로 새 승인 변수 네 개를 비워 둔다.

```powershell
if (-not $python -or -not $controller -or -not $approval -or -not $approvedSha) {
  throw '검수한 인터프리터, Controller, 승인 파일과 동결 해시가 필요합니다.'
}
$actual = (Get-FileHash -LiteralPath $approval -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -cne $approvedSha) { throw '승인 SHA-256 불일치' }
& $python -B -X utf8 $controller --approval $approval --approval-sha256 $approvedSha
```

## 실행의 핵심 관문

| 단계 | §7 전체 TUNING | §8 신규 확증 |
| --- | --- | --- |
| 모집단 | RB1/G0/B 및 RB1/G2a/B, 각 832 Cell과 79,872 Unit | 같은 조건 구조, 새 namespace `OMEGA-G2CONFIRM1`, 새 seed와 인코딩 |
| 비교 기준 | G0 전수 결과가 기존 τ 79,872개와 일치해야 한다 | §7 성능 재사용 없이 신규 측정. 공통 실패 4쌍에 대응하는 조건당 156 Unit은 INF |
| 짝 비교 | family×trial 832쌍. Stage 1 Raw·Consensus 해시, 결과표·채택 행·Read 검증 | 동일한 짝 감사 기능을 적용. 31-prefix 예외는 대상 family의 공통 Pool 규칙과 연결 |
| 확장·분석 | H15 → 동결 조건에서 H20, 공통 구간 검증 → 정규화 v3 → §7 분석 1회 | 같은 보호와 짝 비교 → §8 분석 1회 |
| 독립 검산 | 원본 Cell 결과표, 원래 영수증, τ, ceiling, 실행·분석 기록 보존 | 같은 원칙. 계산된 §8 결과는 확증 범위 내에서만 해석 |

기존 §7·§8은 Stage 1 Read 5,000, Stage 2 H15 기본, 조건부 H20, 4-worker 및 프로세스당 1스레드였다. 용량 값은 십진 바이트 단위다. 작업당 예약 400,000,000 B, 작업 투입 기준 22,600,000,000 B, 운영 코드의 비상 기준 20,000,000,000 B, 가용 RAM 하한 3,000,000,000 B와 추가 슬롯 700,000,000 B를 관련 설정에서 확인한다. 이 값들은 해당 동결 버전의 기준이다. 보존 문서는 새 실행의 절대 최대 점유량을 보증하지 않는다.

## 상태 관찰·재개·완료

```powershell
Get-ChildItem -LiteralPath $state -File | Select-Object Name, LastWriteTime
Get-Content -LiteralPath (Join-Path $state 'events.jsonl') -Tail 30
Get-CimInstance Win32_Process -Filter "ProcessId = $controllerPid" |
    Select-Object ProcessId, CreationDate, ParentProcessId, CommandLine
Get-PSDrive -Name C | Select-Object Name, Used, Free
```

`$state`와 PID는 해당 실행의 공식 상태 경로·로그에서 읽는다. 출력이 잠시 조용해도 작업 상태·CPU·I/O와 현재 단계를 먼저 확인한다. Controller를 감시 목적으로 두 번 시작하지 않는다. 정상적인 종료 후에는 동일 실행의 원본 잠금과 작업 영수증·체크포인트를 검증하고, 해당 버전의 승인된 CLI가 자체 restore로 완료된 작업을 인식하도록 한다. 임의 `--resume` 플래그를 덧붙이지 않는다.

짝 감사 실패, 누락, 원본 변조, 해시 불일치, 입력·출력 결합 불일치, 승인·시한 오류는 STOP이다. `ANALYSIS_INTENT.json`이 생성된 뒤 문제가 있었다면 분석을 다시 시작하기 전에 해당 실험의 단회 분석 원칙과 실제 분석 완료 여부를 확인한다. 기술적 완료 판정은 `ANALYSIS_COMPLETE.json`과 `INDEPENDENT_REVIEW_INDEX.json` 및 동결된 산출물의 대조에 근거한다.
