from __future__ import annotations

from datetime import date

from analysis.popularity import compute_heat_index
from config.catalog import catalog_by_id, load_catalog
from database.models import now_text
from parser.date_parser import offset_date
from parser.html_parser import url_hash
from services.pipeline import ensure_competition_from_catalog
from services.reminder import refresh_reminders

DEMO_SOURCE = {
    "id": "demo",
    "name": "UniCompete 示例数据（演示用）",
    "source_type": "demo",
    "base_url": "local://demo",
    "list_url": "local://demo",
    "enabled": False,
    "note": "内置示例数据，仅用于功能演示，不代表真实竞赛信息，可在数据管理页面清除。",
}

DEMO_PROFILES = [
    {
        "catalog_id": "cumcm",
        "title": "【示例数据】2027年全国大学生数学建模竞赛报名通知（演示用）",
        "publish_offset": -3,
        "registration_start_offset": -5,
        "registration_end_offset": 12,
        "competition_date_offset": 80,
        "requirements": "【示例】面向本科生，3人一队，具体以官方通知为准。",
        "scores": {"participation_scale": 95, "school_coverage": 92, "media_attention": 88, "activity": 90},
    },
    {
        "catalog_id": "jsjds",
        "title": "【示例数据】2027年中国大学生计算机设计大赛报名通知（演示用）",
        "publish_offset": -6,
        "registration_start_offset": -20,
        "registration_end_offset": 5,
        "competition_date_offset": 60,
        "requirements": "【示例】面向本科生，2～9人组队，具体以官方通知为准。",
        "scores": {"participation_scale": 80, "school_coverage": 85, "media_attention": 70, "activity": 75},
    },
    {
        "catalog_id": "tzb",
        "title": "【示例数据】2027年“挑战杯”全国大学生系列科技学术竞赛报名通知（演示用）",
        "publish_offset": -8,
        "registration_start_offset": -10,
        "registration_end_offset": 25,
        "competition_date_offset": 95,
        "requirements": "【示例】面向在校大学生，团队参赛，具体以官方通知为准。",
        "scores": {"participation_scale": 90, "school_coverage": 88, "media_attention": None, "activity": 95},
    },
    {
        "catalog_id": "nuedc",
        "title": "【示例数据】2027年全国大学生电子设计竞赛报名通知（演示用）",
        "publish_offset": -2,
        "registration_start_offset": 3,
        "registration_end_offset": 30,
        "competition_date_offset": 120,
        "requirements": "【示例】面向本科生，3人一队，具体以官方通知为准。",
        "scores": {"participation_scale": 85, "school_coverage": None, "media_attention": 60, "activity": 80},
    },
    {
        "catalog_id": "sanchuang",
        "title": "【示例数据】2027年全国大学生电子商务“创新、创意及创业”挑战赛报名通知（演示用）",
        "publish_offset": -25,
        "registration_start_offset": -30,
        "registration_end_offset": -2,
        "competition_date_offset": 40,
        "requirements": "【示例】面向在校学生，团队参赛，具体以官方通知为准。",
        "scores": {"participation_scale": 70, "school_coverage": 75, "media_attention": 65, "activity": None},
    },
    {
        "catalog_id": "neccs",
        "title": "【示例数据】2027年全国大学生英语竞赛报名通知（演示用）",
        "publish_offset": -1,
        "registration_start_offset": 0,
        "registration_end_offset": 20,
        "competition_date_offset": 100,
        "requirements": "【示例】面向在校大学生，个人报名，具体以官方通知为准。",
        "scores": {"participation_scale": 88, "school_coverage": 78, "media_attention": 72, "activity": 85},
    },
]

DEMO_POPULARITY_NOTE = "示例评分，仅用于演示热度模型与缺失指标处理，不代表真实热度。"
DEMO_POPULARITY_SOURCE = "UniCompete 内置示例数据（非官方统计）"


def seed_demo(db, catalog: list[dict] | None = None, today: date | None = None) -> dict:
    current = today or date.today()
    entries = catalog if catalog is not None else load_catalog()
    index = catalog_by_id(entries)
    db.sync_sources([DEMO_SOURCE])
    demo_source = db.get_source("demo")
    counts = {
        "competitions": 0,
        "announcements_inserted": 0,
        "schedules": 0,
        "popularity": 0,
        "reminders": 0,
    }
    for profile in DEMO_PROFILES:
        entry = index.get(profile["catalog_id"])
        if entry is None:
            continue
        competition_id = ensure_competition_from_catalog(db, entry)
        counts["competitions"] += 1
        registration_start = offset_date(profile["registration_start_offset"], current)
        registration_end = offset_date(profile["registration_end_offset"], current)
        competition_date = offset_date(profile["competition_date_offset"], current)
        publish_date = offset_date(profile["publish_offset"], current)
        db.upsert_schedule(
            competition_id,
            registration_start=registration_start,
            registration_end=registration_end,
            competition_date=competition_date,
            requirements=profile.get("requirements"),
            source_note="内置示例数据（非官方赛程，仅用于功能演示）",
            is_demo=1,
        )
        counts["schedules"] += 1
        url = f"https://example.invalid/unicompete/demo/{profile['catalog_id']}"
        inserted = db.insert_announcement(
            competition_id=competition_id,
            source_id=demo_source["id"] if demo_source else None,
            title=profile["title"],
            url=url,
            url_hash=url_hash(url),
            publish_date=publish_date,
            crawl_time=now_text(),
            is_demo=1,
        )
        if inserted is not None:
            counts["announcements_inserted"] += 1
        scores = profile["scores"]
        result = compute_heat_index(scores)
        db.upsert_popularity_record(
            competition_id,
            participation_scale=scores.get("participation_scale"),
            school_coverage=scores.get("school_coverage"),
            media_attention=scores.get("media_attention"),
            activity=scores.get("activity"),
            heat_index=result.heat_index,
            completeness=result.completeness,
            data_source=DEMO_POPULARITY_SOURCE,
            note=DEMO_POPULARITY_NOTE,
            is_demo=1,
        )
        counts["popularity"] += 1
    counts["reminders"] = refresh_reminders(db, include_demo=True, today=current)
    return counts


def clear_demo_data(db) -> dict:
    counts = db.clear_demo_data()
    counts["reminders_refreshed"] = refresh_reminders(db, include_demo=True)
    return counts
