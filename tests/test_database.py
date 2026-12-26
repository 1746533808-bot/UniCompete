import sqlite3

import pytest

from database.models import SCHEMA_SQL


def _make_sources():
    return [
        {
            "id": "s1",
            "name": "来源一",
            "base_url": "https://s1.example/",
            "source_type": "official",
            "enabled": True,
            "note": "官方来源",
        },
        {
            "id": "s2",
            "name": "来源二",
            "base_url": "https://s2.example/",
            "source_type": "university",
            "enabled": False,
            "note": "高校来源",
        },
    ]


def test_upsert_competition_preserves_existing_fields(db):
    first_id = db.upsert_competition(
        "竞赛甲",
        category="数学建模",
        organizer="主办方甲",
        official_url="https://a.example/",
        catalog_id="cat_a",
    )
    second_id = db.upsert_competition("竞赛甲")
    assert first_id == second_id
    row = db.get_competition(first_id)
    assert row["category"] == "数学建模"
    assert row["organizer"] == "主办方甲"
    assert row["official_url"] == "https://a.example/"
    assert row["catalog_id"] == "cat_a"
    assert db.get_competition_by_name("竞赛甲")["id"] == first_id
    assert db.get_competition_by_catalog("cat_a")["id"] == first_id
    with pytest.raises(ValueError):
        db.upsert_competition("   ")


def test_list_competitions_search_category_and_counts(db):
    first = db.upsert_competition("数学建模竞赛", category="数学建模", organizer="学会甲")
    second = db.upsert_competition("程序设计竞赛", category="计算机与程序设计", organizer="学会乙")
    third = db.upsert_competition("无类别竞赛")
    source_id = db.sync_sources(_make_sources())
    assert source_id == 2
    source = db.get_source("s1")
    db.insert_announcement(first, source["id"], "数学建模报名通知", "https://s1.example/1", "hash1", "2026-03-01", "2026-03-02 10:00:00")
    assert [row["name"] for row in db.list_competitions(search="数学")] == ["数学建模竞赛"]
    assert [row["name"] for row in db.list_competitions(search="学会乙")] == ["程序设计竞赛"]
    assert [row["name"] for row in db.list_competitions(category="数学建模")] == ["数学建模竞赛"]
    all_rows = {row["id"]: row for row in db.list_competitions()}
    assert all_rows[first]["announcement_count"] == 1
    assert all_rows[first]["latest_publish_date"] == "2026-03-01"
    assert all_rows[second]["announcement_count"] == 0
    assert all_rows[third]["category"] is None
    categories = {item["category"]: item["count"] for item in db.get_categories()}
    assert categories == {"数学建模": 1, "计算机与程序设计": 1}
    assert db.count_competitions() == 3


def test_sources_sync_and_crawl_logs(db):
    assert db.sync_sources(_make_sources()) == 2
    sources = db.list_sources()
    assert [row["source_key"] for row in sources] == ["s1", "s2"]
    assert db.list_sources(enabled_only=True)[0]["source_key"] == "s1"
    updated = _make_sources()
    updated[0]["name"] = "来源一（更新）"
    db.sync_sources(updated)
    assert db.get_source("s1")["source_name"] == "来源一（更新）"
    source = db.get_source("s1")
    db.update_source_crawl("s1", "ok", "解析到 2 条公告", "2026-12-25 10:00:00")
    refreshed = db.get_source("s1")
    assert refreshed["last_status"] == "ok"
    assert refreshed["last_crawl_time"] == "2026-12-25 10:00:00"
    db.add_crawl_log(
        source["id"], "来源一（更新）", "2026-12-25 09:59:58", "2026-12-25 10:00:00",
        "ok", "解析到 2 条公告", items_found=2, items_new=1, requests_made=3,
    )
    logs = db.list_crawl_logs()
    assert len(logs) == 1
    assert logs[0]["source_key"] == "s1"
    assert logs[0]["items_new"] == 1
    assert logs[0]["requests_made"] == 3


def test_announcement_dedupe_and_queries(db):
    first = db.upsert_competition("数学建模竞赛", category="数学建模")
    second = db.upsert_competition("程序设计竞赛", category="计算机与程序设计")
    db.sync_sources(_make_sources())
    source = db.get_source("s1")
    inserted = db.insert_announcement(
        first, source["id"], "关于举办2026年全国大学生数学建模竞赛的通知",
        "https://s1.example/1", "hash-1", "2026-03-01", "2026-03-02 10:00:00",
    )
    assert inserted is not None
    duplicate = db.insert_announcement(
        first, source["id"], "重复公告", "https://s1.example/1-dup", "hash-1",
        "2026-03-01", "2026-03-02 10:00:00",
    )
    assert duplicate is None
    found = db.find_announcement_by_hash("hash-1")
    assert found["competition_name"] == "数学建模竞赛"
    assert db.find_announcement_by_hash("missing") is None
    db.insert_announcement(
        first, source["id"], "关于举办2026年全国大学生数学建模竞赛的通知（更新）",
        "https://s1.example/2", "hash-2", "2026-04-01", "2026-04-02 10:00:00",
    )
    similar = db.find_similar_announcement(
        "关于举办2026年全国大学生数学建模竞赛的通知（更新版）", competition_id=first
    )
    assert similar is not None
    assert similar["similarity"] >= 0.9
    assert db.find_similar_announcement("关于举办2026年全国大学生数学建模竞赛的通知", competition_id=second) is None
    assert db.count_announcements() == 2
    assert len(db.list_announcements(competition_id=first)) == 2
    assert len(db.list_announcements(search="程序设计")) == 0
    assert len(db.list_announcements(limit=1)) == 1
    distribution = db.source_distribution()
    assert distribution[0]["source_name"] == "来源一"
    assert distribution[0]["count"] == 2
    months = db.announcement_month_distribution()
    assert months == [{"month": "2026-03", "count": 1}, {"month": "2026-04", "count": 1}]


def test_foreign_keys_and_cascade(db):
    competition_id = db.upsert_competition("级联竞赛")
    with pytest.raises(sqlite3.IntegrityError):
        db.insert_announcement(9999, None, "标题", "https://x.example/1", "hash-x", None, "2026-01-01 00:00:00")
    db.insert_announcement(competition_id, None, "标题", "https://x.example/1", "hash-x", None, "2026-01-01 00:00:00")
    db.upsert_schedule(competition_id, registration_end="2026-06-01")
    db.upsert_authority_record(competition_id, "organizer", status="verified", organizer_verified=1)
    db.upsert_popularity_record(competition_id, participation_scale=80)
    db.replace_reminders(
        [{"competition_id": competition_id, "deadline": "2026-06-01", "remind_date": "2026-05-25", "note": "提醒"}]
    )
    connection = sqlite3.connect(str(db.db_path))
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("DELETE FROM competitions WHERE id = ?", (competition_id,))
    connection.commit()
    connection.close()
    counts = db.table_counts()
    assert counts["competitions"] == 0
    assert counts["announcements"] == 0
    assert counts["schedules"] == 0
    assert counts["authority_records"] == 0
    assert counts["popularity_records"] == 0
    assert counts["reminders"] == 0


def test_schedule_merge_and_demo_precedence(db):
    first = db.upsert_competition("甲竞赛")
    second = db.upsert_competition("乙竞赛")
    db.upsert_schedule(
        first, registration_start="2026-03-01", registration_end="2026-03-10",
        competition_date="2026-05-01", requirements="真实要求", is_demo=0,
    )
    db.upsert_schedule(
        first, registration_start="2026-04-01", registration_end="2026-04-10",
        requirements="演示要求", is_demo=1,
    )
    schedule = db.get_schedule(first)
    assert schedule["registration_end"] == "2026-03-10"
    assert schedule["requirements"] == "真实要求"
    assert schedule["is_demo"] == 0

    db.upsert_schedule(
        second, registration_start="2026-05-01", registration_end="2026-05-10",
        requirements="演示要求", is_demo=1,
    )
    db.upsert_schedule(second, registration_start="2026-06-01", is_demo=0)
    schedule = db.get_schedule(second)
    assert schedule["registration_start"] == "2026-06-01"
    assert schedule["registration_end"] is None
    assert schedule["requirements"] is None
    assert schedule["is_demo"] == 0

    db.upsert_schedule(second, registration_end="2026-06-15", is_demo=0)
    schedule = db.get_schedule(second)
    assert schedule["registration_start"] == "2026-06-01"
    assert schedule["registration_end"] == "2026-06-15"


def test_authority_and_popularity_precedence(db):
    competition_id = db.upsert_competition("丙竞赛")
    db.upsert_authority_record(
        competition_id, "history", status="verified", history_verified=1,
        evidence="真实依据", is_demo=0,
    )
    db.upsert_authority_record(
        competition_id, "history", status="demo", evidence="示例依据", is_demo=1,
    )
    record = db.get_authority_records(competition_id)[0]
    assert record["status"] == "verified"
    assert record["evidence"] == "真实依据"
    assert record["is_demo"] == 0

    other_id = db.upsert_competition("丁竞赛")
    db.upsert_authority_record(other_id, "history", status="demo", evidence="示例依据", is_demo=1)
    db.upsert_authority_record(
        other_id, "history", status="verified", history_verified=1, evidence="真实依据", is_demo=0
    )
    record = db.get_authority_records(other_id)[0]
    assert record["status"] == "verified"
    assert record["evidence"] == "真实依据"

    db.upsert_popularity_record(competition_id, participation_scale=80, data_source="真实数据", is_demo=0)
    db.upsert_popularity_record(competition_id, participation_scale=10, data_source="示例", is_demo=1)
    popularity = db.get_popularity(competition_id)
    assert popularity["participation_scale"] == 80
    assert popularity["data_source"] == "真实数据"
    assert popularity["is_demo"] == 0
    assert db.update_popularity_result(competition_id, 77.5, 0.75, updated_at="2026-12-25 12:00:00")
    popularity = db.get_popularity(competition_id)
    assert popularity["heat_index"] == 77.5
    assert popularity["completeness"] == 0.75
    assert popularity["updated_at"] == "2026-12-25 12:00:00"
    assert not db.update_popularity_result(9999, 1.0, 1.0)

    db.upsert_popularity_record(other_id, participation_scale=50, is_demo=1)
    db.upsert_popularity_record(other_id, participation_scale=60, is_demo=0)
    assert db.get_popularity(other_id)["participation_scale"] == 60
    assert db.get_popularity(other_id)["is_demo"] == 0


def test_reminders_and_demo_filter(db):
    competition_id = db.upsert_competition("提醒竞赛")
    db.upsert_schedule(competition_id, registration_end="2026-12-30", is_demo=1)
    db.replace_reminders(
        [{"competition_id": competition_id, "deadline": "2026-12-30", "remind_date": "2026-12-25", "note": "演示提醒"}]
    )
    assert len(db.list_reminders(include_demo=True)) == 1
    assert db.list_reminders(include_demo=False) == []
    reminder = db.list_reminders()[0]
    assert reminder["competition_name"] == "提醒竞赛"
    assert reminder["schedule_is_demo"] == 1
    assert db.replace_reminders([]) == 0
    assert db.list_reminders() == []


def test_overview_stats_and_clear_demo(db):
    real_competition = db.upsert_competition("真实竞赛")
    demo_competition = db.upsert_competition("示例竞赛")
    db.sync_sources(_make_sources())
    source = db.get_source("s1")
    demo_source_id = db.sync_sources(
        [{"id": "demo", "name": "示例数据", "base_url": "local://demo", "source_type": "demo", "enabled": False}]
    )
    assert demo_source_id == 1
    demo_source = db.get_source("demo")
    db.insert_announcement(real_competition, source["id"], "真实公告", "https://s1.example/real", "h-real", "2026-03-01", "2026-03-02 10:00:00")
    db.insert_announcement(demo_competition, demo_source["id"], "示例公告", "https://example.invalid/demo", "h-demo", "2026-03-01", "2026-03-02 10:00:00", is_demo=1)
    db.upsert_schedule(real_competition, registration_end="2026-06-01", is_demo=0)
    db.upsert_schedule(demo_competition, registration_end="2026-06-02", is_demo=1)
    db.upsert_authority_record(real_competition, "organizer", status="verified", is_demo=0)
    db.upsert_authority_record(demo_competition, "organizer", status="demo", is_demo=1)
    db.upsert_popularity_record(real_competition, participation_scale=70, is_demo=0)
    db.upsert_popularity_record(demo_competition, participation_scale=50, is_demo=1)
    db.replace_reminders(
        [
            {"competition_id": real_competition, "deadline": "2026-06-01", "remind_date": "2026-05-25", "note": "真实"},
            {"competition_id": demo_competition, "deadline": "2026-06-02", "remind_date": "2026-05-26", "note": "示例"},
        ]
    )
    stats = db.get_overview_stats()
    assert stats["competitions"] == 2
    assert stats["announcements"] == 2
    assert stats["real_announcements"] == 1
    assert stats["demo_announcements"] == 1
    assert stats["sources"] == 2
    assert stats["enabled_sources"] == 1
    assert db.has_demo_data() is True
    demo_counts = db.get_demo_counts()
    assert demo_counts == {
        "announcements": 1,
        "schedules": 1,
        "authority_records": 1,
        "popularity_records": 1,
    }
    cleared = db.clear_demo_data()
    assert cleared["announcements"] == 1
    assert cleared["schedules"] == 1
    assert cleared["authority_records"] == 1
    assert cleared["popularity_records"] == 1
    assert cleared["reminders"] == 2
    assert db.has_demo_data() is False
    assert db.count_announcements() == 1
    assert db.get_competition_full(real_competition)["schedule"]["is_demo"] == 0
    assert db.get_schedule(demo_competition) is None
    assert db.list_reminders() == []


def test_competition_full_and_initialize_idempotent(db):
    from config.catalog import load_catalog, load_sources
    from services.pipeline import initialize_database

    expected_competitions = len(load_catalog())
    expected_sources = len(load_sources())
    result = initialize_database(db)
    assert result["competitions"] == expected_competitions
    assert result["sources"] == expected_sources
    assert result["evidence"] > 0
    counts_before = db.table_counts()
    second = initialize_database(db)
    counts_after = db.table_counts()
    assert counts_before == counts_after
    assert second["competitions"] == expected_competitions
    competition = db.get_competition_by_catalog("cumcm")
    full = db.get_competition_full(competition["id"])
    assert full["competition"]["name"] == "全国大学生数学建模竞赛"
    assert full["announcements"] == []
    assert len(full["authority_records"]) == 4
    assert db.get_competition_full(99999) is None
    assert db.drop_all() is None
    db.initialize()
    assert db.count_competitions() == 0
