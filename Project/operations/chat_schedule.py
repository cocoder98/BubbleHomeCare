import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


WEEKDAYS = "월화수목금토일"
VISIT_DATE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}\s*월\s*\d{1,2}\s*일|오늘|내일|모레|(?:다음\s*주\s*)?[월화수목금토일]요일")


def asks_availability(question):
    return bool(
        re.search(r"예약\s*가능|가능한\s*(?:날짜|일정|시간)|가장\s*빠른\s*(?:날짜|일정|시간)|(?:언제|며칠).*(?:방문|예약|가능)|"
                  r"(?:주말|평일|오늘|내일|모레|요일|\d일|\d{4}-\d{2}-\d{2}).*(?:가능|방문|되|돼|예약|시간)", question)
    )


def requested_visit(question, now=None):
    now = now or datetime.now(ZoneInfo("Asia/Seoul"))
    today = now.date()
    dates = list(VISIT_DATE.finditer(question))
    if len(dates) != 1 or re.search(r"(?:말고|제외|사이|이후|이전|또는|부터|까지|아무때)", question):
        return {}
    value = "".join(dates[0][0].split())
    try:
        if "-" in value:
            day = date.fromisoformat(value)
        elif "월" in value and "일" in value and value[0].isdigit():
            month, day_number = map(int, re.findall(r"\d+", value))
            day = date(today.year, month, day_number)
        elif value.endswith("요일"):
            weekday = WEEKDAYS.index(value[-3])
            if value.startswith("다음주"):
                day = today + timedelta(days=7 - today.weekday() + weekday)
            else:
                day = today + timedelta(days=(weekday - today.weekday()) % 7)
        else:
            day = today + timedelta(days={"오늘": 0, "내일": 1, "모레": 2}[value])
    except ValueError:
        return {}
    if day < today:
        return {}
    visit = {"date": day.isoformat()}
    clocks = list(re.finditer(r"(?:(오전|오후)\s*)?(\d{1,2})(?::([0-5]\d)|\s*시(?:\s*(반|[0-5]?\d\s*분))?)", question))
    if len(clocks) != 1:
        return visit
    period, hour, minutes, suffix = clocks[0].groups()
    hour = int(hour)
    minute = int(minutes or re.sub(r"\D", "", suffix or "") or (30 if suffix == "반" else 0))
    if period:
        if not 1 <= hour <= 12:
            return visit
        hour = hour % 12 + (12 if period == "오후" else 0)
    elif hour <= 12 and minutes is None:
        return visit
    if hour < 24 and datetime.combine(day, datetime.min.time().replace(hour=hour, minute=minute)) >= now.replace(tzinfo=None):
        visit["time"] = f"{hour:02}:{minute:02}"
    return visit
