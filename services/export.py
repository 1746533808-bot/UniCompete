from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from config import settings
from parser.date_parser import parse_iso_date

EXPORT_FIELDS = [
    "competition_name",
    "organizer",
    "category",
    "registration_start",
    "registration_end",
    "competition_date",
    "requirements",
    "announcement_title",
    "announcement_url",
    "publish_date",
    "source_name",
    "crawl_time",
    "heat_index",
    "data_completeness",
    "official_url",
    "is_demo",
    "bupt_level",
    "schedule_source_url",
    "schedule_note",
    "schedule_is_demo",
    "popularity_is_demo",
]

EXPORT_FIELD_LABELS = {
    "competition_name": "竞赛名称",
    "organizer": "主办单位",
    "category": "竞赛类别",
    "registration_start": "报名开始时间",
    "registration_end": "报名截止时间",
    "competition_date": "正式比赛时间",
    "requirements": "参赛要求",
    "announcement_title": "公告标题",
    "announcement_url": "官方公告链接",
    "publish_date": "公告发布时间",
    "source_name": "信息来源",
    "crawl_time": "数据采集时间",
    "heat_index": "热度指数",
    "data_completeness": "数据完整度",
    "official_url": "官方网站",
    "bupt_level": "北邮认可竞赛级别",
    "is_demo": "是否示例数据",
    "schedule_source_url": "赛程依据链接",
    "schedule_note": "赛程依据说明",
    "schedule_is_demo": "赛程是否示例数据",
    "popularity_is_demo": "热度是否示例数据",
}


def build_export_dataframe(db, include_demo: bool = True) -> pd.DataFrame:
    competitions = db.list_competitions(include_demo=include_demo)
    announcements = db.list_announcements(include_demo=include_demo)
    by_competition: dict[int, list[dict]] = {}
    for announcement in announcements:
        by_competition.setdefault(announcement["competition_id"], []).append(announcement)
    rows: list[dict] = []
    for competition in competitions:
        competition_id = competition["id"]
        base = {
            "competition_name": competition.get("name"),
            "organizer": competition.get("organizer"),
            "category": competition.get("category"),
            "registration_start": competition.get("registration_start"),
            "registration_end": competition.get("registration_end"),
            "competition_date": competition.get("competition_date"),
            "requirements": competition.get("requirements"),
            "heat_index": competition.get("heat_index"),
            "data_completeness": competition.get("completeness"),
            "official_url": competition.get("official_url"),
            "bupt_level": competition.get("bupt_level"),
            "schedule_source_url": competition.get("schedule_source_url"),
            "schedule_note": competition.get("schedule_note"),
            "schedule_is_demo": int(bool(competition.get("schedule_is_demo"))),
            "popularity_is_demo": int(bool(competition.get("popularity_is_demo"))),
        }
        related = by_competition.get(competition_id, [])
        if related:
            for announcement in related:
                row = dict(base)
                row.update(
                    {
                        "announcement_title": announcement.get("title"),
                        "announcement_url": announcement.get("url"),
                        "publish_date": announcement.get("publish_date"),
                        "source_name": announcement.get("source_name"),
                        "crawl_time": announcement.get("crawl_time"),
                        "is_demo": int(announcement.get("is_demo") or 0),
                    }
                )
                rows.append(row)
        else:
            row = dict(base)
            row.update(
                {
                    "announcement_title": None,
                    "announcement_url": None,
                    "publish_date": None,
                    "source_name": None,
                    "crawl_time": None,
                    "is_demo": 0,
                }
            )
            rows.append(row)
    return pd.DataFrame(rows, columns=EXPORT_FIELDS)


def build_csv_text(db, include_demo: bool = True) -> str:
    dataframe = build_export_dataframe(db, include_demo=include_demo)
    return dataframe.to_csv(index=False)


def csv_download_bytes(db, include_demo: bool = True) -> bytes:
    return build_csv_text(db, include_demo=include_demo).encode("utf-8-sig")


def export_csv(db, path: str | Path | None = None, include_demo: bool = True) -> Path:
    target = Path(path) if path else settings.EXPORT_DIR / f"unicompete_competitions_{date.today().isoformat()}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    dataframe = build_export_dataframe(db, include_demo=include_demo)
    with open(target, "w", encoding="utf-8-sig", newline="") as handle:
        dataframe.to_csv(handle, index=False)
    return target


def _ics_escape(text: str | None) -> str:
    value = "" if text is None else str(text)
    value = value.replace("\\", "\\\\")
    value = value.replace(";", "\\;").replace(",", "\\,")
    value = value.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")
    return value


def fold_ics_line(line: str) -> str:
    if len(line.encode("utf-8")) <= 75:
        return line
    folded: list[str] = []
    current = ""
    current_bytes = 0
    first_line = True
    for character in line:
        char_bytes = len(character.encode("utf-8"))
        limit = 75 if first_line else 74
        if current and current_bytes + char_bytes > limit:
            folded.append(current)
            current = character
            current_bytes = char_bytes
            first_line = False
        else:
            current += character
            current_bytes += char_bytes
    if current:
        folded.append(current)
    return "\r\n ".join(folded)


def _calendar_events(db, include_demo: bool) -> list[dict]:
    events: list[dict] = []
    for schedule in db.list_schedules(include_demo=include_demo):
        name = schedule.get("competition_name") or "未命名竞赛"
        official_url = schedule.get("official_url") or ""
        demo_note = "该日程来自示例数据，仅用于功能演示。" if schedule.get("is_demo") else ""
        base_description = (
            f"由 UniCompete 根据已采集的公开信息生成，具体时间以官方公告为准。"
            f"官方网站：{official_url or '未提供'}。{demo_note}"
        )
        definitions = [
            ("registration_end", "报名截止", "deadline", schedule.get("registration_end")),
            ("registration_start", "报名开始", "start", schedule.get("registration_start")),
            ("competition_date", "正式比赛", "competition", schedule.get("competition_date")),
        ]
        for _, label, suffix, raw_date in definitions:
            event_date = parse_iso_date(raw_date)
            if event_date is None:
                continue
            events.append(
                {
                    "date": event_date,
                    "uid": f"unicompete-{schedule['competition_id']}-{suffix}@unicompete.local",
                    "summary": f"{name} {label}",
                    "description": base_description,
                    "category": schedule.get("category") or "",
                }
            )
    events.sort(key=lambda item: (item["date"], item["uid"]))
    return events


def build_ics(db, include_demo: bool = True, now_utc: datetime | None = None) -> str:
    timestamp = (now_utc or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//UniCompete//Competition Calendar//ZH-CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:UniCompete 竞赛日程",
    ]
    for event in _calendar_events(db, include_demo=include_demo):
        start = event["date"].strftime("%Y%m%d")
        end = (event["date"] + timedelta(days=1)).strftime("%Y%m%d")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{event['uid']}",
                f"DTSTAMP:{timestamp}",
                f"DTSTART;VALUE=DATE:{start}",
                f"DTEND;VALUE=DATE:{end}",
                f"SUMMARY:{_ics_escape(event['summary'])}",
                f"DESCRIPTION:{_ics_escape(event['description'])}",
                f"CATEGORIES:{_ics_escape(event['category'])}",
                "TRANSP:TRANSPARENT",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_ics_line(line) for line in lines) + "\r\n"


def ics_download_bytes(db, include_demo: bool = True) -> bytes:
    return build_ics(db, include_demo=include_demo).encode("utf-8")


def export_ics(db, path: str | Path | None = None, include_demo: bool = True) -> Path:
    target = Path(path) if path else settings.EXPORT_DIR / f"unicompete_deadlines_{date.today().isoformat()}.ics"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(build_ics(db, include_demo=include_demo).encode("utf-8"))
    return target
