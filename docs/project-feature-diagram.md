# 버블홈케어 기능 다이어그램

2026-12-08 기준. Django URL과 화면 스크립트, 작업 기록을 기준으로 정리했다.

## 현재 기능 구조

```mermaid
flowchart TD
    App["버블홈케어"] --> C["고객 화면"]
    App --> A["관리자 화면 · 시연"]
    App --> W["기사 화면 · 시연"]

    C --> Price["서비스 설명 · 기본가"]
    C --> Booking["예약 접수 · 목록 · 상세 · 수정 시연"]
    C --> Support["FAQ · 모델 찾기 · 작업 전후 사례 시연"]
    Price --> API["Django 서비스 목록 API"]
    Booking --> Memory["브라우저 메모리의 예약 데이터"]

    A --> Manage["예약 관리 · 일정 확정 · 기사 배정"]
    A --> Office["상담 · 녹음 · 분석 · 가격 · 매출 화면"]
    W --> Schedule["로그인 · 일정 · 현장 안내"]
    W --> Job["체크리스트 · 전후 사진 · 보고서 · 결제 확인"]
    Manage --> Local["관리자·기사용 브라우저 시연 데이터"]
    Job --> Local
```

## 고객 예약 화면과 서버 API

```mermaid
flowchart TD
    subgraph Screen["고객 예약 화면"]
        Form["연락처 · 방문 희망일 · 작업 대상별 모델과 사진"] --> Receipt["시연 접수번호 발급"]
        Receipt --> Memory["브라우저 메모리"]
        Board["예약 목록의 예시 게시판"] --> Check["이름과 휴대폰 번호 일치 확인"]
        Memory --> Check
        Check --> Detail["내 예약 목록 또는 선택한 예약 상세"]
        Detail --> Edit["접수 상태에서 수정"]
        Edit --> Memory
    end

    subgraph Server["별도로 구현된 Django 예약 API"]
        Request["예약 접수 API 호출"] --> Validate["입력·사진 검증 · 중복 요청 확인"]
        Validate --> DB["예약 · 작업 대상 · 초기 상태 이력 저장"]
        Validate --> Photo["사진 비공개 저장"]
        Lookup["예약 조회 API 호출"] --> Match["접수번호와 신청 당시 연락처 확인"]
        Match --> DB
    end
```

고객 화면의 서비스 가격은 Django API에서 가져온다. 현재 예약 화면의 접수·조회·수정은 시연 데이터로 동작하며, 서버의 예약 접수·조회 API와 화면을 연결하는 작업이 남아 있다. 서버 예약 DB는 기본 SQLite이며 기존 MySQL 설정을 사용할 수 있다.

## 방문 운영 흐름과 검토 중인 자동화

```mermaid
flowchart TD
    Intake["예약 접수"] --> Confirm["관리자 일정 확정"]
    Confirm --> Assign["기사 배정"]
    Assign --> Visit["기사 방문 · 작업 시작"]
    Visit --> Record["체크리스트 · 전후 사진 · 보고서"]
    Record --> Done["작업 완료 · 결제 확인"]

    Call["검토 중 · 통화 녹음 → 전사 → 예약 정보 요약"] -.-> Intake
    FAQ["검토 중 · FAQ와 서비스 최저가 기반 RAG 상담"] -.-> Intake
    Route["검토 중 · 이동시간과 작업량 기반 경로·인력 배분"] -.-> Assign
```

실선은 업무 순서다. 일정 확정부터 결제 확인까지 관리자와 기사 화면에서 시연할 수 있다. 점선은 검토 중인 기능이 지원할 업무 단계를 나타낸다.

관련 자료는 [예약 시스템 ERD](booking-erd.md)와 [작업 기록](../WORK_LOG.md)에서 확인할 수 있다.
