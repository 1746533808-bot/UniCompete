from datetime import date, timedelta

from services import reminder as reminder_service

TODAY = date(2026, 12, 25)


def _offset(days):
    return (TODAY + timedelta(days=days)).isoformat()


def _add_competition(db, name, start_offset=None, end_offset=None, is_demo=0, competition_offset=None):
    competition_id = db.upsert_competition(name)
    db.upsert_schedule(
        competition_id,
        registration_start=_offset(start_offset) if start_offset is not None else None,
        registration_end=_offset(end_offset) if end_offset is not None else None,
        competition_date=_offset(competition_offset) if competition_offset is not None else None,
        requirements="以官方通知为准",
        is_demo=is_demo,
    )
    return competition_id


def test_deadline_status_states():
    closed = reminder_service.deadline_status(_offset(-10), _offset(-1), TODAY)
    assert closed["state"] == "closed"
    assert closed["label"] == "已截止"
    assert closed["days_left"] == -1
    assert closed["urgent"] is False

    not_started = reminder_service.deadline_status(_offset(2), _offset(10), TODAY)
    assert not_started["state"] == "not_started"
    assert not_started["label"] == "未开始报名"
    assert not_started["days_to_start"] == 2
    assert not_started["days_left"] == 10
    assert not_started["urgent"] is False

    closing = reminder_service.deadline_status(_offset(-1), _offset(5), TODAY)
    assert closing["state"] == "closing"
    assert closing["label"] == "即将截止"
    assert closing["urgent"] is True

    today_closing = reminder_service.deadline_status(None, _offset(0), TODAY)
    assert today_closing["state"] == "closing"
    assert today_closing["days_left"] == 0
    assert today_closing["urgent"] is True

    open_state = reminder_service.deadline_status(_offset(-1), _offset(20), TODAY)
    assert open_state["state"] == "open"
    assert open_state["label"] == "报名中"
    assert open_state["urgent"] is False

    unknown = reminder_service.deadline_status(None, None, TODAY)
    assert unknown["state"] == "unknown"
    assert unknown["label"] == "未公布截止日期"
    assert unknown["days_left"] is None


def _prepare(db):
    a = _add_competition(db, "竞赛A", -5, 3)
    b = _add_competition(db, "竞赛B", 2, 10)
    c = _add_competition(db, "竞赛C", -10, 40)
    d = _add_competition(db, "竞赛D", -20, -1)
    e = _add_competition(db, "示例竞赛E", -1, 6, is_demo=1)
    f = _add_competition(db, "竞赛F", -1, None)
    return a, b, c, d, e, f


def test_list_deadlines_filters_and_sorts(db):
    _prepare(db)
    upcoming = reminder_service.list_deadlines(db, days_ahead=30, today=TODAY)
    assert [row["competition_name"] for row in upcoming] == ["竞赛A", "示例竞赛E", "竞赛B"]
    assert [row["days_left"] for row in upcoming] == [3, 6, 10]
    assert [row["label"] for row in upcoming] == ["即将截止", "即将截止", "未开始报名"]
    assert [row["is_demo"] for row in upcoming] == [0, 1, 0]

    without_demo = reminder_service.list_deadlines(db, days_ahead=30, include_demo=False, today=TODAY)
    assert [row["competition_name"] for row in without_demo] == ["竞赛A", "竞赛B"]

    everything = reminder_service.list_deadlines(db, include_past=True, today=TODAY)
    assert [row["competition_name"] for row in everything] == ["竞赛D", "竞赛A", "示例竞赛E", "竞赛B", "竞赛C"]
    assert everything[0]["days_left"] == -1

    assert reminder_service.list_deadlines(db, days_ahead=-1, today=TODAY) == []


def test_build_refresh_and_upcoming_reminders(db):
    _prepare(db)
    rows = reminder_service.build_reminders(db, days_ahead=30, remind_days_before=7, today=TODAY)
    by_name = {}
    competitions = {row["competition_id"]: row["competition_name"] for row in db.list_schedules()}
    for row in rows:
        by_name[competitions[row["competition_id"]]] = row
    assert set(by_name) == {"竞赛A", "示例竞赛E", "竞赛B"}
    assert by_name["竞赛A"]["deadline"] == _offset(3)
    assert by_name["竞赛A"]["remind_date"] == TODAY.isoformat()
    assert "竞赛A" in by_name["竞赛A"]["note"]
    assert "剩余 3 天" in by_name["竞赛A"]["note"]
    assert by_name["示例竞赛E"]["remind_date"] == TODAY.isoformat()
    assert by_name["竞赛B"]["remind_date"] == _offset(3)

    count = reminder_service.refresh_reminders(db, days_ahead=30, remind_days_before=7, today=TODAY)
    assert count == 3
    stored = db.list_reminders()
    assert [row["deadline"] for row in stored] == sorted(row["deadline"] for row in stored)
    upcoming = reminder_service.upcoming_reminders(db, today=TODAY)
    assert [row["competition_name"] for row in upcoming] == ["竞赛A", "示例竞赛E", "竞赛B"]
    assert [row["due"] for row in upcoming] == [True, True, False]
    assert [row["days_left"] for row in upcoming] == [3, 6, 10]

    narrowed = reminder_service.refresh_reminders(db, days_ahead=5, remind_days_before=7, today=TODAY)
    assert narrowed == 1
    assert len(db.list_reminders()) == 1
