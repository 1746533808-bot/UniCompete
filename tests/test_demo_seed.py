from datetime import date

import pytest

from services import reminder as reminder_service
from services.demo_seed import clear_demo_data, seed_demo
from services.pipeline import initialize_database

TODAY = date(2026, 12, 25)


def test_seed_demo_is_marked_and_idempotent(db):
    initialize_database(db)
    counts = seed_demo(db, today=TODAY)
    assert counts == {
        "competitions": 6,
        "announcements_inserted": 6,
        "schedules": 6,
        "popularity": 6,
        "reminders": 5,
    }
    assert db.has_demo_data() is True
    assert db.get_demo_counts() == {
        "announcements": 6,
        "schedules": 6,
        "authority_records": 0,
        "popularity_records": 6,
    }
    records = {row["competition_name"]: row for row in db.list_popularity_records()}
    cumulative = records["全国大学生数学建模竞赛"]
    assert cumulative["heat_index"] == pytest.approx(91.85)
    assert cumulative["completeness"] == 1.0
    assert cumulative["is_demo"] == 1
    challenge = records["“挑战杯”中国大学生创业计划大赛"]
    assert challenge["heat_index"] == pytest.approx(90.625, abs=0.01)
    assert challenge["completeness"] == 0.75
    assert challenge["media_attention"] is None
    ecommerce = records["全国大学生电子商务“创新、创意及创业”挑战赛"]
    assert ecommerce["completeness"] == 0.75
    assert ecommerce["activity"] is None
    for record in records.values():
        assert record["is_demo"] == 1
        assert "示例" in (record["note"] or "")

    cumcm = db.get_competition_by_catalog("cumcm")
    schedule = db.get_schedule(cumcm["id"])
    assert schedule["registration_start"] == "2026-12-20"
    assert schedule["registration_end"] == "2027-01-06"
    assert schedule["competition_date"] == "2027-03-15"
    assert schedule["is_demo"] == 1
    assert "示例" in schedule["requirements"]
    announcements = db.list_announcements(competition_id=cumcm["id"])
    assert len(announcements) == 1
    assert announcements[0]["is_demo"] == 1
    assert announcements[0]["title"].startswith("【示例数据】")
    assert announcements[0]["source_name"] == "UniCompete 示例数据（演示用）"
    assert "example.invalid" in announcements[0]["url"]

    upcoming = reminder_service.list_deadlines(db, days_ahead=30, today=TODAY)
    assert [row["competition_name"] for row in upcoming] == [
        "中国大学生计算机设计大赛",
        "全国大学生数学建模竞赛",
        "全国大学生英语竞赛",
        "“挑战杯”中国大学生创业计划大赛",
        "全国大学生电子设计竞赛",
    ]
    assert all(row["is_demo"] == 1 for row in upcoming)
    reminders = db.list_reminders()
    assert len(reminders) == 5
    assert any(row["remind_date"] == TODAY.isoformat() for row in reminders)

    second = seed_demo(db, today=TODAY)
    assert second["announcements_inserted"] == 0
    assert second["popularity"] == 6
    assert db.count_announcements() == 6
    assert db.get_demo_counts()["announcements"] == 6

    cleared = clear_demo_data(db)
    assert cleared["announcements"] == 6
    assert cleared["schedules"] == 6
    assert cleared["popularity_records"] == 6
    assert cleared["reminders"] == 5
    assert db.has_demo_data() is False
    assert db.count_announcements() == 0
    assert db.list_schedules() == []
    assert db.list_reminders() == []
    assert db.get_demo_counts()["authority_records"] == 0
    assert len(db.list_authority_records()) > 0


def test_demo_does_not_override_real_schedule(db):
    initialize_database(db)
    competition = db.get_competition_by_catalog("cumcm")
    db.upsert_schedule(
        competition["id"],
        registration_start="2026-01-01",
        registration_end="2026-02-01",
        requirements="真实要求",
        is_demo=0,
    )
    seed_demo(db, today=TODAY)
    schedule = db.get_schedule(competition["id"])
    assert schedule["registration_start"] == "2026-01-01"
    assert schedule["registration_end"] == "2026-02-01"
    assert schedule["requirements"] == "真实要求"
    assert schedule["is_demo"] == 0
    clear_demo_data(db)
    schedule = db.get_schedule(competition["id"])
    assert schedule["registration_end"] == "2026-02-01"
    assert schedule["is_demo"] == 0
