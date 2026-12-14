import json
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Booking, BookingItem, BookingItemPhoto, BookingStatusHistory, Service


class BookingTests(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(TemporaryDirectory())
        self.photos = Path(directory)
        stack.enter_context(override_settings(BOOKING_PHOTO_DIR=self.photos))
        self.payload = {
            "customerName": "예약 고객",
            "customerPhone": "010-1234-5678",
            "visitAddress": "테스트 주소",
            "preferredVisitAt": "2026-12-10T10:30:00",
            "items": [{"serviceCode": "AC_WALL", "quantity": 2}],
        }

    def book(self, key="booking-test", photo=None, part="photos.AC_WALL"):
        booking = SimpleUploadedFile(
            "blob", json.dumps(self.payload).encode(), content_type="application/json"
        )
        upload = {"booking": booking}
        if photo is not None:
            upload[part] = SimpleUploadedFile("test.png", photo, content_type="image/png")
        return self.client.post("/api/bookings", upload, headers={"Idempotency-Key": key})

    def lookup(self, receipt, phone, address="192.0.2.1"):
        return self.client.post(
            "/api/bookings/lookup",
            {"receiptNo": receipt, "customerPhone": phone},
            content_type="application/json",
            REMOTE_ADDR=address,
        )

    def customer_list(self, **changes):
        identity = {key: self.payload[key] for key in ("customerName", "customerPhone")}
        return self.client.post("/api/bookings/list", {**identity, **changes}, content_type="application/json")

    @override_settings(BOOKING_LOOKUP_MAX_PER_MINUTE=100)
    def test_customer_directory_edit_and_cancel(self):
        number = self.book(photo=self.png()).json()["receiptNo"]
        self.book("second")
        self.assertEqual(self.customer_list(customerName="다른 고객").status_code, 404)
        self.assertEqual(self.customer_list(customerPhone="01011112222").status_code, 404)
        rows = self.customer_list().json()["bookings"]
        self.assertEqual(len(rows), 2)
        row = next(entry for entry in rows if entry["receiptNo"] == number)
        self.assertNotIn("customerPhone", row)
        self.assertNotIn("photoIds", row["items"][0])
        self.assertEqual(row["items"][0]["photoCount"], 1)
        payload = {**row, "customerPhone": self.payload["customerPhone"], "customerNote": "수정"}
        payload["items"][0]["modelName"] = "ABC"

        def edit(**changes):
            return self.client.post("/api/bookings/update", {"booking": json.dumps({**payload, **changes})})

        self.assertEqual(edit(customerName="다른 고객").status_code, 404)
        self.assertEqual(edit(visitAddress="미검증 주소").status_code, 400)
        changed = edit().json()
        self.assertEqual(changed["items"][0]["model"], "ABC")
        self.assertEqual(changed["items"][0]["photoCount"], 1)
        self.assertEqual(edit().status_code, 409)
        admin = self.client.get("/api/admin/bookings/" + number).json()
        self.assertEqual(admin["customerNote"], "수정")
        photo_id = admin["items"][0]["photoIds"][0]
        photo = self.client.post(f"/api/admin/bookings/{number}/photos/{photo_id}")
        self.assertEqual(b"".join(photo.streaming_content), self.png())
        photo.close()

        def cancel(**changes):
            return self.client.post("/api/bookings/cancel", {**payload, **changes}, content_type="application/json")

        self.assertEqual(cancel(customerPhone="01011112222").status_code, 404)
        self.assertEqual(cancel().status_code, 409)
        for _ in range(2):
            self.assertEqual(cancel(version=changed["version"]).json()["status"], "CANCELLED")
        self.assertEqual(edit().status_code, 409)
        self.assertEqual(BookingStatusHistory.objects.filter(new_status="CANCELLED").count(), 1)
        statuses = {row["receiptNo"]: row["status"] for row in self.client.get("/api/admin/bookings").json()["bookings"]}
        self.assertEqual(statuses[number], "CANCELLED")

    @override_settings(BOOKING_LOOKUP_MAX_PER_MINUTE=100)
    def test_confirmed_visit_visible_and_locked(self):
        number = self.book().json()["receiptNo"]
        row = self.customer_list().json()["bookings"][0]
        visit = "2027-01-15T12:30"
        for _ in range(2):
            response = self.client.post(f"/api/admin/bookings/{number}/confirm",
                                        {"version": row["version"], "confirmedVisitAt": visit})
            self.assertEqual(response.json()["status"], "CONFIRMED")
        self.assertEqual(BookingStatusHistory.objects.filter(new_status="CONFIRMED").count(), 1)
        current = self.customer_list().json()["bookings"][0]
        self.assertEqual(current["confirmedVisitAt"], visit)
        current["customerPhone"] = self.payload["customerPhone"]
        self.assertEqual(self.client.post("/api/bookings/cancel", current, content_type="application/json").status_code, 409)
        self.assertEqual(self.client.post("/api/bookings/update", {"booking": json.dumps(current)}).status_code, 409)

    @override_settings(BOOKING_LOOKUP_MAX_PER_MINUTE=100)
    def test_customer_change_cannot_target_another_booking(self):
        self.book()
        self.payload["customerName"] = "다른 고객"
        number = self.book("other").json()["receiptNo"]
        row, = self.customer_list().json()["bookings"]
        self.assertEqual(row["receiptNo"], number)
        forged = {**row, "customerName": "예약 고객", "customerPhone": self.payload["customerPhone"]}
        self.assertEqual(self.client.post("/api/bookings/update", {"booking": json.dumps(forged)}).status_code, 404)
        self.assertEqual(self.client.post("/api/bookings/cancel", forged, content_type="application/json").status_code, 404)
        self.assertEqual(Booking.objects.filter(status="RECEIVED").count(), 2)

    @override_settings(BOOKING_LOOKUP_MAX_PER_MINUTE=1)
    def test_customer_directory_rate_limit(self):
        identity = {"customerName": "고객", "customerPhone": "01011112222"}
        for expected in (404, 429):
            response = self.client.post("/api/bookings/list", identity, content_type="application/json",
                                        REMOTE_ADDR="192.0.2.90")
            self.assertEqual(response.status_code, expected)

    def png(self):
        content = BytesIO()
        Image.new("RGB", (1, 1)).save(content, "PNG")
        return content.getvalue()

    def test_page_and_catalog(self):
        page = self.client.get("/")
        self.assertContains(page, "예약 접수 완료")
        self.assertContains(page, 'id="booking-identity"')
        self.assertNotContains(page, "인증 코드 받기")
        self.assertEqual(page.content, self.client.get("/BubbleHomeCare.html").content)
        catalog = self.client.get("/api/services").json()
        self.assertEqual(len(catalog), 4)
        self.assertIsNone(catalog[0]["basePrice"])

    @override_settings(DEBUG=True)
    def test_admin_edit_replaces_only_explicitly_removed_photos(self):
        self.payload["items"] = [{"serviceCode": "AC_WALL", "label": "거실"}]
        created = self.book(photo=self.png(), part="photos.0").json()
        url = reverse("admin_manage_booking", args=[created["receiptNo"]])
        detail = self.client.get(url).json()
        original = BookingItemPhoto.objects.get()
        item = {**self.payload["items"][0], "recordId": detail["items"][0]["recordId"]}
        payload = {**self.payload, "version": detail["version"], "items": [item]}
        response = self.client.post(url, {"booking": json.dumps(payload)})
        self.assertEqual(response.status_code, 200)
        self.assertTrue((self.photos / original.storage_key).exists())

        payload["version"] = response.json()["version"]
        item["removePhotos"] = True
        replacement = SimpleUploadedFile("replacement.png", self.png(), content_type="image/png")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, {"booking": json.dumps(payload), "photos.0": replacement})
        self.assertEqual(response.status_code, 200)
        stored = BookingItemPhoto.objects.get()
        self.assertEqual(stored.booking_item_id, original.booking_item_id)
        self.assertNotEqual(stored.storage_key, original.storage_key)
        self.assertFalse((self.photos / original.storage_key).exists())
        self.assertTrue((self.photos / stored.storage_key).exists())

    def test_booking_with_photo_replays_and_rejects_changed_request(self):
        photo = self.png()
        first = self.book(photo=photo)
        self.assertEqual(first.status_code, 200)
        self.payload["customerPhone"] = "010 1234 5678"
        self.assertEqual(self.book(photo=photo).json(), first.json())
        self.payload["items"][0]["quantity"] = 3
        self.assertEqual(self.book(photo=photo).status_code, 409)
        for model in (Booking, BookingItemPhoto, BookingStatusHistory):
            self.assertEqual(model.objects.count(), 1)
        self.assertEqual(BookingItem.objects.count(), 2)
        self.assertEqual(first.json()["items"][0]["quantity"], 2)
        stored = BookingItemPhoto.objects.get()
        self.assertEqual(stored.content_type, "image/png")
        self.assertEqual((self.photos / stored.storage_key).read_bytes(), photo)
        self.assertEqual(self.client.get(f"/{stored.storage_key}").status_code, 404)

    def test_individual_targets_keep_their_details_and_photos(self):
        self.payload["items"] = [
            {"serviceCode": "AC_WALL", "label": "Living room"},
            {"serviceCode": "AC_WALL", "label": "Bedroom", "modelName": "Model B"},
            {},
        ]
        first = self.book(photo=self.png(), part="photos.1")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(self.book(photo=self.png(), part="photos.1").json(), first.json())
        self.assertEqual(BookingItem.objects.count(), 3)
        self.assertEqual(BookingItem.objects.filter(service__code="AC_WALL").count(), 2)
        self.assertTrue(BookingItem.objects.filter(service__isnull=True).exists())
        self.assertEqual(BookingItemPhoto.objects.get().booking_item.label, "Bedroom")
        match = self.lookup(first.json()["receiptNo"], "01012345678")
        self.assertEqual(match.json()["items"][1]["modelName"], "Model B")

    def test_individual_target_limit_and_invalid_fields(self):
        for items in ([{}] * 101, [{"modelName": "a" * 101}], [{"serviceCode": "BAD-CODE"}]):
            with self.subTest(items=items[:1]):
                self.payload["items"] = items
                self.assertEqual(self.book().status_code, 400)
        self.assertFalse(Booking.objects.exists())

    def test_existing_jackson_fingerprint_replays(self):
        self.payload["customerName"] = "예약 😀"
        first = self.book()
        Booking.objects.update(
            request_fingerprint="1ac0a2c1135e9a4dcef35c197fe8247b7f246bafb5a4ef4ba7612f2ac62fc42e"
        )
        self.payload["preferredVisitAt"] += ".000"
        self.assertEqual(self.book().json(), first.json())

    def test_lookup_requires_phone_and_omits_private_fields(self):
        booking = self.book().json()
        match = self.lookup(booking["receiptNo"], "010 1234 5678")
        self.assertEqual(match.status_code, 200)
        self.assertEqual(match.json()["preferredVisitAt"], "2026-12-10T10:30:00")
        self.assertEqual(
            set(match.json()), {"receiptNo", "status", "preferredVisitAt", "confirmedVisitAt", "items"}
        )
        wrong_phone = self.lookup(booking["receiptNo"], "01000000000")
        wrong_number = self.lookup("BHC-" + "A" * 32, "01012345678")
        self.assertEqual(wrong_phone.status_code, 404)
        self.assertEqual(wrong_phone.content, wrong_number.content)

    @override_settings(BOOKING_LOOKUP_MAX_PER_MINUTE=1)
    def test_lookup_limit(self):
        with patch("bookings.views.time", return_value=60):
            self.assertEqual(self.lookup("missing", "01012345678", "192.0.2.2").status_code, 404)
            self.assertEqual(self.lookup("missing", "01012345678", "192.0.2.2").status_code, 429)
        with patch("bookings.views.time", return_value=120):
            self.assertEqual(self.lookup("missing", "01012345678", "192.0.2.2").status_code, 404)

    def test_invalid_quantity_inactive_service_and_photos(self):
        self.payload["items"][0]["quantity"] = 0
        self.assertEqual(self.book().status_code, 400)
        self.payload["items"][0]["quantity"] = 1.0
        self.assertEqual(self.book().status_code, 400)
        self.payload["items"][0]["quantity"] = 1
        self.assertEqual(self.book(photo=b"invalid").status_code, 400)
        self.assertEqual(self.book(photo=self.png(), part="photos.AC_SYSTEM").status_code, 400)
        Service.objects.filter(code="AC_WALL").update(is_active=False)
        self.assertEqual(self.book().status_code, 400)
        self.assertFalse(Booking.objects.exists())

    def test_file_storage_failure_rolls_back_booking(self):
        with patch("bookings.services.save_photo", side_effect=OSError("disk error")):
            self.assertEqual(self.book(photo=self.png()).status_code, 500)
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(list(self.photos.iterdir()), [])

    def test_database_failure_removes_only_new_photo(self):
        existing = self.photos / "existing"
        existing.write_bytes(b"preserve")
        with patch("bookings.services.BookingStatusHistory.objects.create", side_effect=IntegrityError):
            with self.assertLogs("bookings.views", level="ERROR"):
                self.assertEqual(self.book(photo=self.png()).status_code, 500)
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(list(self.photos.iterdir()), [existing])
