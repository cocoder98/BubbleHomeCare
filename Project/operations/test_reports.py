import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from bookings.models import Booking, Service
from .dispatch import assign_booking_team
from .models import Quote, DispatchDay, DispatchDayTeam, DispatchTeam, JobPhoto, Technician


@override_settings(DEBUG=True)
class FieldReportTests(TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.enable = override_settings(BOOKING_PHOTO_DIR=Path(self.folder.name))
        self.enable.enable()
        self.addCleanup(self.enable.disable)
        visit = datetime(2026, 12, 18, 14)
        manager = get_user_model().objects.create_superuser(username="report-lead")
        lead = Technician.objects.create(account=manager, display_name="대표")
        other = Technician.objects.create(account=get_user_model().objects.create_user(username="other"),
                                          display_name="동료")
        self.member = other.pk
        team = DispatchTeam.objects.get(code="A")
        day = DispatchDay.objects.create(visit_date=visit.date(), revision=1)
        DispatchDayTeam.objects.create(day=day, team=team).members.add(lead, other)
        self.booking = Booking.objects.create(
            receipt_no="field-001", customer_name="가상 예약", customer_phone="01000000000",
            visit_address="테스트", preferred_visit_at=visit, confirmed_visit_at=visit, status="CONFIRMED",
            created_at=visit, idempotency_key="report", request_fingerprint="f" * 64,
        )
        for code in ("AC_WALL", "WASHING_MACHINE"):
            self.booking.items.create(service=Service.objects.get(code=code))
        assign_booking_team(booking_id=self.booking.pk, actor=manager, team_id=team.pk, stop_number=1)
        self.fields = dict(date=str(visit.date()), technician=lead.pk, team=team.pk, receipt="field-001")
        self.fields["version"] = self.post("schedule").json()["visits"][0]["version"]
        Quote.objects.create(booking=self.booking, amount=170000, confirmed_by=manager, confirmed_at=visit)
        for status in ("EN_ROUTE", "ARRIVED", "IN_PROGRESS"):
            self.fields["version"] = self.post("status", status=status).json()["version"]
        self.fields["revision"] = 0
        self.targets = self.post("report").json()["report"]["targets"]
        self.draft = {"notes": "세척 확인"}
        for target in self.targets:
            key = target["id"]
            self.draft[f"outcome.{key}"] = "DONE"
            self.draft[f"notes.{key}"] = ""
            self.draft[f"checks.{key}"] = [c["code"] for c in target["checks"]]

    def post(self, action, **data):
        return self.client.post("/api/worker/" + action, {**self.fields, **data})

    def files(self):
        result = {}
        for target in self.targets:
            for stage, color in (("BEFORE", "gray"), ("AFTER", "blue")):
                image = BytesIO()
                Image.new("RGB", (5, 5), color).save(image, "PNG")
                result[f"{stage}.{target['id']}"] = SimpleUploadedFile("sample.png", image.getvalue(), "image/png")
        return result

    def save(self, **changes):
        result = self.post("save-report", **{**self.draft, **changes})
        self.assertEqual(result.status_code, 200, result.content)
        self.fields["revision"] = result.json()["revision"]
        return result.json()

    def finish(self):
        return self.post("status", status="COMPLETED")

    def test_required_checks_photos_and_concurrent_edits(self):
        key = self.targets[0]["id"]
        self.assertNotEqual(self.targets[0]["checks"][-1], self.targets[1]["checks"][-1])
        self.save()
        self.assertEqual(self.finish().status_code, 409)
        self.save(**self.files(), **{f"checks.{key}": []})
        self.assertEqual(self.finish().status_code, 409)
        self.assertEqual(self.post("save-report", revision=0, **self.draft).status_code, 409)
        self.save(**self.files())
        self.assertEqual(JobPhoto.objects.count(), 4)
        self.assertEqual(self.finish().json()["status"], "COMPLETED")
        self.assertEqual(self.finish().status_code, 200)
        self.assertEqual(self.booking.bookingstatushistory_set.filter(new_status="COMPLETED").count(), 1)
        self.assertEqual(self.post("save-report", **self.draft).status_code, 409)
        report = self.client.get("/api/admin/reports").json()["reports"][0]
        self.assertTrue(report["completed"])
        self.assertEqual(report["outcome"], "DONE")
        self.assertEqual(len(report["targets"]), 2)

    def test_photo_isolation_removal_and_rollback(self):
        data = self.files()
        data[f"AFTER.{self.targets[1]['id']}"] = SimpleUploadedFile("bad.png", b"bad")
        self.assertEqual(self.post("save-report", **self.draft, **data).status_code, 400)
        self.assertFalse(JobPhoto.objects.exists())
        self.assertEqual(list(Path(self.folder.name).iterdir()), [])
        self.assertEqual(self.post("save-report", technician=self.member, **self.draft).status_code, 403)
        target = self.save(**self.files())["targets"][0]
        photo = target["photos"][0]["id"]
        self.assertEqual(self.post("job-photo", photo=photo, technician=999999).status_code, 404)
        self.assertEqual(self.client.get(f"/api/admin/reports/other/photos/{photo}").status_code, 404)
        self.assertEqual(self.post("report", technician=self.member).status_code, 200)
        with self.captureOnCommitCallbacks(execute=True):
            self.save(**{f"remove.{target['id']}": str(photo)})
        self.assertEqual(len(list(Path(self.folder.name).iterdir())), 3)
        self.assertEqual(self.finish().status_code, 409)

    def test_mixed_outcome_requires_reason(self):
        key = self.targets[1]["id"]
        files = self.files()
        del files[f"AFTER.{key}"]
        self.draft.update({f"outcome.{key}": "UNABLE", f"checks.{key}": []})
        self.save(**files)
        self.assertEqual(self.finish().status_code, 409)
        self.save(**{f"notes.{key}": "누수로 중단"})
        self.assertEqual(self.finish().json()["status"], "PARTIAL")
        self.assertEqual(self.finish().json()["status"], "PARTIAL")
        self.assertEqual(self.booking.job_report.outcome, "PARTIAL")

    def test_all_unavailable(self):
        for target in self.targets:
            key = target["id"]
            self.draft.update({f"outcome.{key}": "UNABLE", f"notes.{key}": "접근 불가", f"checks.{key}": []})
        self.save(**{k: v for k, v in self.files().items() if k.startswith("BEFORE.")})
        self.assertEqual(self.finish().json()["status"], "UNABLE")

    def test_customer_public_result_does_not_include_internal_data(self):
        identity = {"customerName": "가상 예약", "customerPhone": "01000000000"}
        def lookup():
            return self.client.post("/api/bookings/list", identity, content_type="application/json",
                                    REMOTE_ADDR="192.0.2.75").json()["bookings"][0]
        target = self.targets[0]["id"]
        self.save(**self.files(), **{"publicNotes": "공개 안내", f"publishNew.BEFORE.{target}": "on",
                                    f"notes.{target}": "내부 메모"})
        self.assertIsNone(lookup()["result"])
        self.assertEqual(self.finish().status_code, 200)
        result = lookup()
        self.assertNotIn("내부 메모", str(result))
        self.assertNotIn("세척 확인", str(result))
        self.assertNotIn("history", result["billing"])
        self.assertEqual(result["result"]["notes"], "공개 안내")
        photos = result["result"]["targets"][0]["photos"]
        self.assertEqual(len(photos), 1)
        self.assertEqual(photos[0]["stage"], "BEFORE")
        def download(**changes):
            return self.client.post("/api/bookings/result-photo",
                                    {**identity, "receiptNo": "field-001", "key": photos[0]["key"], **changes},
                                    content_type="application/json", REMOTE_ADDR="192.0.2.75")
        self.assertEqual(download(customerPhone="01011111111").status_code, 404)
        self.assertEqual(download(key="unknown").status_code, 404)
        self.assertTrue(b"".join(download().streaming_content))

    def test_worker_billing_permissions(self):
        bill = self.post("billing").json()
        entry = {"key": "worker-billing", "kind": "QUOTE", "version": bill["version"], "prices": [70000, 100000]}
        self.assertEqual(self.post("bill", technician=self.member, entry=json.dumps(entry)).status_code, 403)
        self.assertEqual(self.post("bill", entry=json.dumps(entry)).status_code, 200)
        self.assertEqual(self.post("bill", entry=json.dumps({"kind": "REFUND", "key": "test-refund"})).status_code, 403)
