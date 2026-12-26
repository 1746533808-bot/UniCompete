import pytest

from crawler.base import CrawlResult
from services import pipeline
from services.pipeline import clean_schedule_fields, ingest_item, run_crawl, sync_catalog, sync_evidence

CATALOG = [
    {
        "id": "cumcm",
        "name": "全国大学生数学建模竞赛",
        "category": "数学建模",
        "organizer": "中国工业与应用数学学会",
        "official_url": "https://www.mcm.edu.cn/",
    },
    {
        "id": "jsjds",
        "name": "中国大学生计算机设计大赛",
        "category": "计算机与程序设计",
        "organizer": "中国大学生计算机设计大赛组织委员会",
        "official_url": "https://jsjds.blcu.edu.cn/",
    },
]

SOURCE = {
    "id": "fake",
    "name": "测试来源",
    "source_type": "official",
    "base_url": "https://example.edu/",
    "list_url": "https://example.edu/news/",
    "enabled": True,
    "catalog_hint": None,
    "max_items": 10,
    "crawl_interval": 0,
}

ITEMS = [
    {
        "title": "关于举办2026年全国大学生数学建模竞赛的通知",
        "url": "https://example.edu/a",
        "publish_date": "2026-03-01",
        "registration_start": "2026-03-01",
        "registration_end": "2026-03-20",
        "requirements": "每队限3人。",
    },
    {"title": "另一条同样链接的公告", "url": "https://example.edu/a", "publish_date": "2026-03-02"},
    {
        "title": "关于举办2026年全国大学生数学建模竞赛的通知（更新）",
        "url": "https://example.edu/b",
        "publish_date": "2026-03-03",
    },
    {"title": "人工智能前沿讲座", "url": "https://example.edu/c", "publish_date": "2026-03-04"},
    {
        "title": "关于2026年中国大学生计算机设计大赛报名的通知",
        "url": "https://example.edu/d",
        "publish_date": "2026-04-01",
        "registration_start": "2026-05-10",
        "registration_end": "2026-04-01",
    },
    {"title": "   ", "url": "https://example.edu/e"},
]


class FakeCrawler:
    def __init__(self, result):
        self.result = result

    def crawl(self):
        return self.result


def make_result(items, source=None):
    return CrawlResult(
        source=source or SOURCE,
        items=items,
        status="ok",
        message=f"解析到 {len(items)} 条公告",
        started_at="2026-12-25 10:00:00",
        finished_at="2026-12-25 10:00:05",
        requests_made=2,
    )


def test_clean_schedule_fields():
    cleaned = clean_schedule_fields(
        {
            "registration_start": "2026-05-10",
            "registration_end": "2026-04-01",
            "competition_date": "2026年6月1日",
            "requirements": "  <b>要求</b>  ",
        }
    )
    assert cleaned == {
        "registration_start": None,
        "registration_end": "2026-04-01",
        "competition_date": "2026-06-01",
        "requirements": "要求",
    }
    assert clean_schedule_fields({}) == {
        "registration_start": None,
        "registration_end": None,
        "competition_date": None,
        "requirements": None,
    }


def test_run_crawl_ingests_cleans_and_dedupes(db):
    result = make_result(ITEMS)
    summaries = run_crawl(
        db,
        sources=[SOURCE],
        catalog=CATALOG,
        crawler_factory=lambda source_config: FakeCrawler(result),
    )
    assert len(summaries) == 1
    summary = summaries[0]
    assert summary["status"] == "ok"
    assert summary["items_found"] == 6
    assert summary["items_new"] == 2
    assert summary["duplicate_url"] == 1
    assert summary["duplicate_title"] == 1
    assert summary["duplicates"] == 2
    assert summary["unmatched"] == 1
    assert summary["invalid"] == 1
    assert summary["errors"] == 0
    assert summary["requests_made"] == 2
    assert db.count_competitions() == 2
    assert db.count_announcements() == 2
    math_competition = db.get_competition_by_catalog("cumcm")
    design_competition = db.get_competition_by_catalog("jsjds")
    assert math_competition["name"] == "全国大学生数学建模竞赛"
    assert design_competition["name"] == "中国大学生计算机设计大赛"
    math_schedule = db.get_schedule(math_competition["id"])
    assert math_schedule["registration_start"] == "2026-03-01"
    assert math_schedule["registration_end"] == "2026-03-20"
    assert math_schedule["requirements"] == "每队限3人。"
    assert math_schedule["is_demo"] == 0
    design_schedule = db.get_schedule(design_competition["id"])
    assert design_schedule["registration_start"] is None
    assert design_schedule["registration_end"] == "2026-04-01"
    logs = db.list_crawl_logs()
    assert len(logs) == 1
    assert logs[0]["items_new"] == 2
    assert logs[0]["items_found"] == 6
    assert db.get_source("fake")["last_status"] == "ok"

    second_summaries = run_crawl(
        db,
        sources=[SOURCE],
        catalog=CATALOG,
        crawler_factory=lambda source_config: FakeCrawler(result),
    )
    second = second_summaries[0]
    assert second["items_new"] == 0
    assert second["duplicate_url"] == 3
    assert second["duplicate_title"] == 1
    assert second["unmatched"] == 1
    assert second["invalid"] == 1
    assert db.count_announcements() == 2
    assert db.count_competitions() == 2
    assert len(db.list_crawl_logs()) == 2


def test_catalog_hint_maps_unmatched_title(db):
    hinted_source = dict(
        SOURCE,
        id="hinted",
        name="使用目录提示的来源",
        catalog_hint="jsjds",
        base_url="https://example2.edu/",
        list_url="https://example2.edu/news/",
    )
    items = [{"title": "4C2026通知", "url": "https://example2.edu/4c", "publish_date": "2026-03-01"}]
    result = make_result(items, source=hinted_source)
    summaries = run_crawl(
        db,
        source_keys=["hinted"],
        sources=[SOURCE, hinted_source],
        catalog=CATALOG,
        crawler_factory=lambda source_config: FakeCrawler(result),
    )
    assert len(summaries) == 1
    assert summaries[0]["items_new"] == 1
    announcements = db.list_announcements()
    assert announcements[0]["competition_name"] == "中国大学生计算机设计大赛"
    assert announcements[0]["title"] == "4C2026通知"


def test_ingest_item_outcomes(db):
    db.sync_sources([SOURCE])
    source_row = db.get_source("fake")
    assert ingest_item(db, {"title": "", "url": "https://x.example/1"}, SOURCE, source_row, CATALOG) == "invalid"
    assert ingest_item(db, {"title": "标题", "url": ""}, SOURCE, source_row, CATALOG) == "invalid"
    assert ingest_item(db, {"title": "无关讲座", "url": "https://x.example/2"}, SOURCE, source_row, CATALOG) == "unmatched"
    first = {"title": "2026年全国大学生数学建模竞赛通知", "url": "https://x.example/3"}
    assert ingest_item(db, first, SOURCE, source_row, CATALOG) == "inserted"
    assert ingest_item(db, first, SOURCE, source_row, CATALOG) == "duplicate_url"
    similar = {"title": "2026年全国大学生数学建模竞赛通知（补充）", "url": "https://x.example/4"}
    assert ingest_item(db, similar, SOURCE, source_row, CATALOG) == "duplicate_title"


def test_ingest_detail_provenance(db):
    db.sync_sources([SOURCE])
    source_row = db.get_source("fake")
    raw = {
        "title": "2026年中国大学生计算机设计大赛报名通知",
        "url": "https://x.example/detail",
        "detail_fetched": True,
        "registration_start": "2026-09-01",
        "registration_end": "2026-09-30",
        "requirements": "每队3人",
    }
    assert ingest_item(db, raw, SOURCE, source_row, CATALOG) == "inserted"
    competition = db.get_competition_by_catalog("jsjds")
    schedule = db.get_schedule(competition["id"])
    assert schedule["source_url"] == "https://x.example/detail"
    assert "自动提取" in schedule["source_note"]
    assert schedule["registration_start"] == "2026-09-01"
    assert schedule["registration_end"] == "2026-09-30"


def test_run_crawl_isolates_single_item_errors(db, monkeypatch):
    original = pipeline.ingest_item

    def flaky(db_arg, raw_item, source_config, source_row, catalog, catalog_index, crawl_time, threshold=None):
        if raw_item.get("title") == "触发异常":
            raise RuntimeError("模拟入库异常")
        return original(db_arg, raw_item, source_config, source_row, catalog, catalog_index, crawl_time, threshold)

    monkeypatch.setattr(pipeline, "ingest_item", flaky)
    items = [
        {"title": "2026年全国大学生数学建模竞赛通知", "url": "https://x.example/ok1"},
        {"title": "触发异常", "url": "https://x.example/boom"},
        {"title": "2026年中国大学生计算机设计大赛通知", "url": "https://x.example/ok2"},
    ]
    summaries = run_crawl(
        db,
        sources=[SOURCE],
        catalog=CATALOG,
        crawler_factory=lambda source_config: FakeCrawler(make_result(items)),
    )
    summary = summaries[0]
    assert summary["status"] == "ok"
    assert summary["errors"] == 1
    assert summary["items_new"] == 2
    assert db.count_announcements() == 2


def test_sync_catalog_and_evidence(db):
    mapping = sync_catalog(db, CATALOG)
    assert mapping == {
        "cumcm": db.get_competition_by_catalog("cumcm")["id"],
        "jsjds": db.get_competition_by_catalog("jsjds")["id"],
    }
    evidence = [
        {
            "competition_id": "cumcm",
            "indicator": "organizer",
            "status": "verified",
            "organizer_verified": 1,
            "evidence": "官网信息",
            "source_url": "https://www.mcm.edu.cn/",
            "publisher": "官网",
            "year": 2026,
        },
        {
            "competition_id": "unknown",
            "indicator": "history",
            "status": "unknown",
            "evidence": "无效引用",
        },
    ]
    assert sync_evidence(db, evidence, CATALOG) == 1
    records = db.get_authority_records(mapping["cumcm"])
    assert len(records) == 1
    assert records[0]["status"] == "verified"
    assert records[0]["checked_at"] is not None


def test_run_crawl_unknown_source_warns_and_returns_empty(db):
    summaries = run_crawl(
        db,
        source_keys=["does-not-exist"],
        sources=[SOURCE],
        catalog=CATALOG,
        crawler_factory=lambda source_config: FakeCrawler(make_result([])),
    )
    assert summaries == []


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)
