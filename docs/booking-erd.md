# 예약 시스템 ERD

현재 구현된 고객 예약 접수·조회와 품목별 사진 첨부를 다룹니다. [Django 모델](../Project/bookings/models.py)과 [마이그레이션](../Project/bookings/migrations/)을 기준으로 작성했습니다.

## 상세 ERD

![예약 시스템 상세 ERD](booking-erd.svg)

<details>
<summary>편집용 Mermaid ERD</summary>

자료형은 MySQL 기준입니다. `NULL`로 표시한 컬럼만 비워 둘 수 있습니다. `PK`는 기본 키, `FK`는 외래 키, `UK`는 고유 키입니다.

```mermaid
erDiagram
    direction TB
    bookings ||..|{ booking_items : "예약 품목"
    services ||..o{ booking_items : "선택된 서비스"
    booking_items ||..o{ booking_item_photos : "첨부 사진"
    bookings ||..|{ booking_status_history : "상태 이력"
    bookings {
        bigint id PK "자동 증가"
        varchar(40) receipt_no UK
        varchar(100) customer_name
        varchar(20) customer_phone
        varchar(300) visit_address
        datetime(6) preferred_visit_at
        datetime(6) confirmed_visit_at "NULL"
        text customer_note "NULL"
        varchar(32) status
        datetime(6) created_at
        varchar(64) idempotency_key UK "ascii_bin"
        varchar(64) request_fingerprint
    }
    services {
        bigint id PK "자동 증가"
        varchar(40) code UK
        varchar(80) name
        int base_price "UNSIGNED / NULL"
        boolean is_active "Django 기본값 TRUE"
    }
    booking_items {
        bigint id PK "자동 증가"
        bigint booking_id FK "bookings.id / 복합 UNIQUE"
        bigint service_id FK "services.id / 복합 UNIQUE"
        int quantity "UNSIGNED / CHECK 1 이상"
    }
    booking_item_photos {
        bigint id PK "자동 증가"
        bigint booking_item_id FK "booking_items.id"
        varchar(255) storage_key UK
        varchar(80) content_type
        int file_size_bytes "UNSIGNED / CHECK 1 이상"
        datetime(6) created_at
    }
    booking_status_history {
        bigint id PK "자동 증가"
        bigint booking_id FK "bookings.id"
        varchar(32) previous_status "NULL"
        varchar(32) new_status
        datetime(6) changed_at
    }
    classDef readableText fill:#d8efff,color:#000000
    class bookings,services,booking_items,booking_item_photos,booking_status_history readableText
```

</details>

## 관계 요약

```mermaid
erDiagram
    direction TB
    bookings ||..|{ booking_items : "예약 품목"
    services ||..o{ booking_items : "선택된 서비스"
    booking_items ||..o{ booking_item_photos : "첨부 사진"
    bookings ||..|{ booking_status_history : "상태 이력"
    classDef readableText fill:#d8efff,color:#000000
    class bookings,services,booking_items,booking_item_photos,booking_status_history readableText
```

## 예약 처리 규칙

- 서버는 예약당 품목을 하나 이상 받습니다. 품목별 사진은 생략할 수 있습니다.
- 새 예약의 상태는 `RECEIVED`이며 최초 상태 이력을 함께 저장합니다.
- 공개 조회에는 접수번호와 신청 당시 휴대폰 번호가 모두 필요합니다. 같은 휴대폰 번호로 여러 건을 신청할 수 있습니다.
- `booking_items`의 복합 고유 제약은 `(booking_id, service_id)`에 적용됩니다. 벽걸이 에어컨 2대와 세탁기 1대를 신청하면 예약 1행과 품목 2행이 생깁니다.

## 변경 방법

테이블, 컬럼, 제약 또는 예약 규칙이 바뀌면 Django 모델·마이그레이션, 이 문서의 Mermaid 원본, [상세 이미지](booking-erd.svg)를 같은 PR에서 수정합니다.

- 테이블 제목 배경은 연한 하늘색 `#D8EFFF`, 컬럼 배경은 흰색 `#FFFFFF`, 글씨는 검은색 `#000000`으로 표시합니다.
- 각 컬럼의 이름, 자료형, 키, 제약을 표시합니다. 외래 키는 참조 테이블과 컬럼을 적고 관계선으로 연결합니다.
- 복합 고유 제약은 적용 대상 컬럼 조합을 함께 적습니다.
