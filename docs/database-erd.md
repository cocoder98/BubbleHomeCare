# 버블홈케어 데이터베이스 ERD

기존 [예약 시스템 ERD](booking-erd.md)와 같은 양식으로 정리했습니다. 자료형은 MySQL 기준입니다. `NULL`은 빈 값 허용, `PK`는 기본 키, `FK`는 외래 키, `UK`는 고유 키입니다. 여러 컬럼에 걸친 제약은 표 하단에 표시합니다.

## 예약·서비스·제품

![예약·서비스·제품 상세 ERD](booking-catalog-erd.svg)

<details>
<summary>편집용 Mermaid ERD</summary>

```mermaid
erDiagram
    direction TB
    bookings ||..|{ booking_items : "booking_id"
    services o|..o{ booking_items : "service_id"
    bookings ||..|{ booking_status_history : "booking_id"
    services ||..o{ product_models : "service_id"
    bookings ||..o| booking_quotes : "booking_id"
    auth_user ||..o{ booking_quotes : "confirmed_by_id"
    booking_items ||..o{ booking_item_photos : "booking_item_id"
    bookings ||..o| booking_visit_locations : "booking_id"
    product_models ||..o{ product_manuals : "product_model_id"
    bookings {
        bigint id PK "자동 증가"
        varchar(40) receipt_no UK
        varchar(100) customer_name
        varchar(20) customer_phone
        varchar(300) visit_address
        datetime(6) preferred_visit_at
        datetime(6) confirmed_visit_at "NULL"
        longtext customer_note "NULL"
        varchar(32) status
        datetime(6) created_at
        varchar(64) idempotency_key UK
        varchar(64) request_fingerprint
    }
    services {
        bigint id PK "자동 증가"
        varchar(40) code UK
        varchar(80) name
        integer_unsigned base_price "NULL"
        boolean is_active "Django 기본값 TRUE"
    }
    auth_user {
        integer id PK "자동 증가"
        varchar(128) password
        datetime(6) last_login "NULL"
        boolean is_superuser "Django 기본값 FALSE"
        varchar(150) username UK
        varchar(150) first_name
        varchar(150) last_name
        varchar(254) email
        boolean is_staff "Django 기본값 FALSE"
        boolean is_active "Django 기본값 TRUE"
        datetime(6) date_joined
    }
    booking_items {
        bigint id PK "자동 증가"
        bigint booking_id FK "bookings.id"
        bigint service_id FK "services.id / NULL"
        varchar(100) label "NULL"
        varchar(100) model_name "NULL"
    }
    booking_status_history {
        bigint id PK "자동 증가"
        bigint booking_id FK "bookings.id"
        varchar(32) previous_status "NULL"
        varchar(32) new_status
        datetime(6) changed_at
    }
    product_models {
        bigint id PK "자동 증가"
        varchar(100) manufacturer
        varchar(100) model_name
        integer_unsigned price_override "NULL"
        boolean is_active "Django 기본값 TRUE"
        bigint service_id FK "services.id"
    }
    booking_quotes {
        bigint id PK "자동 증가"
        integer_unsigned amount
        datetime(6) confirmed_at
        bigint booking_id FK,UK "bookings.id"
        integer confirmed_by_id FK "auth_user.id"
    }
    booking_item_photos {
        bigint id PK "자동 증가"
        bigint booking_item_id FK "booking_items.id"
        varchar(255) storage_key UK
        varchar(80) content_type
        integer_unsigned file_size_bytes
        datetime(6) created_at
    }
    booking_visit_locations {
        bigint id PK "자동 증가"
        bigint booking_id FK,UK "bookings.id"
        numeric latitude "NUMERIC(8, 6)"
        numeric longitude "NUMERIC(9, 6)"
    }
    product_manuals {
        bigint id PK "자동 증가"
        varchar(150) title
        longtext instructions
        bigint product_model_id FK "product_models.id"
    }
    classDef readableText fill:#d8efff,color:#000000
    class bookings,services,auth_user,booking_items,booking_status_history,product_models,booking_quotes,booking_item_photos,booking_visit_locations,product_manuals readableText
```

- `product_models` · **UK** `service_id, manufacturer, model_name`
- `booking_item_photos` · **CHECK** `file_size_bytes > 0`
- `booking_visit_locations` · **CHECK** `위도 −90~90, 경도 −180~180`

</details>

<details>
<summary>관계 요약</summary>

```mermaid
erDiagram
    direction TB
    bookings ||..|{ booking_items : "booking_id"
    services o|..o{ booking_items : "service_id"
    bookings ||..|{ booking_status_history : "booking_id"
    services ||..o{ product_models : "service_id"
    bookings ||..o| booking_quotes : "booking_id"
    auth_user ||..o{ booking_quotes : "confirmed_by_id"
    booking_items ||..o{ booking_item_photos : "booking_item_id"
    bookings ||..o| booking_visit_locations : "booking_id"
    product_models ||..o{ product_manuals : "product_model_id"
    classDef readableText fill:#d8efff,color:#000000
    class bookings,services,auth_user,booking_items,booking_status_history,product_models,booking_quotes,booking_item_photos,booking_visit_locations,product_manuals readableText
```

</details>

서비스·제조사·모델명 조합은 제품 모델당 고유하다. 기본 단가는 기존 `services.base_price`에 두고, 모델 단가는 선택으로 둔다. 기존 예약 품목의 자유 입력 모델명을 유지한다. 좌표는 예약당 한 쌍이며 위도 −90~90도, 경도 −180~180도 범위만 허용한다.

## 직원·팀·방문 배정

![직원·팀·방문 배정 상세 ERD](team-dispatch-erd.svg)

<details>
<summary>편집용 Mermaid ERD</summary>

```mermaid
erDiagram
    direction TB
    auth_user ||..o| technicians : "account_id"
    dispatch_teams o|..o{ visit_routes : "team_id"
    technicians o|..o{ visit_routes : "technician_id"
    auth_user ||..o| staff_preferences : "account_id"
    dispatch_teams ||..o{ team_memberships : "team_id"
    technicians ||..o{ team_memberships : "technician_id"
    bookings ||..o| visit_assignments : "booking_id"
    visit_routes ||..o{ visit_assignments : "route_id"
    services ||..o{ technician_services : "service_id"
    technicians ||..o{ technician_services : "technician_id"
    bookings ||..o{ visit_assignment_history : "booking_id"
    visit_routes o|..o{ visit_assignment_history : "previous_route_id"
    visit_routes o|..o{ visit_assignment_history : "new_route_id"
    auth_user ||..o{ visit_assignment_history : "changed_by_id"
    auth_user {
        integer id PK "자동 증가"
        varchar(128) password
        datetime(6) last_login "NULL"
        boolean is_superuser "Django 기본값 FALSE"
        varchar(150) username UK
        varchar(150) first_name
        varchar(150) last_name
        varchar(254) email
        boolean is_staff "Django 기본값 FALSE"
        boolean is_active "Django 기본값 TRUE"
        datetime(6) date_joined
    }
    dispatch_teams {
        bigint id PK "자동 증가"
        varchar(20) code UK
        varchar(80) name
        varchar(7) map_color
        boolean is_active "Django 기본값 TRUE"
    }
    services {
        bigint id PK "자동 증가"
        varchar(40) code UK
        varchar(80) name
        integer_unsigned base_price "NULL"
        boolean is_active "Django 기본값 TRUE"
    }
    technicians {
        bigint id PK "자동 증가"
        varchar(100) display_name
        boolean is_available "Django 기본값 TRUE"
        integer account_id FK,UK "auth_user.id"
    }
    visit_routes {
        bigint id PK "자동 증가"
        date visit_date
        bigint team_id FK "dispatch_teams.id / NULL"
        bigint technician_id FK "technicians.id / NULL"
    }
    staff_preferences {
        bigint id PK "자동 증가"
        boolean status_notifications "Django 기본값 FALSE"
        integer account_id FK,UK "auth_user.id"
    }
    team_memberships {
        bigint id PK "자동 증가"
        bigint team_id FK "dispatch_teams.id"
        bigint technician_id FK "technicians.id"
        date starts_on
        date ends_on "NULL"
    }
    visit_assignments {
        bigint id PK "자동 증가"
        smallint_unsigned stop_number "NULL"
        datetime(6) assigned_at
        bigint booking_id FK,UK "bookings.id"
        bigint route_id FK "visit_routes.id"
    }
    technician_services {
        bigint id PK "자동 증가"
        bigint service_id FK "services.id"
        bigint technician_id FK "technicians.id"
    }
    bookings {
        bigint id PK "자동 증가"
        varchar(40) receipt_no UK
        varchar(100) customer_name
        varchar(20) customer_phone
        varchar(300) visit_address
        datetime(6) preferred_visit_at
        datetime(6) confirmed_visit_at "NULL"
        longtext customer_note "NULL"
        varchar(32) status
        datetime(6) created_at
        varchar(64) idempotency_key UK
        varchar(64) request_fingerprint
    }
    visit_assignment_history {
        bigint id PK "자동 증가"
        bigint booking_id FK "bookings.id"
        bigint previous_route_id FK "visit_routes.id / NULL"
        bigint new_route_id FK "visit_routes.id / NULL"
        smallint_unsigned previous_stop_number "NULL"
        smallint_unsigned new_stop_number "NULL"
        integer changed_by_id FK "auth_user.id"
        datetime(6) changed_at
    }
    classDef readableText fill:#d8efff,color:#000000
    class auth_user,dispatch_teams,services,technicians,visit_routes,staff_preferences,team_memberships,visit_assignments,technician_services,bookings,visit_assignment_history readableText
```

- `visit_routes` · **UK** `technician_id, visit_date`
- `visit_routes` · **UK** `team_id, visit_date`
- `visit_routes` · **CHECK** `team_id와 technician_id 중 하나만 입력`
- `team_memberships` · **UK** `technician_id, starts_on`
- `team_memberships` · **CHECK** `ends_on이 있으면 starts_on 이상`
- `visit_assignments` · **UK** `route_id, stop_number`
- `visit_assignments` · **CHECK** `stop_number가 있으면 0보다 커야 함`
- `technician_services` · **UK** `technician_id, service_id`

</details>

<details>
<summary>관계 요약</summary>

```mermaid
erDiagram
    direction TB
    auth_user ||..o| technicians : "account_id"
    dispatch_teams o|..o{ visit_routes : "team_id"
    technicians o|..o{ visit_routes : "technician_id"
    auth_user ||..o| staff_preferences : "account_id"
    dispatch_teams ||..o{ team_memberships : "team_id"
    technicians ||..o{ team_memberships : "technician_id"
    bookings ||..o| visit_assignments : "booking_id"
    visit_routes ||..o{ visit_assignments : "route_id"
    services ||..o{ technician_services : "service_id"
    technicians ||..o{ technician_services : "technician_id"
    bookings ||..o{ visit_assignment_history : "booking_id"
    visit_routes o|..o{ visit_assignment_history : "previous_route_id"
    visit_routes o|..o{ visit_assignment_history : "new_route_id"
    auth_user ||..o{ visit_assignment_history : "changed_by_id"
    classDef readableText fill:#d8efff,color:#000000
    class auth_user,dispatch_teams,services,technicians,visit_routes,staff_preferences,team_memberships,visit_assignments,technician_services,bookings,visit_assignment_history readableText
```

</details>

- 신규 방문 경로는 팀·방문일 조합당 하나다. 이전 기사 기준 경로가 있는 DB를 그대로 이관할 수 있도록 경로 소유자는 팀과 기사 중 정확히 하나를 가리킨다.
- 예약당 현재 배정은 0~1건이다. 순번이 있는 방문은 경로 안에서 순번 중복을 막는다. 배정을 해제하면 현재 배정 행을 제거하고 이전 경로·순번을 이력에 남긴다.
- 배정 서비스는 변경 권한과 확정 방문 일시를 확인하고, 현재 배정·예약 상태·이력을 한 트랜잭션으로 저장한다. 동일 요청 재시도는 이력을 중복 생성하지 않는다.
- 팀 소속 종료일은 시작일 이후 또는 같은 날이어야 한다. 소속 기간 중첩 제한은 팀 관리 기능에서 처리할 업무 규칙이다.
- A·B·C팀과 지도 색상을 기본 등록한다. 기사 계정과 팀 소속, 예약이 연결되는 실제 방문 데이터는 별도로 등록한다.

## 작업·공개 사례·결제

![작업·공개 사례·결제 상세 ERD](work-billing-erd.svg)

<details>
<summary>편집용 Mermaid ERD</summary>

```mermaid
erDiagram
    direction TB
    auth_user ||..o| technicians : "account_id"
    bookings ||..o| job_reports : "booking_id"
    technicians ||..o{ job_reports : "technician_id"
    bookings ||..o| payments : "booking_id"
    auth_user ||..o{ payments : "recorded_by_id"
    job_reports ||..o{ job_photos : "report_id"
    job_reports ||..o| work_cases : "report_id"
    services ||..o{ work_cases : "service_id"
    auth_user o|..o{ work_cases : "approved_by_id"
    payments ||..o| payment_refunds : "payment_id"
    auth_user ||..o{ payment_refunds : "recorded_by_id"
    checklist_items ||..o{ job_checklist_entries : "item_id"
    job_reports ||..o{ job_checklist_entries : "report_id"
    bookings {
        bigint id PK "자동 증가"
        varchar(40) receipt_no UK
        varchar(100) customer_name
        varchar(20) customer_phone
        varchar(300) visit_address
        datetime(6) preferred_visit_at
        datetime(6) confirmed_visit_at "NULL"
        longtext customer_note "NULL"
        varchar(32) status
        datetime(6) created_at
        varchar(64) idempotency_key UK
        varchar(64) request_fingerprint
    }
    technicians {
        bigint id PK "자동 증가"
        varchar(100) display_name
        boolean is_available "Django 기본값 TRUE"
        integer account_id FK,UK "auth_user.id"
    }
    auth_user {
        integer id PK "자동 증가"
        varchar(128) password
        datetime(6) last_login "NULL"
        boolean is_superuser "Django 기본값 FALSE"
        varchar(150) username UK
        varchar(150) first_name
        varchar(150) last_name
        varchar(254) email
        boolean is_staff "Django 기본값 FALSE"
        boolean is_active "Django 기본값 TRUE"
        datetime(6) date_joined
    }
    job_reports {
        bigint id PK "자동 증가"
        datetime(6) started_at
        datetime(6) completed_at "NULL"
        longtext notes
        bigint booking_id FK,UK "bookings.id"
        bigint technician_id FK "technicians.id"
    }
    payments {
        bigint id PK "자동 증가"
        varchar(8) method
        integer_unsigned amount
        datetime(6) paid_at
        bigint booking_id FK,UK "bookings.id"
        integer recorded_by_id FK "auth_user.id"
    }
    services {
        bigint id PK "자동 증가"
        varchar(40) code UK
        varchar(80) name
        integer_unsigned base_price "NULL"
        boolean is_active "Django 기본값 TRUE"
    }
    checklist_items {
        bigint id PK "자동 증가"
        varchar(40) code UK
        varchar(120) label
        smallint_unsigned position
        boolean is_active "Django 기본값 TRUE"
    }
    job_photos {
        bigint id PK "자동 증가"
        varchar(6) stage
        varchar(255) storage_key UK
        varchar(80) content_type
        integer_unsigned file_size_bytes
        datetime(6) created_at
        bigint report_id FK "job_reports.id"
    }
    work_cases {
        bigint id PK "자동 증가"
        bigint report_id FK,UK "job_reports.id"
        bigint service_id FK "services.id"
        varchar(150) title
        longtext description
        varchar(255) before_image_key
        varchar(255) after_image_key
        integer approved_by_id FK "auth_user.id / NULL"
        datetime(6) approved_at "NULL"
        datetime(6) published_at "NULL"
    }
    payment_refunds {
        bigint id PK "자동 증가"
        datetime(6) refunded_at
        longtext reason
        bigint payment_id FK,UK "payments.id"
        integer recorded_by_id FK "auth_user.id"
    }
    job_checklist_entries {
        bigint id PK "자동 증가"
        datetime(6) checked_at
        bigint item_id FK "checklist_items.id"
        bigint report_id FK "job_reports.id"
    }
    classDef readableText fill:#d8efff,color:#000000
    class bookings,technicians,auth_user,job_reports,payments,services,checklist_items,job_photos,work_cases,payment_refunds,job_checklist_entries readableText
```

- `job_reports` · **CHECK** `completed_at이 있으면 started_at 이상`
- `payments` · **CHECK** `method IN (CARD, TRANSFER, ONLINE)`
- `job_photos` · **CHECK** `file_size_bytes > 0`
- `job_photos` · **CHECK** `stage IN (BEFORE, AFTER)`
- `work_cases` · **CHECK** `approved_by_id와 approved_at은 함께 입력`
- `work_cases` · **CHECK** `published_at이 있으면 approved_at 이상`
- `job_checklist_entries` · **UK** `report_id, item_id`

</details>

<details>
<summary>관계 요약</summary>

```mermaid
erDiagram
    direction TB
    auth_user ||..o| technicians : "account_id"
    bookings ||..o| job_reports : "booking_id"
    technicians ||..o{ job_reports : "technician_id"
    bookings ||..o| payments : "booking_id"
    auth_user ||..o{ payments : "recorded_by_id"
    job_reports ||..o{ job_photos : "report_id"
    job_reports ||..o| work_cases : "report_id"
    services ||..o{ work_cases : "service_id"
    auth_user o|..o{ work_cases : "approved_by_id"
    payments ||..o| payment_refunds : "payment_id"
    auth_user ||..o{ payment_refunds : "recorded_by_id"
    checklist_items ||..o{ job_checklist_entries : "item_id"
    job_reports ||..o{ job_checklist_entries : "report_id"
    classDef readableText fill:#d8efff,color:#000000
    class bookings,technicians,auth_user,job_reports,payments,services,checklist_items,job_photos,work_cases,payment_refunds,job_checklist_entries readableText
```

</details>

작업 사진은 파일 키와 메타데이터를 저장한다. 공개 사례는 별도로 준비한 공개용 전후 이미지 키를 사용한다. 승인 담당자와 승인 시각은 함께 기록하며, 승인 전 게시를 DB에서 차단한다. 보고서와 점검 항목의 조합은 고유하다. 결제는 예약당 한 건, 전액 환불은 결제당 한 건이며 매출은 결제와 환불에서 집계한다.

## 상담·녹음·분석

![상담·녹음·분석 상세 ERD](consultation-erd.svg)

<details>
<summary>편집용 Mermaid ERD</summary>

```mermaid
erDiagram
    direction TB
    bookings o|..o{ consultations : "booking_id"
    auth_user ||..o{ consultations : "recorded_by_id"
    consultations ||..o{ consultation_recordings : "consultation_id"
    auth_user o|..o{ consultation_analyses : "reviewed_by_id"
    consultation_recordings ||..o| consultation_analyses : "recording_id"
    bookings {
        bigint id PK "자동 증가"
        varchar(40) receipt_no UK
        varchar(100) customer_name
        varchar(20) customer_phone
        varchar(300) visit_address
        datetime(6) preferred_visit_at
        datetime(6) confirmed_visit_at "NULL"
        longtext customer_note "NULL"
        varchar(32) status
        datetime(6) created_at
        varchar(64) idempotency_key UK
        varchar(64) request_fingerprint
    }
    auth_user {
        integer id PK "자동 증가"
        varchar(128) password
        datetime(6) last_login "NULL"
        boolean is_superuser "Django 기본값 FALSE"
        varchar(150) username UK
        varchar(150) first_name
        varchar(150) last_name
        varchar(254) email
        boolean is_staff "Django 기본값 FALSE"
        boolean is_active "Django 기본값 TRUE"
        datetime(6) date_joined
    }
    consultations {
        bigint id PK "자동 증가"
        varchar(100) customer_name
        varchar(20) customer_phone
        longtext notes
        datetime(6) created_at
        bigint booking_id FK "bookings.id / NULL"
        integer recorded_by_id FK "auth_user.id"
    }
    consultation_recordings {
        bigint id PK "자동 증가"
        varchar(255) storage_key UK
        varchar(80) content_type
        integer_unsigned file_size_bytes
        datetime(6) uploaded_at
        bigint consultation_id FK "consultations.id"
    }
    consultation_analyses {
        bigint id PK "자동 증가"
        longtext transcript
        longtext summary
        datetime(6) reviewed_at "NULL"
        integer reviewed_by_id FK "auth_user.id / NULL"
        bigint recording_id FK,UK "consultation_recordings.id"
    }
    classDef readableText fill:#d8efff,color:#000000
    class bookings,auth_user,consultations,consultation_recordings,consultation_analyses readableText
```

- `consultation_recordings` · **CHECK** `file_size_bytes > 0`
- `consultation_analyses` · **CHECK** `reviewed_by_id와 reviewed_at은 함께 입력`

</details>

<details>
<summary>관계 요약</summary>

```mermaid
erDiagram
    direction TB
    bookings o|..o{ consultations : "booking_id"
    auth_user ||..o{ consultations : "recorded_by_id"
    consultations ||..o{ consultation_recordings : "consultation_id"
    auth_user o|..o{ consultation_analyses : "reviewed_by_id"
    consultation_recordings ||..o| consultation_analyses : "recording_id"
    classDef readableText fill:#d8efff,color:#000000
    class bookings,auth_user,consultations,consultation_recordings,consultation_analyses readableText
```

</details>

녹음 한 건에 분석 결과 한 건을 연결한다. 검수 담당자와 검수 시각은 함께 기록한다.

## 계정·그룹·권한

![계정·그룹·권한 상세 ERD](auth-erd.svg)

<details>
<summary>편집용 Mermaid ERD</summary>

```mermaid
erDiagram
    direction TB
    auth_user ||..o{ auth_user_groups : "user_id"
    auth_group ||..o{ auth_user_groups : "group_id"
    django_content_type ||..o{ auth_permission : "content_type_id"
    auth_user ||..o{ auth_user_user_permissions : "user_id"
    auth_permission ||..o{ auth_user_user_permissions : "permission_id"
    auth_group ||..o{ auth_group_permissions : "group_id"
    auth_permission ||..o{ auth_group_permissions : "permission_id"
    auth_user {
        integer id PK "자동 증가"
        varchar(128) password
        datetime(6) last_login "NULL"
        boolean is_superuser "Django 기본값 FALSE"
        varchar(150) username UK
        varchar(150) first_name
        varchar(150) last_name
        varchar(254) email
        boolean is_staff "Django 기본값 FALSE"
        boolean is_active "Django 기본값 TRUE"
        datetime(6) date_joined
    }
    auth_group {
        integer id PK "자동 증가"
        varchar(150) name UK
    }
    django_content_type {
        integer id PK "자동 증가"
        varchar(100) app_label
        varchar(100) model
    }
    auth_user_groups {
        integer id PK "자동 증가"
        integer user_id FK "auth_user.id"
        integer group_id FK "auth_group.id"
    }
    auth_permission {
        integer id PK "자동 증가"
        varchar(255) name
        integer content_type_id FK "django_content_type.id"
        varchar(100) codename
    }
    auth_user_user_permissions {
        integer id PK "자동 증가"
        integer user_id FK "auth_user.id"
        integer permission_id FK "auth_permission.id"
    }
    auth_group_permissions {
        integer id PK "자동 증가"
        integer group_id FK "auth_group.id"
        integer permission_id FK "auth_permission.id"
    }
    classDef readableText fill:#d8efff,color:#000000
    class auth_user,auth_group,django_content_type,auth_user_groups,auth_permission,auth_user_user_permissions,auth_group_permissions readableText
```

- `django_content_type` · **UK** `app_label, model`
- `auth_user_groups` · **UK** `user_id, group_id`
- `auth_permission` · **UK** `content_type_id, codename`
- `auth_user_user_permissions` · **UK** `user_id, permission_id`
- `auth_group_permissions` · **UK** `group_id, permission_id`

</details>

<details>
<summary>관계 요약</summary>

```mermaid
erDiagram
    direction TB
    auth_user ||..o{ auth_user_groups : "user_id"
    auth_group ||..o{ auth_user_groups : "group_id"
    django_content_type ||..o{ auth_permission : "content_type_id"
    auth_user ||..o{ auth_user_user_permissions : "user_id"
    auth_permission ||..o{ auth_user_user_permissions : "permission_id"
    auth_group ||..o{ auth_group_permissions : "group_id"
    auth_permission ||..o{ auth_group_permissions : "permission_id"
    classDef readableText fill:#d8efff,color:#000000
    class auth_user,auth_group,django_content_type,auth_user_groups,auth_permission,auth_user_user_permissions,auth_group_permissions readableText
```

</details>

## 적용 범위

- `python manage.py migrate`로 SQLite와 MySQL에 같은 관계를 적용한다. 기존 업무 마이그레이션이 적용된 DB는 `operations.0003`부터 이어서 진행한다.
- 회원 가입과 관리자·기사 로그인 화면, 업무 API, 공개 사례 이미지 처리, 실제 결제·녹음 처리, EC2 배포는 별도 단계다.
