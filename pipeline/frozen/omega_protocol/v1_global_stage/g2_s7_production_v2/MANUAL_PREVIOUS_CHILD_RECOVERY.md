# STOP_UNVERIFIED_PREVIOUS_CHILD 수동 복구

이 절차는 별도 실행 승인 이후 사용한다. 현재 Production은 LAUNCH_BLOCKED다. 전원 차단이나 강제 종료 뒤에는 기존 Controller가 해당 작업을 계속 쓸 수 있는지가 확인되기 전까지 STOP을 유지한다.

1. STOP 이벤트, `live_state/events.jsonl`, 작업의 `INTENT.json`, `*_START.json`, `*_EXIT.json`, `controller.lock`, 완료 anchor와 실제 H15/H20 출력 경로를 읽기 전용으로 보존한다. 시간, 작업 키, 절대 경로, 승인 및 Controller 동결 해시를 남긴다.
2. Windows의 정상 부팅 시각 및 시스템 이벤트를 이전 시도 시각·PID·생성 시각·명령줄과 대조한다. `Get-CimInstance Win32_OperatingSystem`의 `LastBootUpTime`과 `Get-CimInstance Win32_Process`의 `ProcessId`, `ParentProcessId`, `CreationDate`, `ExecutablePath`, `CommandLine`을 증거로 남긴다. PID 재사용과 Cygwin 자식·손자를 함께 확인한다. 같은 부팅 세션이면 기존 Job Object의 트리 종료 증거나 동등한 독립 증거가 필요하다. PID 부재만으로 트리 종료를 선언하지 않는다.
3. 원래 `controller.lock`에서 기존 코드와 동일한 비차단 Windows 바이트 잠금을 확인한다. 복구 조치가 승인된 경우 잠금을 보유한 상태로 수행한다. 잠금을 얻을 수 없거나 출력 루트에 쓸 수 있는 이전 프로세스를 배제할 수 없으면 STOP한다. 잠금 파일을 지우거나 다른 실행 루트를 만들어 차단을 피하지 않는다.
4. 완료된 작업은 `COMMITTED.json`과 별도 anchor, 작업 key·H·명령 identity, 자식 종료 증거, 영수증의 journal·출력 SHA-256을 대조한다. 정상 완료 작업이 기존 Controller의 restore로 재사용 가능한지 확인한다. `.pending`, 미봉인 영수증, 부분 기록은 완료로 인정하지 않는다. 불일치가 발견되면 별도 STOP으로 보존한다.
5. 미완료 작업의 부분 출력과 시도 폴더를 개별 목록 및 SHA-256과 함께 보존한다. 보존 위치와 원래 경로를 연결한다. 수동 검토가 끝날 때까지 원래 출력을 이동·삭제·덮어쓰거나 종료 증거와 `ABORTED.json`·`COMMITTED.json`을 임의로 작성하지 않는다.
6. 트리 비활성, 잠금, 해시 및 보존 증거가 확보되더라도 영수증 없이 중단된 시도는 현 Controller에서 계속 STOP한다. 그 경우 검토자가 작업 키별 복구 기록과 재개 허가를 확정한 후, 검증된 기존 영수증 형식에 맞는 별도 승인된 수동 연결 절차를 사용한다. 운영 복구 기록은 재부팅 또는 외부 트리 증거를 인용하고 이전 작업을 정상 종료나 성공으로 바꾸지 않는다. 이 연결 조치는 이번 변경에 포함되지 않았다.
7. 미확인 시도가 해소되고 최종 승인된 Controller가 restore를 통과하면, 동일한 동결 명령·출력 루트에서 정상 완료 작업은 재사용한다. 미완료 작업만 새 attempt로 수행하며 기존 부분 산출물과 STOP 기록을 보존한다. 복구 검증에 실패하면 Controller를 시작하지 않는다.

