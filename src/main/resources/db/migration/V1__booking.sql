CREATE TABLE services (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 code VARCHAR(40) NOT NULL UNIQUE,
 name VARCHAR(80) NOT NULL,
 base_price INT CHECK (base_price >= 0),
 is_active BOOLEAN NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE bookings (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 receipt_no VARCHAR(40) NOT NULL UNIQUE,
 customer_name VARCHAR(100) NOT NULL,
 customer_phone VARCHAR(20) NOT NULL,
 visit_address VARCHAR(300) NOT NULL,
 preferred_visit_at DATETIME NOT NULL,
 confirmed_visit_at DATETIME,
 customer_note TEXT,
 status VARCHAR(32) NOT NULL,
 created_at DATETIME NOT NULL,
 idempotency_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
 request_fingerprint CHAR(64) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE booking_items (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 booking_id BIGINT NOT NULL,
 service_id BIGINT NOT NULL,
 quantity INT NOT NULL CHECK (quantity > 0),
 UNIQUE (booking_id,service_id),
 FOREIGN KEY (booking_id) REFERENCES bookings(id),
 FOREIGN KEY (service_id) REFERENCES services(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE booking_item_photos (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 booking_item_id BIGINT NOT NULL,
 storage_key VARCHAR(255) NOT NULL UNIQUE,
 content_type VARCHAR(80) NOT NULL,
 file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes > 0),
 created_at DATETIME NOT NULL,
 FOREIGN KEY (booking_item_id) REFERENCES booking_items(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE booking_status_history (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 booking_id BIGINT NOT NULL,
 previous_status VARCHAR(32),
 new_status VARCHAR(32) NOT NULL,
 changed_at DATETIME NOT NULL,
 FOREIGN KEY (booking_id) REFERENCES bookings(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO services (code,name,base_price,is_active) VALUES
 ('AC_WALL','벽걸이 에어컨',NULL,TRUE),
 ('AC_STAND','스탠드 에어컨',NULL,TRUE),
 ('AC_SYSTEM','시스템 에어컨',NULL,TRUE),
 ('WASHING_MACHINE','세탁기',NULL,TRUE);
