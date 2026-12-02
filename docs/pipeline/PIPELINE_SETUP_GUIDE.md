# 환경 준비와 원래 경로 복원

## 기록을 먼저 대조한다

`ENVIRONMENT_LOCK/ENVIRONMENT_LOCK.json`에는 Windows·Python·컴파일러의 기존 기록과 수집 당시 확인한 증거가 들어 있다. `CYGWIN_OFFLINE_PACKAGES.csv`는 설치 등록부의 패키지·버전과 로컬 캐시 파일을 연결한다. `PYTHON_PACKAGE_LOCK.csv`에는 Python 루트별 설치 메타데이터와 선별 보존한 파일 수가 있다. `PE_IMPORT_DEPENDENCIES.csv`에는 실제 보존 바이너리의 정적 PE import와 로컬 DLL 후보·호스트 제공 DLL·미해결 후보를 기록한다. 동적 로딩과 OS 구성 확인에는 소규모 Windows 기동 시험이 필요하다.

Cygwin과 Windows Python은 다른 실행 환경이다. 설치된 GCC와 Cygwin DLL은 과거 빌드·실행 근거를 연결할 때에만 동일하다고 판정한다. Windows Python 3.12의 패치 버전과 루트는 실행별 증거를 확인한다. 역사적 루트가 사라졌다면 현재 설치본이나 다른 버전으로 조용히 대체하지 않는다. 구 HELDOUT에 바인딩된 참조는 정적 기록만 보존하고 별도 승인 없이는 읽지 않는다.

## 보존본 검사

다음 명령은 Phase 4 보존 객체만 확인한다. 기존 실험 명령을 실행하거나 원래 경로에 파일을 쓰지 않는다.

```powershell
$archive = 'C:\캡스톤 프로젝트\RESEARCH_ARCHIVE_PHASE4_20261128'
$python = (Get-Command python.exe).Source
& $python -B (Join-Path $archive 'TOOLS\verify_vault.py')
```

스냅샷은 SHA-256과 논리 크기로 대조한다. 파일 길이·수정 시각·`git status` 또는 경로 존재만으로 동일성을 판정하지 않는다. 불일치 상태는 경로별로 확인하며, 보존한 현재 바이트와 과학 동결본을 혼동하지 않는다.

## Phase 5에서 사용할 설치·복원 순서

1. 쓰기가 승인된 별도 NTFS 준비 루트를 선택한다. 기존 절대 경로가 동결된 작업은 그 경로에 이미 존재하는 증거를 확인하고, 경로 재바인딩이나 동등 위치 복원은 별도 기록한다.
2. 오프라인 Cygwin 설치기와 로컬 미러 캐시를 manifest로 재구성한다. 캐시 파일명 일치만으로 설치한 DLL의 동일성을 판정하지 않는다. 설치 로그·패키지 목록·바이너리·DLL 해시를 수집하고, 보존본과 비교한다.
3. 정확한 Windows Python 실행 경로를 선택하고, 필요한 stdlib·DLL·패키지 파일을 버전과 바이트로 대조한다. 보존된 패키지 metadata와 일부 설치 파일에서 전체 환경의 재설치 가능성을 추론하지 않는다. installer나 wheel이 없는 의존성은 gap으로 둔다.
4. 원래 소스 및 build 기록에 따라 빈 빌드 폴더에서 컴파일한다. 기존 실행 파일과 해시 비교를 먼저 시도한다. 빌드가 타임스탬프 등으로 바이트 재현되지 않으면 그 차이를 기록하고, 승인된 fixture에서 수치·과학 출력 동일성을 따로 판단한다.
5. 승인된 공개 G0 fixture만 연결한다. Windows Job Object, NTFS reparse 방어, 4-worker 상한, PATH의 자식 프로세스 범위를 확인한다. 시스템 PATH·DLL은 변경하지 않는다.

## 입력과 폴더 계약

| 구성 | 바이트·순서 근거 |
| --- | --- |
| 원래 데이터 | 원본 JPG와 `v1_freeze/source_hash_list.csv`의 변환본 SHA-256 |
| 분포 | 실제 로더가 읽는 PMF 바이트와 binary64 기반 CDF, 후보 및 freeze ID |
| Seed·채널 | family 기본값과 prefix별 유효값, local/global/sampling seed, abundance·CRC 설정 |
| Pool | 두 arm 동일 순서·prefix/barcode 매핑, 승인된 공통 누락만 적용. §7과 §8의 기존 실패 처리가 다르므로 섞지 않는다 |
| 실행 상태 | 새 출력 루트, attempt별 폴더, 동결 명령, 별도 승인, 완료 및 실패 영수증, 분석 intent·complete |

상세 빌드 근거는 `ENVIRONMENT_LOCK/BUILD_ENVIRONMENT.md` 및 manifest의 build·runtime 역할을 참고한다.
