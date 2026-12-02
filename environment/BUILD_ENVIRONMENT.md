# 빌드 환경과 공급자 기록

## 근거 파일

- `ENVIRONMENT_LOCK.json`의 historical_reference는 `v1_freeze/reference_machine.json`의 기존 기록으로 복원 가능하며, 그때 관측한 Python, Windows, Cygwin, 컴파일러 경로를 보여준다.
- `CYGWIN_OFFLINE_PACKAGES.csv`와 Vault의 setup 실행 파일·설치 레지스트리·캐시 카탈로그·개별 번들은 현재 보관된 오프라인 설치 자료다. 패키지 아카이브의 버전 이름은 설치 레지스트리와 대조한다. 캐시 DLL과 설치 DLL의 해시가 다를 수 있어, 과거 런타임은 실행 증거에서 특정한 DLL 해시를 우선한다.
- `PE_IMPORT_DEPENDENCIES.csv`는 C/C++ native 실행 파일과 Python 확장 모듈의 정적 import 관측이다. Windows 시스템 공급 DLL은 호스트에서 제공한다. DLL path 충돌 후보와 미해결 항목은 실제 경로를 검증하기 전까지 NOT VERIFIED다.
- `PYTHON_PACKAGE_LOCK.csv`는 Windows Python 루트별 설치 메타데이터를 나타낸다. 선택된 분석 패키지의 설치 파일은 Vault에 별도로 들어 있다. wheel·설치 패키지의 존재와 클린 설치 결과는 별도 증거가 필요하다.
- 실제 컴파일 옵션은 manifest에 보존한 원본 build driver·command·build record에서 확인한다. 프로젝트 문서상의 일반 설정으로 실제 명령을 대체하지 않는다. 역사적 루트에서 사라진 컴파일러·실행기·Python 설치 증거는 다른 현재 설치본과 구별한다.

## 파일 수준 이식성

경로, 버전 또는 fingerprint, 원래 export 설정, 프로그램 및 DLL의 bind를 함께 확인한다. PE 헤더 정적 해석은 지연 로딩·경로 우선순위·라이브러리 초기화가 올바르게 작동하는지 증명하지 않는다. NTFS의 hardlink·전용 파일 권한·타임스탬프·작업 경로 lifecycle도 content-addressed 복사에서 자동 복구되지 않는다. SHA-256 객체에서 원래 경로를 되살리는 절차와 오프라인 빌드 복원은 Phase 5의 소규모 공개 fixture로 검증할 항목이다.
