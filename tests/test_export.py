from datetime import datetime, timezone

import pandas as pd

from services import export as export_service

FIXED_NOW = datetime(2026, 12, 25, 1, 2, 3, tzinfo=timezone.utc)


def _prepare(db):
    db.sync_sources(
        [
            {
                "id": "real_source",
                "name": "真实来源",
                "base_url": "https://example.edu/",
                "source_type": "official",
                "enabled": True,
            },
            {
                "id": "demo",
                "name": "示例数据（演示用）",
                "base_url": "local://demo",
                "source_type": "demo",
                "enabled": False,
            },
        ]
    )
    real_source = db.get_source("real_source")
    demo_source = db.get_source("demo")
    math_id = db.upsert_competition(
        "数学建模竞赛", category="数学建模", organizer="主办方", official_url="https://example.edu/math"
    )
    demo_id = db.upsert_competition("示例竞赛", category="创新创业", organizer="示例主办方")
    empty_id = db.upsert_competition("无公告竞赛", category="外语")
    db.upsert_schedule(
        math_id,
        registration_start="2026-03-01",
        registration_end="2026-03-20",
        competition_date="2026-05-01",
        requirements="每队3人",
        is_demo=0,
    )
    db.upsert_schedule(demo_id, registration_end="2026-12-30", is_demo=1)
    db.insert_announcement(
        math_id, real_source["id"], "公告一", "https://example.edu/a", "hash-a",
        "2026-03-01", "2026-03-02 10:00:00", is_demo=0,
    )
    db.insert_announcement(
        math_id, real_source["id"], "公告二", "https://example.edu/b", "hash-b",
        "2026-03-02", "2026-03-03 10:00:00", is_demo=0,
    )
    db.insert_announcement(
        demo_id, demo_source["id"], "示例公告", "https://example.invalid/demo", "hash-demo",
        "2026-03-01", "2026-03-02 10:00:00", is_demo=1,
    )
    db.upsert_popularity_record(
        math_id, participation_scale=90, school_coverage=80, media_attention=70, activity=None,
        heat_index=88.5, completeness=0.75, data_source="测试", is_demo=0,
    )
    db.upsert_popularity_record(
        demo_id, participation_scale=50, school_coverage=None, media_attention=None, activity=None,
        heat_index=50.0, completeness=0.25, data_source="示例", is_demo=1,
    )
    return math_id, demo_id, empty_id


def test_build_export_dataframe(db):
    math_id, demo_id, empty_id = _prepare(db)
    frame = export_service.build_export_dataframe(db)
    assert list(frame.columns) == export_service.EXPORT_FIELDS
    assert len(frame) == 4
    math_rows = frame[frame["competition_name"] == "数学建模竞赛"]
    assert len(math_rows) == 2
    first = math_rows[math_rows["announcement_title"] == "公告一"].iloc[0]
    assert first["organizer"] == "主办方"
    assert first["category"] == "数学建模"
    assert first["registration_start"] == "2026-03-01"
    assert first["registration_end"] == "2026-03-20"
    assert first["competition_date"] == "2026-05-01"
    assert first["requirements"] == "每队3人"
    assert first["announcement_url"] == "https://example.edu/a"
    assert first["publish_date"] == "2026-03-01"
    assert first["source_name"] == "真实来源"
    assert first["crawl_time"] == "2026-03-02 10:00:00"
    assert first["heat_index"] == 88.5
    assert first["data_completeness"] == 0.75
    assert first["official_url"] == "https://example.edu/math"
    assert int(first["is_demo"]) == 0
    demo_row = frame[frame["competition_name"] == "示例竞赛"].iloc[0]
    assert int(demo_row["is_demo"]) == 1
    assert demo_row["source_name"] == "示例数据（演示用）"
    empty_row = frame[frame["competition_name"] == "无公告竞赛"].iloc[0]
    assert pd.isna(empty_row["announcement_title"])
    assert int(empty_row["is_demo"]) == 0

    without_demo = export_service.build_export_dataframe(db, include_demo=False)
    assert "示例公告" not in set(without_demo["announcement_title"].dropna())
    assert "示例数据（演示用）" not in set(without_demo["source_name"].dropna())
    demo_without = without_demo[without_demo["competition_name"] == "示例竞赛"].iloc[0]
    assert pd.isna(demo_without["registration_end"])
    assert pd.isna(demo_without["heat_index"])
    assert int(demo_without["is_demo"]) == 0


def test_export_distinguishes_demo_schedule_for_real_announcement(db):
    db.sync_sources(
        [
            {
                "id": "real_source",
                "name": "真实来源",
                "base_url": "https://example.edu/",
                "source_type": "official",
                "enabled": True,
            }
        ]
    )
    source = db.get_source("real_source")
    competition_id = db.upsert_competition("混合竞赛", category="测试")
    db.insert_announcement(
        competition_id, source["id"], "真实公告", "https://example.edu/x", "hash-x",
        "2026-03-01", "2026-03-02 10:00:00", is_demo=0,
    )
    db.upsert_schedule(competition_id, registration_end="2026-12-30", source_note="示例赛程", is_demo=1)
    db.upsert_popularity_record(
        competition_id, participation_scale=50, heat_index=50.0, completeness=0.25, is_demo=1
    )
    frame = export_service.build_export_dataframe(db)
    row = frame[frame["competition_name"] == "混合竞赛"].iloc[0]
    assert int(row["is_demo"]) == 0
    assert int(row["schedule_is_demo"]) == 1
    assert int(row["popularity_is_demo"]) == 1
    assert row["registration_end"] == "2026-12-30"
    without_demo = export_service.build_export_dataframe(db, include_demo=False)
    filtered = without_demo[without_demo["competition_name"] == "混合竞赛"].iloc[0]
    assert pd.isna(filtered["registration_end"])
    assert pd.isna(filtered["heat_index"])
    assert int(filtered["schedule_is_demo"]) == 0
    assert int(filtered["popularity_is_demo"]) == 0


def test_csv_export(db, tmp_path):
    _prepare(db)
    text = export_service.build_csv_text(db)
    first_line = text.splitlines()[0]
    assert first_line == ",".join(export_service.EXPORT_FIELDS)
    assert "公告一" in text
    raw_bytes = export_service.csv_download_bytes(db)
    assert raw_bytes.startswith(b"\xef\xbb\xbf")

    target = tmp_path / "out" / "competitions.csv"
    returned = export_service.export_csv(db, target)
    assert returned == target
    assert target.exists()
    loaded = pd.read_csv(target, encoding="utf-8-sig")
    assert list(loaded.columns) == export_service.EXPORT_FIELDS
    assert len(loaded) == 4


def test_ics_export_structure_and_escape(db, tmp_path):
    math_id, demo_id, _ = _prepare(db)
    ics = export_service.build_ics(db, now_utc=FIXED_NOW)
    assert ics.endswith("\r\n")
    assert "\r\n" in ics
    assert ics.count("BEGIN:VEVENT") == 4
    assert ics.count("END:VEVENT") == 4
    assert "DTSTAMP:20261225T010203Z" in ics
    unfolded = ics.replace("\r\n ", "")
    assert "DTSTART;VALUE=DATE:20260320" in unfolded
    assert "DTEND;VALUE=DATE:20260321" in unfolded
    assert "SUMMARY:数学建模竞赛 报名截止" in unfolded
    assert f"UID:unicompete-{math_id}-deadline@unicompete.local" in unfolded
    assert f"UID:unicompete-{math_id}-start@unicompete.local" in unfolded
    assert f"UID:unicompete-{math_id}-competition@unicompete.local" in unfolded
    assert f"UID:unicompete-{demo_id}-deadline@unicompete.local" in unfolded
    assert "该日程来自示例数据" in unfolded
    assert "BEGIN:VCALENDAR" in ics and "END:VCALENDAR" in ics
    for line in ics.split("\r\n"):
        if line:
            assert len(line.encode("utf-8")) <= 75

    without_demo = export_service.build_ics(db, include_demo=False, now_utc=FIXED_NOW)
    assert without_demo.count("BEGIN:VEVENT") == 3
    assert f"UID:unicompete-{demo_id}-deadline@unicompete.local" not in without_demo

    target = tmp_path / "deadlines.ics"
    returned = export_service.export_ics(db, target, include_demo=False)
    assert returned == target
    assert target.read_text(encoding="utf-8").startswith("BEGIN:VCALENDAR")
    assert export_service.ics_download_bytes(db).startswith(b"BEGIN:VCALENDAR")


def test_ics_empty_calendar(db):
    ics = export_service.build_ics(db, now_utc=FIXED_NOW)
    assert ics.startswith("BEGIN:VCALENDAR\r\n")
    assert ics.endswith("END:VCALENDAR\r\n")
    assert "BEGIN:VEVENT" not in ics


def test_fold_ics_line_roundtrip():
    line = "DESCRIPTION:" + "中文内容，包含逗号与分号；以及较长文本" * 4
    folded = export_service.fold_ics_line(line)
    parts = folded.split("\r\n")
    assert len(parts) > 1
    assert len(parts[0].encode("utf-8")) <= 75
    for part in parts[1:]:
        assert part.startswith(" ")
        assert len(part.encode("utf-8")) <= 75
    unfolded = parts[0] + "".join(part[1:] for part in parts[1:])
    assert unfolded == line
    assert export_service.fold_ics_line("SHORT") == "SHORT"
