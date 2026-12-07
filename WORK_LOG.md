# 버블홈케어 작업 기록

## 2026-12-07 · Codex · 화면별 Django 템플릿 분리

- 단일 HTML을 `Project/templates`로 옮기고 고객·관리자·기사 화면을 세부 기능별 HTML로 분리했다. 공통 헤더·푸터·스타일과 화면 동작 스크립트도 분리했다. 기존 진입 주소와 JavaScript 메뉴 전환 방식을 유지했다.
- Django 시스템 검사와 테스트 8개를 통과했다. 분리 전후 JavaScript를 실행해 고객·관리자·기사 메뉴 38개의 렌더링 결과가 줄바꿈을 제외하고 같은지 확인했다. 실제 브라우저에서의 클릭과 EC2 배포는 검증 범위에 포함하지 않았다.

## 2026-12-07 · Codex · 예약 기능을 Django로 이전

- 기존 고객 예약 화면과 서비스 목록·예약 접수·예약 조회 API 3개를 `Project`의 Django 앱으로 옮겼다. 사진 내용 검증과 비공개 저장, 중복 요청 방지, 예약 상태 이력, 연락처 기반 조회를 유지했다. Spring Java 코드·Maven 설정·Flyway 마이그레이션과 중복 HTML을 제거했다.
- 기본 저장소는 SQLite이며, 기존 MySQL 예약 테이블과 사진 디렉터리를 이어서 쓰는 절차를 README에 기록했다. 기존 MySQL 스키마를 복제한 테스트에서 저장된 단가, 기존 예약 조회, 기존 요청 키 재시도를 확인했다.
- SQLite와 MySQL에서 Django 테스트 8개를 통과했다. 입력 오류, 권한 없는 조회, 중복·변경 재제출, 사진 및 DB 쓰기 실패 시 롤백을 확인했다. 동시 요청 4건에서 접수번호와 최초 이력이 한 건으로 유지되는 것을 확인했다. Django 시스템 검사·마이그레이션 차이 검사·페이지 JavaScript 문법 검사도 통과했다.
- EC2 배포와 실제 운영 DB 전환은 수행하지 않았다. 이전 Spring 실행 절차는 아래 작업 이력에만 남겨 두었다.

## 2026-12-07 · Codex · 서비스 목록 로드 복구

### 변경 내용

- `localhost:8080`에서 예약 서버가 응답하지 않았고 기존 MySQL은 프로젝트 기본 계정으로 접속할 수 없었다. 별도 로컬 MySQL 인스턴스(`127.0.0.1:33317`)와 예약 서버(`localhost:8080`)를 시작했다.
- HTML을 파일로 열면 예약 서버로 이동하는 링크를 표시한다. 로컬 DB 파일과 자격 증명은 Git에서 제외한 `.local-booking`에 보관한다.

### 검증 결과

- Maven 패키징과 새 로컬 MySQL 스키마의 Flyway 적용 성공. `GET /api/services`가 서비스 4종을 반환했다.
- Edge에서 HTML 파일 열기 → 예약 서버로 이동 → 예약 신청 순서로 진입해 체크박스 4종을 확인했다.

### 로컬 서버 다시 시작

PC를 재시작한 뒤에는 프로젝트 폴더의 PowerShell에서 아래 명령으로 로컬 서버를 다시 시작할 수 있다. MySQL 시작 로그는 `.local-booking/mysql.log`에 기록된다.

```powershell
$db = (Resolve-Path .local-booking).Path
Start-Process 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe' -ArgumentList "--defaults-file=$db/mysql.ini" -WindowStyle Hidden
$env:BOOKING_DB_URL = 'jdbc:mysql://127.0.0.1:33317/bubble_home_care'
$env:BOOKING_DB_USER = 'bubble_home_care'
$env:BOOKING_DB_PASSWORD = (Get-Content .local-booking/password -Raw).Trim()
java -jar target/bubble-home-care-0.1.0.jar --server.address=127.0.0.1
```

## 2026-12-07 · Codex

### 변경 내용

- `src/main/resources/db/migration/V1__booking.sql`에 InnoDB·utf8mb4 예약 테이블 5개, 외래 키 및 고유 제약을 추가했다. 서비스 4종의 운영 단가는 미확정(`NULL`)으로 초기화했다.
- Java 17, Spring Boot 3.5.16, Maven, JDBC, Flyway로 `GET /api/services`, `POST /api/bookings`, `POST /api/bookings/lookup`을 구현했다. 방문 일정은 서울 현지 시각으로 받고 저장하며, 생성 및 이력 시각은 UTC로 기록한다.
- 예약·품목·사진 메타데이터·최초 `RECEIVED` 이력은 단일 트랜잭션에 저장한다. DB 고유 제약과 정규화된 입력 및 사진 SHA-256 지문을 사용해 재시도를 처리한다. 조회는 접수번호와 정규화한 휴대폰 번호로 제한하고, 응답에는 접수번호, 상태, 품목, 방문 일정만 반환한다.
- 사용자가 선택한 JPEG·PNG, 품목당 5장, 장당 5MB를 사진 기본값으로 적용했다. 파일 내용은 실제 이미지 디코딩으로 검사한다. 사진은 `private-booking-photos`에 저장하고 경로·형식·개수·용량을 환경 변수로 변경할 수 있다.
- `BubbleHomeCare.html`에 서비스 목록, 견적 선택값, 복수 품목과 사진 제출, 실패 후 재시도, 접수번호 복사 및 단건 조회를 연결했다. 관리자·기사 메뉴에는 데모 표시를 적용했다.

### 검증 결과

| 사례 | 결과 |
| --- | --- |
| Maven 패키징 및 Flyway 초기 적용 | Java 17에서 패키징 성공. 격리된 MySQL 8.0.46에 마이그레이션 적용 및 단가가 NULL인 활성 서비스 4종 확인 |
| 세탁기 1대, 사진 없음 | 예약 1건, 품목 1건, 사진 0건, 최초 이력 1건. 이전 상태 NULL 및 UTC 시각 확인 |
| 벽걸이 2대와 세탁기 1대, 벽걸이 사진 2장 | 예약 1건, 품목 2건, 벽걸이 품목 사진 2건, 최초 이력 1건 |
| 같은 휴대폰 번호로 두 번 신청 | 접수번호 각각 발급. 공백·하이픈 표기가 달라도 접수번호에 맞는 한 건 조회 |
| 접수번호 또는 휴대폰 번호 불일치 | 동일한 404 응답 본문 확인. 정상 조회도 주소·연락처·내부 ID·저장 키 미포함. 요청 제한 도달 뒤 429 확인 |
| 잘못된 품목과 사진 | 품목 없음, 수량 0, 비활성 서비스, 이미지로 위장한 데이터, 미선택 품목 사진, 중복 품목, 사진 6장 모두 400. 해당 요청 DB 행 0건 |
| 재시도와 동시 접수 | 동시 요청 4개에 같은 접수번호 반환. DB에서 예약·이력 1건 및 품목·사진 각 2건 확인. 순서를 바꾸고 휴대폰 표기를 정규화한 재시도는 기존 결과, 사진 내용 변경 후 같은 키는 409 |
| 파일 저장 실패 | 사진 디렉터리 경로를 일반 파일로 대체해 실패 주입. 500, 해당 요청 DB 행 0건, 기존 파일 보존 |
| DB 쓰기/커밋 실패 | 최초 이력 INSERT 실패와 별도로 MySQL 테스트 프록시에서 COMMIT 요청을 롤백으로 바꾸고 JDBC에 오류를 반환. 두 경우 모두 500, 해당 요청 DB 행 0건, 신규 사진 정리 및 기존 파일 보존 |
| Edge 고객 및 데모 동선 | 견적 단가 미확정 표시, 품목·수량 이관, 선택 해제 시 첨부 제거, 제출 중 비활성화, 실패 후 입력 보존 및 같은 키 재시도, 접수번호 복사, 빈 연락처로 시작하는 조회, 관리자·기사 전체 데모 메뉴 확인 |

### 실행과 남은 사항

- 비어 있는 MySQL 스키마와 해당 스키마에 접근 가능한 계정을 준비한다. `BOOKING_DB_URL`, `BOOKING_DB_USER`, `BOOKING_DB_PASSWORD`로 연결을 설정한다. 기본 스키마 이름은 `bubble_home_care`이다.
- `mvn package` 후 `java -jar target/bubble-home-care-0.1.0.jar`로 실행한다. 고객 화면은 `http://localhost:8080/BubbleHomeCare.html`에서 연다.
- 조회 제한은 단일 서버에서 원격 IP당 분당 10회이며 `BOOKING_LOOKUP_MAX_PER_MINUTE`로 변경할 수 있다. 사진 설정은 `BOOKING_PHOTO_DIR`, `BOOKING_PHOTO_FORMATS`, `BOOKING_PHOTO_MAX_COUNT`, `BOOKING_PHOTO_MAX_BYTES`를 사용한다. 첨부 한도를 늘릴 때 전체 요청 한도 `BOOKING_MULTIPART_MAX_SIZE`와 파트 수 한도 `BOOKING_MAX_PARTS`도 함께 확인한다.
- 검증은 격리된 로컬 환경에서 수행했다. 실제 DB 연결이 끊겨 커밋 결과를 다시 확인할 수 없는 경우의 파일 정리는 이번 장애 주입에 포함하지 않았다. 운영 가격과 운영 배포는 미확정이다.

Codex가 직접 구현하거나 수정한 코드 작업을 최신순으로 기록한다. 각 항목에는 날짜, 작업자(Codex), 변경 내용, 검증 결과를 적는다. 남은 작업이나 검증하지 못한 항목이 있으면 이유를 함께 남긴다.

## 2026-12-07 / Codex

- Django 실행 파일, 설정 패키지, 의존성 목록을 `Project` 아래로 옮겼다. HTML 경로와 로컬 실행 및 EC2 작업 디렉터리 안내를 수정했다.
- `Project`에서 `manage.py check`를 통과했다. 첫 페이지의 HTTP 200 응답과 HTML 원본 일치, WSGI 애플리케이션 로드를 확인했다.
- 기존 루트 가상환경은 보존했다. 이후 로컬 가상환경은 `Project/.venv`에 생성하도록 안내했다. EC2 배포는 접속 정보가 없어 검증하지 않았다.

## 2026-12-07 / Codex

- Django 5.2 프로젝트를 추가하고 기존 `Project/BubbleHomeCare.html`을 첫 페이지에 연결했다. README에 로컬 실행과 EC2 운영 설정을 기록했다.
- `manage.py check`를 통과했다. Django 테스트 클라이언트로 첫 페이지의 HTTP 200 응답과 HTML 원본 일치, 미등록 경로의 404 응답, 허용되지 않은 호스트의 400 응답을 확인했다.
- 검증은 로컬 Django 응답을 대상으로 했다. 브라우저 상호작용은 별도로 테스트하지 않았다. EC2 접속 정보가 없어 서버 배포와 공개 주소 확인은 진행하지 않았다. 예약 데이터는 기존 브라우저 저장소에 남으며, 서버 저장 및 인증은 이번 작업 범위에 포함하지 않았다.
