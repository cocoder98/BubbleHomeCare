# BubbleHomeCare

Django가 `Project/templates/BubbleHomeCare.html`을 첫 화면으로 제공하며 고객 예약 접수·조회와 사진 첨부를 처리합니다. 개발과 실행은 `Project`에서 합니다.

## 데이터베이스 ERD

[ERDCloud 다이어그램](https://www.erdcloud.com/d/WN8byJHx7ujWXREDS)에 챗봇 테이블과 대화–질문 관계를 추가했습니다. 서비스–챗봇 안내 관계까지 포함한 최신 챗봇 구조는 [챗봇 ERD](docs/schema/chatbot-erd.md)에 정리되어 있습니다. [MySQL SQL 내보내기](docs/schema/erdcloud-mysql.sql)에는 전체 테이블 41개와 외래 키 53개가 포함되어 있습니다.

테이블별 역할, 저장 정보, 연결 관계와 주요 제약은 [데이터베이스 테이블 안내](docs/schema/table-guide.md)에 정리되어 있습니다.

SQL 파일은 스키마 참고용입니다. 일부 제약과 초기 데이터는 Django 마이그레이션에서 관리하므로 실제 DB 구축에는 `manage.py migrate`를 사용합니다.

화면 템플릿은 `Project/templates` 안에서 고객(`customer`), 관리자(`admin`), 기사(`worker`)와 공통 요소(`shared`)로 나뉩니다. 화면을 표시하고 폼을 처리하는 JavaScript는 `scripts`에 있습니다.

## 로컬 실행

Python 3.10 이상이 설치된 환경에서 저장소 루트에서 아래 명령을 실행합니다. Django 실행 파일과 가상환경은 `Project` 아래에 둡니다.

```bash
cd Project
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

브라우저에서 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)을 엽니다.

관리자 화면은 로그인 없이 열립니다. 관리자 인증을 구현하기 전에는 샘플 데이터를 사용하고 시연 서버를 로컬 또는 제한된 네트워크에서 실행합니다.

신규 환경의 예약 데이터는 `Project/db.sqlite3`, 사진은 `Project/private-booking-photos`에 저장됩니다. 고객 화면에서 신청 당시 이름과 휴대폰 번호로 일치하는 예약 전체를 조회합니다. 접수 상태에서만 수정·취소할 수 있습니다. 관리자 예약 목록에서 첨부 사진을 열고 방문 일정을 확정하면 고객이 다시 조회할 때 반영됩니다.

기존 단건 조회 API는 그대로 유지합니다. 고객 목록·수정·취소는 각각 `POST /api/bookings/list`, `/update`, `/cancel`을 사용합니다. 변경 요청에는 조회 결과의 접수번호와 버전이 필요합니다. 이번 변경에 신규 DB 마이그레이션은 없습니다.

이름과 번호만으로는 휴대폰 소유자를 확인할 수 없습니다. 두 값을 아는 사람은 주소와 요청사항을 조회하고 접수된 예약을 변경할 수 있습니다. 관리자 API도 인증 없이 열려 있으므로 본인인증과 관리자 접근 제어를 적용하기 전에는 외부 공개와 실제 고객 데이터 사용을 피하세요.

테스트는 `Project`에서 `.venv/bin/python manage.py test`로 실행합니다.

## 기사 현장 작업 및 관리자 보고서

코드를 반영한 후 Django의 `python manage.py migrate`로 `operations.0010_field_reports`까지 적용합니다. 작업 사진은 `BOOKING_PHOTO_DIR`에 저장합니다. 백업할 때 DB와 사진 폴더를 함께 보존합니다.

1. 기사 모바일에서 테스트 기사와 방문일을 선택합니다. 당일 팀에서 기사 ID가 가장 작은 기사가 대표입니다.
2. 대표 기사가 출발, 도착 확인, 작업 시작을 순서대로 누릅니다. 체크리스트·사진·보고서는 한 양식이며, 화면을 떠나기 전에 임시 저장합니다.
3. 제품별 결과와 전체 작업 내용을 입력하고 저장 후 작업 종료를 누릅니다. 정상 완료는 전체 체크와 전후 사진, 부분 완료는 사유와 전후 사진, 작업 불가는 사유와 작업 전 사진이 필요합니다. 여러 결과가 섞인 예약은 부분 완료로 표시됩니다.
4. 관리자 → 작업 관리에서 임시 저장 내역과 종료한 보고서를 확인합니다. 종료 후에는 수정할 수 없습니다.

로그인 도입 전까지 기사 선택과 작업 보고서 조회는 개발 모드 전용입니다. 테스트에는 가상 고객 정보만 사용합니다.

## 최종 견적·현장 수납·고객 결과 조회

다른 환경에서는 `python manage.py migrate`로 `operations.0011_billing_results`까지 적용합니다. 기존 결제와 환불은 그대로 읽으며 새 견적 변경·수납·환불은 `billing_entries`에 추가합니다. 새 결제 내역을 조회할 때는 기존 `payments` 테이블만 사용하면 일부 거래가 누락됩니다.

1. 관리자 → 결제 관리에서 이름이나 접수번호로 찾거나, 대표 기사가 작업 상세 → 최종 견적·결제 확인을 엽니다. 등록 단가·일치하는 세부 유형 또는 시작가를 확인하고 미등록 금액은 입력합니다. 추가 요금과 할인 사유는 고객에게 공개됩니다.
2. 견적 확정 후 작업을 시작합니다. 견적을 확정하면 예약 편집이 잠기고 첫 수납 전까지 견적 자체는 수정할 수 있습니다. 작업 보고서에서 고객 안내와 공개할 사진을 선택합니다. 사진은 기본 비공개입니다.
3. 정상·부분 완료 후 실제 수납한 금액을 현금·카드·계좌이체별로 기록합니다. 환불은 관리자 화면에서 원 결제를 선택해 기록합니다. 환불액은 실결제액에서 차감하며 미수금에 더하지 않습니다. 외부 결제 승인이나 송금은 발생하지 않습니다.
4. 고객 → 예약 목록에서 신청 당시 이름과 휴대폰 번호로 조회하고 접수번호를 누르면 확정 견적, 결제 현황, 작업 종료 후 공개된 결과와 사진을 확인할 수 있습니다.

새 관리자 결제 및 기사 API는 개발 모드 전용입니다. 로그인과 본인인증을 적용하기 전에는 로컬에서 가상 데이터로만 테스트하세요.

## 기존 MySQL 예약 이어서 사용하기

1. 기존 예약 서버를 중지하고 MySQL 예약 DB와 사진 디렉터리를 백업합니다.
2. `Project`에서 `.venv/bin/python -m pip install -r requirements-mysql.txt`를 실행합니다. mysqlclient 빌드에는 MySQL 클라이언트 개발 라이브러리와 pkg-config가 필요합니다.
3. `BOOKING_DB_NAME`, `BOOKING_DB_HOST`, `BOOKING_DB_PORT`, `BOOKING_DB_USER`, `BOOKING_DB_PASSWORD`를 기존 MySQL 연결과 동일하게 설정합니다. `BOOKING_PHOTO_DIR`에는 **기존 사진 디렉터리의 절대 경로**를 지정합니다. 기존 `BOOKING_DB_URL` 변수는 새 연결 설정으로 바꿉니다.
4. Flyway가 만든 기존 테이블 5개(`services`, `bookings`, `booking_items`, `booking_item_photos`, `booking_status_history`)가 모두 있는지 확인한 후 `.venv/bin/python manage.py migrate --fake-initial`을 실행합니다. 처음 사용하는 빈 MySQL 스키마에는 `manage.py migrate`를 실행합니다.
5. 기존 접수번호와 연락처로 조회하고 신규 예약을 테스트합니다.

## 로컬 챗봇 실행 (8002번 포트)

**챗봇 기능을 확인하려면 [http://127.0.0.1:8002/](http://127.0.0.1:8002/)로 이동해 `상담`을 선택합니다.** 관리자 기능은 **관리자(데모) → 챗봇 관리**에서 확인할 수 있습니다.

Windows PowerShell에서 저장소 루트를 기준으로 실행합니다. 규칙 모드와 화면을 검증할 때는 익명 질문 기록과 FAQ도 로컬 DB에 저장됩니다.

```powershell
cd Project
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8002
```

실제 OpenAI 답변을 검증하려면 실행 중인 8002번 서버를 종료하고, 같은 PowerShell에서 아래 명령으로 다시 실행합니다. API 키는 이 터미널의 환경변수로만 설정합니다.

```powershell
$env:OPENAI_API_KEY = Read-Host 'OpenAI API key' -MaskInput
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8002
```

기본 모델은 `gpt-5.4-mini`이며 `OPENAI_CHAT_MODEL` 환경변수로 바꿀 수 있습니다. 자유 입력은 최근 대화, 게시 FAQ, 고객 서비스 안내를 근거로 처리합니다. 단가와 예상가는 Django에서 계산합니다. 키 미설정, API 오류 또는 연락처·주소가 감지된 질문은 로컬 규칙으로 처리합니다.

**챗봇 관리 → 질문 기록**에서 브라우저 세션별 대화와 당시 답변을 볼 수 있습니다. **미답변 질문**에서 작성한 FAQ를 게시하면 이후 질문에 적용됩니다. 상담 전화번호를 정하면 서버 실행 전에 `CHAT_SUPPORT_PHONE`에 설정합니다. 번호가 있으면 근거가 부족한 답변에 전화 버튼을 표시합니다.

챗봇 API는 현재 로컬 개발 서버에서만 열립니다. 각 작업자의 로컬 FAQ, 질문 기록, OpenAI 키는 각자 사용하는 DB와 실행 환경에서 관리합니다.

## EC2 배포 설정

외부 공개 시 `Project`를 작업 디렉터리로 지정하고, 배포에 쓰는 가상환경에 의존성을 설치한 뒤 같은 DB 설정으로 `manage.py migrate`를 실행합니다. 운영용 WSGI 서버에서 `bubblehomecare.wsgi:application`을 실행하고 `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`를 설정합니다. HTTPS를 구성하고 사진 디렉터리는 웹 공개 경로 밖에 둡니다.

조회 제한은 접속 IP당 분당 10회이며 `BOOKING_LOOKUP_MAX_PER_MINUTE`로 조정합니다. 제한은 WSGI 워커마다 적용되므로 여러 워커를 쓰는 운영 환경에서는 웹 진입점에도 공통 제한을 적용합니다. 업로드 전체 한도는 `BOOKING_MAX_REQUEST_BYTES`(기본 101 MiB)이며 프록시의 요청 본문 한도도 확인합니다.
