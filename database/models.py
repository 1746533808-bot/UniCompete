from __future__ import annotations

from datetime import date, datetime
from typing import TypedDict

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS competitions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    category TEXT,
    organizer TEXT,
    official_url TEXT,
    catalog_id TEXT UNIQUE,
    bupt_level TEXT,
    award_rate REAL,
    award_info TEXT,
    award_source_url TEXT,
    award_updated_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_key TEXT NOT NULL UNIQUE,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'generic',
    enabled INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    last_crawl_time TEXT,
    last_status TEXT,
    last_message TEXT
);

CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competition_id INTEGER NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    url_hash TEXT NOT NULL UNIQUE,
    publish_date TEXT,
    crawl_time TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS schedules (
    competition_id INTEGER PRIMARY KEY REFERENCES competitions(id) ON DELETE CASCADE,
    registration_start TEXT,
    registration_end TEXT,
    competition_date TEXT,
    requirements TEXT,
    source_url TEXT,
    source_note TEXT,
    is_previous_year INTEGER NOT NULL DEFAULT 0,
    is_demo INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS authority_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competition_id INTEGER NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    indicator TEXT NOT NULL,
    directory_name TEXT,
    organizer_verified INTEGER,
    official_info_complete INTEGER,
    history_verified INTEGER,
    status TEXT NOT NULL DEFAULT 'unknown',
    evidence TEXT,
    source_url TEXT,
    publisher TEXT,
    year INTEGER,
    checked_at TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    UNIQUE (competition_id, indicator)
);

CREATE TABLE IF NOT EXISTS popularity_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competition_id INTEGER NOT NULL UNIQUE REFERENCES competitions(id) ON DELETE CASCADE,
    participation_scale REAL,
    school_coverage REAL,
    media_attention REAL,
    activity REAL,
    heat_index REAL,
    completeness REAL,
    data_source TEXT,
    note TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competition_id INTEGER NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    deadline TEXT NOT NULL,
    remind_date TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (competition_id, deadline)
);

CREATE TABLE IF NOT EXISTS crawl_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    source_name TEXT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    message TEXT,
    items_found INTEGER NOT NULL DEFAULT 0,
    items_new INTEGER NOT NULL DEFAULT 0,
    requests_made INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_announcements_competition ON announcements(competition_id);
CREATE INDEX IF NOT EXISTS idx_announcements_publish_date ON announcements(publish_date);
CREATE INDEX IF NOT EXISTS idx_announcements_source ON announcements(source_id);
CREATE INDEX IF NOT EXISTS idx_authority_competition ON authority_records(competition_id);
CREATE INDEX IF NOT EXISTS idx_reminders_deadline ON reminders(deadline);
CREATE INDEX IF NOT EXISTS idx_crawl_logs_started ON crawl_logs(started_at);
"""

TABLES = [
    "competitions",
    "sources",
    "announcements",
    "schedules",
    "authority_records",
    "popularity_records",
    "reminders",
    "crawl_logs",
]

AUTHORITY_INDICATORS = ["directory", "organizer", "official_info", "history"]

HEAT_METRICS = ["participation_scale", "school_coverage", "media_attention", "activity"]


class RawAnnouncement(TypedDict, total=False):
    title: str
    url: str
    url_hash: str
    publish_date: str | None
    source_key: str
    source_name: str
    source_type: str
    source_url: str
    crawl_time: str
    registration_start: str | None
    registration_end: str | None
    competition_date: str | None
    requirements: str | None


class ScheduleFields(TypedDict, total=False):
    registration_start: str | None
    registration_end: str | None
    competition_date: str | None
    requirements: str | None


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_iso() -> str:
    return date.today().isoformat()
