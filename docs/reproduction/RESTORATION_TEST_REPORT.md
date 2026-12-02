# Phase 5 독립 복원 시험

**공개 fixture 복원 및 작동 PASS. Phase 4 Vault 단독 구성은 미완결로 확인.**

독립 시험 경로는 C:/QBHLT_PHASE5_20261128_RESTORE다. 복원된 Windows Python에서 Phase 4 Vault의 30,868개 객체(1,067,400,365 B)를 SHA-256 및 크기로 다시 대조했다. 원래 파일명과 상대 경로를 새 실행 트리에 매핑했고, 실제 출처와 해시는 EVIDENCE/RESTORED_RUNTIME_FILES.json 및 EVIDENCE/PUBLIC_FIXTURE/DEPENDENCIES.json에 적었다.

## 오프라인 환경과 실제 동적 연결

Cygwin 패키지 104개는 Vault의 오프라인 번들에서 풀었다. Windows tar가 19개 패키지에서 심볼릭 링크 등의 생성 오류를 기록했다. 초기 배치에서는 /usr/bin과 /usr/lib의 파일이 Windows의 Cygwin 실제 마운트 루트에 연결되지 않아 Python과 GCC에 DLL 로딩 실패가 발생했다. 별도 폴더 안에서 두 마운트를 구성하고 Vault의 배포 런타임에 맞춘 뒤 Cygwin Python 3.12.12, GCC 14.4.0을 실행했다. Windows용 CPython 3.12.14와 NumPy 2.3.5도 별도 폴더의 실행 파일·라이브러리로 기동했다. 전체 Cygwin 설치 훅과 시험에 쓰지 않은 심볼릭 링크·기능은 미검증이다.

복원된 GCC로 과거 Global PMF/CDF 로더 probe를 오프라인 빌드했다. 로더 출력 SHA-256은 공개 기준값 684203aa0410730895db78b8f769394b1b8806a65e3f79b150387efe27cccbc3과 일치했다. 실행 파일 자체의 SHA-256은 과거 빌드와 다르며 원인은 미확인이다. 공개 smoke에는 보존해 둔 실제 인코더·디코더 바이너리를 사용했다.

실행 중 관측한 모듈의 실제 경로와 SHA-256은 EVIDENCE/PUBLIC_FIXTURE/RUNS.json에 있다. DLL의 Windows 확장 경로 접두사가 외부 경로로 오인된 초기 판독을 정규화했다. 확인된 로딩 경로는 시험 루트 또는 Windows 시스템 영역에 있었다. 호스트 의존성은 NTFS, Windows 시스템 DLL, 프로세스 및 Job Object API, System32의 tar.exe다. 시스템 PATH와 DLL은 교체하지 않았다.

## 원본 의존성과 보충 자료

공개 fixture의 인코딩 영수증과 명령 입력 JSON 64개(171,037 B)가 Phase 4 Vault에 없었다. 공개 동결 Pool 바인딩과 원본 완료 영수증의 SHA-256으로 이 파일들을 묶어 시험 폴더에 명시적으로 공급했다. Phase 5의 EVIDENCE/PUBLIC_FIXTURE/SUPPLEMENT 및 SUPPLEMENT_INDEX.json에도 그대로 보존했다. 보충본의 독립 재복원 64/64를 추가로 확인했다. 이 재복원에서는 기존 프로젝트 원본을 읽지 않았다. 인코더 입력, Pool, 프로그램, DLL 및 과학 출력 경로는 모두 시험 루트에 연결했다. 실행 명령과 인수, 관측 모듈, 복원된 활성 소스에서 원본 절대 경로에 대한 우발 사용을 확인했다. 전체 파일 열기 및 모든 자식의 모듈 호출 추적은 미실시다.

공개 시험 성공으로 본실험 전체의 재설치·작동이 입증되지는 않는다. 기존 절대 경로 고정과 구 HELDOUT 분석 manifest를 요구하는 준비기, 공용 Seed 등록부의 보호 경계는 유지된다. 구 HELDOUT은 접근하지 않았다.
