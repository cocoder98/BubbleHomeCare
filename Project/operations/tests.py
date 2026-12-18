import json
from datetime import datetime
from io import BytesIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from bookings.models import Booking, BookingItem, Service

from .dispatch import assign_booking_team
from .models import (
    BookingVisitLocation,
    ChecklistItem,
    Consultation,
    ConsultationAnalysis,
    ConsultationRecording,
    DispatchDay,
    DispatchDayTeam,
    DispatchTeam,
    JobChecklistEntry,
    JobPhoto,
    JobReport,
    Payment,
    PaymentRefund,
    ProductManual,
    ProductModel,
    Quote,
    StaffPreference,
    TeamMembership,
    Technician,
    TechnicianService,
    WorkCase,
)
from .views import ADDRESS_SELECTION_SALT


@override_settings(DEBUG=False)
class TechnicianCreationTests(TestCase):
    def setUp(self):
        self.account_model = get_user_model()
        self.service = Service.objects.create(code="creation-test", name="기사 추가 테스트")
        self.url = reverse("admin_add_technician")
        self.payload = {
            "name": " 신규 기사 ", "username": "field-tech", "available": False,
            "services": [self.service.code],
        }

    def post(self, **changes):
        return self.client.post(self.url, {**self.payload, **changes}, content_type="application/json")

    def test_creates_profile_and_services_once(self):
        response = self.post()
        self.assertEqual(response.status_code, 201)
        profile = Technician.objects.get(pk=response.json()["id"])
        self.assertEqual(profile.display_name, "신규 기사")
        self.assertFalse(profile.is_available)
        self.assertFalse(profile.account.is_active)
        self.assertFalse(profile.account.has_usable_password())
        self.assertEqual(list(profile.services.all()), [self.service])
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(Technician.objects.filter(account__username="field-tech").count(), 1)

    def test_invalid_input_does_not_create_account(self):
        for changes, field in (
            ({"name": " "}, "name"),
            ({"username": "INVALID"}, "username"),
            ({"available": "false"}, "available"),
            ({"services": ["unknown"]}, "services"),
        ):
            with self.subTest(field=field):
                response = self.post(**changes)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["field"], field)
        self.assertFalse(self.account_model.objects.filter(username="field-tech").exists())

    def test_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(self.url, self.payload, content_type="application/json").status_code, 403)


class OperationsTests(TestCase):
    def setUp(self):
        self.visit = datetime(2026, 12, 10, 10)
        self.manager = get_user_model().objects.create_superuser(username="manager")
        self.worker = get_user_model().objects.create_user(username="worker")
        self.team = DispatchTeam.objects.get(code="A")

    def booking(self, reference):
        return Booking.objects.create(
            receipt_no=reference, customer_name="테스트", customer_phone="01000000000",
            visit_address="테스트 주소", preferred_visit_at=self.visit, confirmed_visit_at=self.visit,
            status="CONFIRMED", created_at=self.visit, idempotency_key=reference, request_fingerprint="a" * 64,
        )

    def assign(self, booking, team=None, stop=None):
        return assign_booking_team(
            booking_id=booking.pk, actor=self.manager, team_id=team.pk if team else None, stop_number=stop,
        )

    @override_settings(DEBUG=False, TMAP_REST_APP_KEY="test-rest-key")
    @patch("operations.tmap.urlopen")
    def test_admin_booking_address_search(self, fetch):
        url = reverse("admin_booking_address_search")

        def search(query):
            return self.client.post(url, {"query": query}, content_type="application/json")

        self.assertEqual(search(" ").status_code, 400)
        fetch.assert_not_called()
        coordinates = [
            {"city_do": "서울특별시", "gu_gun": "중구", "newRoadName": "세종대로",
             "newBuildingIndex": "110", "newBuildingName": "서울시청"},
            {"city_do": "서울특별시", "gu_gun": "중구", "legalDong": "태평로1가", "bunji": "31"},
        ]
        fetch.return_value = BytesIO(json.dumps({"coordinateInfo": {"coordinate": coordinates}}).encode())
        response = search("서울 중구 세종대로 110")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["address"] for item in response.json()["results"]],
                         ["서울특별시 중구 세종대로 110", "서울특별시 중구 태평로1가 31"])
        selection = response.json()["results"][0]["selectionToken"]
        self.assertEqual(signing.loads(selection, salt=ADDRESS_SELECTION_SALT), "서울특별시 중구 세종대로 110")
        request = fetch.call_args.args[0]
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(query["fullAddr"], ["서울 중구 세종대로 110"])
        self.assertEqual(query["addressFlag"], ["F00"])
        self.assertEqual(request.get_header("Appkey"), "test-rest-key")
        self.assertNotIn("test-rest-key", response.content.decode())
        fetch.return_value = BytesIO(b'{"coordinateInfo":{"coordinate":[]}}')
        self.assertEqual(search("없는 주소 123").json(), {"results": []})
        fetch.side_effect = TimeoutError
        self.assertEqual(search("서울 중구 세종대로 110").status_code, 502)

    @override_settings(DEBUG=False, TMAP_REST_APP_KEY="test-rest-key")
    @patch("operations.views.search_addresses", return_value=[{"address": "서울 중구 세종대로 110", "building": "서울시청"}])
    def test_customer_can_search_addresses_without_admin_login(self, search):
        url = reverse("customer_booking_address_search")
        payload = {"query": "서울 중구 세종대로 110"}
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(url, payload, content_type="application/json").status_code, 403)
        client.get("/")
        response = client.post(
            url, payload, content_type="application/json",
            headers={"X-CSRFToken": client.cookies["csrftoken"].value},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["address"], payload["query"])
        search.assert_called_once_with(payload["query"], "test-rest-key")

    @override_settings(DEBUG=False)
    def test_technician_deletion_preserves_team_records(self):
        profile = Technician.objects.create(account=self.worker, display_name="삭제 테스트 기사")
        service = Service.objects.create(code="TECH_DELETE_TEST", name="삭제 테스트 서비스")
        profile.services.add(service)
        url = reverse("admin_delete_technician", args=[profile.pk])
        self.assertTrue(self.client.get(reverse("admin_technicians")).json()["canDelete"])
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        self.assertEqual(csrf_client.post(url).status_code, 403)

        day = DispatchDay.objects.create(visit_date=self.visit.date())
        day_team = DispatchDayTeam.objects.create(day=day, team=self.team)
        day_team.members.add(profile)
        self.assertEqual(self.client.post(url).status_code, 409)
        day_team.members.remove(profile)
        membership = TeamMembership.objects.create(
            technician=profile, team=self.team, starts_on=self.visit.date(),
        )
        self.assertEqual(self.client.post(url).status_code, 409)
        self.assertTrue(profile.services.filter(pk=service.pk).exists())
        membership.delete()
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertFalse(Technician.objects.filter(pk=profile.pk).exists())
        self.assertTrue(get_user_model().objects.filter(pk=self.worker.pk).exists())
        self.assertTrue(Service.objects.filter(pk=service.pk).exists())
        self.assertEqual(self.client.post(url).status_code, 404)

    @override_settings(DEBUG=False)
    def test_admin_booking_creation_and_listing(self):
        url = reverse("admin_add_booking")
        directory = reverse("admin_bookings")
        service = Service.objects.create(code="ADMIN_BOOKING_TEST", name="관리자 접수 서비스")
        payload = {
            "customerName": "관리자 접수 고객", "customerPhone": "010-1234-5678",
            "visitAddress": "서울 테스트 주소", "preferredVisitAt": "2026-12-11T15:00",
            "visitAddressDetail": "101동 202호",
            "items": [
                {"serviceCode": service.code, "label": "거실", "modelName": "TEST-MODEL"},
                {"serviceCode": None, "label": "안방", "modelName": ""},
            ],
        }

        def post(data, key):
            return self.client.post(url, {"booking": json.dumps(data)}, headers={"Idempotency-Key": key})

        self.assertEqual(self.client.get(directory).status_code, 200)
        self.assertEqual(post(payload, "missing-address-selection").status_code, 400)
        payload["addressSelectionToken"] = signing.dumps(payload["visitAddress"], salt=ADDRESS_SELECTION_SALT)
        self.assertEqual(post({**payload, "visitAddress": "직접 입력 주소"}, "tampered-address").status_code, 400)
        self.assertEqual(post({**payload, "addressSelectionToken": "forged"}, "forged-selection").status_code, 400)
        self.assertEqual(post({**payload, "items": []}, "invalid-admin-booking").status_code, 400)
        response = post(payload, "admin-booking")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post(payload, "admin-booking").json(), response.json())
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(Booking.objects.get().bookingstatushistory_set.count(), 1)
        entry = self.client.get(directory).json()["bookings"][0]
        self.assertEqual(entry["receiptNo"], response.json()["receiptNo"])
        self.assertEqual(entry["status"], "RECEIVED")
        self.assertEqual(entry["visitAddressDetail"], "101동 202호")
        self.assertEqual(Booking.objects.get().full_visit_address, "서울 테스트 주소 101동 202호")
        self.assertEqual(entry["items"], ["거실", "안방"])
        self.assertEqual(BookingItem.objects.get(label="거실").model_name, "TEST-MODEL")

    @override_settings(DEBUG=False)
    def test_admin_booking_edit_validates_stale_changes(self):
        booking = self.booking("BHC-ADMIN-EDIT")
        booking.status = "RECEIVED"
        booking.confirmed_visit_at = None
        booking.save(update_fields=["status", "confirmed_visit_at"])
        item = booking.items.create(label="기존 대상")
        url = reverse("admin_manage_booking", args=[booking.receipt_no])
        detail = self.client.get(url).json()
        self.assertTrue(detail["canEdit"])
        payload = {
            "version": detail["version"], "customerName": "변경 고객", "customerPhone": "010-1111-2222",
            "visitAddress": "변경 주소", "preferredVisitAt": "2026-12-11T15:00",
            "items": [{"recordId": str(item.pk), "serviceCode": None, "label": "변경 대상", "modelName": "TEST"}],
        }

        def save(data):
            return self.client.post(url, {"booking": json.dumps(data)})

        self.assertEqual(save(payload).status_code, 400)
        payload["addressSelectionToken"] = signing.dumps(payload["visitAddress"], salt=ADDRESS_SELECTION_SALT)
        self.assertEqual(save({**payload, "items": [dict(payload["items"][0], recordId="999999")]}).status_code, 409)
        response = save(payload)
        self.assertEqual(response.status_code, 200)
        booking.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(booking.visit_address, "변경 주소")
        self.assertEqual(item.label, "변경 대상")
        self.assertEqual(booking.bookingstatushistory_set.count(), 0)
        self.assertEqual(save(payload).status_code, 409)
        for status in ("CONFIRMED", "ASSIGNED", "COMPLETED", "CANCELLED"):
            with self.subTest(status=status):
                booking.status = status
                booking.confirmed_visit_at = self.visit
                booking.save(update_fields=["status", "confirmed_visit_at"])
                BookingVisitLocation.objects.create(booking=booking, latitude="37.55", longitude="126.98")
                detail = self.client.get(url).json()
                self.assertTrue(detail["canEdit"])
                address = f"수정 주소 {status}"
                token = signing.dumps(address, salt=ADDRESS_SELECTION_SALT)
                response = save({**payload, "version": detail["version"], "visitAddress": address,
                                 "addressSelectionToken": token})
                self.assertEqual(response.status_code, 200)
                booking.refresh_from_db()
                self.assertEqual(booking.status, status)
                self.assertEqual(booking.confirmed_visit_at, self.visit)
                self.assertEqual(booking.visit_address, f"수정 주소 {status}")
                self.assertFalse(BookingVisitLocation.objects.filter(booking=booking).exists())

    @override_settings(DEBUG=False)
    def test_worker_selector_disabled_outside_debug(self):
        self.assertEqual(self.client.post("/api/worker/technicians").status_code, 403)

    @override_settings(DEBUG=True)
    def test_worker_schedule_permissions_sequence_and_retry(self):
        leader = Technician.objects.create(account=self.worker, display_name="대표")
        member = Technician.objects.create(account=self.manager, display_name="동료")
        day = DispatchDay.objects.create(visit_date=self.visit.date(), revision=1)
        group = DispatchDayTeam.objects.create(day=day, team=self.team)
        group.members.add(member, leader)
        first = self.booking("visit-first")
        second = self.booking("visit-second")
        self.assign(second, self.team, 2)
        self.assign(first, self.team, 1)
        self.booking("unassigned")
        fields = {"technician": leader.pk, "date": str(day.visit_date)}
        schedule = "/api/worker/schedule"
        rows = self.client.post(schedule, fields).json()["visits"]
        self.assertEqual([r["receiptNo"] for r in rows], ["visit-first", "visit-second"])
        self.assertEqual(self.client.post(schedule, {**fields, "technician": 999999}).json()["visits"], [])
        self.assertEqual(self.client.post(schedule, {**fields, "date": "2026-12-11"}).json()["visits"], [])
        self.assertIsNone(self.client.post(schedule, {**fields, "technician": member.pk}).json()["visits"][0]["next"])
        payload = {**fields, "receipt": first.receipt_no, "team": self.team.pk, "version": rows[0]["version"]}

        def advance(status, **changes):
            return self.client.post("/api/worker/status", {**payload, "status": status, **changes})

        self.assertEqual(advance("COMPLETED").status_code, 409)
        self.assertEqual(advance("EN_ROUTE", technician=member.pk).status_code, 403)
        self.assertEqual(advance("EN_ROUTE", technician=999999).status_code, 404)
        self.assertEqual(advance("EN_ROUTE", team=999999).status_code, 404)
        self.assertEqual(advance("EN_ROUTE", version="stale").status_code, 409)
        self.assertEqual(self.client.post("/api/worker/photo", {**payload, "photo": 1, "technician": 999999}).status_code, 404)
        BookingItem.objects.create(booking=first, service=Service.objects.get(code="AC_WALL"))
        payload["version"] = self.client.post(schedule, fields).json()["visits"][0]["version"]
        for status in ("EN_ROUTE", "ARRIVED", "IN_PROGRESS", "COMPLETED"):
            if status == "IN_PROGRESS":
                self.assertEqual(advance(status).status_code, 409)
                Quote.objects.create(booking=first, amount=70000, confirmed_by=self.manager, confirmed_at=self.visit)
            if status == "COMPLETED":
                payload["revision"] = 0
                self.assertEqual(advance(status).status_code, 409)
                report = first.job_report
                report.notes = "정상 작업"
                report.save()
                target = report.targets.get()
                target.outcome = "DONE"
                for check in target.checklist:
                    check["checked"] = True
                target.save()
                for stage in ("BEFORE", "AFTER"):
                    JobPhoto.objects.create(report=report, target=target, stage=stage, storage_key=stage,
                                            content_type="image/png", file_size_bytes=1, created_at=self.visit)
            result = advance(status)
            self.assertEqual(result.status_code, 200, result.content)
            self.assertEqual(result.json()["status"], status)
            self.assertEqual(advance(status).status_code, 200)
            self.assertEqual(first.bookingstatushistory_set.filter(new_status=status).count(), 1)
            payload["version"] = result.json()["version"]
        self.assertEqual(advance("IN_PROGRESS").status_code, 409)
        self.assertEqual(self.client.post(schedule, fields).json()["visits"][0]["status"], "COMPLETED")
        locked = self.client.post("/api/admin/orders/teams", {
            "date": fields["date"], "revision": 1, "teams": [{"id": self.team.code, "members": [str(member.pk)]}],
        }, content_type="application/json")
        self.assertEqual(locked.status_code, 409)
        self.assign(second)
        self.assertEqual(advance("EN_ROUTE", receipt=second.receipt_no).status_code, 404)
        self.assertEqual(len(self.client.post(schedule, fields).json()["visits"]), 1)

    @override_settings(TMAP_REST_APP_KEY="test")
    @patch("operations.tmap.urlopen")
    def test_signed_search_coordinates_follow_booking(self, fetch):
        fetch.return_value = BytesIO(json.dumps({"coordinateInfo": {"coordinate": [{
            "city_do": "서울", "newRoadName": "세종대로", "newBuildingIndex": "110",
            "newLat": "37.566317", "newLon": "126.977829",
        }]}}).encode())
        result = self.client.post("/api/bookings/address-search", {"query": "서울 세종대로 110"},
                                  content_type="application/json").json()["results"][0]
        payload = {"customerName": "테스트", "customerPhone": "01000000000", "visitAddress": result["address"],
                   "addressSelectionToken": result["selectionToken"], "preferredVisitAt": self.visit.isoformat(),
                   "items": [{"serviceCode": "AC_WALL"}], "coordinates": [1, 1]}
        for _ in range(2):
            response = self.client.post("/api/bookings", {"booking": json.dumps(payload)},
                                        headers={"Idempotency-Key": "worker-test"})
            self.assertEqual(response.status_code, 200)
        booking = Booking.objects.get(receipt_no=response.json()["receiptNo"])
        self.assertEqual(float(booking.visit_location.latitude), 37.566317)
        self.assertEqual(float(booking.visit_location.longitude), 126.977829)

    @override_settings(DEBUG=False)
    def test_remote_admin_access_without_login(self):
        remote = {"REMOTE_ADDR": "192.0.2.1"}
        for url in (
            reverse("admin_bookings"),
            reverse("admin_technicians"),
            f"{reverse('admin_orders')}?date=2026-12-10",
        ):
            with self.subTest(url=url):
                response = self.client.get(url, **remote)
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(self.client.get(reverse("admin_bookings"), **remote).json()["canAdd"])
        self.assertTrue(self.client.get(reverse("admin_technicians"), **remote).json()["canDelete"])
        self.assertTrue(self.client.get(reverse("admin_orders") + "?date=2026-12-10", **remote).json()["canDispatch"])
        self.assertEqual(self.client.post(
            reverse("admin_add_technician"), {}, content_type="application/json", **remote,
        ).status_code, 400)

    def test_order_history_reads_confirmed_visit_data_for_selected_day(self):
        booking = self.booking("TEST-A")
        other = self.booking("TEST-B")
        other.confirmed_visit_at = self.visit.replace(day=11)
        other.save(update_fields=["confirmed_visit_at"])
        excluded = self.booking("TEST-C")
        self.assign(excluded, self.team, 2)
        excluded.status = "COMPLETED"
        excluded.save(update_fields=["status"])
        BookingItem.objects.create(booking=booking, service=Service.objects.get(code="AC_WALL"))
        BookingItem.objects.create(booking=booking, label="고객 입력", model_name="TEST-1")
        Quote.objects.create(booking=booking, amount=50000, confirmed_by=self.manager, confirmed_at=self.visit)
        BookingVisitLocation.objects.create(booking=booking, latitude="37.759900", longitude="126.780000")
        self.assign(booking, self.team, 1)
        self.client.force_login(self.manager)

        response = self.client.get("/api/admin/orders", {"date": "2026-12-10"})
        self.assertEqual(response.status_code, 200)
        order, = response.json()["orders"]
        self.assertEqual(order["id"], "TEST-A")
        self.assertEqual(order["assignedTeamId"], "A")
        self.assertEqual(order["sequence"], 1)
        self.assertEqual(order["time"], "10:00")
        self.assertEqual(order["price"], 50000)
        self.assertEqual(order["qty"], 2)
        self.assertEqual(order["items"][1]["model"], "TEST-1")
        self.assertEqual(order["coordinates"], [37.7599, 126.78])
        self.assertEqual(response.json()["reservedStops"], {"A": [2]})
        self.assertEqual(self.client.get("/api/admin/orders", {"date": "2026-02-30"}).status_code, 400)

    def post_dispatch(self, *changes, client=None, **headers):
        return (client or self.client).post(
            "/api/admin/orders/dispatch", {"date": self.visit.date().isoformat(), "assignments": list(changes)},
            content_type="application/json", **headers,
        )

    def test_dispatch_swaps_stops_and_retries_without_duplicate_history(self):
        first = self.booking("TEST-A")
        second = self.booking("TEST-B")
        self.assign(first, self.team, 1)
        self.assign(second, self.team, 2)
        self.client.force_login(self.manager)
        swap = [
            {"receipt": first.receipt_no, "team": "A", "sequence": 2, "previousTeam": "A", "previousSequence": 1},
            {"receipt": second.receipt_no, "team": "A", "sequence": 1, "previousTeam": "A", "previousSequence": 2},
        ]
        self.assertEqual(self.post_dispatch(*swap).status_code, 200)
        self.assertEqual(self.post_dispatch(*swap).status_code, 200)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.assignment.stop_number, second.assignment.stop_number), (2, 1))
        self.assertEqual(list(first.assignment_history.order_by("id").values_list(
            "previous_stop_number", "new_stop_number",
        )), [(None, 1), (1, 2)])
        self.assertEqual(second.assignment_history.count(), 2)

    def test_dispatch_rejects_conflicts_without_partial_changes(self):
        first = self.booking("TEST-A")
        second = self.booking("TEST-B")
        self.assign(first, self.team, 1)
        self.assign(second, self.team, 2)
        third = self.booking("TEST-C")
        self.client.force_login(self.manager)
        move = {"receipt": first.receipt_no, "team": "B", "sequence": 1, "previousTeam": "A", "previousSequence": 1}
        conflict = {"receipt": third.receipt_no, "team": "A", "sequence": 2, "previousTeam": "", "previousSequence": None}
        self.assertEqual(self.post_dispatch(move, conflict).status_code, 409)
        self.assertEqual(self.post_dispatch({**move, "previousSequence": 9}).status_code, 409)
        self.assertEqual(self.post_dispatch(move, move).status_code, 400)
        first.refresh_from_db()
        self.assertEqual(first.assignment.route.team, self.team)
        self.assertEqual(first.assignment.stop_number, 1)
        self.assertEqual(first.assignment_history.count(), 1)
        self.assertFalse(third.assignment_history.exists())

    @override_settings(DEBUG=True)
    def test_local_dispatch_bulk_uses_csrf_and_records_audit_actor(self):
        first = self.booking("TEST-A")
        second = self.booking("TEST-B")
        self.assign(first, self.team, 1)
        changes = [
            {"receipt": first.receipt_no, "team": "A", "previousTeam": "A", "previousSequence": 1},
            {"receipt": second.receipt_no, "team": "A", "previousTeam": "", "previousSequence": None},
        ]
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.post_dispatch(*changes, client=client).status_code, 403)
        token = client.get("/").cookies["csrftoken"].value
        self.assertEqual(self.post_dispatch(*changes, client=client, HTTP_X_CSRFTOKEN=token).status_code, 200)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.assignment.stop_number, 1)
        self.assertEqual(first.assignment_history.count(), 1)
        self.assertEqual(second.status, "ASSIGNED")
        self.assertEqual(second.assignment.route.team, self.team)
        self.assertEqual(second.assignment.stop_number, 2)
        actor = second.assignment_history.get().changed_by
        self.assertFalse(actor.is_active)
        self.assertFalse(actor.has_usable_password())

    def test_dispatch_move_recalculates_both_teams_preserving_completed_stop(self):
        completed = self.booking("TEST-DONE")
        moved = self.booking("TEST-MOVE")
        remaining = self.booking("TEST-KEEP")
        existing = self.booking("TEST-DEST")
        team_b = DispatchTeam.objects.get(code="B")
        self.assign(completed, self.team, 1)
        completed.status = "COMPLETED"
        completed.save(update_fields=["status"])
        self.assign(moved, self.team, 2)
        self.assign(remaining, self.team, 4)
        self.assign(existing, team_b, 3)
        self.client.force_login(self.manager)
        change = {"receipt": moved.receipt_no, "team": "B", "previousTeam": "A", "previousSequence": 2}
        self.assertEqual(self.post_dispatch(change).status_code, 200)
        self.assertEqual(self.post_dispatch(change).status_code, 200)
        for booking, team, stop, history_count in (
            (completed, self.team, 1, 1), (remaining, self.team, 2, 2),
            (existing, team_b, 1, 2), (moved, team_b, 2, 2),
        ):
            booking.refresh_from_db()
            self.assertEqual(booking.assignment.route.team, team)
            self.assertEqual(booking.assignment.stop_number, stop)
            self.assertEqual(booking.assignment_history.count(), history_count)

    def save_roster(self, day, revision, teams, new_technicians=None):
        return self.client.post("/api/admin/orders/teams", {
            "date": day, "revision": revision, "teams": teams, "newTechnicians": new_technicians or {},
        }, content_type="application/json")

    def test_daily_roster_is_date_specific_and_controls_dispatch_destinations(self):
        technician = Technician.objects.create(account=self.worker, display_name="김기사")
        self.client.force_login(self.manager)
        booking = self.booking("TEST-ROSTER")
        day = self.visit.date().isoformat()
        destination = "D-0123456789abcdef"
        teams = [{"id": destination, "newName": "지원팀", "members": [str(technician.pk)]}]
        self.assertEqual(self.save_roster(day, 0, teams).json(), {"revision": 1})
        self.assertEqual(self.save_roster(day, 0, teams).json(), {"revision": 1})
        self.assertEqual(self.save_roster(day, 0, []).status_code, 409)
        self.assertEqual(DispatchDay.objects.get(visit_date=day).teams.count(), 1)

        response = self.client.get("/api/admin/orders", {"date": day}).json()
        self.assertEqual([(team["name"], team["members"]) for team in response["teams"]], [("지원팀", ["김기사"])])
        next_day = self.client.get("/api/admin/orders", {"date": "2026-12-11"}).json()
        self.assertEqual([team["id"] for team in next_day["teams"]], ["A", "B", "C"])
        self.assertIn(destination, [team["id"] for team in next_day["roster"]["teams"]])

        change = {"receipt": booking.receipt_no, "team": "A", "previousTeam": "", "previousSequence": None}
        self.assertEqual(self.post_dispatch(change).status_code, 409)
        self.assertEqual(self.post_dispatch({**change, "team": destination}).status_code, 200)
        self.assertEqual(self.save_roster(day, 1, []).status_code, 409)
        self.assertEqual(DispatchDay.objects.get(visit_date=day).revision, 1)

    def test_daily_roster_rejects_duplicate_member_and_supports_empty_day(self):
        technician = Technician.objects.create(account=self.worker, display_name="김기사")
        self.client.force_login(self.manager)
        day = self.visit.date().isoformat()
        teams = [{"id": code, "members": [str(technician.pk)]} for code in ("A", "B")]
        self.assertEqual(self.save_roster(day, 0, teams).status_code, 409)
        self.assertFalse(DispatchDay.objects.filter(visit_date=day).exists())
        self.assertEqual(self.save_roster(day, 0, []).status_code, 200)
        self.assertEqual(self.client.get("/api/admin/orders", {"date": day}).json()["teams"], [])

    def test_daily_roster_registers_members_without_login_access(self):
        self.client.force_login(self.manager)
        day = self.visit.date().isoformat()
        new_member = "N-0123456789abcdef"
        teams = [{"id": "A", "members": [new_member]}]
        for _ in range(2):
            self.assertEqual(self.save_roster(day, 0, teams, {new_member: "박기사"}).json(), {"revision": 1})
        member = Technician.objects.get(display_name="박기사")
        self.assertFalse(member.account.is_active)
        self.assertFalse(member.account.has_usable_password())
        self.assertEqual(list(DispatchDay.objects.get(visit_date=day).teams.get().members.all()), [member])

    def test_manual_assignment_retries_and_team_changes(self):
        booking = self.booking("TEST-A")
        self.assertIsNone(self.assign(booking, self.team).stop_number)
        self.assertEqual(self.assign(booking, self.team, 1).stop_number, 1)
        self.assertEqual(self.assign(booking, self.team).stop_number, 1)

        team_b = DispatchTeam.objects.get(code="B")
        self.assertIsNone(self.assign(booking, team_b).stop_number)
        self.assertIsNone(self.assign(booking))
        self.assertIsNone(self.assign(booking))
        booking.refresh_from_db()
        self.assertEqual(booking.status, "CONFIRMED")
        self.assertFalse(hasattr(booking, "assignment"))
        self.assertEqual(
            list(booking.assignment_history.values_list(
                "previous_route__team__code", "new_route__team__code", "new_stop_number",
            )),
            [(None, "A", None), ("A", "A", 1), ("A", "B", None), ("B", None, None)],
        )
        self.assertEqual(booking.bookingstatushistory_set.count(), 2)

    def test_duplicate_stop_and_unpermitted_assignment_leave_no_partial_changes(self):
        first = self.booking("TEST-A")
        second = self.booking("TEST-B")
        third = self.booking("TEST-C")
        with self.assertRaises(PermissionDenied):
            assign_booking_team(booking_id=first.pk, actor=self.worker, team_id=self.team.pk)
        self.assign(first, self.team, 1)
        with self.assertRaises(IntegrityError):
            self.assign(second, self.team, 1)
        self.assertFalse(second.assignment_history.exists())
        second.refresh_from_db()
        self.assertEqual(second.status, "CONFIRMED")
        self.assertEqual(self.assign(second, self.team).route, self.assign(third, self.team).route)

    def test_operations_storage_round_trip(self):
        booking = self.booking("TEST-A")
        service = Service.objects.get(code="AC_WALL")
        technician = Technician.objects.create(account=self.worker, display_name="테스트 기사")
        TechnicianService.objects.create(technician=technician, service=service)
        TeamMembership.objects.create(team=self.team, technician=technician, starts_on=self.visit.date())
        BookingVisitLocation.objects.create(booking=booking, latitude="37.759900", longitude="126.780000")
        product = ProductModel.objects.create(service=service, manufacturer="테스트", model_name="TEST-1")
        ProductManual.objects.create(product_model=product, title="작업 순서", instructions="테스트")
        Quote.objects.create(booking=booking, amount=50000, confirmed_by=self.manager, confirmed_at=self.visit)
        report = JobReport.objects.create(booking=booking, technician=technician, started_at=self.visit)
        item = ChecklistItem.objects.get(code="pre_inspection")
        self.assertEqual(ChecklistItem.objects.count(), 4)
        JobChecklistEntry.objects.create(report=report, item=item, checked_at=self.visit)
        JobPhoto.objects.create(
            report=report, stage="BEFORE", storage_key="private/before.png",
            content_type="image/png", file_size_bytes=100, created_at=self.visit,
        )
        work_case = WorkCase.objects.create(
            report=report, service=service, title="테스트 사례",
            before_image_key="gallery/before.png", after_image_key="gallery/after.png",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkCase.objects.filter(pk=work_case.pk).update(published_at=self.visit)
        WorkCase.objects.filter(pk=work_case.pk).update(
            approved_by=self.manager, approved_at=self.visit, published_at=self.visit,
        )
        payment = Payment.objects.create(
            booking=booking, method="CARD", amount=50000, paid_at=self.visit, recorded_by=self.manager,
        )
        PaymentRefund.objects.create(payment=payment, recorded_by=self.manager, refunded_at=self.visit)
        consultation = Consultation.objects.create(
            booking=booking, notes="테스트 상담", recorded_by=self.manager, created_at=self.visit,
        )
        recording = ConsultationRecording.objects.create(
            consultation=consultation, storage_key="private/audio.wav",
            content_type="audio/wav", file_size_bytes=100, uploaded_at=self.visit,
        )
        ConsultationAnalysis.objects.create(recording=recording, summary="테스트 요약")
        StaffPreference.objects.create(account=self.worker, status_notifications=True)

        saved = Booking.objects.get(pk=booking.pk)
        self.assertEqual(saved.quote.amount, 50000)
        self.assertEqual(saved.job_report.technician.memberships.get().team, self.team)
        self.assertEqual(saved.job_report.checklist_entries.get().item, item)
        self.assertEqual(saved.job_report.photos.get().stage, "BEFORE")
        self.assertEqual(saved.job_report.work_case.approved_by, self.manager)
        self.assertEqual(saved.payment.refund.recorded_by, self.manager)
        self.assertEqual(saved.consultation_set.get().recordings.get().analysis.summary, "테스트 요약")
        self.assertEqual(product.manuals.get().title, "작업 순서")
        self.assertTrue(self.worker.staffpreference.status_notifications)
