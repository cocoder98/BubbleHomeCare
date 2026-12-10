from datetime import datetime

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import TestCase

from bookings.models import Booking, Service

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
