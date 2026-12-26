import requests

from crawler.base import BaseCrawler

LISTING_HTML = """
<html><body>
<ul class="news">
  <li><a href="/notice/1.html">关于举办2026年全国大学生数学建模竞赛的通知</a><span class="date">2026-03-01</span></li>
  <li><a href="/notice/2.html">关于举办2026年中国大学生计算机设计大赛的通知</a><span class="date">2026-03-05</span></li>
</ul>
</body></html>
"""

DETAIL_HTML = """
<html><body>
<div class="v_news_content">
  <h1>关于举办2026年全国大学生数学建模竞赛的通知</h1>
  <p>报名时间：2026年3月1日至3月20日。</p>
  <p>报名要求：每队由3名本科生组成，具体以通知为准。</p>
</div>
</body></html>
"""


class FakeResponse:
    def __init__(self, text="", status_code=200, encoding="utf-8"):
        self.text = text
        self.status_code = status_code
        self.encoding = encoding
        self.apparent_encoding = encoding
        self.content = text.encode(encoding or "utf-8", errors="replace")


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        if not self.responses:
            raise AssertionError(f"未预期的请求：{url}")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


ROBOTS_ALLOW = FakeResponse("User-agent: *\nAllow: /\n", 200)


def make_source(**overrides):
    source = {
        "id": "sample",
        "name": "示例来源",
        "source_type": "official",
        "base_url": "https://example.edu/",
        "list_url": "https://example.edu/news/",
        "max_items": 10,
        "crawl_interval": 0,
        "list": {
            "item": "ul.news li",
            "title": {"selector": "a", "attr": None},
            "link": {"selector": "a", "attr": "href"},
            "date": {"selector": "span.date", "attr": None},
            "date_formats": ["%Y-%m-%d"],
        },
        "filters": {"include": [], "exclude": []},
    }
    source.update(overrides)
    return source


def make_crawler(responses, source=None, **kwargs):
    session = FakeSession(responses)
    crawler = BaseCrawler(source or make_source(), session=session, sleep_func=lambda seconds: None, **kwargs)
    return crawler, session


def test_crawl_parses_listing_and_respects_robots():
    crawler, session = make_crawler([ROBOTS_ALLOW, FakeResponse(LISTING_HTML)])
    result = crawler.crawl()
    assert result.status == "ok"
    assert len(result.items) == 2
    assert result.items[0]["title"] == "关于举办2026年全国大学生数学建模竞赛的通知"
    assert result.items[0]["url"] == "https://example.edu/notice/1.html"
    assert result.requests_made == 2
    assert session.calls == ["https://example.edu/robots.txt", "https://example.edu/news/"]
    assert "2" in result.message


def test_crawl_respects_robots_disallow():
    robots = FakeResponse("User-agent: *\nDisallow: /private/\n", 200)
    source = make_source(list_url="https://example.edu/private/news.html")
    crawler, session = make_crawler([robots], source=source)
    result = crawler.crawl()
    assert result.status == "skipped"
    assert "robots" in result.message.lower()
    assert result.items == []
    assert session.calls == ["https://example.edu/robots.txt"]


def test_crawl_robots_server_error_is_conservative():
    crawler, session = make_crawler([FakeResponse("error", 500)])
    result = crawler.crawl()
    assert result.status == "skipped"
    assert session.calls == ["https://example.edu/robots.txt"]


def test_crawl_robots_404_allows_fetching():
    crawler, session = make_crawler([FakeResponse("not found", 404), FakeResponse(LISTING_HTML)])
    result = crawler.crawl()
    assert result.status == "ok"
    assert len(result.items) == 2


def test_request_timeout_retries_then_succeeds():
    sleeps = []
    session = FakeSession([ROBOTS_ALLOW, requests.Timeout("timed out"), FakeResponse(LISTING_HTML)])
    crawler = BaseCrawler(
        make_source(max_retries=2), session=session, sleep_func=sleeps.append
    )
    result = crawler.crawl()
    assert result.status == "ok"
    assert len(result.items) == 2
    assert result.requests_made == 3
    assert session.calls == [
        "https://example.edu/robots.txt",
        "https://example.edu/news/",
        "https://example.edu/news/",
    ]
    assert len(sleeps) >= 1


def test_5xx_retries_then_succeeds():
    crawler, session = make_crawler(
        [ROBOTS_ALLOW, FakeResponse("bad gateway", 502), FakeResponse(LISTING_HTML)],
        source=make_source(max_retries=2),
    )
    result = crawler.crawl()
    assert result.status == "ok"
    assert result.requests_made == 3


def test_5xx_retries_exhausted_fails():
    crawler, session = make_crawler(
        [ROBOTS_ALLOW, FakeResponse("bad gateway", 502), FakeResponse("bad gateway", 502)],
        source=make_source(max_retries=1),
    )
    result = crawler.crawl()
    assert result.status == "failed"
    assert "502" in result.message
    assert result.requests_made == 3
    assert result.items == []


def test_403_stops_without_retry():
    crawler, session = make_crawler([ROBOTS_ALLOW, FakeResponse("forbidden", 403)])
    result = crawler.crawl()
    assert result.status == "blocked"
    assert "403" in result.message
    assert result.requests_made == 2
    assert session.calls.count("https://example.edu/news/") == 1


def test_429_stops_without_retry():
    crawler, session = make_crawler([ROBOTS_ALLOW, FakeResponse("too many requests", 429)])
    result = crawler.crawl()
    assert result.status == "blocked"
    assert "429" in result.message
    assert session.calls.count("https://example.edu/news/") == 1


def test_404_is_reported_as_failure():
    crawler, _ = make_crawler([ROBOTS_ALLOW, FakeResponse("not found", 404)])
    result = crawler.crawl()
    assert result.status == "failed"
    assert "404" in result.message


def test_proxy_error_is_retried():
    crawler, session = make_crawler(
        [ROBOTS_ALLOW, requests.exceptions.ProxyError("proxy down"), FakeResponse(LISTING_HTML)],
        source=make_source(max_retries=2),
    )
    result = crawler.crawl()
    assert result.status == "ok"
    assert result.requests_made == 3


def test_max_items_limits_records():
    crawler, _ = make_crawler([ROBOTS_ALLOW, FakeResponse(LISTING_HTML)], source=make_source(max_items=1))
    result = crawler.crawl()
    assert result.status == "ok"
    assert len(result.items) == 1


def test_detail_page_enrichment():
    source = make_source(
        detail={"enabled": True, "max_items": 1, "content_selector": "div.v_news_content"}
    )
    crawler, session = make_crawler(
        [ROBOTS_ALLOW, FakeResponse(LISTING_HTML), FakeResponse(DETAIL_HTML)], source=source
    )
    result = crawler.crawl()
    assert result.status == "ok"
    first = result.items[0]
    assert first["registration_start"] == "2026-03-01"
    assert first["registration_end"] == "2026-03-20"
    assert first["requirements"].startswith("报名要求")
    assert first["detail_fetched"] is True
    assert result.requests_made == 3
    assert session.calls[-1] == "https://example.edu/notice/1.html"


def test_detail_access_denied_keeps_listing():
    source = make_source(
        detail={"enabled": True, "max_items": 1, "content_selector": "div.v_news_content"}
    )
    crawler, _ = make_crawler([ROBOTS_ALLOW, FakeResponse(LISTING_HTML), FakeResponse("forbidden", 403)], source=source)
    result = crawler.crawl()
    assert result.status == "ok"
    assert len(result.items) == 2
    assert "registration_end" not in result.items[0]


def test_empty_listing_reports_empty():
    crawler, _ = make_crawler([ROBOTS_ALLOW, FakeResponse("<html><body>改版后的页面</body></html>")])
    result = crawler.crawl()
    assert result.status == "empty"
    assert "结构" in result.message


def test_missing_list_url_fails():
    source = make_source(base_url="", list_url="")
    crawler, session = make_crawler([], source=source)
    result = crawler.crawl()
    assert result.status == "failed"
    assert session.calls == []


def test_respect_robots_false_skips_robots_request():
    crawler, session = make_crawler([FakeResponse(LISTING_HTML)], respect_robots=False)
    result = crawler.crawl()
    assert result.status == "ok"
    assert session.calls == ["https://example.edu/news/"]
