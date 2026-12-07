# BubbleHomeCare

Django가 `Project/BubbleHomeCare.html`을 첫 페이지(`/`)로 제공합니다.

## 로컬 실행

Python 3.10 이상이 설치된 환경에서 저장소 루트에서 아래 명령을 실행합니다. Django 실행 파일과 가상환경은 `Project` 아래에 둡니다.

```bash
cd Project
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py runserver
```

브라우저에서 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)을 엽니다.

예약 화면은 기존 브라우저 저장소(localStorage)를 사용합니다. 기존 파일을 직접 열었을 때 저장한 데이터는 새 주소에서 자동으로 표시되지 않습니다. 실제 고객 예약을 받으려면 서버 저장소와 관리자 인증이 필요합니다.

## EC2 배포 설정

외부 공개 시 `Project`를 작업 디렉터리로 지정하고 운영용 WSGI 서버에서 `bubblehomecare.wsgi:application`을 실행합니다. 환경 변수 `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`(별도로 생성한 비밀 키), `DJANGO_ALLOWED_HOSTS`(접속할 도메인이나 IP)를 설정하고 HTTPS를 구성합니다. `runserver`는 로컬 개발용입니다.
