-- 2026-12-10 주문 내역 검증용 SQLite 테스트 예약 18건.
-- Django migrate를 적용한 MySQL 개발 DB를 선택하고 실행한다.
-- 예: mysql --default-character-set=utf8mb4 DB_NAME < docs/schema/order-history-test-data.sql
-- 오류 발생 시 배치 실행을 중단하고 연결을 닫는다. mysql --force 사용 금지.
-- 방문 일정은 서울 현지 시각이며, 예약 등록 및 변경 이력 시각은 원본 UTC 값을 보존한다.
-- 같은 접수번호와 요청 키가 이미 있는 예약 및 그 하위 데이터는 유지한다.
-- 기존 팀 경로의 방문 순번과 충돌하면 제약 조건 오류로 가져오기가 중단된다.
SET NAMES utf8mb4;
START TRANSACTION;

INSERT INTO services (code, name, base_price, is_active)
VALUES
    ('AC_WALL', '벽걸이 에어컨', NULL, 1),
    ('AC_STAND', '스탠드 에어컨', NULL, 1),
    ('AC_SYSTEM', '시스템 에어컨', NULL, 1),
    ('WASHING_MACHINE', '세탁기', NULL, 1)
ON DUPLICATE KEY UPDATE code = services.code;

INSERT INTO dispatch_teams (code, name, map_color, is_active)
VALUES
    ('A', 'A팀', '#1d4ed8', 1),
    ('B', 'B팀', '#047857', 1),
    ('C', 'C팀', '#7e22ce', 1)
ON DUPLICATE KEY UPDATE code = dispatch_teams.code;

-- 감사 이력과 작업 보고서에서 참조하는 로그인 불가 테스트 계정.

INSERT INTO auth_user (username, date_joined, password, first_name, last_name, email, is_active, is_staff, is_superuser)
VALUES
    ('bhc-test-seed-operator', '2026-12-10 14:33:54.507266', '!', '', '', '', 0, 0, 0),
    ('bhc-test-seed-worker-A', '2026-12-10 14:33:54.508660', '!', '', '', '', 0, 0, 0),
    ('bhc-test-seed-worker-B', '2026-12-10 14:33:54.514791', '!', '', '', '', 0, 0, 0),
    ('bhc-test-seed-worker-C', '2026-12-10 14:33:54.520044', '!', '', '', '', 0, 0, 0)
ON DUPLICATE KEY UPDATE username = auth_user.username;
SET @user_operator = (SELECT id FROM auth_user WHERE username = 'bhc-test-seed-operator');
SET @user_worker_A = (SELECT id FROM auth_user WHERE username = 'bhc-test-seed-worker-A');
SET @user_worker_B = (SELECT id FROM auth_user WHERE username = 'bhc-test-seed-worker-B');
SET @user_worker_C = (SELECT id FROM auth_user WHERE username = 'bhc-test-seed-worker-C');
SET @service_AC_WALL = (SELECT id FROM services WHERE code = 'AC_WALL');
SET @service_AC_STAND = (SELECT id FROM services WHERE code = 'AC_STAND');
SET @service_AC_SYSTEM = (SELECT id FROM services WHERE code = 'AC_SYSTEM');
SET @service_WASHING_MACHINE = (SELECT id FROM services WHERE code = 'WASHING_MACHINE');
SET @team_A = (SELECT id FROM dispatch_teams WHERE code = 'A');
SET @team_B = (SELECT id FROM dispatch_teams WHERE code = 'B');
SET @team_C = (SELECT id FROM dispatch_teams WHERE code = 'C');

INSERT INTO technicians (account_id, display_name, is_available)
VALUES
    (@user_worker_A, '테스트 A팀 기사', 1),
    (@user_worker_B, '테스트 B팀 기사', 1),
    (@user_worker_C, '테스트 C팀 기사', 1)
ON DUPLICATE KEY UPDATE account_id = technicians.account_id;
SET @technician_worker_A = (SELECT id FROM technicians WHERE account_id = @user_worker_A);
SET @technician_worker_B = (SELECT id FROM technicians WHERE account_id = @user_worker_B);
SET @technician_worker_C = (SELECT id FROM technicians WHERE account_id = @user_worker_C);

INSERT INTO team_memberships (technician_id, team_id, starts_on, ends_on)
VALUES
    (@technician_worker_A, @team_A, '2000-01-01', NULL),
    (@technician_worker_B, @team_B, '2000-01-01', NULL),
    (@technician_worker_C, @team_C, '2000-01-01', NULL)
ON DUPLICATE KEY UPDATE technician_id = team_memberships.technician_id;

INSERT INTO technician_services (technician_id, service_id)
VALUES
    (@technician_worker_A, @service_AC_STAND),
    (@technician_worker_A, @service_AC_SYSTEM),
    (@technician_worker_A, @service_AC_WALL),
    (@technician_worker_A, @service_WASHING_MACHINE),
    (@technician_worker_B, @service_AC_STAND),
    (@technician_worker_B, @service_AC_SYSTEM),
    (@technician_worker_B, @service_AC_WALL),
    (@technician_worker_B, @service_WASHING_MACHINE),
    (@technician_worker_C, @service_AC_STAND),
    (@technician_worker_C, @service_AC_SYSTEM),
    (@technician_worker_C, @service_AC_WALL),
    (@technician_worker_C, @service_WASHING_MACHINE)
ON DUPLICATE KEY UPDATE technician_id = technician_services.technician_id;

INSERT INTO visit_routes (visit_date, team_id, technician_id)
VALUES
    ('2026-12-10', @team_A, NULL),
    ('2026-12-10', @team_B, NULL),
    ('2026-12-10', @team_C, NULL)
ON DUPLICATE KEY UPDATE team_id = visit_routes.team_id;
SET @route_A = (SELECT id FROM visit_routes WHERE team_id = @team_A AND visit_date = '2026-12-10');
SET @route_B = (SELECT id FROM visit_routes WHERE team_id = @team_B AND visit_date = '2026-12-10');
SET @route_C = (SELECT id FROM visit_routes WHERE team_id = @team_C AND visit_date = '2026-12-10');
SET @checklist_pre_inspection = (SELECT id FROM checklist_items WHERE code = 'pre_inspection');
SET @checklist_disassembly_cleaning = (SELECT id FROM checklist_items WHERE code = 'disassembly_cleaning');
SET @checklist_drying_reassembly = (SELECT id FROM checklist_items WHERE code = 'drying_reassembly');
SET @checklist_function_test = (SELECT id FROM checklist_items WHERE code = 'function_test');

-- 테스트 고객 01 / RECEIVED / 2026-12-10 09:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-E8D709B6A8365DADB33F5F5E6BADBBAE' AND idempotency_key = 'bhc-test-seed-2026-12-10-01'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-E8D709B6A8365DADB33F5F5E6BADBBAE', '테스트 고객 01', '00000000001', '서울특별시 종로구 사직로 161', '2026-12-10 09:00:00', NULL, '버블홈케어 기능 검증용 가상 예약', 'RECEIVED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-01', '1001c24114a904a6cfb1f040da2a16424db6f7d75a835dfdbac932727d206d67'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5796, 126.977, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 02 / CONFIRMED / 2026-12-10 10:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-3327EFF2628D59FF8300D685846FB238' AND idempotency_key = 'bhc-test-seed-2026-12-10-02'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-3327EFF2628D59FF8300D685846FB238', '테스트 고객 02', '00000000002', '서울특별시 중구 세종대로 110', '2026-12-10 10:00:00', '2026-12-10 10:00:00', '버블홈케어 기능 검증용 가상 예약', 'CONFIRMED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-02', 'b2627a9bf8029e6559e437ef650f2dff49dbde2d4c49c0a44ea7e68cca8c46b0'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_STAND
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:33:54.547204', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5663, 126.9784, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 180000, '2026-12-10 05:33:54.547204', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 03 / ASSIGNED / 2026-12-10 11:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-B3D29A0ED7205F958DDB374A00183824' AND idempotency_key = 'bhc-test-seed-2026-12-10-03'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-B3D29A0ED7205F958DDB374A00183824', '테스트 고객 03', '00000000003', '서울특별시 용산구 이태원로 29', '2026-12-10 11:00:00', '2026-12-10 11:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-03', '3e8a49bc0f422f63476659ba254072695a82b393d2bd905b05cf371535f78f55'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:33:54.551712', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:33:54.554860', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5363, 126.9771, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 130000, '2026-12-10 05:33:54.551712', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:33:54.554860', @booking_id, @route_A, 1
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 1, '2026-12-10 05:33:54.554860', @booking_id, @user_operator, @route_A, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 04 / ASSIGNED / 2026-12-10 12:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-4038404C3DF05529B77596E5DF2821E4' AND idempotency_key = 'bhc-test-seed-2026-12-10-04'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-4038404C3DF05529B77596E5DF2821E4', '테스트 고객 04', '00000000004', '서울특별시 용산구 서빙고로 137', '2026-12-10 12:00:00', '2026-12-10 12:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-04', '7d03ffac2d11341bf917adff42204e543fb998c79b6e089e613fd76ac595972e'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:33:54.560219', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:33:54.562480', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.524, 126.98, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 140000, '2026-12-10 05:33:54.560219', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:33:54.562480', @booking_id, @route_A, 2
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 2, '2026-12-10 05:33:54.562480', @booking_id, @user_operator, @route_A, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 05 / ASSIGNED / 2026-12-10 13:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-A78F3E945D20524F866E1E7AED4DD30A' AND idempotency_key = 'bhc-test-seed-2026-12-10-05'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-A78F3E945D20524F866E1E7AED4DD30A', '테스트 고객 05', '00000000005', '서울특별시 영등포구 의사당대로 1', '2026-12-10 13:00:00', '2026-12-10 13:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-05', '5cb747a87afe07bf4b6ec967199fe6d4249a73c5aea11d311920e5277c370df1'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_STAND
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:33:54.567278', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:33:54.569801', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.532, 126.9141, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 110000, '2026-12-10 05:33:54.567278', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:33:54.569801', @booking_id, @route_B, 1
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 1, '2026-12-10 05:33:54.569801', @booking_id, @user_operator, @route_B, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 06 / ASSIGNED / 2026-12-10 14:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-041264DA15965C31BA516DA32785B594' AND idempotency_key = 'bhc-test-seed-2026-12-10-06'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-041264DA15965C31BA516DA32785B594', '테스트 고객 06', '00000000006', '서울특별시 송파구 올림픽로 424', '2026-12-10 14:00:00', '2026-12-10 14:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-06', '268ec53685c3a0ff5ca3d47d774f73fbdca316e64193a82d6e008d823f6bbeb3'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_WASHING_MACHINE
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:33:54.576016', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:33:54.578764', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5211, 127.1217, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 100000, '2026-12-10 05:33:54.576016', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:33:54.578764', @booking_id, @route_C, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, NULL, '2026-12-10 05:33:54.578764', @booking_id, @user_operator, @route_C, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 07 / COMPLETED / 2026-12-10 15:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-A36C11D1A15E5EB282161E04624313EE' AND idempotency_key = 'bhc-test-seed-2026-12-10-07'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-A36C11D1A15E5EB282161E04624313EE', '테스트 고객 07', '00000000007', '서울특별시 송파구 올림픽로 240', '2026-12-10 15:00:00', '2026-12-10 15:00:00', '버블홈케어 기능 검증용 가상 예약', 'COMPLETED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-07', 'ffd0026e2cd3bc57627314f3a4fed541939a37b133a037d2ae1688a4e517c74e'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:33:54.586614', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:33:54.589496', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'ASSIGNED', 'COMPLETED', '2026-12-10 05:33:54.591555', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5111, 127.0981, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 130000, '2026-12-10 05:33:54.586614', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:33:54.589496', @booking_id, @route_C, 1
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 1, '2026-12-10 05:33:54.589496', @booking_id, @user_operator, @route_C, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO job_reports (started_at, completed_at, notes, booking_id, technician_id)
SELECT '2026-12-10 04:33:54.591555', '2026-12-10 05:33:54.591555', '테스트 작업 완료', @booking_id, @technician_worker_C
FROM DUAL
WHERE @booking_id IS NOT NULL;
SET @report_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO job_checklist_entries (checked_at, item_id, report_id)
SELECT '2026-12-10 05:33:54.591555', @checklist_pre_inspection, @report_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT '2026-12-10 05:33:54.591555', @checklist_disassembly_cleaning, @report_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT '2026-12-10 05:33:54.591555', @checklist_drying_reassembly, @report_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT '2026-12-10 05:33:54.591555', @checklist_function_test, @report_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO payments (method, amount, paid_at, booking_id, recorded_by_id)
SELECT 'CARD', 130000, '2026-12-10 05:33:54.591555', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 08 / CANCELLED / 2026-12-10 16:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-E936B98E94005134940283296BE0A0A8' AND idempotency_key = 'bhc-test-seed-2026-12-10-08'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-E936B98E94005134940283296BE0A0A8', '테스트 고객 08', '00000000008', '서울특별시 종로구 세종대로 175', '2026-12-10 16:00:00', NULL, '버블홈케어 기능 검증용 가상 예약', 'CANCELLED', '2026-12-10 05:33:54', 'bhc-test-seed-2026-12-10-08', 'c4c58d48c0141d8260a574fd6fa6b2c87561280e646c50c20227adefb13ccdd4'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:33:54', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CANCELLED', '2026-12-10 05:33:54.600083', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5726, 126.9757, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 09 / ASSIGNED / 2026-12-10 14:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-331B68AF954B50E7ABCB27F8BD7D5E84' AND idempotency_key = 'bhc-test-seed-2026-12-10-09'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-331B68AF954B50E7ABCB27F8BD7D5E84', '테스트 고객 09', '00000000009', '서울특별시 중구 을지로 281', '2026-12-10 14:00:00', '2026-12-10 14:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-09', '1068524acdb3cd310b5055c692cb17e608eedef99ed843d8b17c3c1a987a2385'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.704584', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.708501', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5665, 127.0091, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 330000, '2026-12-10 05:39:30.704584', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.708501', @booking_id, @route_A, 3
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 3, '2026-12-10 05:39:30.708501', @booking_id, @user_operator, @route_A, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 10 / ASSIGNED / 2026-12-10 16:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-129A38DF6C8A5F129C73E53FD3AB1935' AND idempotency_key = 'bhc-test-seed-2026-12-10-10'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-129A38DF6C8A5F129C73E53FD3AB1935', '테스트 고객 10', '00000000010', '서울특별시 중구 덕수궁길 61', '2026-12-10 16:00:00', '2026-12-10 16:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-10', 'ca845a11726e531c95da436069e0f280c5eba8f79128cacfa3fcef0c53edd23f'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.715746', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.718320', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5641, 126.9739, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 70000, '2026-12-10 05:39:30.715746', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.718320', @booking_id, @route_A, 4
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 4, '2026-12-10 05:39:30.718320', @booking_id, @user_operator, @route_A, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 11 / ASSIGNED / 2026-12-10 14:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-0F0CCCB04ED9542AB7539555F890E1B1' AND idempotency_key = 'bhc-test-seed-2026-12-10-11'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-0F0CCCB04ED9542AB7539555F890E1B1', '테스트 고객 11', '00000000011', '서울특별시 영등포구 여의동로 330', '2026-12-10 14:00:00', '2026-12-10 14:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-11', 'd5c1e7bcb743251500b1dc015640d7fb39387de98a40dfec56bb002b292ac00f'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_STAND
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.724137', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.726711', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5284, 126.934, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 180000, '2026-12-10 05:39:30.724137', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.726711', @booking_id, @route_B, 2
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 2, '2026-12-10 05:39:30.726711', @booking_id, @user_operator, @route_B, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 12 / ASSIGNED / 2026-12-10 15:30:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-200EBF7B39205AC29E97C88EB889239C' AND idempotency_key = 'bhc-test-seed-2026-12-10-12'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-200EBF7B39205AC29E97C88EB889239C', '테스트 고객 12', '00000000012', '서울특별시 영등포구 여의대방로 376', '2026-12-10 15:30:00', '2026-12-10 15:30:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-12', 'e58953830a45fd9a458fdde598e9fdfb39ad29035dd52d97220c0c6aa32b422d'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.732096', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.735024', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5183, 126.9335, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 260000, '2026-12-10 05:39:30.732096', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.735024', @booking_id, @route_B, 3
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 3, '2026-12-10 05:39:30.735024', @booking_id, @user_operator, @route_B, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 13 / ASSIGNED / 2026-12-10 17:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-B5F210A9499757A2A68DE180B6A517EB' AND idempotency_key = 'bhc-test-seed-2026-12-10-13'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-B5F210A9499757A2A68DE180B6A517EB', '테스트 고객 13', '00000000013', '서울특별시 영등포구 당산로 123', '2026-12-10 17:00:00', '2026-12-10 17:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-13', 'ffb3677fa588967f9c5be67b8ced0a5338953fa96daeb8ddf4251827be3e6ee6'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_WASHING_MACHINE
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.740541', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.743086', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5263, 126.8963, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 100000, '2026-12-10 05:39:30.740541', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.743086', @booking_id, @route_B, 4
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 4, '2026-12-10 05:39:30.743086', @booking_id, @user_operator, @route_B, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 14 / ASSIGNED / 2026-12-10 10:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-D39B2AE3E87D5F31B0AA31A0291F04E7' AND idempotency_key = 'bhc-test-seed-2026-12-10-14'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-D39B2AE3E87D5F31B0AA31A0291F04E7', '테스트 고객 14', '00000000014', '서울특별시 송파구 잠실로 180', '2026-12-10 10:00:00', '2026-12-10 10:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-14', '8fa0c7e47946930049428ef7b6d87a6edfecc1ef9cca01267534194a7ab2d473'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.748810', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.751548', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5105, 127.105, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 140000, '2026-12-10 05:39:30.748810', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.751548', @booking_id, @route_C, 2
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 2, '2026-12-10 05:39:30.751548', @booking_id, @user_operator, @route_C, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 15 / ASSIGNED / 2026-12-10 12:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-0E080DDEFEBF52EE9E61AB5D114F7495' AND idempotency_key = 'bhc-test-seed-2026-12-10-15'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-0E080DDEFEBF52EE9E61AB5D114F7495', '테스트 고객 15', '00000000015', '서울특별시 송파구 올림픽로 25', '2026-12-10 12:00:00', '2026-12-10 12:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-15', 'e07969be060ce9f0c8ada02a96056d5b1866a4616e7109c00b4f0464bfdf1aa2'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_STAND
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.758062', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.760655', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5159, 127.0731, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 110000, '2026-12-10 05:39:30.758062', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.760655', @booking_id, @route_C, 3
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 3, '2026-12-10 05:39:30.760655', @booking_id, @user_operator, @route_C, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 16 / ASSIGNED / 2026-12-10 16:00:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-B11294B5CDC55BFBBA6945B6AAA1BFF8' AND idempotency_key = 'bhc-test-seed-2026-12-10-16'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-B11294B5CDC55BFBBA6945B6AAA1BFF8', '테스트 고객 16', '00000000016', '서울특별시 송파구 올림픽로35길 10', '2026-12-10 16:00:00', '2026-12-10 16:00:00', '버블홈케어 기능 검증용 가상 예약', 'ASSIGNED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-16', '5e7296dd432dabaf301060252db9bcd97b6ed738babcd5c6da15f29614c9761b'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_WASHING_MACHINE
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.767191', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'CONFIRMED', 'ASSIGNED', '2026-12-10 05:39:30.769850', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5151, 127.1031, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 230000, '2026-12-10 05:39:30.767191', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignments (assigned_at, booking_id, route_id, stop_number)
SELECT '2026-12-10 05:39:30.769850', @booking_id, @route_C, 4
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO visit_assignment_history (previous_stop_number, new_stop_number, changed_at, booking_id, changed_by_id, new_route_id, previous_route_id)
SELECT NULL, 4, '2026-12-10 05:39:30.769850', @booking_id, @user_operator, @route_C, NULL
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 17 / CONFIRMED / 2026-12-10 11:30:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-0A774166527D54538EDC981D31155C14' AND idempotency_key = 'bhc-test-seed-2026-12-10-17'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-0A774166527D54538EDC981D31155C14', '테스트 고객 17', '00000000017', '서울특별시 마포구 월드컵로 240', '2026-12-10 11:30:00', '2026-12-10 11:30:00', '버블홈케어 기능 검증용 가상 예약', 'CONFIRMED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-17', '28aafcc45f4cf9a47fca4d96d32ee1a3f21f7b12180f849d89b6d698f5c6da1b'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_WASHING_MACHINE
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.776147', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5683, 126.8973, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 170000, '2026-12-10 05:39:30.776147', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;

-- 테스트 고객 18 / CONFIRMED / 2026-12-10 15:30:00
SET @insert_booking = NOT EXISTS (
    SELECT 1 FROM bookings WHERE receipt_no = 'BHC-12A63190D98356658C9C7EAD46051B62' AND idempotency_key = 'bhc-test-seed-2026-12-10-18'
);
INSERT INTO bookings (receipt_no, customer_name, customer_phone, visit_address, preferred_visit_at, confirmed_visit_at, customer_note, status, created_at, idempotency_key, request_fingerprint)
SELECT 'BHC-12A63190D98356658C9C7EAD46051B62', '테스트 고객 18', '00000000018', '서울특별시 성동구 뚝섬로 273', '2026-12-10 15:30:00', '2026-12-10 15:30:00', '버블홈케어 기능 검증용 가상 예약', 'CONFIRMED', '2026-12-10 05:39:30', 'bhc-test-seed-2026-12-10-18', 'd7abf1c26e8541ec4d504b84d60b0fadcb053ac3bf45fd166a4663fcf365efc3'
FROM DUAL
WHERE @insert_booking;
SET @booking_id = IF(@insert_booking, LAST_INSERT_ID(), NULL);
INSERT INTO booking_items (booking_id, label, model_name, service_id)
SELECT @booking_id, NULL, NULL, @service_AC_STAND
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_SYSTEM
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT @booking_id, NULL, NULL, @service_AC_WALL
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_status_history (previous_status, new_status, changed_at, booking_id)
SELECT NULL, 'RECEIVED', '2026-12-10 05:39:30', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL
UNION ALL
SELECT 'RECEIVED', 'CONFIRMED', '2026-12-10 05:39:30.780636', @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_visit_locations (latitude, longitude, booking_id)
SELECT 37.5444, 127.0374, @booking_id
FROM DUAL
WHERE @booking_id IS NOT NULL;
INSERT INTO booking_quotes (amount, confirmed_at, booking_id, confirmed_by_id)
SELECT 310000, '2026-12-10 05:39:30.780636', @booking_id, @user_operator
FROM DUAL
WHERE @booking_id IS NOT NULL;

COMMIT;
