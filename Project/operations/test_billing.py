from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from bookings.models import Booking, Service
from .models import BillingEntry, Payment, Quote


@override_settings(DEBUG=True)
class BillingTests(TestCase):
    def setUp(self):
        self.visit = datetime(2026, 12, 18, 10)
        self.booking = Booking.objects.create(
            receipt_no="bill-1", customer_name="가상 결제", customer_phone="01000000000",
            visit_address="테스트", preferred_visit_at=self.visit, confirmed_visit_at=self.visit,
            status="COMPLETED", created_at=self.visit, idempotency_key="bill", request_fingerprint="b" * 64,
        )
        self.booking.items.create(service=Service.objects.get(code="AC_WALL"))
        self.booking.items.create(service=Service.objects.get(code="WASHING_MACHINE"), label="드럼 세탁기")
        self.url = "/api/admin/billing"

    def get_bill(self):
        return self.client.get(self.url, {"q": "가상"}).json()["bookings"][0]

    def submit(self, kind, key, expected=200, **values):
        payload = {"receipt": "bill-1", "version": self.get_bill()["version"], "kind": kind, "key": key, **values}
        response = self.client.post(self.url, payload, content_type="application/json")
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_quoted_prices_and_revisions(self):
        before = self.get_bill()
        self.assertEqual([p["price"] for p in before["lines"]], [70000, 100000])
        self.submit("QUOTE", "quote-001", 400, prices=[70000, 100000], extra=3000)
        self.submit("QUOTE", "quote-001", 400, prices=[True, 100000])
        self.submit("QUOTE", "quote-001", 400, prices=[70000, 100000], discount=190000, discountReason="할인")
        result = self.submit("QUOTE", "quote-001", prices=[70000, 100000], extra=20000, extraReason="오염",
                             discount=10000, discountReason="다량")
        self.assertEqual(result["total"], 180000)
        self.submit("QUOTE", "quote-002", 409, prices=[70000, 90000], version=before["version"])
        result = self.submit("QUOTE", "quote-002", prices=[70000, 90000])
        self.assertEqual([e["amount"] for e in result["history"]], [180000, 160000])
        self.assertEqual(Quote.objects.get().amount, 160000)

    def test_payment_replay_balance_and_partial_refund(self):
        self.submit("PAY", "payment-1", 409, amount=100, method="CARD")
        quote = self.submit("QUOTE", "quote-001", prices=[70000, 100000])
        values = dict(amount=70000, method="CASH", version=quote["version"])
        for _ in range(2):
            first = self.submit("PAY", "payment-1", **values)
            self.assertEqual(first["due"], 100000)
        self.submit("PAY", "payment-1", 409, amount=1000, method="CASH")
        self.submit("PAY", "payment-2", 409, **values)
        self.submit("QUOTE", "quote-002", 409, prices=[70000, 80000])
        self.submit("PAY", "payment-2", 409, amount=100001, method="TRANSFER")
        paid = self.submit("PAY", "payment-2", amount=100000, method="TRANSFER")
        self.assertEqual(paid["state"], "결제 완료")
        payment = paid["history"][-1]["id"]
        self.submit("REFUND", "refund-01", 400, payment=payment, amount=20000)
        refund = self.submit("REFUND", "refund-01", payment=payment, amount=20000, reason="조정")
        self.assertEqual((refund["net"], refund["due"], refund["state"]), (150000, 0, "부분 환불"))
        self.submit("REFUND", "refund-02", 409, payment=payment, amount=80001, reason="초과")
        self.assertEqual(BillingEntry.objects.count(), 4)

    def test_existing_payment_and_full_refund(self):
        actor = get_user_model().objects.create_user(username="existing")
        Quote.objects.create(booking=self.booking, amount=70000, confirmed_at=self.visit, confirmed_by=actor)
        Payment.objects.create(booking=self.booking, method="CARD", amount=70000, paid_at=self.visit, recorded_by=actor)
        self.assertEqual(self.get_bill()["state"], "결제 완료")
        refund = self.submit("REFUND", "refund-01", payment="legacy", amount=70000, reason="취소")
        self.assertEqual(refund["state"], "전액 환불")
        self.assertEqual(refund["due"], 0)

    @override_settings(DEBUG=False)
    def test_demo_admin_disabled_in_production(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
