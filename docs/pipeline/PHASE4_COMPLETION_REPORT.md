# QBHLT Phase 4 완료 보고

**PRESERVATION_COMPLETE_PHASE5_PENDING** · 2026-11-28 KST

원본 동결 파일, 승인·완료 영수증, 소스, 실행 바이너리·DLL, 준비기와 분석 코드, runtime 설정을 원래 경로·버전·해시와 함께 기록했다. 바이트 확인된 34,707개 원본 경로에 대응하는 30,868개 고유 객체를 저장했다. Vault의 논리 크기는 **1,067,400,365 B (1.067 GB)**이다. 정확한 폴더 전체의 논리·할당 크기는 `PHASE4_SIZE_SNAPSHOT.json`에 있다.

## 결과

| 검증 항목 | 판정 |
| --- | --- |
| Vault의 사본 바이트·크기 재검증 | PASS · 30,868 객체 |
| §7·§8 실행 동결·명령·독립 사전검수 SHA-256 | PASS · ENVIRONMENT_LOCK에 원본 경로·선언값·실측값 기록 |
| Cygwin 오프라인 패키지 버전명과 설치 등록부 대조 | 104/104 · 설치·실제 런타임 결합은 NOT VERIFIED |
| PDF | 9쪽, 106,470 B · 내장 Noto Sans KR·목차·페이지 번호·전 페이지 렌더 검수 |
| 저장 공간 실측·분류 | A~D 인벤토리 및 개별 C/D 후보 완성 · 삭제·이동·압축 적용 0건 |
| 복원·작동·동결 실험 재실행 | Phase 4에서 실시하지 않음 |

## 경로별 의존 상태

| 상태 | 개수 |
| --- | ---: |
| COPIED_BYTE_VERIFIED_CURRENT | 30,433 |
| COPIED_MATCHES_DECLARED_SHA256 | 4,274 |
| REFERENCE_IN_PLACE_ARCHIVE_INDEX_DIGEST | 1 |
| REFERENCE_IN_PLACE_DECLARED_HASH_NOT_RECHECKED | 57,524 |
| REFERENCE_IN_PLACE_SHA256_VERIFIED | 9 |
| RESTRICTED_OR_SHARED_LEGACY_REFERENCE | 2 |

`COPIED_BYTE_VERIFIED_CURRENT`는 현재 원본과 복사본 간 바이트 동일성을 뜻한다. 기존 승인 해시 또는 실행 시의 바이트와 연결된 항목은 `COPIED_MATCHES_DECLARED_SHA256`에 따로 나타난다. `ENVIRONMENT_LOCK/UNRESOLVED_STATIC_REFERENCES.csv`에서 해시 충돌·제자리 자료·미해결 경로·접근 제한을 찾을 수 있다.

## 인계

1. Phase 5에서는 원본을 쓰지 않는 승인된 공개 fixture로 exact PATH 및 DLL을 확인하고, 오프라인 빌드·런타임의 실제 작동을 검증한다. 과거 빌드와의 바이트 비교 및 결과 결정론 검증은 따로 기록한다.
2. 원래 절대 경로·Pool 경로·권한·시간·네이티브 값 고정 여부를 확인한다. `FUTURE_RESEARCH` 설정은 승인이나 즉시 실행 인터페이스로 사용하지 않는다. 구 HELDOUT을 참조하는 기존 `preflight_b.py`에는 허용된 공개 fixture 또는 대체 참조가 필요하다.
3. 경량화는 승인된 fixture의 복원·해시 대조, τ·Bootstrap, 대표 Rank/Peeling 검산에 필요한 자료 조합을 확인한 뒤 심사한다. 과거 실행 기록, 동결·승인 필수 자료, 구 HELDOUT은 별도 보호 범위다.
4. 새 후속 연구나 복원 시험의 승인은 과거 승인서의 재사용으로 대체하지 않는다. 실제 삭제는 Phase 5 검증 후 별도 승인을 받는다.

## 문서 및 데이터 위치

- `PDF/QBHLT_PIPELINE_TECHNICAL_GUIDE.pdf`와 6개 한국어 편집본 안내서
- `FUTURE_RESEARCH/RESEARCH_CONFIG_TEMPLATE.json`, `PARAMETER_SUPPORT.json`, `PRELAUNCH_STAGE_MAP.json`
- `ENVIRONMENT_LOCK/ENVIRONMENT_LOCK.json`, Cygwin·Python·PE import 인벤토리와 빌드 환경 기록
- `PIPELINE_DEPENDENCY_MANIFEST.csv`, `ARCHIVE_RETENTION_CLASSIFICATION.csv`, `STORAGE_REDUCTION_ESTIMATE.md`, `SHA256SUMS.txt`
