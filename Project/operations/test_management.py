from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from bookings.models import Booking, Service
from .models import BillingEntry, JobReport, Quote, Technician, TechnicianSettlement


@override_settings(DEBUG=True)
class ManagementTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_user(username="analytics")
        self.when = datetime(2026, 11, 30, 14, 59, 59)
        self.booking = Booking.objects.create(
            receipt_no="ANALYTICS", customer_name="시험", customer_phone="01012345678",
            visit_address="비공개 상세 주소", preferred_visit_at=self.when, confirmed_visit_at=self.when,
            status="COMPLETED", created_at=self.when, idempotency_key="analytics", request_fingerprint="a"*64,
        )
        self.booking.items.create(service=Service.objects.get(code="AC_WALL"))
        self.booking.items.create(service=Service.objects.get(code="WASHING_MACHINE"))
        Quote.objects.create(booking=self.booking, confirmed_by=self.actor, amount=150, confirmed_at=self.when)

    def entry(self, kind, amount, at, details=None, method="CARD"):
        return BillingEntry.objects.create(
            booking=self.booking, actor=self.actor, actor_label="테스트", method=method, amount=amount, kind=kind,
            created_at=at, details=details or {}, request_key=f"item-{BillingEntry.objects.count()}", fingerprint="a"*64,
        )

    customers = "/api/admin/customers"
    settlements = "/api/admin/settlements"

    def post(self, path, **body):
        return self.client.post(path, body, content_type="application/json")

    def test_customer_identity_history_and_private_note(self):
        self.entry("PAY", 50, self.when)
        for i, (name, phone, status) in enumerate([
            ("시험", "01012345678", "PARTIAL"), ("시험", "01012345678", "CANCELLED"),
            ("가족", "01012345678", "COMPLETED"), ("시험", "01012345679", "COMPLETED"),
        ]):
            Booking.objects.create(receipt_no=str(i), customer_name=name, customer_phone=phone,
                                   visit_address="테스트", preferred_visit_at=self.when, status=status,
                                   created_at=self.when, idempotency_key=str(i), request_fingerprint="a"*64)
        self.assertEqual(self.client.get(self.customers).json()["count"], 3)
        result = self.client.get(self.customers, {"returning": 1, "q": "analytics"}).json()
        row, = result["rows"]
        self.assertEqual((row["count"], row["visits"], row["net"], row["due"]), (3, 2, 50, 100))
        body = dict(id=row["id"], receipt="ANALYTICS", revision=0, note="관리자 전용")
        self.assertEqual(self.post(self.customers, **body).status_code, 200)
        self.assertEqual(self.post(self.customers, **body).status_code, 409)
        result = self.client.get(self.customers, {"id": row["id"]}).json()
        self.assertEqual(result["detail"]["note"], body["note"])
        self.assertEqual(len(result["detail"]["history"]), 3)
        self.assertNotIn(body["note"], str(result["rows"]))

    def settlement_data(self):
        tech = Technician.objects.create(display_name="기사", account=self.actor)
        end = self.when + timedelta(seconds=1)
        JobReport.objects.create(booking=self.booking, technician=tech, started_at=self.when, completed_at=end)
        first = self.entry("PAY", 50, self.when)
        self.entry("PAY", 100, end)
        self.entry("REFUND", 21, end, {"payment": str(first.pk), "reason": "환불"})
        return dict(id=tech.pk, month="2026-12", revision=0, net=79, action="draft",
                    adjustment=5, rate=30, reason="추가 수당")

    def test_month_boundary_and_settlement_locks(self):
        body = self.settlement_data()
        row, = self.client.get(self.settlements, {"month": "2026-12"}).json()["rows"]
        self.assertEqual((row["completed"], row["net"]), (1, 79))
        for invalid in [dict(reason=""), dict(rate=101), dict(rate=True), dict(action="pay"), dict(net=80)]:
            self.assertIn(self.post(self.settlements, **(body | invalid)).status_code, [400, 409])
        for revision, action in enumerate(["draft", "confirm", "pay"]):
            body.update(revision=revision, action=action)
            self.assertEqual(self.post(self.settlements, **body).json()["amount"], 28)
            self.assertEqual(self.post(self.settlements, **body).status_code, 409)
        self.assertTrue(TechnicianSettlement.objects.get().paid_at)
        body.update(revision=3, action="draft")
        self.assertEqual(self.post(self.settlements, **body).status_code, 409)

    def test_late_refund_preserves_confirmation(self):
        body = self.settlement_data()
        body.update(action="confirm")
        self.assertEqual(self.post(self.settlements, **body).status_code, 200)
        self.entry("REFUND", 5, self.when + timedelta(days=1), {"payment": "1", "reason": "환불"})
        body.update(action="pay", revision=1, net=74)
        self.assertEqual(self.post(self.settlements, **body).status_code, 409)
        record = TechnicianSettlement.objects.get()
        self.assertEqual(record.net, 79)
        self.assertIsNone(record.paid_at)

    @override_settings(DEBUG=False)
    def test_no_production_access(self):
        for path in [self.customers, self.settlements]:
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.post(path).status_code, 403)
