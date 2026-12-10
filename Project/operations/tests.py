from datetime import datetime

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings

from bookings.models import Booking, BookingItem, Service

from .dispatch import assign_booking_team
from .models import (
    BookingVisitLocation,
    ChecklistItem,
    Consultation,
    ConsultationAnalysis,
    ConsultationRecording,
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

    @override_settings(DEBUG=True)
    def test_local_development_order_history_opens_without_login(self):
        url = "/api/admin/orders?date=2026-12-10"
        self.assertEqual(self.client.get(url, REMOTE_ADDR="127.0.0.1").status_code, 200)
        self.assertEqual(self.client.get(url, REMOTE_ADDR="192.0.2.1").status_code, 401)

    @override_settings(DEBUG=False)
    def test_order_history_requires_booking_view_permission(self):
        url = "/api/admin/orders?date=2026-12-10"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.worker.user_permissions.add(Permission.objects.get(
            content_type__app_label="bookings", codename="view_booking",
        ))
        response = self.client.get(url)
        self.assertEqual(response.json()["orders"], [])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.post(url).status_code, 405)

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

    @override_settings(DEBUG=False)
    def test_order_view_permission_does_not_grant_dispatch_permission(self):
        self.worker.user_permissions.add(Permission.objects.get(
            content_type__app_label="bookings", codename="view_booking",
        ))
        self.client.force_login(self.worker)
        self.assertFalse(self.client.get("/api/admin/orders", {"date": "2026-12-10"}).json()["canDispatch"])
        self.assertEqual(self.post_dispatch(
            {"receipt": "TEST-A", "team": "A", "previousTeam": "", "previousSequence": None},
        ).status_code, 403)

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
