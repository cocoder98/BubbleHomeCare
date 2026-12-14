CREATE TABLE `django_content_type` (
	`id`	INT	NOT NULL,
	`app_label`	VARCHAR(100)	NOT NULL,
	`model`	VARCHAR(100)	NOT NULL
);

CREATE TABLE `auth_permission` (
	`id`	INT	NOT NULL,
	`name`	VARCHAR(255)	NOT NULL,
	`content_type_id`	INT	NOT NULL,
	`codename`	VARCHAR(100)	NOT NULL
);

CREATE TABLE `auth_group` (
	`id`	INT	NOT NULL,
	`name`	VARCHAR(150)	NOT NULL
);

CREATE TABLE `auth_user` (
	`id`	INT	NOT NULL,
	`password`	VARCHAR(128)	NOT NULL,
	`last_login`	DATETIME(6)	NULL,
	`is_superuser`	BOOLEAN	NOT NULL,
	`username`	VARCHAR(150)	NOT NULL,
	`first_name`	VARCHAR(150)	NOT NULL,
	`last_name`	VARCHAR(150)	NOT NULL,
	`email`	VARCHAR(254)	NOT NULL,
	`is_staff`	BOOLEAN	NOT NULL,
	`is_active`	BOOLEAN	NOT NULL,
	`date_joined`	DATETIME(6)	NOT NULL
);

CREATE TABLE `auth_group_permissions` (
	`id`	INT	NOT NULL,
	`group_id`	INT	NOT NULL,
	`permission_id`	INT	NOT NULL
);

CREATE TABLE `auth_user_groups` (
	`id`	INT	NOT NULL,
	`user_id`	INT	NOT NULL,
	`group_id`	INT	NOT NULL
);

CREATE TABLE `auth_user_user_permissions` (
	`id`	INT	NOT NULL,
	`user_id`	INT	NOT NULL,
	`permission_id`	INT	NOT NULL
);

CREATE TABLE `services` (
	`id`	BIGINT	NOT NULL,
	`code`	VARCHAR(40)	NOT NULL,
	`name`	VARCHAR(80)	NOT NULL,
	`base_price`	INT	NULL,
	`is_active`	BOOLEAN	NOT NULL
);

CREATE TABLE `bookings` (
	`id`	BIGINT	NOT NULL,
	`receipt_no`	VARCHAR(40)	NOT NULL,
	`customer_name`	VARCHAR(100)	NOT NULL,
	`customer_phone`	VARCHAR(20)	NOT NULL,
	`visit_address`	VARCHAR(300)	NOT NULL,
	`visit_address_detail`	VARCHAR(200)	NOT NULL DEFAULT '',
	`preferred_visit_at`	DATETIME(6)	NOT NULL,
	`confirmed_visit_at`	DATETIME(6)	NULL,
	`customer_note`	LONGTEXT	NULL,
	`status`	VARCHAR(32)	NOT NULL,
	`created_at`	DATETIME(6)	NOT NULL,
	`idempotency_key`	VARCHAR(64)	NOT NULL,
	`request_fingerprint`	VARCHAR(64)	NOT NULL
);

CREATE TABLE `booking_items` (
	`id`	BIGINT	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`service_id`	BIGINT	NULL,
	`label`	VARCHAR(100)	NULL,
	`model_name`	VARCHAR(100)	NULL
);

CREATE TABLE `booking_item_photos` (
	`id`	BIGINT	NOT NULL,
	`booking_item_id`	BIGINT	NOT NULL,
	`storage_key`	VARCHAR(255)	NOT NULL,
	`content_type`	VARCHAR(80)	NOT NULL,
	`file_size_bytes`	INT	NOT NULL,
	`created_at`	DATETIME(6)	NOT NULL
);

CREATE TABLE `booking_status_history` (
	`id`	BIGINT	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`previous_status`	VARCHAR(32)	NULL,
	`new_status`	VARCHAR(32)	NOT NULL,
	`changed_at`	DATETIME(6)	NOT NULL
);

CREATE TABLE `checklist_items` (
	`id`	BIGINT	NOT NULL,
	`code`	VARCHAR(40)	NOT NULL,
	`label`	VARCHAR(120)	NOT NULL,
	`position`	SMALLINT	NOT NULL,
	`is_active`	BOOLEAN	NOT NULL
);

CREATE TABLE `consultations` (
	`id`	BIGINT	NOT NULL,
	`customer_name`	VARCHAR(100)	NOT NULL,
	`customer_phone`	VARCHAR(20)	NOT NULL,
	`notes`	LONGTEXT	NOT NULL,
	`created_at`	DATETIME(6)	NOT NULL,
	`booking_id`	BIGINT	NULL,
	`recorded_by_id`	INT	NOT NULL
);

CREATE TABLE `consultation_recordings` (
	`id`	BIGINT	NOT NULL,
	`storage_key`	VARCHAR(255)	NOT NULL,
	`content_type`	VARCHAR(80)	NOT NULL,
	`file_size_bytes`	INT	NOT NULL,
	`uploaded_at`	DATETIME(6)	NOT NULL,
	`consultation_id`	BIGINT	NOT NULL
);

CREATE TABLE `consultation_analyses` (
	`id`	BIGINT	NOT NULL,
	`transcript`	LONGTEXT	NOT NULL,
	`summary`	LONGTEXT	NOT NULL,
	`reviewed_at`	DATETIME(6)	NULL,
	`reviewed_by_id`	INT	NULL,
	`recording_id`	BIGINT	NOT NULL
);

CREATE TABLE `product_manuals` (
	`id`	BIGINT	NOT NULL,
	`title`	VARCHAR(150)	NOT NULL,
	`instructions`	LONGTEXT	NOT NULL,
	`product_model_id`	BIGINT	NOT NULL
);

CREATE TABLE `product_models` (
	`id`	BIGINT	NOT NULL,
	`manufacturer`	VARCHAR(100)	NOT NULL,
	`model_name`	VARCHAR(100)	NOT NULL,
	`price_override`	INT	NULL,
	`is_active`	BOOLEAN	NOT NULL,
	`service_id`	BIGINT	NOT NULL
);

CREATE TABLE `booking_quotes` (
	`id`	BIGINT	NOT NULL,
	`amount`	INT	NOT NULL,
	`confirmed_at`	DATETIME(6)	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`confirmed_by_id`	INT	NOT NULL
);

CREATE TABLE `staff_preferences` (
	`id`	BIGINT	NOT NULL,
	`status_notifications`	BOOLEAN	NOT NULL,
	`account_id`	INT	NOT NULL
);

CREATE TABLE `technicians` (
	`id`	BIGINT	NOT NULL,
	`display_name`	VARCHAR(100)	NOT NULL,
	`is_available`	BOOLEAN	NOT NULL,
	`account_id`	INT	NOT NULL
);

CREATE TABLE `technician_services` (
	`id`	BIGINT	NOT NULL,
	`service_id`	BIGINT	NOT NULL,
	`technician_id`	BIGINT	NOT NULL
);

CREATE TABLE `dispatch_teams` (
	`id`	BIGINT	NOT NULL,
	`code`	VARCHAR(20)	NOT NULL,
	`name`	VARCHAR(80)	NOT NULL,
	`map_color`	VARCHAR(7)	NOT NULL,
	`is_active`	BOOLEAN	NOT NULL,
	`is_default`	BOOLEAN	NOT NULL DEFAULT TRUE
);

CREATE TABLE `dispatch_days` (
	`id`	BIGINT	NOT NULL PRIMARY KEY,
	`visit_date`	DATE	NOT NULL UNIQUE,
	`revision`	INT UNSIGNED	NOT NULL
);

CREATE TABLE `dispatch_day_teams` (
	`id`	BIGINT	NOT NULL PRIMARY KEY,
	`day_id`	BIGINT	NOT NULL,
	`team_id`	BIGINT	NOT NULL,
	UNIQUE (`day_id`, `team_id`)
);

CREATE TABLE `dispatch_day_team_members` (
	`id`	BIGINT	NOT NULL PRIMARY KEY,
	`dispatchdayteam_id`	BIGINT	NOT NULL,
	`technician_id`	BIGINT	NOT NULL,
	UNIQUE (`dispatchdayteam_id`, `technician_id`)
);

CREATE TABLE `team_memberships` (
	`id`	BIGINT	NOT NULL,
	`team_id`	BIGINT	NOT NULL,
	`technician_id`	BIGINT	NOT NULL,
	`starts_on`	DATE	NOT NULL,
	`ends_on`	DATE	NULL
);

CREATE TABLE `booking_visit_locations` (
	`id`	BIGINT	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`latitude`	DECIMAL(8,6)	NOT NULL,
	`longitude`	DECIMAL(9,6)	NOT NULL
);

CREATE TABLE `visit_routes` (
	`id`	BIGINT	NOT NULL,
	`visit_date`	DATE	NOT NULL,
	`team_id`	BIGINT	NULL,
	`technician_id`	BIGINT	NULL
);

CREATE TABLE `visit_assignments` (
	`id`	BIGINT	NOT NULL,
	`stop_number`	SMALLINT	NULL,
	`assigned_at`	DATETIME(6)	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`route_id`	BIGINT	NOT NULL
);

CREATE TABLE `visit_assignment_history` (
	`id`	BIGINT	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`previous_route_id`	BIGINT	NULL,
	`new_route_id`	BIGINT	NULL,
	`previous_stop_number`	SMALLINT	NULL,
	`new_stop_number`	SMALLINT	NULL,
	`changed_by_id`	INT	NOT NULL,
	`changed_at`	DATETIME(6)	NOT NULL
);

CREATE TABLE `job_reports` (
	`id`	BIGINT	NOT NULL,
	`started_at`	DATETIME(6)	NOT NULL,
	`completed_at`	DATETIME(6)	NULL,
	`notes`	LONGTEXT	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`technician_id`	BIGINT	NOT NULL
);

CREATE TABLE `job_photos` (
	`id`	BIGINT	NOT NULL,
	`stage`	VARCHAR(6)	NOT NULL,
	`storage_key`	VARCHAR(255)	NOT NULL,
	`content_type`	VARCHAR(80)	NOT NULL,
	`file_size_bytes`	INT	NOT NULL,
	`created_at`	DATETIME(6)	NOT NULL,
	`report_id`	BIGINT	NOT NULL
);

CREATE TABLE `job_checklist_entries` (
	`id`	BIGINT	NOT NULL,
	`checked_at`	DATETIME(6)	NOT NULL,
	`item_id`	BIGINT	NOT NULL,
	`report_id`	BIGINT	NOT NULL
);

CREATE TABLE `payments` (
	`id`	BIGINT	NOT NULL,
	`method`	VARCHAR(8)	NOT NULL,
	`amount`	INT	NOT NULL,
	`paid_at`	DATETIME(6)	NOT NULL,
	`booking_id`	BIGINT	NOT NULL,
	`recorded_by_id`	INT	NOT NULL
);

CREATE TABLE `payment_refunds` (
	`id`	BIGINT	NOT NULL,
	`refunded_at`	DATETIME(6)	NOT NULL,
	`reason`	LONGTEXT	NOT NULL,
	`payment_id`	BIGINT	NOT NULL,
	`recorded_by_id`	INT	NOT NULL
);

CREATE TABLE `work_cases` (
	`id`	BIGINT	NOT NULL,
	`report_id`	BIGINT	NOT NULL,
	`service_id`	BIGINT	NOT NULL,
	`title`	VARCHAR(150)	NOT NULL,
	`description`	LONGTEXT	NOT NULL,
	`before_image_key`	VARCHAR(255)	NOT NULL,
	`after_image_key`	VARCHAR(255)	NOT NULL,
	`approved_by_id`	INT	NULL,
	`approved_at`	DATETIME(6)	NULL,
	`published_at`	DATETIME(6)	NULL
);

ALTER TABLE `django_content_type` ADD CONSTRAINT `PK_DJANGO_CONTENT_TYPE` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_permission` ADD CONSTRAINT `PK_AUTH_PERMISSION` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_group` ADD CONSTRAINT `PK_AUTH_GROUP` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_user` ADD CONSTRAINT `PK_AUTH_USER` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_group_permissions` ADD CONSTRAINT `PK_AUTH_GROUP_PERMISSIONS` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_user_groups` ADD CONSTRAINT `PK_AUTH_USER_GROUPS` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_user_user_permissions` ADD CONSTRAINT `PK_AUTH_USER_USER_PERMISSIONS` PRIMARY KEY (
	`id`
);

ALTER TABLE `services` ADD CONSTRAINT `PK_SERVICES` PRIMARY KEY (
	`id`
);

ALTER TABLE `bookings` ADD CONSTRAINT `PK_BOOKINGS` PRIMARY KEY (
	`id`
);

ALTER TABLE `booking_items` ADD CONSTRAINT `PK_BOOKING_ITEMS` PRIMARY KEY (
	`id`
);

ALTER TABLE `booking_item_photos` ADD CONSTRAINT `PK_BOOKING_ITEM_PHOTOS` PRIMARY KEY (
	`id`
);

ALTER TABLE `booking_status_history` ADD CONSTRAINT `PK_BOOKING_STATUS_HISTORY` PRIMARY KEY (
	`id`
);

ALTER TABLE `checklist_items` ADD CONSTRAINT `PK_CHECKLIST_ITEMS` PRIMARY KEY (
	`id`
);

ALTER TABLE `consultations` ADD CONSTRAINT `PK_CONSULTATIONS` PRIMARY KEY (
	`id`
);

ALTER TABLE `consultation_recordings` ADD CONSTRAINT `PK_CONSULTATION_RECORDINGS` PRIMARY KEY (
	`id`
);

ALTER TABLE `consultation_analyses` ADD CONSTRAINT `PK_CONSULTATION_ANALYSES` PRIMARY KEY (
	`id`
);

ALTER TABLE `product_manuals` ADD CONSTRAINT `PK_PRODUCT_MANUALS` PRIMARY KEY (
	`id`
);

ALTER TABLE `product_models` ADD CONSTRAINT `PK_PRODUCT_MODELS` PRIMARY KEY (
	`id`
);

ALTER TABLE `booking_quotes` ADD CONSTRAINT `PK_BOOKING_QUOTES` PRIMARY KEY (
	`id`
);

ALTER TABLE `staff_preferences` ADD CONSTRAINT `PK_STAFF_PREFERENCES` PRIMARY KEY (
	`id`
);

ALTER TABLE `technicians` ADD CONSTRAINT `PK_TECHNICIANS` PRIMARY KEY (
	`id`
);

ALTER TABLE `technician_services` ADD CONSTRAINT `PK_TECHNICIAN_SERVICES` PRIMARY KEY (
	`id`
);

ALTER TABLE `dispatch_teams` ADD CONSTRAINT `PK_DISPATCH_TEAMS` PRIMARY KEY (
	`id`
);

ALTER TABLE `team_memberships` ADD CONSTRAINT `PK_TEAM_MEMBERSHIPS` PRIMARY KEY (
	`id`
);

ALTER TABLE `booking_visit_locations` ADD CONSTRAINT `PK_BOOKING_VISIT_LOCATIONS` PRIMARY KEY (
	`id`
);

ALTER TABLE `visit_routes` ADD CONSTRAINT `PK_VISIT_ROUTES` PRIMARY KEY (
	`id`
);

ALTER TABLE `visit_assignments` ADD CONSTRAINT `PK_VISIT_ASSIGNMENTS` PRIMARY KEY (
	`id`
);

ALTER TABLE `visit_assignment_history` ADD CONSTRAINT `PK_VISIT_ASSIGNMENT_HISTORY` PRIMARY KEY (
	`id`
);

ALTER TABLE `job_reports` ADD CONSTRAINT `PK_JOB_REPORTS` PRIMARY KEY (
	`id`
);

ALTER TABLE `job_photos` ADD CONSTRAINT `PK_JOB_PHOTOS` PRIMARY KEY (
	`id`
);

ALTER TABLE `job_checklist_entries` ADD CONSTRAINT `PK_JOB_CHECKLIST_ENTRIES` PRIMARY KEY (
	`id`
);

ALTER TABLE `payments` ADD CONSTRAINT `PK_PAYMENTS` PRIMARY KEY (
	`id`
);

ALTER TABLE `payment_refunds` ADD CONSTRAINT `PK_PAYMENT_REFUNDS` PRIMARY KEY (
	`id`
);

ALTER TABLE `work_cases` ADD CONSTRAINT `PK_WORK_CASES` PRIMARY KEY (
	`id`
);

ALTER TABLE `auth_permission` ADD CONSTRAINT `FK_django_content_type_TO_auth_permission_1` FOREIGN KEY (
	`content_type_id`
)
REFERENCES `django_content_type` (
	`id`
);

ALTER TABLE `auth_group_permissions` ADD CONSTRAINT `FK_auth_group_TO_auth_group_permissions_1` FOREIGN KEY (
	`group_id`
)
REFERENCES `auth_group` (
	`id`
);

ALTER TABLE `auth_group_permissions` ADD CONSTRAINT `FK_auth_permission_TO_auth_group_permissions_1` FOREIGN KEY (
	`permission_id`
)
REFERENCES `auth_permission` (
	`id`
);

ALTER TABLE `auth_user_groups` ADD CONSTRAINT `FK_auth_user_TO_auth_user_groups_1` FOREIGN KEY (
	`user_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `auth_user_groups` ADD CONSTRAINT `FK_auth_group_TO_auth_user_groups_1` FOREIGN KEY (
	`group_id`
)
REFERENCES `auth_group` (
	`id`
);

ALTER TABLE `auth_user_user_permissions` ADD CONSTRAINT `FK_auth_user_TO_auth_user_user_permissions_1` FOREIGN KEY (
	`user_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `auth_user_user_permissions` ADD CONSTRAINT `FK_auth_permission_TO_auth_user_user_permissions_1` FOREIGN KEY (
	`permission_id`
)
REFERENCES `auth_permission` (
	`id`
);

ALTER TABLE `booking_items` ADD CONSTRAINT `FK_bookings_TO_booking_items_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `booking_items` ADD CONSTRAINT `FK_services_TO_booking_items_1` FOREIGN KEY (
	`service_id`
)
REFERENCES `services` (
	`id`
);

ALTER TABLE `booking_item_photos` ADD CONSTRAINT `FK_booking_items_TO_booking_item_photos_1` FOREIGN KEY (
	`booking_item_id`
)
REFERENCES `booking_items` (
	`id`
);

ALTER TABLE `booking_status_history` ADD CONSTRAINT `FK_bookings_TO_booking_status_history_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `consultations` ADD CONSTRAINT `FK_bookings_TO_consultations_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `consultations` ADD CONSTRAINT `FK_auth_user_TO_consultations_1` FOREIGN KEY (
	`recorded_by_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `consultation_recordings` ADD CONSTRAINT `FK_consultations_TO_consultation_recordings_1` FOREIGN KEY (
	`consultation_id`
)
REFERENCES `consultations` (
	`id`
);

ALTER TABLE `consultation_analyses` ADD CONSTRAINT `FK_auth_user_TO_consultation_analyses_1` FOREIGN KEY (
	`reviewed_by_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `consultation_analyses` ADD CONSTRAINT `FK_consultation_recordings_TO_consultation_analyses_1` FOREIGN KEY (
	`recording_id`
)
REFERENCES `consultation_recordings` (
	`id`
);

ALTER TABLE `product_manuals` ADD CONSTRAINT `FK_product_models_TO_product_manuals_1` FOREIGN KEY (
	`product_model_id`
)
REFERENCES `product_models` (
	`id`
);

ALTER TABLE `product_models` ADD CONSTRAINT `FK_services_TO_product_models_1` FOREIGN KEY (
	`service_id`
)
REFERENCES `services` (
	`id`
);

ALTER TABLE `booking_quotes` ADD CONSTRAINT `FK_bookings_TO_booking_quotes_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `booking_quotes` ADD CONSTRAINT `FK_auth_user_TO_booking_quotes_1` FOREIGN KEY (
	`confirmed_by_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `staff_preferences` ADD CONSTRAINT `FK_auth_user_TO_staff_preferences_1` FOREIGN KEY (
	`account_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `technicians` ADD CONSTRAINT `FK_auth_user_TO_technicians_1` FOREIGN KEY (
	`account_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `technician_services` ADD CONSTRAINT `FK_services_TO_technician_services_1` FOREIGN KEY (
	`service_id`
)
REFERENCES `services` (
	`id`
);

ALTER TABLE `technician_services` ADD CONSTRAINT `FK_technicians_TO_technician_services_1` FOREIGN KEY (
	`technician_id`
)
REFERENCES `technicians` (
	`id`
);

ALTER TABLE `dispatch_day_teams`
	ADD CONSTRAINT `FK_dispatch_day_teams_TO_day` FOREIGN KEY (`day_id`) REFERENCES `dispatch_days` (`id`),
	ADD CONSTRAINT `FK_dispatch_day_teams_TO_team` FOREIGN KEY (`team_id`) REFERENCES `dispatch_teams` (`id`);

ALTER TABLE `dispatch_day_team_members`
	ADD CONSTRAINT `FK_dispatch_day_team_members_TO_day_team` FOREIGN KEY (`dispatchdayteam_id`) REFERENCES `dispatch_day_teams` (`id`),
	ADD CONSTRAINT `FK_dispatch_day_team_members_TO_technician` FOREIGN KEY (`technician_id`) REFERENCES `technicians` (`id`);

ALTER TABLE `team_memberships` ADD CONSTRAINT `FK_dispatch_teams_TO_team_memberships_1` FOREIGN KEY (
	`team_id`
)
REFERENCES `dispatch_teams` (
	`id`
);

ALTER TABLE `team_memberships` ADD CONSTRAINT `FK_technicians_TO_team_memberships_1` FOREIGN KEY (
	`technician_id`
)
REFERENCES `technicians` (
	`id`
);

ALTER TABLE `booking_visit_locations` ADD CONSTRAINT `FK_bookings_TO_booking_visit_locations_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `visit_routes` ADD CONSTRAINT `FK_dispatch_teams_TO_visit_routes_1` FOREIGN KEY (
	`team_id`
)
REFERENCES `dispatch_teams` (
	`id`
);

ALTER TABLE `visit_routes` ADD CONSTRAINT `FK_technicians_TO_visit_routes_1` FOREIGN KEY (
	`technician_id`
)
REFERENCES `technicians` (
	`id`
);

ALTER TABLE `visit_assignments` ADD CONSTRAINT `FK_bookings_TO_visit_assignments_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `visit_assignments` ADD CONSTRAINT `FK_visit_routes_TO_visit_assignments_1` FOREIGN KEY (
	`route_id`
)
REFERENCES `visit_routes` (
	`id`
);

ALTER TABLE `visit_assignment_history` ADD CONSTRAINT `FK_bookings_TO_visit_assignment_history_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `visit_assignment_history` ADD CONSTRAINT `FK_visit_routes_TO_visit_assignment_history_1` FOREIGN KEY (
	`previous_route_id`
)
REFERENCES `visit_routes` (
	`id`
);

ALTER TABLE `visit_assignment_history` ADD CONSTRAINT `FK_visit_routes_TO_visit_assignment_history_2` FOREIGN KEY (
	`new_route_id`
)
REFERENCES `visit_routes` (
	`id`
);

ALTER TABLE `visit_assignment_history` ADD CONSTRAINT `FK_auth_user_TO_visit_assignment_history_1` FOREIGN KEY (
	`changed_by_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `job_reports` ADD CONSTRAINT `FK_bookings_TO_job_reports_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `job_reports` ADD CONSTRAINT `FK_technicians_TO_job_reports_1` FOREIGN KEY (
	`technician_id`
)
REFERENCES `technicians` (
	`id`
);

ALTER TABLE `job_photos` ADD CONSTRAINT `FK_job_reports_TO_job_photos_1` FOREIGN KEY (
	`report_id`
)
REFERENCES `job_reports` (
	`id`
);

ALTER TABLE `job_checklist_entries` ADD CONSTRAINT `FK_checklist_items_TO_job_checklist_entries_1` FOREIGN KEY (
	`item_id`
)
REFERENCES `checklist_items` (
	`id`
);

ALTER TABLE `job_checklist_entries` ADD CONSTRAINT `FK_job_reports_TO_job_checklist_entries_1` FOREIGN KEY (
	`report_id`
)
REFERENCES `job_reports` (
	`id`
);

ALTER TABLE `payments` ADD CONSTRAINT `FK_bookings_TO_payments_1` FOREIGN KEY (
	`booking_id`
)
REFERENCES `bookings` (
	`id`
);

ALTER TABLE `payments` ADD CONSTRAINT `FK_auth_user_TO_payments_1` FOREIGN KEY (
	`recorded_by_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `payment_refunds` ADD CONSTRAINT `FK_payments_TO_payment_refunds_1` FOREIGN KEY (
	`payment_id`
)
REFERENCES `payments` (
	`id`
);

ALTER TABLE `payment_refunds` ADD CONSTRAINT `FK_auth_user_TO_payment_refunds_1` FOREIGN KEY (
	`recorded_by_id`
)
REFERENCES `auth_user` (
	`id`
);

ALTER TABLE `work_cases` ADD CONSTRAINT `FK_job_reports_TO_work_cases_1` FOREIGN KEY (
	`report_id`
)
REFERENCES `job_reports` (
	`id`
);

ALTER TABLE `work_cases` ADD CONSTRAINT `FK_services_TO_work_cases_1` FOREIGN KEY (
	`service_id`
)
REFERENCES `services` (
	`id`
);

ALTER TABLE `work_cases` ADD CONSTRAINT `FK_auth_user_TO_work_cases_1` FOREIGN KEY (
	`approved_by_id`
)
REFERENCES `auth_user` (
	`id`
);

-- Chatbot schema (Django operations.0006 through operations.0009)

CREATE TABLE `operations_chatserviceguide` (
	`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	`service_id` BIGINT NOT NULL UNIQUE,
	`scope` LONGTEXT NOT NULL,
	`preparation` LONGTEXT NOT NULL,
	`reference_price` LONGTEXT NOT NULL,
	`starting_price` INT UNSIGNED NULL,
	`starting_price_condition` VARCHAR(100) NOT NULL,
	`price_variants` JSON NOT NULL
);

CREATE TABLE `operations_chatconversation` (
	`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	`token` CHAR(32) NOT NULL UNIQUE,
	`created_at` DATETIME(6) NOT NULL
);

CREATE TABLE `operations_chatquestion` (
	`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	`request_id` CHAR(32) NOT NULL UNIQUE,
	`conversation_id` BIGINT NULL,
	`question` VARCHAR(500) NOT NULL,
	`topic` VARCHAR(20) NOT NULL,
	`result` VARCHAR(12) NOT NULL,
	`reply` JSON NOT NULL,
	`created_at` DATETIME(6) NOT NULL,
	INDEX `idx_chatquestion_created_at` (`created_at`)
);

CREATE TABLE `operations_chatfaq` (
	`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
	`question` VARCHAR(200) NOT NULL,
	`alternatives` LONGTEXT NOT NULL,
	`answer` LONGTEXT NOT NULL,
	`is_published` BOOLEAN NOT NULL,
	`updated_at` DATETIME(6) NOT NULL
);

ALTER TABLE `operations_chatserviceguide`
	ADD CONSTRAINT `FK_chatserviceguide_services` FOREIGN KEY (`service_id`) REFERENCES `services` (`id`);

ALTER TABLE `operations_chatquestion`
	ADD CONSTRAINT `FK_chatquestion_chatconversation` FOREIGN KEY (`conversation_id`) REFERENCES `operations_chatconversation` (`id`);
