"""网页清洗、列表/详情解析以及去重辅助函数。

去重分成两类：
- URL 去重：先把链接规范化（去掉锚点、utm 参数、末尾斜杠差异），再算 SHA-1 作为唯一标识；
- 标题去重：标题规范化后计算相似度，并结合“预通知/讲座/培训”等类型词和“更新/补充/第二轮”等版本词判断。
"""
from __future__ import annotations

import hashlib
import html as html_lib
import re
from datetime import datetime
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

from config.catalog import normalize_title
from parser.date_parser import extract_registration_window, normalize_date

_WHITESPACE_RE = re.compile(r"\s+")
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_TAG_RE = re.compile(r"<[^>]+>")
_REQUIREMENT_KEYWORDS = [
    "参赛对象",
    "参赛资格",
    "参赛要求",
    "报名要求",
    "报名对象",
    "报名资格",
    "参赛条件",
    "报名条件",
]


def clean_text(text) -> str:
    if text is None:
        return ""
    value = html_lib.unescape(str(text))
    value = _TAG_RE.sub(" ", value)
    value = _WHITESPACE_RE.sub(" ", value)
    value = value.replace("\u3000", " ").replace("\xa0", " ")
    value = _ZERO_WIDTH_RE.sub("", value)
    return _WHITESPACE_RE.sub(" ", value).strip()


def extract_text(html_text: str) -> str:
    soup = BeautifulSoup(html_text or "", "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    root = soup.body or soup
    return clean_text(root.get_text(" ", strip=True))


def normalize_url(url: str | None, base_url: str | None = None) -> str:
    # 同一公告可能带 ?utm_source=...、#top、末尾斜杠或大小写不同的域名，
    # 规范化后再做去重，避免这些细节导致重复入库。
    raw = str(url or "").strip()
    if not raw:
        return ""
    joined = urljoin(base_url, raw) if base_url else raw
    parsed = urlparse(joined)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    query_items = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    query = urlencode(query_items)
    return urlunparse((scheme, netloc, path, "", query, ""))


def url_hash(url: str) -> str:
    # 数据库里 url_hash 列有唯一约束，同一规范化 URL 只保留第一条公告。
    return hashlib.sha1(normalize_url(url).encode("utf-8")).hexdigest()


def title_similarity(first: str | None, second: str | None) -> float:
    # 去掉标点和空格后计算字符序列相似度，返回 0~1 的小数。
    left = normalize_title(first)
    right = normalize_title(second)
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


_VERSION_MARKERS = (
    "更新",
    "修订",
    "补充",
    "更正",
    "新版",
    "第二轮",
    "第三轮",
    "延期",
    "变更",
    "调整",
    "修改",
    "重发",
    "追加",
    "版",
    "最新",
)
_DISTINCT_MARKERS = (
    "预通知",
    "预告",
    "预赛",
    "初赛",
    "复赛",
    "决赛",
    "培训",
    "讲座",
    "论坛",
    "研讨会",
    "启动会",
    "颁奖",
    "公示",
    "名单",
    "获奖",
)


def is_duplicate_title(first: str | None, second: str | None, threshold: float = 0.9) -> bool:
    """判断两条标题是否重复。

    单纯用相似度会把“通知”和“预通知”、“通知”和“培训通知”误判为重复，
    因此先比较类型词；如果一个是另一个的子串，只有多出来的是“更新/补充/修订”等
    版本说明词时才认为是重复公告。
    """
    left = normalize_title(first)
    right = normalize_title(second)
    if not left or not right:
        return False
    if left == right:
        return True
    distinct_left = {marker for marker in _DISTINCT_MARKERS if marker in left}
    distinct_right = {marker for marker in _DISTINCT_MARKERS if marker in right}
    if distinct_left != distinct_right:
        return False
    ratio = SequenceMatcher(None, left, right).ratio()
    if ratio < threshold:
        return False
    shorter, longer = (left, right) if len(left) <= len(right) else (right, left)
    if shorter in longer:
        extra = longer.replace(shorter, "", 1)
        return any(marker in extra for marker in _VERSION_MARKERS)
    return True


def _select_value(node, spec) -> str:
    if not spec:
        return ""
    if isinstance(spec, str):
        spec = {"selector": spec}
    selector = spec.get("selector")
    element = node.select_one(selector) if selector else node
    if element is None:
        return ""
    attr = spec.get("attr")
    if attr:
        value = element.get(attr)
        return "" if value is None else str(value)
    return element.get_text(" ", strip=True)


def extract_records(
    html_text: str,
    source_config: dict,
    list_url: str | None = None,
    crawl_time: str | None = None,
) -> list[dict]:
    list_config = source_config.get("list") or {}
    item_selector = list_config.get("item")
    if not item_selector or not html_text:
        return []
    soup = BeautifulSoup(html_text, "lxml")
    base_url = list_url or source_config.get("list_url") or source_config.get("base_url") or ""
    filters = source_config.get("filters") or {}
    include = [clean_text(word) for word in filters.get("include", []) if word]
    exclude = [clean_text(word) for word in filters.get("exclude", []) if word]
    date_formats = list_config.get("date_formats")
    now_text = crawl_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    source_type = source_config.get("source_type", "official")
    source_name = source_config.get("name") or source_config.get("id") or ""
    seen: set[str] = set()
    records: list[dict] = []
    for node in soup.select(item_selector):
        title = clean_text(_select_value(node, list_config.get("title")))
        href = _select_value(node, list_config.get("link")).strip()
        if not title or not href:
            continue
        date_spec = list_config.get("date")
        date_text = clean_text(_select_value(node, date_spec)) if date_spec else ""
        # 配置了日期规则的列表页里，没有日期的 li 多为导航或广告项，直接跳过。
        if date_spec and not date_text:
            continue
        if include and not any(word in title for word in include):
            continue
        if exclude and any(word in title for word in exclude):
            continue
        url = normalize_url(href, base_url=base_url)
        if not url:
            continue
        digest = url_hash(url)
        if digest in seen:
            continue
        seen.add(digest)
        publish_date = normalize_date(date_text, date_formats) if date_text else None
        records.append(
            {
                "title": title,
                "url": url,
                "url_hash": digest,
                "publish_date": publish_date,
                "source_key": source_config.get("id"),
                "source_name": source_name,
                "source_type": source_type,
                "source_url": source_config.get("base_url") or base_url,
                "crawl_time": now_text,
            }
        )
    return records


def extract_requirements(text: str, keywords: list[str] | None = None) -> str | None:
    cleaned = clean_text(text)
    for keyword in keywords or _REQUIREMENT_KEYWORDS:
        index = cleaned.find(keyword)
        if index == -1:
            continue
        snippet = cleaned[index:index + 220].strip()
        snippet = snippet.lstrip("：: ")
        if len(snippet) > 200:
            snippet = snippet[:200].rstrip() + "…"
        if snippet:
            return snippet
    return None


def extract_detail_info(
    html_text: str,
    source_config: dict | None = None,
    default_year: int | None = None,
) -> dict:
    detail_config = (source_config or {}).get("detail") or {}
    soup = BeautifulSoup(html_text or "", "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    # 不同学校/网站的正文容器类名不同，优先用数据源配置的 content_selector，
    # 找不到再按常见类名尝试，尽量把导航、页脚等内容排除在外。
    selector = detail_config.get("content_selector")
    container = soup.select_one(selector) if selector else None
    if container is None:
        container = soup.select_one(
            "article, div.v_news_content, div.content-con, div.news_content, "
            "div.article-content, div.content, main"
        )
    if container is None:
        container = soup.body or soup
    content_text = clean_text(container.get_text(" ", strip=True))
    window = extract_registration_window(content_text, default_year=default_year)
    requirements = extract_requirements(content_text, detail_config.get("requirements_keywords"))
    return {
        "text": content_text,
        "registration_start": window["start"],
        "registration_end": window["end"],
        "requirements": requirements,
    }
