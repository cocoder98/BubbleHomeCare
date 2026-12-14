import json
import re
from ipaddress import ip_address
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Max
from django.http import Http404, JsonResponse
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from bookings.models import Service

from . import chat_openai
from .chat_pricing import find_variant, format_variant_quote, normalize, read_variants, variant_context
from .chat_schedule import asks_availability, requested_visit
from .models import ChatConversation, ChatFAQ, ChatQuestion, ChatServiceGuide


def require_local(request):
    try:
        local = ip_address(request.META.get("REMOTE_ADDR", "")).is_loopback
    except ValueError:
        local = False
    host = urlsplit(f"//{request.get_host()}").hostname
    if not settings.DEBUG or not local or host not in {"localhost", "127.0.0.1", "::1", "testserver"}:
        raise Http404


def read_json(request):
    if len(request.body) > 16000:
        raise ValueError("입력이 너무 깁니다.")
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError("입력 형식을 확인해 주세요.")
    return data


def read_text(data, key, limit, *, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError("필수 항목과 글자 수를 확인해 주세요.")
    return value.strip()


def guides():
    return ChatServiceGuide.objects.filter(service__is_active=True).select_related("service")


def guide_data(guide):
    return {
        "code": guide.service.code,
        "name": guide.service.name,
        "scope": guide.scope,
        "preparation": guide.preparation,
        "referencePrice": guide.reference_price,
        "startingPrice": guide.starting_price,
        "startingPriceCondition": guide.starting_price_condition,
        "priceVariants": guide.price_variants,
        "basePrice": guide.service.base_price,
    }


def faq_data(faq):
    return {
        "id": faq.pk, "question": faq.question, "alternatives": faq.alternatives,
        "answer": faq.answer, "published": faq.is_published, "updatedAt": faq.updated_at,
    }


def match_faq(question, faqs):
    normalized = normalize(question)
    matches = (
        (len(alias), faq)
        for faq in faqs
        for wording in [faq.question, *faq.alternatives.splitlines()]
        if (alias := normalize(wording)) and (alias == normalized or len(alias) >= 4 and alias in normalized)
    )
    match = max(matches, key=lambda item: item[0], default=None)
    return match[1] if match else None


def redact(question):
    if re.search(r"[\w가-힣]+(?:대로|로|길)\s*\d|[가-힣]+[읍면동]\s+\d|\d+\s*동\s*\d+\s*호", question):
        return "[주소 포함 문의]"
    question = re.sub(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", "[이메일]", question)
    return re.sub(r"(?<!\d)(?:\+?82[ .-]?)?0?1[016789](?:[ .-]?\d){7,8}(?!\d)|(?<!\d)0\d{1,2}[ .-]\d{3,4}[ .-]\d{4}", "[연락처]", question)


def support_reply(reply):
    phone = settings.CHAT_SUPPORT_PHONE
    if re.fullmatch(r"\+?[0-9 ()-]{7,24}", phone) and 7 <= len(re.sub(r"\D", "", phone)) <= 15:
        reply["supportPhone"] = re.sub(r"[^+\d]", "", phone)
        reply["answer"] += "\n상담사에게 전화로 확인해 보시겠어요?"
    else:
        reply["answer"] += "\n상담사 확인이 필요해요. 현재 연결 가능한 전화번호가 등록되어 있지 않습니다."


def local_context(question, history):
    normalized = normalize(question)
    service_codes = [
        code for code, names in (
            ("AC_WALL", ("벽걸이",)), ("AC_STAND", ("스탠드",)),
            ("AC_SYSTEM", ("시스템에어컨", "천장형")), ("WASHING_MACHINE", ("세탁기", "통돌이", "드럼")),
        ) if any(name in normalized for name in names)
    ]
    code = service_codes[0] if len(service_codes) == 1 else ""
    counts = ("한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열")
    count = re.search(r"(\d+|" + "|".join(counts) + r")\s*대", question)
    number = count[1] if count else ""
    quantity = int(number) if number.isdecimal() else counts.index(number) + 1 if number else None
    topic = "free"
    if any(word in normalized for word in ("얼마", "가격", "비용", "견적")):
        topic = "estimate"
    elif any(word in normalized for word in ("준비", "청소범위", "어디까지", "옮겨야", "치워야")):
        topic = "guide"
    if history:
        previous = history[-1].reply
        previous_topic = previous.get("choose") or previous.get("topic")
        if topic == "free" and (code or quantity) and previous_topic in {"estimate", "guide"}:
            topic = previous_topic
        if topic in {"estimate", "guide"} and not service_codes:
            code = previous.get("serviceCode", "")
        if topic == "estimate" and quantity and code and code == previous.get("serviceCode") and count:
            after_count = question[count.end():].lstrip()
            if after_count.startswith("더") and previous_topic == "estimate":
                quantity += previous.get("quantity", 0)
    return topic, code, quantity


def answer_question(data, history=()):
    question = read_text(data, "question", 500, required=True)
    topic = read_text(data, "topic", 20) or "free"
    if topic not in {"free", "estimate", "guide", "booking", "lookup"}:
        raise ValueError("문의 유형을 확인해 주세요.")
    code = read_text(data, "serviceCode", 40)
    selected_variant = read_text(data, "priceVariant", 80)
    quantity = data.get("quantity", 1)
    if type(quantity) is not int or not 1 <= quantity <= 20:
        raise ValueError("수량은 1~20대까지 선택할 수 있습니다.")
    service = Service.objects.filter(code=code, is_active=True).first() if code else None
    if code and service is None:
        raise ValueError("현재 신청 가능한 서비스를 선택해 주세요.")

    faq = None
    source = "local"
    prose = None
    quantity_out_of_range = False
    needs_support = any(word in normalize(question) for word in ("상담사연결", "상담원연결", "전화연결", "전화상담"))
    if topic == "free":
        published = ChatFAQ.objects.filter(is_published=True).order_by("-updated_at", "-pk")
        faq = match_faq(question, published)
        safe_question = redact(question)
        if settings.OPENAI_API_KEY and safe_question == question and not needs_support:
            services = {item.code: item for item in Service.objects.filter(is_active=True)}
            recent = list(published[:40])
            if faq and faq not in recent:
                recent[-1:] = [faq]
            candidates = [
                {"id": item.pk, "question": redact(item.question), "alternatives": redact(item.alternatives)[:300],
                 "answer": redact(item.answer)}
                for item in recent
            ]
            service_guides = [
                {"code": item.service.code, "scope": redact(item.scope), "preparation": redact(item.preparation),
                 "priceTypes": [variant["label"] for variant in item.price_variants]}
                for item in guides()
            ]
            context = [
                {"question": item.question, "answer": redact(item.reply.get("answer", ""))[:1000]}
                for item in history
            ]
            classified = chat_openai.classify(safe_question, list(services.values()), candidates, context, service_guides)
            if classified:
                intent = classified["intent"]
                source = "openai"
                prose = classified.get("answer")
                if intent == "faq":
                    faq = published.filter(pk=classified["faqId"]).first()
                elif intent in {"estimate", "guide", "booking", "lookup"}:
                    topic = intent
                    service = services.get(classified["serviceCode"])
                    code = service.code if service else ""
                    quantity = classified["quantity"] or 1
        if source == "local" and not faq and not needs_support:
            local_topic, local_code, local_quantity = local_context(question, history)
            if local_topic != "free":
                topic = local_topic
                service = Service.objects.filter(code=local_code, is_active=True).first() if local_code else None
                code = service.code if service else ""
                if local_quantity and 1 <= local_quantity <= 20:
                    quantity = local_quantity
                elif local_quantity is not None:
                    service = None
                    quantity_out_of_range = True

    availability = asks_availability(question)
    if topic == "free" and not needs_support and availability and not any(
        word in normalize(question) for word in ("예약변경", "예약조회", "예약확인", "이미예약")
    ):
        topic = "booking"
    if topic == "estimate" and service is None and not quantity_out_of_range:
        matches = [guide for guide in guides() if find_variant(variant_context(question), guide.price_variants)]
        if len(matches) == 1:
            service = matches[0].service
            code = service.code

    reply = {"topic": topic, "answered": True, "source": source}
    if quantity_out_of_range:
        reply.update(answer="한 번에 1~20대까지 견적을 안내해 드려요. 그 범위에서 수량을 알려주세요.", choose="estimate")
    elif needs_support:
        reply.update(answer="상담사와 연결을 도와드릴게요.", answered=False)
    elif topic == "estimate" and service:
        guide = guides().filter(service=service).first()
        variants = guide.price_variants if guide else []
        chosen = selected_variant or find_variant(variant_context(question), variants)
        if not chosen and history:
            last = history[-1].reply
            if last.get("serviceCode") == code and re.search(r"그럼|더\s*하면|추가", question):
                chosen = last.get("priceVariant")
        variant = next((item for item in variants if item["label"] == chosen), None)
        if selected_variant and variant is None:
            raise ValueError("등록된 세부 유형을 선택해 주세요.")
        if variant:
            reply.update(answer=format_variant_quote(variant, quantity), priceVariant=variant["label"])
        elif variants and service.base_price is None:
            labels = ", ".join(item["label"] for item in variants)
            reply.update(answer=f"{service.name}은 세부 유형에 따라 요금이 달라요. 어떤 유형인가요? ({labels})",
                         choose="estimate", serviceCode=code, quantity=quantity)
            if availability:
                reply["answer"] += "\n희망 방문일은 예약 접수 후 가능 여부를 확인해 드려요."
                reply.update(action="booking", visit=requested_visit(question))
            return question, reply
        elif service.base_price is not None:
            total = service.base_price * quantity
            reply["answer"] = f"{service.name} {quantity}대 청소 예상 비용은 {total:,}원이에요. 최종 견적은 접수 후 안내해 드려요."
        elif guide and guide.starting_price is not None and guide.starting_price_condition:
            total = guide.starting_price * quantity
            reply["answer"] = (
                f"{service.name} {quantity}대는 {guide.starting_price_condition} 기준으로 "
                f"총 {total:,}원부터예요. "
                f"1대당 {guide.starting_price:,}원부터이며, 최종 견적은 접수 후 확인해 드려요."
            )
        elif guide and guide.reference_price:
            reply["answer"] = f"{service.name}의 기존 요금표는 아래와 같아요.\n{guide.reference_price}\n현재 적용할 금액은 접수 후 확인해 드려요."
        else:
            reply.update(answer="현재 등록된 요금이 없어 견적 확인이 필요해요.", answered=False)
        if reply["answered"]:
            if availability:
                reply["answer"] += "\n희망 방문일은 접수 후 가능 여부를 확인해 드려요."
            reply["answer"] += "\n이 조건으로 예약을 신청하시겠어요?"
        reply.update(action="booking", serviceCode=code, quantity=quantity)
    elif topic == "guide" and service:
        guide = guides().filter(service=service).first()
        if guide:
            reply["answer"] = prose or f"{service.name}\n청소 범위 · {guide.scope}\n방문 준비 · {guide.preparation}"
            reply["serviceCode"] = code
        else:
            reply.update(answer="이 제품의 청소 범위나 방문 준비는 확인이 필요해요.", answered=False)
    elif topic == "booking":
        reply.update(answer="희망 일정으로 예약을 신청하실 수 있어요. 방문 가능 여부는 접수 후 확인해 드려요.",
                     action="booking", serviceCode=code, quantity=quantity)
    elif topic == "lookup":
        reply.update(answer="내 예약 찾기에서 신청 당시 이름과 휴대폰 번호를 입력해 주세요. 접수 상태에서는 수정과 취소가 가능해요.", action="lookup")
    elif topic == "estimate":
        reply.update(answer="어떤 제품을 몇 대 청소하실 예정인가요? 예를 들어 ‘벽걸이 에어컨 두 대’라고 알려주세요.", choose="estimate")
    elif topic == "guide":
        reply.update(answer="어떤 제품의 청소나 방문 준비가 궁금하세요? 벽걸이 에어컨이나 세탁기처럼 제품을 알려주세요.", choose="guide")
    else:
        normalized = normalize(question)
        if faq:
            same_source = source == "openai" and classified["intent"] == "faq"
            reply.update(answer=(prose if same_source else None) or faq.answer, faqId=faq.pk)
        elif any(word in normalized for word in ("예약변경", "예약조회", "예약확인")):
            reply.update(answer="예약 목록에서 본인 확인 후 예약을 확인해 주세요.", action="lookup")
        else:
            reply.update(answer="등록된 안내에서 답을 찾지 못했어요. 남겨주신 질문은 상담 담당자가 확인할 수 있어요.", answered=False)
    if not reply["answered"]:
        support_reply(reply)
    if reply.get("action") == "booking":
        reply["visit"] = requested_visit(question)
    return question, reply


def conversation_for(request, page_id=None, *, create=True):
    if page_id is not None:
        page_id = UUID(page_id)
        if not request.session.session_key:
            if not create:
                return None
            request.session.create()
        digest = salted_hmac("chat-page", f"{request.session.session_key}:{page_id}", algorithm="sha256")
        token = UUID(hex=digest.hexdigest()[:32])
        if not create:
            return ChatConversation.objects.filter(token=token).first()
        return ChatConversation.objects.get_or_create(token=token)[0]
    token = request.session.get("chat_conversation")
    conversation = ChatConversation.objects.filter(token=token).first() if token else None
    if conversation is None:
        conversation = ChatConversation.objects.create()
        request.session["chat_conversation"] = str(conversation.token)
    return conversation


def question_history(questions):
    return list(questions.order_by("created_at", "pk").values(
        "id", "question", "topic", "result", "reply", "created_at",
    ))


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def chat(request):
    require_local(request)
    if request.method == "GET":
        if request.GET.get("history") == "1":
            page_id = request.GET.get("pageId")
            try:
                conversation = conversation_for(request, page_id, create=False)
            except ValueError:
                return JsonResponse({"error": "대화 번호를 확인해 주세요."}, status=400)
            if conversation is None:
                return JsonResponse({"messages": []})
            recent = conversation.questions.order_by("-created_at", "-pk").values("question", "reply")[:50]
            return JsonResponse({"messages": list(recent)[::-1]})
        return JsonResponse({
            "services": list(Service.objects.filter(is_active=True).order_by("pk").values("code", "name")),
            "guides": [guide_data(guide) for guide in guides()],
            "openaiConfigured": bool(settings.OPENAI_API_KEY),
        })
    try:
        data = read_json(request)
        request_id = UUID(read_text(data, "requestId", 36, required=True))
        read_text(data, "question", 500, required=True)
        page_id = read_text(data, "pageId", 36) or None
        conversation = conversation_for(request, page_id)
        existing = ChatQuestion.objects.filter(request_id=request_id).first()
        if existing:
            if existing.conversation_id != conversation.pk:
                return JsonResponse({"error": "현재 대화의 요청을 사용해 주세요."}, status=409)
            return JsonResponse(existing.reply)
        history = list(conversation.questions.order_by("-created_at", "-pk")[:6])[::-1]
        question, reply = answer_question(data, history)
        entry, _ = ChatQuestion.objects.get_or_create(request_id=request_id, defaults={
            "conversation": conversation,
            "question": redact(question), "topic": reply["topic"],
            "result": ChatQuestion.Result.ANSWERED if reply["answered"] else ChatQuestion.Result.UNANSWERED,
            "reply": reply,
        })
        if entry.conversation_id != conversation.pk:
            return JsonResponse({"error": "현재 대화의 요청을 사용해 주세요."}, status=409)
    except (ValueError, UnicodeError) as error:
        return JsonResponse({"error": str(error) if type(error) is ValueError else "요청을 확인해 주세요."}, status=400)
    return JsonResponse(entry.reply)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def chat_admin(request):
    require_local(request)
    if request.method == "GET":
        selected = request.GET.get("conversation")
        if selected is not None:
            if selected == "legacy":
                questions = ChatQuestion.objects.filter(conversation__isnull=True)
            elif selected.isascii() and selected.isdecimal() and len(selected) <= 18:
                questions = ChatQuestion.objects.filter(conversation_id=int(selected))
            else:
                return JsonResponse({"error": "대화 번호를 확인해 주세요."}, status=400)
            return JsonResponse({"questions": question_history(questions)})
        unanswered = ChatQuestion.objects.filter(result=ChatQuestion.Result.UNANSWERED).values("question").annotate(
            count=Count("pk"), latest=Max("created_at"),
        ).order_by("-count", "-latest")[:50]
        faqs = list(ChatFAQ.objects.order_by("-updated_at", "-pk"))
        published = [faq for faq in faqs if faq.is_published]
        groups = [
            {**row, "faq": faq.pk if (faq := match_faq(row["question"], published)) else None}
            for row in unanswered
        ]
        return JsonResponse({
            "conversations": list(ChatQuestion.objects.values("conversation_id").annotate(
                count=Count("pk"), latest=Max("created_at"),
            ).order_by("-latest", "-conversation_id")),
            "unanswered": groups,
            "faqs": [faq_data(faq) for faq in faqs],
            "guides": [guide_data(guide) for guide in guides()],
            "openaiConfigured": bool(settings.OPENAI_API_KEY),
        })
    try:
        data = read_json(request)
        action = data.get("action")
        if action == "preview":
            _, reply = answer_question(data)
            return JsonResponse(reply)
        if action == "guide":
            code = read_text(data, "serviceCode", 40, required=True)
            scope = read_text(data, "scope", 1000, required=True)
            preparation = read_text(data, "preparation", 1000, required=True)
            reference_price = read_text(data, "referencePrice", 1000)
            base_price = read_text(data, "basePrice", 8)
            starting_price = read_text(data, "startingPrice", 8)
            price_condition = read_text(data, "startingPriceCondition", 100)
            if base_price and (not base_price.isascii() or not base_price.isdecimal()):
                raise ValueError("기본 단가는 0 이상의 정수로 입력해 주세요.")
            if starting_price and (not starting_price.isascii() or not starting_price.isdecimal()):
                raise ValueError("시작가는 0 이상의 정수로 입력해 주세요.")
            if ("startingPrice" in data or "startingPriceCondition" in data) and bool(starting_price) != bool(price_condition):
                raise ValueError("시작가와 적용 조건을 함께 입력해 주세요.")
            with transaction.atomic():
                guide = guides().get(service__code=code)
                guide.scope, guide.preparation, guide.reference_price = scope, preparation, reference_price
                guide.save(update_fields=["scope", "preparation", "reference_price"])
                if "startingPrice" in data or "startingPriceCondition" in data:
                    guide.starting_price = int(starting_price) if starting_price else None
                    guide.starting_price_condition = price_condition
                    guide.save(update_fields=["starting_price", "starting_price_condition"])
                if "priceVariants" in data:
                    guide.price_variants = read_variants(data["priceVariants"])
                    guide.save(update_fields=["price_variants"])
                if "basePrice" in data:
                    guide.service.base_price = int(base_price) if base_price else None
                    guide.service.save(update_fields=["base_price"])
            return JsonResponse(guide_data(guide))
        if action != "faq" or type(data.get("published")) is not bool:
            raise ValueError("저장 유형을 확인해 주세요.")
        question = read_text(data, "question", 200, required=True)
        alternatives = read_text(data, "alternatives", 1000)
        answer = read_text(data, "answer", 2000, required=True)
        faq_id = data.get("id")
        if faq_id is not None and (type(faq_id) is not int or faq_id < 1):
            raise ValueError("FAQ 번호를 확인해 주세요.")
        faq = ChatFAQ.objects.get(pk=faq_id) if faq_id is not None else ChatFAQ()
        faq.question, faq.alternatives, faq.answer = question, alternatives, answer
        faq.is_published = data["published"]
        faq.save()
        return JsonResponse(faq_data(faq))
    except (ChatFAQ.DoesNotExist, ChatServiceGuide.DoesNotExist):
        return JsonResponse({"error": "수정할 항목을 찾을 수 없습니다."}, status=404)
    except (ValueError, UnicodeError) as error:
        return JsonResponse({"error": str(error) if type(error) is ValueError else "요청을 확인해 주세요."}, status=400)
