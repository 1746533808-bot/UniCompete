"""日期规范化与报名时间识别工具。

网页中的日期写法比较杂，这里先做统一预处理，再分别处理：
1. 单个日期：统一转成 YYYY-MM-DD；
2. 日期区间：识别“3月1日至3月20日”这类起止时间，短日期缺年份时按上下文补年份；
3. 报名窗口：只在“报名/截止/提交”等关键词所在句子附近找日期，减少把比赛时间误当成报名时间。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable

_FULLWIDTH_MAP = str.maketrans(
    "０１２３４５６７８９／．－～：　",
    "0123456789/.-~: ",
)

_FULL_DATE_RE = re.compile(
    r"(?P<year>\d{4})\s*[年./\-]\s*(?P<month>\d{1,2})\s*[月./\-]\s*(?P<day>\d{1,2})\s*[日号]?"
)
_COMPACT_DATE_RE = re.compile(r"(?<!\d)(?P<year>\d{4})(?P<month>\d{2})(?P<day>\d{2})(?!\d)")
_SHORT_DATE_RE = re.compile(
    r"(?<![\d./])(?P<month1>\d{1,2})\s*月\s*(?P<day1>\d{1,2})\s*[日号]?"
    r"|(?<![\d./])(?P<month2>\d{1,2})\s*[./]\s*(?P<day2>\d{1,2})(?![\d./])"
)
_RANGE_CONNECTOR_RE = re.compile(r"[至到\-—–~～]|截止|截至|起")
_REGISTRATION_KEYWORD_RE = re.compile(r"报名|申报|提交|截止|截至|时间节点|时间安排")
_DEADLINE_WORD_RE = re.compile(r"截止|截至")


@dataclass(frozen=True)
class DateToken:
    start: int
    end: int
    value: str | None
    has_year: bool
    year: int
    month: int
    day: int


_DIGIT_GAP_RE = re.compile(r"(?<=\d)[ \t\u3000]+(?=\d)")
_URL_RE = re.compile(r"https?://\S+|www\.\S+")


def _to_ascii_digits(text: str) -> str:
    return text.translate(_FULLWIDTH_MAP)


def _prepare_text(text) -> str:
    # 部分网站会把“2026 年 12 月”拆成带空格的“202 6 年 1 2 月”，先合并数字间的空格。
    # URL 里的日期（如 /2026-03-21/xxx.shtml）不是公告时间，先替换成等长空格，避免打乱位置。
    value = _to_ascii_digits(str(text))
    value = _URL_RE.sub(lambda match: " " * len(match.group(0)), value)
    return _DIGIT_GAP_RE.sub("", value)


def _build_iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def normalize_date(value, formats: Iterable[str] | None = None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = _prepare_text(value).strip()
    if not text:
        return None
    cleaned = text.strip("[]()（）【】 ")
    if formats:
        for fmt in formats:
            try:
                return datetime.strptime(cleaned, fmt).date().isoformat()
            except (ValueError, TypeError):
                continue
    match = _FULL_DATE_RE.search(text)
    if match:
        return _build_iso(int(match.group("year")), int(match.group("month")), int(match.group("day")))
    compact = _COMPACT_DATE_RE.search(text)
    if compact:
        return _build_iso(int(compact.group("year")), int(compact.group("month")), int(compact.group("day")))
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except (ValueError, TypeError):
            continue
    return None


def parse_iso_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _prepare_text(value).strip()
    if len(text) >= 10:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            pass
    iso = normalize_date(text)
    if iso:
        try:
            return date.fromisoformat(iso)
        except ValueError:
            return None
    return None


def _find_date_tokens(text: str, default_year: int | None = None) -> list[DateToken]:
    tokens: list[DateToken] = []
    occupied: list[tuple[int, int]] = []
    for match in _FULL_DATE_RE.finditer(text):
        year, month, day = int(match.group("year")), int(match.group("month")), int(match.group("day"))
        iso = _build_iso(year, month, day)
        if iso is None:
            continue
        tokens.append(DateToken(match.start(), match.end(), iso, True, year, month, day))
        occupied.append((match.start(), match.end()))
    fallback_year = default_year or date.today().year
    for match in _SHORT_DATE_RE.finditer(text):
        if any(not (match.end() <= left or match.start() >= right) for left, right in occupied):
            continue
        if match.group("month2") is not None:
            # “3.16”“4/30”这类短日期容易和“3.5%”“雅思>=7.5”混淆，
            # 百分数、比例和“倍”前面的数字不当作日期。
            prev_char = text[match.start() - 1] if match.start() > 0 else ""
            next_char = text[match.end()] if match.end() < len(text) else ""
            if (prev_char and prev_char in "=><≥≤≈约~") or (next_char and next_char in "%％‰倍"):
                continue
        month = int(match.group("month1") or match.group("month2"))
        day = int(match.group("day1") or match.group("day2"))
        iso = _build_iso(fallback_year, month, day)
        if iso is None:
            continue
        tokens.append(DateToken(match.start(), match.end(), iso, False, fallback_year, month, day))
        occupied.append((match.start(), match.end()))
    tokens.sort(key=lambda token: token.start)
    return tokens


def _resolve_pair(first: DateToken, second: DateToken) -> tuple[str | None, str | None]:
    if first.value is None or second.value is None:
        return first.value, second.value
    start = first.value
    end = second.value
    if not second.has_year and first.has_year and end < start:
        bumped = _build_iso(second.year + 1, second.month, second.day)
        if bumped:
            end = bumped
    return start, end


def parse_date_range(
    text: str | None,
    default_year: int | None = None,
    require_connector: bool = False,
) -> tuple[str | None, str | None]:
    if not text:
        return None, None
    normalized = _prepare_text(text)
    tokens = _find_date_tokens(normalized, default_year=default_year)
    if len(tokens) < 2:
        return None, None
    candidates: list[tuple[DateToken, DateToken]] = []
    for first, second in zip(tokens, tokens[1:]):
        gap = normalized[first.end:second.start]
        # 只有中间隔着“至/到/—/-/~/截止”等连接词时才组合成起止区间，
        # 否则两个日期可能属于不同事件（比如报名截止和比赛时间）。
        if len(gap) <= 30 and _RANGE_CONNECTOR_RE.search(gap):
            candidates.append((first, second))
    if candidates:
        first, second = candidates[0]
        return _resolve_pair(first, second)
    if require_connector:
        return None, None
    return _resolve_pair(tokens[0], tokens[1])


def _window_from_chunk(chunk: str, default_year: int | None) -> tuple[str | None, str | None]:
    normalized = _prepare_text(chunk)
    start, end = parse_date_range(normalized, default_year=default_year, require_connector=True)
    if end is not None:
        return start, end
    tokens = _find_date_tokens(normalized, default_year=default_year)
    if not tokens:
        return None, None
    # 文本里只有一个日期时，根据前后词判断它是开始还是截止：
    # “截止/即日起/……前”按截止处理，“……开始”按开始处理，其余默认按截止处理。
    if _DEADLINE_WORD_RE.search(normalized):
        return None, tokens[0].value
    if "即日起" in normalized:
        return None, tokens[0].value
    if any(word in normalized for word in ("前", "之前", "以前")):
        return None, tokens[0].value
    if "开始" in normalized:
        return tokens[0].value, None
    return None, tokens[0].value


def _sentence_chunk(text: str, start: int, limit: int = 160) -> str:
    segment = text[start:start + limit]
    cut = len(segment)
    for boundary in ("。", "；", "\n"):
        position = segment.find(boundary)
        if position != -1:
            cut = min(cut, position + 1)
    return segment[:cut]


def _extract_deadline_phrase(normalized: str, default_year: int | None) -> str | None:
    # 处理“请于 2026年9月17日 前提交”“并于 10月7日 之前完成报名”这类
    # 关键词和日期顺序颠倒的截止表达：日期后面有“前/之前”，前面有“须于/请于/并于”等。
    for token in _find_date_tokens(normalized, default_year=default_year):
        tail = normalized[token.end:token.end + 12]
        head = normalized[max(0, token.start - 14):token.start]
        if any(word in tail for word in ("前", "之前", "以前")) and re.search(
            r"(须于|请于|并于|应于|需于|于|在|截止|截至|最晚)\s*$", head
        ):
            return token.value
    return None


def extract_registration_window(text: str | None, default_year: int | None = None) -> dict[str, str | None]:
    if not text:
        return {"start": None, "end": None}
    normalized = _prepare_text(text)
    for match in _REGISTRATION_KEYWORD_RE.finditer(normalized):
        # 只看关键词所在的句子（最多 160 字），避免把后面比赛安排里的日期误当成报名时间。
        chunk = _sentence_chunk(normalized, match.start())
        start, end = _window_from_chunk(chunk, default_year)
        if end is not None or start is not None:
            if start and end and end < start:
                continue
            return {"start": start, "end": end}
    deadline = _extract_deadline_phrase(normalized, default_year)
    if deadline:
        return {"start": None, "end": deadline}
    start, end = parse_date_range(normalized, default_year=default_year, require_connector=True)
    return {"start": start, "end": end}


def extract_deadline(text: str | None, default_year: int | None = None) -> str | None:
    return extract_registration_window(text, default_year=default_year)["end"]


def offset_date(days: int, base: date | None = None) -> str:
    return ((base or date.today()) + timedelta(days=days)).isoformat()


def days_until(target, today: date | None = None) -> int | None:
    target_date = parse_iso_date(target)
    if target_date is None:
        return None
    return (target_date - (today or date.today())).days
