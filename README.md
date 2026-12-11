# BubbleHomeCare

Django가 `Project/templates/BubbleHomeCare.html`을 첫 화면으로 제공하며 고객 예약 접수·조회와 사진 첨부를 처리합니다. 개발과 실행은 `Project`에서 합니다.

## 데이터베이스 ERD

[ERDCloud 다이어그램](https://www.erdcloud.com/d/WN8byJHx7ujWXREDS)에서 테이블과 관계를 확인할 수 있습니다. [MySQL SQL 내보내기](docs/schema/erdcloud-mysql.sql)에는 테이블 34개와 외래 키 47개가 포함되어 있습니다.

테이블별 역할, 저장 정보, 연결 관계와 주요 제약은 [데이터베이스 테이블 안내](docs/schema/table-guide.md)에 정리되어 있습니다.

SQL 파일은 스키마 참고용입니다. ERDCloud 내보내기에는 `UNIQUE`, `CHECK`, `UNSIGNED`, `AUTO_INCREMENT`가 빠져 있으므로 실제 DB 구축에는 Django 마이그레이션을 사용합니다.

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

신규 환경의 예약 데이터는 `Project/db.sqlite3`, 사진은 `Project/private-booking-photos`에 저장됩니다. 고객 예약은 서버에 저장되고 접수번호와 신청 당시 연락처로 조회합니다. 관리자·기사 화면은 브라우저에 저장되는 데모입니다.

테스트는 `Project`에서 `.venv/bin/python manage.py test`로 실행합니다.

## 기존 MySQL 예약 이어서 사용하기

1. 기존 예약 서버를 중지하고 MySQL 예약 DB와 사진 디렉터리를 백업합니다.
2. `Project`에서 `.venv/bin/python -m pip install -r requirements-mysql.txt`를 실행합니다. mysqlclient 빌드에는 MySQL 클라이언트 개발 라이브러리와 pkg-config가 필요합니다.
3. `BOOKING_DB_NAME`, `BOOKING_DB_HOST`, `BOOKING_DB_PORT`, `BOOKING_DB_USER`, `BOOKING_DB_PASSWORD`를 기존 MySQL 연결과 동일하게 설정합니다. `BOOKING_PHOTO_DIR`에는 **기존 사진 디렉터리의 절대 경로**를 지정합니다. 기존 `BOOKING_DB_URL` 변수는 새 연결 설정으로 바꿉니다.
4. Flyway가 만든 기존 테이블 5개(`services`, `bookings`, `booking_items`, `booking_item_photos`, `booking_status_history`)가 모두 있는지 확인한 후 `.venv/bin/python manage.py migrate --fake-initial`을 실행합니다. 처음 사용하는 빈 MySQL 스키마에는 `manage.py migrate`를 실행합니다.
5. 기존 접수번호와 연락처로 조회하고 신규 예약을 테스트합니다.

## EC2 배포 설정

외부 공개 시 `Project`를 작업 디렉터리로 지정하고, 배포에 쓰는 가상환경에 의존성을 설치한 뒤 같은 DB 설정으로 `manage.py migrate`를 실행합니다. 운영용 WSGI 서버에서 `bubblehomecare.wsgi:application`을 실행하고 `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`를 설정합니다. HTTPS를 구성하고 사진 디렉터리는 웹 공개 경로 밖에 둡니다.

조회 제한은 접속 IP당 분당 10회이며 `BOOKING_LOOKUP_MAX_PER_MINUTE`로 조정합니다. 제한은 WSGI 워커마다 적용되므로 여러 워커를 쓰는 운영 환경에서는 웹 진입점에도 공통 제한을 적용합니다. 업로드 전체 한도는 `BOOKING_MAX_REQUEST_BYTES`(기본 101 MiB)이며 프록시의 요청 본문 한도도 확인합니다.
