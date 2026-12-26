from __future__ import annotations

from datetime import date, timedelta

from config import settings
from parser.date_parser import parse_iso_date

STATUS_LABELS = {
    "closed": "已截止",
    "not_started": "未开始报名",
    "closing": "即将截止",
    "open": "报名中",
    "unknown": "未公布截止日期",
}

CLOSING_THRESHOLD_DAYS = 7


def deadline_status(registration_start, registration_end, today: date | None = None) -> dict:
    current = today or date.today()
    start = parse_iso_date(registration_start)
    end = parse_iso_date(registration_end)
    days_to_start = (start - current).days if start else None
    if end is None:
        return {
            "state": "unknown",
            "label": STATUS_LABELS["unknown"],
            "days_left": None,
            "days_to_start": days_to_start,
            "urgent": False,
        }
    days_left = (end - current).days
    if days_left < 0:
        state = "closed"
    elif start is not None and current < start:
        state = "not_started"
    elif days_left <= CLOSING_THRESHOLD_DAYS:
        state = "closing"
    else:
        state = "open"
    return {
        "state": state,
        "label": STATUS_LABELS[state],
        "days_left": days_left,
        "days_to_start": days_to_start,
        "urgent": state == "closing",
    }


def list_deadlines(
    db,
    days_ahead: int | None = None,
    include_past: bool = False,
    include_demo: bool = True,
    today: date | None = None,
) -> list[dict]:
    current = today or date.today()
    results: list[dict] = []
    for row in db.list_schedules(include_demo=include_demo):
        if not row.get("registration_end"):
            continue
        status = deadline_status(row.get("registration_start"), row.get("registration_end"), current)
        days_left = status["days_left"]
        if days_left is None:
            continue
        if not include_past and days_left < 0:
            continue
        if days_ahead is not None and not (0 <= days_left <= days_ahead):
            continue
        item = dict(row)
        item.update(status)
        item["is_demo"] = int(row.get("is_demo") or 0)
        results.append(item)
    results.sort(key=lambda item: (item["days_left"], item.get("competition_name") or ""))
    return results


def build_reminders(
    db,
    days_ahead: int | None = None,
    remind_days_before: int | None = None,
    include_demo: bool = True,
    today: date | None = None,
) -> list[dict]:
    current = today or date.today()
    ahead = settings.REMIND_DAYS_AHEAD if days_ahead is None else int(days_ahead)
    before = settings.REMIND_DAYS_BEFORE if remind_days_before is None else int(remind_days_before)
    reminders: list[dict] = []
    for row in db.list_schedules(include_demo=include_demo):
        end = parse_iso_date(row.get("registration_end"))
        if end is None:
            continue
        days_left = (end - current).days
        if days_left < 0 or days_left > ahead:
            continue
        remind_day = end - timedelta(days=before)
        if remind_day < current:
            remind_day = current
        status = deadline_status(row.get("registration_start"), end, current)
        reminders.append(
            {
                "competition_id": row["competition_id"],
                "deadline": end.isoformat(),
                "remind_date": remind_day.isoformat(),
                "note": f"{row.get('competition_name')} 报名截止，剩余 {days_left} 天（{status['label']}）",
            }
        )
    reminders.sort(key=lambda item: (item["deadline"], item["competition_id"]))
    return reminders


def refresh_reminders(
    db,
    days_ahead: int | None = None,
    remind_days_before: int | None = None,
    include_demo: bool = True,
    today: date | None = None,
) -> int:
    rows = build_reminders(
        db,
        days_ahead=days_ahead,
        remind_days_before=remind_days_before,
        include_demo=include_demo,
        today=today,
    )
    return db.replace_reminders(rows)


def upcoming_reminders(db, include_demo: bool = True, today: date | None = None) -> list[dict]:
    current = today or date.today()
    results: list[dict] = []
    for reminder in db.list_reminders(include_demo=include_demo):
        deadline = parse_iso_date(reminder.get("deadline"))
        remind_date = parse_iso_date(reminder.get("remind_date"))
        if deadline is None:
            continue
        days_left = (deadline - current).days
        if days_left < 0:
            continue
        item = dict(reminder)
        item["days_left"] = days_left
        item["due"] = bool(remind_date and remind_date <= current)
        results.append(item)
    results.sort(key=lambda item: (item["deadline"], item.get("competition_name") or ""))
    return results
