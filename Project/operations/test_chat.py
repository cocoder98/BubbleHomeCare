import io
import json
from unittest.mock import patch
from urllib.error import URLError
from uuid import uuid4

from django.test import Client, TestCase, override_settings

from bookings.models import Service

from .models import ChatQuestion


@override_settings(DEBUG=True, OPENAI_API_KEY="")
class ChatTests(TestCase):
    def ask(self, question, **kwargs):
        return self.client.post("/api/chat", {
            "question": question, "requestId": str(uuid4()), **kwargs,
        }, content_type="application/json")

    def admin(self, **data):
        return self.client.post("/api/admin/chat", data, content_type="application/json")

    def test_estimate_and_booking_use_the_active_service(self):
        Service.objects.filter(code="AC_WALL").update(base_price=70000)
        result = self.ask("벽걸이 2대", topic="estimate", serviceCode="AC_WALL", quantity=2).json()
        self.assertIn("140,000원", result["answer"])
        self.assertEqual((result["action"], result["serviceCode"], result["quantity"]), ("booking", "AC_WALL", 2))
        self.assertEqual(self.ask("견적", topic="estimate", serviceCode="AC_WALL", quantity=0).status_code, 400)
        self.assertEqual(self.ask("예약 신청", topic="booking").json()["action"], "booking")

    def test_starting_price_total_uses_quantity_and_keeps_its_condition(self):
        response = self.ask("벽걸이 5대 하면 얼마예요?").json()
        self.assertIn("10평 이하 기준으로 총 350,000원부터", response["answer"])
        self.assertEqual((response["quantity"], response["action"]), (5, "booking"))
        fields = {"action": "guide", "serviceCode": "AC_WALL",
                  "scope": "필터 세척", "preparation": "공간을 비워 주세요."}
        self.assertEqual(self.admin(**fields, startingPrice="80000").status_code, 400)
        self.assertEqual(self.admin(**fields, startingPrice="80000", startingPriceCondition="10평 이하").status_code, 200)
        self.assertIn("400,000원부터", self.ask("벽걸이 5대 얼마예요?").json()["answer"])

    def test_price_variants_calculate_system_stand_and_washing_machine(self):
        cases = [
            ("천장형 4Way 4대 전체 비용이 얼마예요?", "480,000~560,000원", "AC_SYSTEM"),
            ("스마트형 스탠드 2대 얼마예요?", "240,000~280,000원", "AC_STAND"),
            ("드럼 세탁기 17kg 두 대 얼마예요?", "220,000원부터", "WASHING_MACHINE"),
            ("아기사랑 두 대 얼마예요?", "100,000원", "WASHING_MACHINE"),
        ]
        for question, expected, code in cases:
            with self.subTest(question=question):
                reply = self.ask(question).json()
                self.assertIn(expected, reply["answer"])
                self.assertEqual(reply["serviceCode"], code)
        self.assertIn("어떤 유형인가요?", self.ask("천장형 에어컨 얼마예요?").json()["answer"])
        self.assertIn("1~20대", self.ask("천장형 4Way 100대 얼마예요?").json()["answer"])

    def test_availability_routes_to_booking_with_unconfirmed_date(self):
        reply = self.ask("2099-12-19 오전 10시에 방문 가능해요?").json()
        self.assertEqual(reply["action"], "booking")
        self.assertEqual(reply["visit"], {"date": "2099-12-19", "time": "10:00"})
        self.assertIn("접수 후 확인", reply["answer"])
        combined = self.ask("천장형 4Way 4대 비용이 얼마고 2099-12-19 오전 10시에 가능해요?").json()
        self.assertIn("480,000~560,000원", combined["answer"])
        self.assertEqual((combined["action"], combined["visit"], combined["quantity"]),
                         ("booking", {"date": "2099-12-19", "time": "10:00"}, 4))
        flexible = self.ask("가장 빠른 예약 가능 날짜가 언제예요?").json()
        self.assertEqual((flexible["action"], flexible["visit"]), ("booking", {}))

    def test_publish_answers_the_next_question_and_updates_unanswered_list(self):
        question = "실외기도 청소해 주나요?"
        self.assertFalse(self.ask(question).json()["answered"])
        faq = self.admin(action="faq", question=question, answer="별도 확인이 필요합니다.",
                         alternatives="실외기 청소도 포함인가요", published=False).json()
        self.assertFalse(self.ask(question).json()["answered"])
        self.admin(action="faq", id=faq["id"], question=question, answer=faq["answer"],
                   alternatives=faq["alternatives"], published=True)
        self.assertEqual(self.ask("실외기 청소도 포함인가요?").json()["answer"], faq["answer"])
        unanswered = self.client.get("/api/admin/chat").json()["unanswered"]
        self.assertEqual((unanswered[0]["count"], unanswered[0]["faq"]), (2, faq["id"]))
        self.admin(action="preview", question=question)
        self.assertEqual(ChatQuestion.objects.count(), 3)

    def test_guide_edit_is_used_by_the_public_chat(self):
        self.assertEqual(self.admin(action="guide", serviceCode="WASHING_MACHINE", scope="세탁조 세척",
                                    preparation="세탁물을 먼저 비워 주세요.", basePrice="70000").status_code, 200)
        self.assertIn("세탁물을 먼저 비워 주세요.", self.ask("세탁기 준비 사항", topic="guide",
                                                           serviceCode="WASHING_MACHINE").json()["answer"])
        self.assertIn("70,000원", self.ask("세탁기 요금", topic="estimate",
                                          serviceCode="WASHING_MACHINE").json()["answer"])

    def test_retry_is_logged_once_and_contact_is_redacted(self):
        request_id = str(uuid4())
        for _ in range(2):
            self.ask("010-1234-5678로 연락 주세요", requestId=request_id)
        self.assertEqual(ChatQuestion.objects.get().question, "[연락처]로 연락 주세요")

    def test_admin_requires_loopback_debug_and_csrf(self):
        self.assertEqual(self.client.get("/api/admin/chat", REMOTE_ADDR="192.0.2.1").status_code, 404)
        with override_settings(DEBUG=False):
            self.assertEqual(self.client.get("/api/admin/chat").status_code, 404)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/api/admin/chat", {}).status_code, 403)

    @override_settings(OPENAI_API_KEY="test-key")
    def test_openai_routes_free_text_to_server_estimate(self):
        Service.objects.filter(code="AC_WALL").update(base_price=70000)
        decision = {"intent": "estimate", "serviceCode": "AC_WALL", "quantity": 2, "faqId": None}
        result = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(decision)},
        ]}]}
        with patch("operations.chat_openai.urlopen", return_value=io.BytesIO(json.dumps(result).encode())) as call:
            response = self.ask("벽걸이 두 대 청소하려면 얼마예요?").json()
        self.assertEqual(response["source"], "openai")
        self.assertIn("140,000원", response["answer"])
        self.assertEqual(response["quantity"], 2)
        request = call.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        payload = json.loads(request.data)
        self.assertFalse(payload["store"])
        self.assertEqual(payload["text"]["format"]["type"], "json_schema")
        self.assertNotIn("140,000", payload["input"])

    @override_settings(OPENAI_API_KEY="test-key")
    def test_openai_can_select_only_published_faqs_and_falls_back_on_error(self):
        public = self.admin(action="faq", question="실외기 별도 세척", answer="별도 확인이 필요합니다.", published=True).json()
        hidden = self.admin(action="faq", question="테스트 초안", answer="초안 답변", published=False).json()
        decision = {"intent": "faq", "serviceCode": None, "quantity": None, "faqId": public["id"]}
        blob = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(decision)},
        ]}]}
        with patch("operations.chat_openai.urlopen", return_value=io.BytesIO(json.dumps(blob).encode())) as call:
            response = self.ask("바깥쪽 기기도 닦나요?").json()
        self.assertEqual(response["answer"], public["answer"])
        candidates = json.loads(json.loads(call.call_args.args[0].data)["input"])["publishedFaqs"]
        self.assertNotIn(hidden["id"], {item["id"] for item in candidates})
        with patch("operations.chat_openai.urlopen", side_effect=URLError("offline")) as call:
            result = self.ask("얼마예요?").json()
            self.assertEqual((result["source"], result["choose"]), ("local", "estimate"))
            self.ask("010-1234-5678로 답 주세요")
            self.ask("예약 신청", topic="booking")
            self.assertEqual(call.call_count, 1)

    @override_settings(CHAT_SUPPORT_PHONE="1661-1234")
    def test_conversation_replays_replies_and_is_private_to_browser_session(self):
        self.client.get("/api/chat?history=1")
        unknown = self.ask("로컬에 등록되지 않은 시공 문의", requestId=str(uuid4())).json()
        self.assertEqual(unknown["supportPhone"], "16611234")
        self.assertFalse(unknown["answered"])
        self.ask("세탁기 방문 준비", topic="guide", serviceCode="WASHING_MACHINE")
        messages = self.client.get("/api/chat?history=1").json()["messages"]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["reply"], unknown)
        other = Client()
        self.assertEqual(other.get("/api/chat?history=1").json()["messages"], [])
        request_id = str(ChatQuestion.objects.first().request_id)
        response = other.post("/api/chat", {"requestId": request_id, "question": "다른 대화"}, content_type="application/json")
        self.assertEqual(response.status_code, 409)
        summary = self.client.get("/api/admin/chat").json()["conversations"][0]
        details = self.client.get("/api/admin/chat", {"conversation": summary["conversation_id"]}).json()["questions"]
        self.assertEqual([item["result"] for item in details], ["unanswered", "answered"])
        self.assertEqual(details[0]["reply"], unknown)

    def test_no_key_supports_a_price_followup_and_leaves_phone_unset(self):
        Service.objects.filter(code="AC_WALL").update(base_price=70000)
        self.assertEqual(self.ask("청소 비용이 궁금해요").json()["choose"], "estimate")
        self.assertIn("140,000원", self.ask("벽걸이 두 대요").json()["answer"])
        followup = self.ask("그럼 한 대 더 하면요? 토요일에도 가능해요?").json()
        self.assertIn("210,000원", followup["answer"])
        self.assertIn("희망 방문일은 접수 후", followup["answer"])
        self.assertIn("이 조건으로 예약을 신청하시겠어요?", followup["answer"])
        self.assertIn("350,000원", self.ask("벽걸이 다섯 대면 얼마예요?").json()["answer"])
        self.assertIn("가구와 물건을 옮겨", self.ask("그 제품은 뭘 옮겨야 하나요?").json()["answer"])
        response = self.ask("상담사 연결해 주세요").json()
        self.assertNotIn("supportPhone", response)
        self.assertIn("전화번호가 등록되어 있지", response["answer"])

    def test_new_page_starts_empty_and_keeps_previous_conversation_for_admin(self):
        first, refreshed = str(uuid4()), str(uuid4())
        self.ask("첫 페이지 문의", pageId=first)
        self.assertEqual(len(self.client.get("/api/chat", {"history": "1", "pageId": first}).json()["messages"]), 1)
        self.assertEqual(self.client.get("/api/chat", {"history": "1", "pageId": refreshed}).json()["messages"], [])
        self.ask("새로고침 뒤 문의", pageId=refreshed)
        groups = self.client.get("/api/admin/chat").json()["conversations"]
        self.assertEqual(len(groups), 2)
        self.assertEqual([group["count"] for group in groups], [1, 1])
        self.assertEqual(Client().get("/api/chat", {"history": "1", "pageId": first}).json()["messages"], [])

    @override_settings(OPENAI_API_KEY="test-key")
    def test_openai_uses_prior_turn_and_public_guide_to_answer_in_natural_language(self):
        self.ask("벽걸이 준비 안내", topic="guide", serviceCode="AC_WALL")
        decision = {"intent": "guide", "serviceCode": "AC_WALL", "quantity": None, "faqId": None,
                    "answer": "벽걸이 실내기 아래에 놓인 가구와 물건을 옮겨 주세요."}
        raw = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(decision)},
        ]}]}
        with patch("operations.chat_openai.urlopen", return_value=io.BytesIO(json.dumps(raw).encode())) as call:
            response = self.ask("그럼 가구를 치워야 하나요?").json()
        self.assertEqual(response["answer"], decision["answer"])
        data = json.loads(json.loads(call.call_args.args[0].data)["input"])
        self.assertEqual(data["history"][0]["question"], "벽걸이 준비 안내")
        self.assertTrue(any(guide["code"] == "AC_WALL" for guide in data["serviceGuides"]))
