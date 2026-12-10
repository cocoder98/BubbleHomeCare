from datetime import date, datetime, time, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from bookings.models import Booking, BookingStatusHistory, Service
from bookings.services import fingerprint, insert_booking, normalize_booking
from operations.dispatch import assign_booking_team
from operations.models import (
    BookingVisitLocation, ChecklistItem, DispatchTeam, JobChecklistEntry,
    JobReport, Payment, Quote, TeamMembership, Technician, TechnicianService,
)


# Coordinates correspond to public landmarks used as test visit locations.
VISITS = (
    ("RECEIVED", None, None, "서울특별시 종로구 사직로 161", "37.579600", "126.977000", ("AC_WALL",)),
    ("CONFIRMED", None, None, "서울특별시 중구 세종대로 110", "37.566300", "126.978400", ("AC_WALL", "AC_STAND")),
    ("ASSIGNED", "A", 1, "서울특별시 용산구 이태원로 29", "37.536300", "126.977100", ("AC_SYSTEM",)),
    ("ASSIGNED", "A", 2, "서울특별시 용산구 서빙고로 137", "37.524000", "126.980000", ("AC_WALL", "AC_WALL")),
    ("ASSIGNED", "B", 1, "서울특별시 영등포구 의사당대로 1", "37.532000", "126.914100", ("AC_STAND",)),
    ("ASSIGNED", "C", None, "서울특별시 송파구 올림픽로 424", "37.521100", "127.121700", ("WASHING_MACHINE",)),
    ("COMPLETED", "C", 1, "서울특별시 송파구 올림픽로 240", "37.511100", "127.098100", ("AC_SYSTEM",)),
    ("CANCELLED", None, None, "서울특별시 종로구 세종대로 175", "37.572600", "126.975700", ("AC_WALL",)),
    ("ASSIGNED", "A", 3, "서울특별시 중구 을지로 281", "37.566500", "127.009100", ("AC_SYSTEM", "AC_SYSTEM", "AC_WALL")),
    ("ASSIGNED", "A", 4, "서울특별시 중구 덕수궁길 61", "37.564100", "126.973900", ("AC_WALL",)),
    ("ASSIGNED", "B", 2, "서울특별시 영등포구 여의동로 330", "37.528400", "126.934000", ("AC_WALL", "AC_STAND")),
    ("ASSIGNED", "B", 3, "서울특별시 영등포구 여의대방로 376", "37.518300", "126.933500", ("AC_SYSTEM", "AC_SYSTEM")),
    ("ASSIGNED", "B", 4, "서울특별시 영등포구 당산로 123", "37.526300", "126.896300", ("WASHING_MACHINE",)),
    ("ASSIGNED", "C", 2, "서울특별시 송파구 잠실로 180", "37.510500", "127.105000", ("AC_WALL", "AC_WALL")),
    ("ASSIGNED", "C", 3, "서울특별시 송파구 올림픽로 25", "37.515900", "127.073100", ("AC_STAND",)),
    ("ASSIGNED", "C", 4, "서울특별시 송파구 올림픽로35길 10", "37.515100", "127.103100", ("AC_SYSTEM", "WASHING_MACHINE")),
    ("CONFIRMED", None, None, "서울특별시 마포구 월드컵로 240", "37.568300", "126.897300", ("AC_WALL", "WASHING_MACHINE")),
    ("CONFIRMED", None, None, "서울특별시 성동구 뚝섬로 273", "37.544400", "127.037400", ("AC_STAND", "AC_SYSTEM", "AC_WALL")),
)
VISIT_TIMES = (
    time(9), time(10), time(11), time(12), time(13), time(14), time(15), time(16),
    time(14), time(16), time(14), time(15, 30), time(17), time(10), time(12),
    time(16), time(11, 30), time(15, 30),
)
PRICES = {"AC_WALL": 70000, "AC_STAND": 110000, "AC_SYSTEM": 130000, "WASHING_MACHINE": 100000}


def change_status(booking, status, changed_at):
    BookingStatusHistory.objects.create(
        booking=booking, previous_status=booking.status, new_status=status, changed_at=changed_at,
    )
    booking.status = status
    booking.save(update_fields=["status", "confirmed_visit_at"])


class Command(BaseCommand):
    help = "Create sample bookings and dispatch data in the local SQLite development database."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=date.fromisoformat, help="Visit date in Seoul (YYYY-MM-DD).")

    def handle(self, *args, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError("테스트 데이터는 DEBUG가 켜진 로컬 SQLite에서만 생성할 수 있습니다.")
        visit_date = options["date"] or datetime.now(ZoneInfo("Asia/Seoul")).date()
        with transaction.atomic():
            rows = self.seed(visit_date)
        for booking, created in rows:
            action = "생성" if created else "기존"
            self.stdout.write(f"{action} {booking.status} {booking.receipt_no} {booking.customer_phone}")

    def seed(self, visit_date):
        teams = {team.code: team for team in DispatchTeam.objects.filter(code__in=["A", "B", "C"], is_active=True)}
        services = Service.objects.in_bulk(PRICES, field_name="code")
        if len(teams) != 3 or len(services) != len(PRICES) or not all(service.is_active for service in services.values()):
            raise CommandError("기본 서비스와 A·B·C팀을 확인해 주세요. 먼저 migrate를 실행하세요.")

        users = get_user_model().objects
        actor, _ = users.get_or_create(
            username="bhc-test-seed-operator", defaults={"password": "!", "is_superuser": True, "is_staff": True},
        )
        if actor.has_usable_password() or not actor.is_superuser:
            raise CommandError("테스트 작업자 계정 이름이 기존 계정과 충돌합니다.")

        technicians = {}
        for code, team in teams.items():
            account, _ = users.get_or_create(username=f"bhc-test-seed-worker-{code}", defaults={"password": "!"})
            if account.has_usable_password():
                raise CommandError("테스트 기사 계정 이름이 기존 계정과 충돌합니다.")
            technician, _ = Technician.objects.get_or_create(account=account, defaults={"display_name": f"테스트 {code}팀 기사"})
            TeamMembership.objects.get_or_create(technician=technician, starts_on=date(2000, 1, 1), defaults={"team": team})
            for service in services.values():
                TechnicianService.objects.get_or_create(technician=technician, service=service)
            technicians[code] = technician

        rows = []
        for index, (visit, visit_time) in enumerate(zip(VISITS, VISIT_TIMES, strict=True), start=1):
            status, team, stop, address, latitude, longitude, codes = visit
            key = f"bhc-test-seed-{visit_date.isoformat()}-{index:02d}"
            number = f"BHC-{uuid5(NAMESPACE_URL, key).hex.upper()}"
            existing = Booking.objects.filter(idempotency_key=key).first()
            if existing:
                if existing.receipt_no != number:
                    raise CommandError("테스트 예약 키가 기존 예약과 충돌합니다.")
                rows.append((existing, False))
                continue

            scheduled = datetime.combine(visit_date, visit_time)
            payload = normalize_booking({
                "customerName": f"테스트 고객 {index:02d}",
                "customerPhone": f"0000000{index:04d}",
                "visitAddress": address,
                "preferredVisitAt": scheduled.isoformat(),
                "customerNote": "버블홈케어 기능 검증용 가상 예약",
                "items": [{"serviceCode": code} for code in codes],
            })
            insert_booking(key, payload, {}, fingerprint(payload, {}), number, [])
            booking = Booking.objects.get(receipt_no=number)
            BookingVisitLocation.objects.create(booking=booking, latitude=latitude, longitude=longitude)
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if status == "CANCELLED":
                change_status(booking, status, now)
            elif status != "RECEIVED":
                booking.confirmed_visit_at = scheduled
                change_status(booking, "CONFIRMED", now)
                amount = sum(PRICES[code] for code in codes)
                Quote.objects.create(booking=booking, amount=amount, confirmed_at=now, confirmed_by=actor)
                if team:
                    assign_booking_team(booking_id=booking.pk, actor=actor, team_id=teams[team].pk, stop_number=stop)
                    booking.refresh_from_db()
                if status == "COMPLETED":
                    finished = datetime.now(timezone.utc).replace(tzinfo=None)
                    report = JobReport.objects.create(
                        booking=booking, technician=technicians[team], started_at=finished - timedelta(hours=1),
                        completed_at=finished, notes="테스트 작업 완료",
                    )
                    JobChecklistEntry.objects.bulk_create([
                        JobChecklistEntry(report=report, item=item, checked_at=finished)
                        for item in ChecklistItem.objects.filter(is_active=True)
                    ])
                    Payment.objects.create(booking=booking, amount=amount, method="CARD", paid_at=finished, recorded_by=actor)
                    change_status(booking, status, finished)
            rows.append((booking, True))
        return rows
