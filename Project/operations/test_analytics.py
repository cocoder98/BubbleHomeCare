from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from bookings.models import Booking, Service
from .models import BillingEntry, JobReport, Payment, PaymentRefund, Quote, Technician


@override_settings(DEBUG=True)
class AnalyticsTests(TestCase):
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

    def sales(self, start="2026-11-30", end="2026-12-01", period="day", page=1):
        return self.client.get("/api/admin/revenue", {"start": start, "end": end, "period": period, "page": page})

    def test_seoul_month_boundary_split_payments_and_refund(self):
        self.entry("QUOTE", 150, self.when, {"products": [{"price": 50}, {"price": 100}]})
        first = self.entry("PAY", 101, self.when)
        after = self.when + timedelta(seconds=1)
        self.entry("PAY", 49, after, method="TRANSFER")
        self.entry("REFUND", 20, after, {"payment": str(first.pk), "reason": "내부 환불 메모"})
        tech = Technician.objects.create(display_name="담당자", account=self.actor)
        JobReport.objects.create(booking=self.booking, technician=tech, started_at=self.when)
        data = self.sales(period="month").json()
        self.assertEqual(data["periods"]["2026-11"]["net"], 101)
        self.assertEqual(data["periods"]["2026-12"]["net"], 29)
        self.assertEqual(data["total"], {"paid":150, "refunded":20, "net":130, "payments":2, "refunds":1})
        self.assertEqual(data["workers"][f"담당자 · #{tech.pk}"]["net"], 130)
        self.assertEqual(data["methods"]["CARD"]["net"], 81)
        for group in ("methods", "services", "workers", "periods"):
            for field in ("paid", "refunded", "net"):
                self.assertEqual(sum(row[field] for row in data[group].values()), data["total"][field])
        self.assertEqual(len(data["transactions"]), 3)
        self.assertNotIn("내부 환불 메모", str(data))
        self.assertNotIn("01012345678", str(data))

    def test_legacy_refund_only_day_and_no_duplicate_debt(self):
        payment = Payment.objects.create(booking=self.booking, recorded_by=self.actor, paid_at=self.when,
                                         method="CARD", amount=150)
        PaymentRefund.objects.create(payment=payment, recorded_by=self.actor, refunded_at=self.when+timedelta(days=1))
        data = self.sales(start="2026-12-01").json()
        self.assertEqual(data["total"]["net"], -150)
        self.assertEqual(data["services"]["품목별 금액 미확인"]["net"], -150)
        self.assertEqual(self.client.get("/api/admin/dashboard").json()["balances"]["amount"], 0)

    def test_dashboard_visit_date_is_local_and_balance_is_all_time(self):
        self.entry("PAY", 100, self.when)
        with patch("operations.analytics.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 11, 30, 23, 59, 59)
            data = self.client.get("/api/admin/dashboard").json()
        self.assertEqual(data["visits"][0]["receipt"], "ANALYTICS")
        self.assertEqual(data["balances"]["amount"], 50)
        self.assertEqual(data["sales"]["net"], 100)
        self.assertEqual(len(data["week"]), 7)
        self.assertNotIn("비공개 상세 주소", str(data))
        self.booking.status = "CANCELLED"
        self.booking.save()
        self.assertEqual(self.client.get("/api/admin/dashboard").json()["balances"]["amount"], 0)

    def test_pagination_and_empty_dates(self):
        for n in range(21):
            self.entry("PAY", 1, self.when-timedelta(seconds=n))
        data = self.sales(page=2).json()
        self.assertEqual(data["total"]["net"], 21)
        self.assertEqual(len(data["transactions"]), 1)
        self.assertEqual(data["periods"]["2026-12-01"]["net"], 0)
        self.assertEqual(self.sales(start="2026-12-01").json()["transactions"], [])

    def test_invalid_filters(self):
        for options in ({"start":"invalid"}, {"start":"2026-12-02"}, {"start":"2020-01-01"},
                        {"period":"hour"}, {"page":0}):
            self.assertEqual(self.sales(**options).status_code, 400)

    @override_settings(DEBUG=False)
    def test_statistics_not_public_outside_development(self):
        for endpoint in ("dashboard", "revenue"):
            self.assertEqual(self.client.get("/api/admin/"+endpoint).status_code, 403)
