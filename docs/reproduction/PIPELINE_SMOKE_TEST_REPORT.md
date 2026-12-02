# 공개 파이프라인 작동 시험

**PASS · RB1/G0/B r02/t01 공개 Cell 1개**

| 단계 | 확인 내용 |
| --- | --- |
| 명령·Seed | 동결 ledger를 SHA-256과 대조. Sampling label을 독립 SHA-256 파생으로 재검증. 32개 Quad-Block의 local/global seed 및 입력 순서는 원래 공개 영수증에 고정 |
| PMF/CDF | 복원 GCC로 빌드한 probe가 과거 G0 기준 출력을 바이트 단위로 재현 |
| 인코딩 | H 32개 및 oligo 32개 SHA-256 일치. 가닥 48,000행의 DNA 제약과 payload XOR 검사 |
| Pool | 고정 prefix 순서로 합쳐 baff843607da7e24ab5b4f18f3ba6cac9e68c66c3d1957c6278fbabba57b1ce7 대조 |
| 채널·Consensus·CRC | Raw Read 96/96과 CRC 통과 Consensus 96/96의 SHA-256 일치 |
| Stage 1·2 및 Ceiling | τ 96/96 일치. Stage 2 trace, fallback 체크포인트표, ceiling 표 3종 바이트 일치 |
| 경로·시간 메타데이터 | CSV 99개가 출력 경로, Pool의 입출력 이름, 소요 시간 이외의 필드에서 일치. 이전 Pool 파일명은 동일한 고정 Pool 해시로 연결 |
| 통계·검수 | 이 Cell의 결과표로 P(H)와 기대 Read 계산 연결. 공식 성능 결과와 분리. 검수 ZIP의 전 구성원 SHA-256 검증 |

동일 공개 Cell의 raw.tar.xz에서 Raw Read, abundance, Consensus, Stage 2 trace, fallback 표, ceiling 표 6개를 새 폴더로 풀었다. 복원 파일의 SHA-256은 원래 영수증과 재생 파일에 모두 일치했다.

복원된 시험용 AuditController에서 합성 작업 2건을 2-worker로 실행해 Job Object 트리 종료와 완료 작업 재사용 2/2를 확인했다. 위 native 경로는 공개 Cell로 제한한 harness에서 검증했다. 생산 Controller의 실제 본실험 실행 또는 H20 확장 전체를 검증한 범위는 아니다.

원래 경로, 실행 인자, SHA-256, ZIP 및 경로·시간 차이의 근거는 EVIDENCE/PUBLIC_FIXTURE 폴더에 있다. 이전 시험 오류의 로그와 부분 출력도 독립 시험 루트에 남겼다.
