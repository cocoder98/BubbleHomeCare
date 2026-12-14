import re


def normalize(text):
    return "".join(character for character in text.casefold() if character.isalnum())


def find_variant(question, variants):
    normalized = normalize(question)
    matches = [
        (len(alias), variant["label"])
        for variant in variants
        for wording in [variant["label"], *variant["aliases"]]
        if (alias := normalize(wording)) and alias in normalized
    ]
    if not matches:
        return None
    longest = max(length for length, _ in matches)
    labels = {label for length, label in matches if length == longest}
    return next(iter(labels)) if len(labels) == 1 else None


def format_variant_quote(variant, quantity):
    minimum = variant["minimum"] * quantity
    maximum = variant["maximum"]
    if maximum is None:
        amount = f"{minimum:,}원부터예요"
    elif maximum == variant["minimum"]:
        amount = f"{minimum:,}원이에요"
    else:
        amount = f"{minimum:,}~{maximum * quantity:,}원이에요"
    condition = f' ({variant["condition"]})' if variant["condition"] else ""
    return f'{variant["label"]} {quantity}대는 기존 안내 기준 총 {amount}{condition}. 최종 견적은 접수 후 확인해 드려요.'


def variant_context(question):
    # Weight-specific rates apply to drum and top-load washers.
    capacity = re.search(r"(?<!\d)(\d{1,3})\s*(?:kg|킬로그램|킬로)", question, re.IGNORECASE)
    if not capacity:
        return question
    weight = int(capacity[1])
    normalized = normalize(question)
    if weight >= 15 and not any(word in normalized for word in ("빌트인", "트윈워시", "꼬망스", "벽걸이드럼")):
        if "통돌이" in normalized or "일반세탁기" in normalized:
            return question + " 통돌이 15kg 이상"
        if "드럼" in normalized:
            return question + " 드럼 15kg 이상"
    return question


def read_variants(rows):
    if not isinstance(rows, list) or len(rows) > 30:
        raise ValueError("세부 요금은 최대 30개까지 등록할 수 있어요.")
    variants = []
    labels = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("세부 요금 형식을 확인해 주세요.")
        label, aliases, condition = (row.get(field, "") for field in ("label", "aliases", "condition"))
        minimum, maximum = row.get("minimum"), row.get("maximum")
        if not all(isinstance(value, str) for value in (label, aliases, condition)):
            raise ValueError("유형, 유사 표현, 조건을 확인해 주세요.")
        label, condition = label.strip(), condition.strip()
        if not label or len(label) > 80 or len(aliases) > 300 or len(condition) > 100 or normalize(label) in labels:
            raise ValueError("세부 유형 이름과 조건을 확인해 주세요. 이름은 중복될 수 없어요.")
        if type(minimum) is not int or not 0 <= minimum <= 99_999_999:
            raise ValueError("최저가를 0 이상의 정수로 입력해 주세요.")
        if maximum is not None and (type(maximum) is not int or not minimum <= maximum <= 99_999_999):
            raise ValueError("최고가는 최저가 이상으로 입력해 주세요.")
        labels.add(normalize(label))
        variants.append({"label": label, "aliases": [item.strip() for item in aliases.split(",") if item.strip()],
                         "minimum": minimum, "maximum": maximum, "condition": condition})
    return variants
