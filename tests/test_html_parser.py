from parser.html_parser import (
    clean_text,
    extract_detail_info,
    extract_records,
    extract_requirements,
    is_duplicate_title,
    normalize_url,
    title_similarity,
    url_hash,
)

LIST_HTML = """
<html><body>
<nav><ul class="news"><li><a href="/nav">导航</a></li></ul></nav>
<ul class="news">
  <li><a href="/notice/1.html">关于举办2026年全国大学生数学建模竞赛的通知</a><span class="date">2026-03-01</span></li>
  <li><a href="notice/2.html">关于举办2026年中国大学生计算机设计大赛的通知</a><span class="date">2026年3月5日</span></li>
  <li><a href="/notice/3.html">获奖学生名单公示</a><span class="date">2026-03-06</span></li>
  <li><a href="/notice/1.html?utm_source=feed#top">重复链接的公告</a><span class="date">2026-03-07</span></li>
  <li><a href="/notice/4.html">缺少日期的公告</a><span class="date">待定</span></li>
</ul>
</body></html>
"""


def make_source(**overrides):
    source = {
        "id": "sample",
        "name": "示例来源",
        "source_type": "official",
        "base_url": "https://example.edu/",
        "list_url": "https://example.edu/news/",
        "list": {
            "item": "ul.news li",
            "title": {"selector": "a", "attr": None},
            "link": {"selector": "a", "attr": "href"},
            "date": {"selector": "span.date", "attr": None},
            "date_formats": ["%Y-%m-%d"],
        },
        "filters": {"include": [], "exclude": ["名单"]},
    }
    source.update(overrides)
    return source


def test_clean_text():
    raw = "  <b>通知</b>&nbsp;&nbsp;报名\u200b时间：\n 2026年3月1日 &amp; 截止  "
    assert clean_text(raw) == "通知 报名时间： 2026年3月1日 & 截止"
    assert clean_text(None) == ""


def test_normalize_url_and_hash():
    assert normalize_url("/a/b/", base_url="https://example.edu/news/") == "https://example.edu/a/b"
    assert normalize_url("https://EXAMPLE.com/a?utm_source=x&id=2#part") == "https://example.com/a?id=2"
    assert normalize_url("notice/1.html", base_url="https://example.edu/news/") == "https://example.edu/news/notice/1.html"
    first = normalize_url("https://example.com/a/?utm_medium=email#frag")
    second = normalize_url("https://example.com/a")
    assert first == second
    assert url_hash(first) == url_hash(second)


def test_title_similarity():
    base = "关于举办2026年全国大学生数学建模竞赛的通知"
    assert title_similarity(base, base) == 1.0
    assert title_similarity(base, "关于举办2026年全国大学生数学建模竞赛的通知（更新）") > 0.9
    assert title_similarity(base, "全国大学生英语竞赛报名通知") < 0.6
    assert title_similarity("", base) == 0.0


def test_is_duplicate_title_distinguishes_pre_notice_and_updates():
    assert is_duplicate_title("4C2026通知", "4C2026预通知") is False
    assert is_duplicate_title("4C2026通知", "4C2026通知！") is True
    assert is_duplicate_title("关于举办2026年数学建模竞赛的通知", "关于举办2026年数学建模竞赛的通知（更新）") is True
    assert is_duplicate_title("关于举办2026年数学建模竞赛的通知", "关于举办2026年数学建模竞赛的通知（补充）") is True
    assert is_duplicate_title("关于举办2026年数学建模竞赛的通知（第二轮）", "关于举办2026年数学建模竞赛的通知") is True
    assert is_duplicate_title("关于举办2026年数学建模竞赛的通知", "关于举办2026年数学建模竞赛培训的通知") is False
    assert is_duplicate_title("关于举办2026年数学建模竞赛的通知", "关于举办2026年数学建模竞赛的通知（更新版）") is True
    assert is_duplicate_title("数学建模竞赛报名通知", "全国大学生英语竞赛报名通知") is False
    assert is_duplicate_title("", "任意标题") is False


def test_extract_records_filters_resolves_and_dedupes():
    records = extract_records(LIST_HTML, make_source(), crawl_time="2026-12-25 10:00:00")
    titles = [item["title"] for item in records]
    assert "关于举办2026年全国大学生数学建模竞赛的通知" in titles
    assert "关于举办2026年中国大学生计算机设计大赛的通知" in titles
    assert "获奖学生名单公示" not in titles
    assert "导航" not in titles
    assert len(records) == 3
    first = records[0]
    assert first["url"] == "https://example.edu/notice/1.html"
    assert first["publish_date"] == "2026-03-01"
    assert first["source_name"] == "示例来源"
    second = records[1]
    assert second["url"] == "https://example.edu/news/notice/2.html"
    assert second["publish_date"] == "2026-03-05"
    missing_date = records[2]
    assert missing_date["publish_date"] is None
    assert missing_date["title"] == "缺少日期的公告"


def test_extract_records_include_filter():
    source = make_source(filters={"include": ["数学建模"], "exclude": []})
    records = extract_records(LIST_HTML, source)
    assert [item["title"] for item in records] == ["关于举办2026年全国大学生数学建模竞赛的通知"]


def test_extract_records_empty_or_invalid_html():
    assert extract_records("", make_source()) == []
    broken_source = make_source(list={})
    assert extract_records(LIST_HTML, broken_source) == []


def test_extract_requirements():
    text = "报名要求：每队由2～3名本科生组成，具体以通知为准。其他内容"
    snippet = extract_requirements(text)
    assert snippet is not None
    assert snippet.startswith("报名要求")
    assert "每队由2～3名本科生组成" in snippet
    priority = extract_requirements("参赛对象：全日制本科生。报名要求：每队3人。")
    assert priority.startswith("参赛对象")
    assert extract_requirements("没有相关关键词") is None


def test_extract_detail_info_uses_content_selector():
    html = """
    <html><body>
      <nav>参赛要求 导航菜单</nav>
      <div class="v_news_content">
        <h1>关于举办2026年竞赛的通知</h1>
        <p>报名时间：2026年3月1日至3月20日。</p>
        <p>报名要求：每队由2～3名本科生组成，具体以通知为准。</p>
      </div>
    </body></html>
    """
    source = {"detail": {"content_selector": "div.v_news_content"}}
    info = extract_detail_info(html, source, default_year=2026)
    assert info["registration_start"] == "2026-03-01"
    assert info["registration_end"] == "2026-03-20"
    assert info["requirements"].startswith("报名要求")
    assert "导航菜单" not in info["text"]
    assert "关于举办2026年竞赛的通知" in info["text"]


def test_extract_detail_info_without_dates():
    info = extract_detail_info("<html><body><div class='v_news_content'>暂无时间信息</div></body></html>")
    assert info["registration_start"] is None
    assert info["registration_end"] is None
    assert info["requirements"] is None
