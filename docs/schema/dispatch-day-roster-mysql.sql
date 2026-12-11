-- 날짜별 팀 설정용 MySQL DDL. operations.0005 마이그레이션에 대응한다.
-- operations.0004까지 적용한 대상 DB를 선택한 뒤 스크립트 전체를 한 번 실행한다.
-- MySQL DDL은 문장 단위로 반영된다. 오류가 발생하면 후속 실행을 중단하고 적용된 구문을 확인한다.

CREATE TABLE `dispatch_days` (
    `id` BIGINT NOT NULL AUTO_INCREMENT,
    `visit_date` DATE NOT NULL,
    `revision` INT UNSIGNED NOT NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `unique_dispatch_day_date` (`visit_date`)
) ENGINE=InnoDB;

ALTER TABLE `dispatch_teams`
    ADD COLUMN `is_default` BOOLEAN NOT NULL DEFAULT TRUE;

CREATE TABLE `dispatch_day_teams` (
    `id` BIGINT NOT NULL AUTO_INCREMENT,
    `day_id` BIGINT NOT NULL,
    `team_id` BIGINT NOT NULL,
    PRIMARY KEY (`id`),
    CONSTRAINT `unique_dispatch_day_team` UNIQUE (`day_id`, `team_id`),
    CONSTRAINT `fk_dispatch_day_teams_day`
        FOREIGN KEY (`day_id`) REFERENCES `dispatch_days` (`id`),
    CONSTRAINT `fk_dispatch_day_teams_team`
        FOREIGN KEY (`team_id`) REFERENCES `dispatch_teams` (`id`)
) ENGINE=InnoDB;

CREATE TABLE `dispatch_day_team_members` (
    `id` BIGINT NOT NULL AUTO_INCREMENT,
    `dispatchdayteam_id` BIGINT NOT NULL,
    `technician_id` BIGINT NOT NULL,
    PRIMARY KEY (`id`),
    CONSTRAINT `unique_dispatch_day_team_member` UNIQUE (`dispatchdayteam_id`, `technician_id`),
    CONSTRAINT `fk_dispatch_day_team_members_day_team`
        FOREIGN KEY (`dispatchdayteam_id`) REFERENCES `dispatch_day_teams` (`id`),
    CONSTRAINT `fk_dispatch_day_team_members_technician`
        FOREIGN KEY (`technician_id`) REFERENCES `technicians` (`id`)
) ENGINE=InnoDB;
