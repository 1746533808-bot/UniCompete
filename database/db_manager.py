from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from config import settings
from database.models import SCHEMA_SQL, TABLES, now_text
from parser.html_parser import is_duplicate_title, title_similarity


class DatabaseManager:
    """SQLite 数据访问层。

    每次操作通过上下文管理器创建连接，开启外键约束并在结束后自动提交/回滚与关闭，
    避免在 Streamlit 多次刷新时复用同一个连接引发线程问题。
    """

    def __init__(self, db_path: str | Path | None = None):
        self.db_path = Path(db_path) if db_path else settings.DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _session(self):
        connection = sqlite3.connect(str(self.db_path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._session() as connection:
            connection.executescript(SCHEMA_SQL)
            self._migrate(connection)

    @staticmethod
    def _migrate(connection) -> None:
        # 兼容旧版本数据库：CREATE TABLE IF NOT EXISTS 不会给已有表加新列，
        # 这里检查并补充后续版本新增的字段，直接运行新代码也不会报错。
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(schedules)").fetchall()
        }
        if "source_url" not in columns:
            connection.execute("ALTER TABLE schedules ADD COLUMN source_url TEXT")
        if "source_note" not in columns:
            connection.execute("ALTER TABLE schedules ADD COLUMN source_note TEXT")
        if "is_previous_year" not in columns:
            connection.execute("ALTER TABLE schedules ADD COLUMN is_previous_year INTEGER NOT NULL DEFAULT 0")
        competition_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(competitions)").fetchall()
        }
        if "bupt_level" not in competition_columns:
            connection.execute("ALTER TABLE competitions ADD COLUMN bupt_level TEXT")
        for column, column_type in (
            ("award_rate", "REAL"),
            ("award_info", "TEXT"),
            ("award_source_url", "TEXT"),
            ("award_updated_at", "TEXT"),
        ):
            if column not in competition_columns:
                connection.execute(f"ALTER TABLE competitions ADD COLUMN {column} {column_type}")

    def drop_all(self) -> None:
        with self._session() as connection:
            for table in reversed(TABLES):
                connection.execute(f"DROP TABLE IF EXISTS {table}")

    def table_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        with self._session() as connection:
            for table in TABLES:
                row = connection.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()
                counts[table] = int(row["count"])
        return counts

    def sync_sources(self, sources: list[dict]) -> int:
        with self._session() as connection:
            for source in sources:
                connection.execute(
                    """
                    INSERT INTO sources (source_key, source_name, source_url, source_type, enabled, description)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_key) DO UPDATE SET
                        source_name = excluded.source_name,
                        source_url = excluded.source_url,
                        source_type = excluded.source_type,
                        enabled = excluded.enabled,
                        description = excluded.description
                    """,
                    (
                        source["id"],
                        source.get("name") or source["id"],
                        source.get("base_url") or source.get("list_url") or "",
                        source.get("source_type", "official"),
                        int(bool(source.get("enabled", True))),
                        source.get("note"),
                    ),
                )
        return len(sources)

    def get_source(self, source_key: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute("SELECT * FROM sources WHERE source_key = ?", (source_key,)).fetchone()
        return dict(row) if row else None

    def list_sources(self, enabled_only: bool = False) -> list[dict]:
        query = "SELECT * FROM sources"
        if enabled_only:
            query += " WHERE enabled = 1"
        query += " ORDER BY CASE source_type WHEN 'demo' THEN 2 WHEN 'official' THEN 0 ELSE 1 END, source_name"
        with self._session() as connection:
            rows = connection.execute(query).fetchall()
        return [dict(row) for row in rows]

    def update_source_crawl(self, source_key: str, status: str, message: str, crawl_time: str) -> None:
        with self._session() as connection:
            connection.execute(
                """
                UPDATE sources
                SET last_crawl_time = ?, last_status = ?, last_message = ?
                WHERE source_key = ?
                """,
                (crawl_time, status, message, source_key),
            )

    def add_crawl_log(
        self,
        source_id: int | None,
        source_name: str,
        started_at: str,
        finished_at: str,
        status: str,
        message: str,
        items_found: int = 0,
        items_new: int = 0,
        requests_made: int = 0,
    ) -> int:
        with self._session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO crawl_logs
                    (source_id, source_name, started_at, finished_at, status, message,
                     items_found, items_new, requests_made)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (source_id, source_name, started_at, finished_at, status, message,
                 items_found, items_new, requests_made),
            )
            return int(cursor.lastrowid)

    def list_crawl_logs(self, limit: int = 50) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT l.*, s.source_key
                FROM crawl_logs l
                LEFT JOIN sources s ON s.id = l.source_id
                ORDER BY l.id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_competition(
        self,
        name: str,
        category: str | None = None,
        organizer: str | None = None,
        official_url: str | None = None,
        catalog_id: str | None = None,
        bupt_level: str | None = None,
    ) -> int:
        cleaned_name = (name or "").strip()
        if not cleaned_name:
            raise ValueError("竞赛名称不能为空")
        now = now_text()
        with self._session() as connection:
            connection.execute(
                """
                INSERT INTO competitions (name, category, organizer, official_url, catalog_id, bupt_level, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    category = COALESCE(NULLIF(excluded.category, ''), competitions.category),
                    organizer = COALESCE(NULLIF(excluded.organizer, ''), competitions.organizer),
                    official_url = COALESCE(NULLIF(excluded.official_url, ''), competitions.official_url),
                    catalog_id = COALESCE(excluded.catalog_id, competitions.catalog_id),
                    bupt_level = COALESCE(excluded.bupt_level, competitions.bupt_level),
                    updated_at = excluded.updated_at
                """,
                (cleaned_name, category, organizer, official_url, catalog_id, bupt_level, now, now),
            )
            row = connection.execute("SELECT id FROM competitions WHERE name = ?", (cleaned_name,)).fetchone()
        return int(row["id"])

    def get_competition(self, competition_id: int) -> dict | None:
        with self._session() as connection:
            row = connection.execute("SELECT * FROM competitions WHERE id = ?", (int(competition_id),)).fetchone()
        return dict(row) if row else None

    def get_competition_by_name(self, name: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute("SELECT * FROM competitions WHERE name = ?", ((name or "").strip(),)).fetchone()
        return dict(row) if row else None

    def update_competition_awards(
        self,
        competition_id: int,
        award_rate: float | None = None,
        award_info: str | None = None,
        award_source_url: str | None = None,
        award_updated_at: str | None = None,
    ) -> bool:
        with self._session() as connection:
            cursor = connection.execute(
                """
                UPDATE competitions
                SET award_rate = ?, award_info = ?, award_source_url = ?, award_updated_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (award_rate, award_info, award_source_url,
                 award_updated_at or now_text(), award_updated_at or now_text(), int(competition_id)),
            )
            return cursor.rowcount > 0

    def get_competition_by_catalog(self, catalog_id: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute("SELECT * FROM competitions WHERE catalog_id = ?", (catalog_id,)).fetchone()
        return dict(row) if row else None

    def list_competitions(
        self,
        search: str | None = None,
        category: str | None = None,
        include_demo: bool = True,
    ) -> list[dict]:
        query = """
            SELECT c.*,
                   s.registration_start, s.registration_end, s.competition_date, s.requirements,
                   s.source_url AS schedule_source_url, s.source_note AS schedule_note,
                   s.is_previous_year AS schedule_is_previous,
                   s.is_demo AS schedule_is_demo, s.updated_at AS schedule_updated_at,
                   p.participation_scale, p.school_coverage, p.media_attention, p.activity,
                   p.heat_index, p.completeness, p.data_source AS popularity_data_source,
                   p.note AS popularity_note, p.is_demo AS popularity_is_demo,
                   p.updated_at AS popularity_updated_at,
                   COALESCE(a.announcement_count, 0) AS announcement_count,
                   a.latest_publish_date
            FROM competitions c
            LEFT JOIN schedules s ON s.competition_id = c.id AND (? = 1 OR s.is_demo = 0)
            LEFT JOIN popularity_records p ON p.competition_id = c.id AND (? = 1 OR p.is_demo = 0)
            LEFT JOIN (
                SELECT competition_id, COUNT(*) AS announcement_count, MAX(publish_date) AS latest_publish_date
                FROM announcements
                WHERE (? = 1 OR is_demo = 0)
                GROUP BY competition_id
            ) a ON a.competition_id = c.id
        """
        clauses: list[str] = []
        params: list = [int(include_demo), int(include_demo), int(include_demo)]
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            clauses.append(
                "(c.name LIKE ? OR COALESCE(c.organizer, '') LIKE ? OR COALESCE(c.category, '') LIKE ?)"
            )
            params.extend([pattern, pattern, pattern])
        if category and category.strip() and category != "全部":
            clauses.append("c.category = ?")
            params.append(category.strip())
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY COALESCE(c.category, ''), c.name"
        with self._session() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_categories(self) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT category, COUNT(*) AS count
                FROM competitions
                WHERE category IS NOT NULL AND TRIM(category) <> ''
                GROUP BY category
                ORDER BY count DESC, category
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def count_competitions(self) -> int:
        with self._session() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM competitions").fetchone()
        return int(row["count"])

    def get_competition_full(self, competition_id: int) -> dict | None:
        with self._session() as connection:
            row = connection.execute("SELECT * FROM competitions WHERE id = ?", (int(competition_id),)).fetchone()
            if not row:
                return None
            competition = dict(row)
            schedule_row = connection.execute(
                "SELECT * FROM schedules WHERE competition_id = ?", (int(competition_id),)
            ).fetchone()
            popularity_row = connection.execute(
                "SELECT * FROM popularity_records WHERE competition_id = ?", (int(competition_id),)
            ).fetchone()
            authority_rows = connection.execute(
                "SELECT * FROM authority_records WHERE competition_id = ? ORDER BY id", (int(competition_id),)
            ).fetchall()
            announcement_rows = connection.execute(
                """
                SELECT a.*, c.name AS competition_name, s.source_name, s.source_type
                FROM announcements a
                JOIN competitions c ON c.id = a.competition_id
                LEFT JOIN sources s ON s.id = a.source_id
                WHERE a.competition_id = ?
                ORDER BY COALESCE(a.publish_date, '') DESC, a.id DESC
                """,
                (int(competition_id),),
            ).fetchall()
        return {
            "competition": competition,
            "schedule": dict(schedule_row) if schedule_row else None,
            "popularity": dict(popularity_row) if popularity_row else None,
            "authority_records": [dict(item) for item in authority_rows],
            "announcements": [dict(item) for item in announcement_rows],
        }

    def insert_announcement(
        self,
        competition_id: int,
        source_id: int | None,
        title: str,
        url: str,
        url_hash: str,
        publish_date: str | None,
        crawl_time: str,
        is_demo: int = 0,
    ) -> int | None:
        with self._session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO announcements
                    (competition_id, source_id, title, url, url_hash, publish_date, crawl_time, is_demo)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url_hash) DO NOTHING
                """,
                (int(competition_id), source_id, title, url, url_hash, publish_date, crawl_time, int(is_demo)),
            )
            if cursor.rowcount:
                return int(cursor.lastrowid)
        return None

    def find_announcement_by_hash(self, url_hash: str) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                """
                SELECT a.*, c.name AS competition_name
                FROM announcements a
                JOIN competitions c ON c.id = a.competition_id
                WHERE a.url_hash = ?
                """,
                (url_hash,),
            ).fetchone()
        return dict(row) if row else None

    def list_announcement_titles(
        self,
        competition_id: int | None = None,
        include_demo: bool = True,
    ) -> list[dict]:
        query = "SELECT id, competition_id, title FROM announcements WHERE (? = 1 OR is_demo = 0)"
        params: list = [int(include_demo)]
        if competition_id is not None:
            query += " AND competition_id = ?"
            params.append(int(competition_id))
        with self._session() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def find_similar_announcement(
        self,
        title: str,
        competition_id: int | None = None,
        threshold: float = settings.TITLE_SIMILARITY_THRESHOLD,
        include_demo: bool = True,
    ) -> dict | None:
        if not (title or "").strip():
            return None
        # 先取出同一竞赛的已有标题，再用 is_duplicate_title 判断重复（含版本词规则）。
        candidates = self.list_announcement_titles(competition_id=competition_id, include_demo=include_demo)
        best: dict | None = None
        best_score = -1.0
        for candidate in candidates:
            if not is_duplicate_title(title, candidate["title"], threshold):
                continue
            score = title_similarity(title, candidate["title"])
            if score > best_score:
                best_score = score
                best = candidate
        if best is not None:
            result = dict(best)
            result["similarity"] = round(max(best_score, 0.0), 4)
            return result
        return None

    def list_announcements(
        self,
        competition_id: int | None = None,
        search: str | None = None,
        include_demo: bool = True,
        limit: int | None = None,
    ) -> list[dict]:
        query = """
            SELECT a.*, c.name AS competition_name, c.category,
                   s.source_name, s.source_type
            FROM announcements a
            JOIN competitions c ON c.id = a.competition_id
            LEFT JOIN sources s ON s.id = a.source_id
            WHERE (? = 1 OR a.is_demo = 0)
        """
        params: list = [int(include_demo)]
        if competition_id is not None:
            query += " AND a.competition_id = ?"
            params.append(int(competition_id))
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            query += " AND (a.title LIKE ? OR c.name LIKE ?)"
            params.extend([pattern, pattern])
        query += " ORDER BY COALESCE(a.publish_date, '') DESC, a.id DESC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(int(limit))
        with self._session() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def count_announcements(self, include_demo: bool = True) -> int:
        with self._session() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM announcements WHERE (? = 1 OR is_demo = 0)",
                (int(include_demo),),
            ).fetchone()
        return int(row["count"])

    def source_distribution(self, include_demo: bool = True) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT COALESCE(s.source_name, '未知来源') AS source_name,
                       COALESCE(s.source_type, 'unknown') AS source_type,
                       COUNT(*) AS count
                FROM announcements a
                LEFT JOIN sources s ON s.id = a.source_id
                WHERE (? = 1 OR a.is_demo = 0)
                GROUP BY COALESCE(s.source_name, '未知来源'), COALESCE(s.source_type, 'unknown')
                ORDER BY count DESC, source_name
                """,
                (int(include_demo),),
            ).fetchall()
        return [dict(row) for row in rows]

    def announcement_month_distribution(self, include_demo: bool = True) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT substr(publish_date, 1, 7) AS month, COUNT(*) AS count
                FROM announcements
                WHERE publish_date IS NOT NULL AND LENGTH(publish_date) >= 7
                  AND (? = 1 OR is_demo = 0)
                GROUP BY substr(publish_date, 1, 7)
                ORDER BY month
                """,
                (int(include_demo),),
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_schedule(
        self,
        competition_id: int,
        registration_start: str | None = None,
        registration_end: str | None = None,
        competition_date: str | None = None,
        requirements: str | None = None,
        source_url: str | None = None,
        source_note: str | None = None,
        is_demo: int = 0,
        is_previous_year: int = 0,
    ) -> None:
        now = now_text()
        with self._session() as connection:
            # 赛程优先级：当年官方采集/真实导入 > 往年参考 > 测试数据。
            # 往年参考不能覆盖官方赛程；一旦导入了当年官方赛程，会替换掉旧的往年参考。
            existing = connection.execute(
                "SELECT is_demo, is_previous_year FROM schedules WHERE competition_id = ?",
                (int(competition_id),),
            ).fetchone()
            existing_demo = bool(existing["is_demo"]) if existing is not None else False
            existing_prev = bool(existing["is_previous_year"]) if existing is not None else False
            new_demo = bool(is_demo)
            new_prev = bool(is_previous_year)
            if existing is not None and not existing_demo and not existing_prev and (new_demo or new_prev):
                return
            if existing is not None and not new_demo and not new_prev and (existing_demo or existing_prev):
                connection.execute(
                    """
                    UPDATE schedules
                    SET registration_start = ?, registration_end = ?, competition_date = ?,
                        requirements = ?, source_url = ?, source_note = ?,
                        is_demo = 0, is_previous_year = 0, updated_at = ?
                    WHERE competition_id = ?
                    """,
                    (
                        registration_start, registration_end, competition_date, requirements,
                        source_url, source_note, now, int(competition_id),
                    ),
                )
                return
            connection.execute(
                """
                INSERT INTO schedules
                    (competition_id, registration_start, registration_end, competition_date,
                     requirements, source_url, source_note, is_previous_year, is_demo, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(competition_id) DO UPDATE SET
                    registration_start = COALESCE(excluded.registration_start, schedules.registration_start),
                    registration_end = COALESCE(excluded.registration_end, schedules.registration_end),
                    competition_date = COALESCE(excluded.competition_date, schedules.competition_date),
                    requirements = COALESCE(NULLIF(excluded.requirements, ''), schedules.requirements),
                    source_url = COALESCE(NULLIF(excluded.source_url, ''), schedules.source_url),
                    source_note = COALESCE(NULLIF(excluded.source_note, ''), schedules.source_note),
                    is_previous_year = excluded.is_previous_year,
                    is_demo = excluded.is_demo,
                    updated_at = excluded.updated_at
                """,
                (
                    int(competition_id), registration_start, registration_end, competition_date,
                    requirements, source_url, source_note, int(is_previous_year), int(is_demo), now,
                ),
            )

    def get_schedule(self, competition_id: int) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM schedules WHERE competition_id = ?", (int(competition_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_schedules(self, include_demo: bool = True) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT s.*, c.name AS competition_name, c.category, c.organizer, c.official_url,
                       c.bupt_level, p.heat_index
                FROM schedules s
                JOIN competitions c ON c.id = s.competition_id
                LEFT JOIN popularity_records p ON p.competition_id = c.id
                WHERE (? = 1 OR s.is_demo = 0)
                ORDER BY COALESCE(s.registration_end, '9999-12-31'), c.name
                """,
                (int(include_demo),),
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_authority_record(
        self,
        competition_id: int,
        indicator: str,
        status: str = "unknown",
        directory_name: str | None = None,
        organizer_verified: int | None = None,
        official_info_complete: int | None = None,
        history_verified: int | None = None,
        evidence: str | None = None,
        source_url: str | None = None,
        publisher: str | None = None,
        year: int | None = None,
        checked_at: str | None = None,
        is_demo: int = 0,
    ) -> None:
        with self._session() as connection:
            existing = connection.execute(
                "SELECT is_demo FROM authority_records WHERE competition_id = ? AND indicator = ?",
                (int(competition_id), indicator),
            ).fetchone()
            if existing is not None and existing["is_demo"] == 0 and is_demo == 1:
                return
            connection.execute(
                """
                INSERT INTO authority_records
                    (competition_id, indicator, directory_name, organizer_verified,
                     official_info_complete, history_verified, status, evidence,
                     source_url, publisher, year, checked_at, is_demo)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(competition_id, indicator) DO UPDATE SET
                    directory_name = excluded.directory_name,
                    organizer_verified = excluded.organizer_verified,
                    official_info_complete = excluded.official_info_complete,
                    history_verified = excluded.history_verified,
                    status = excluded.status,
                    evidence = excluded.evidence,
                    source_url = excluded.source_url,
                    publisher = excluded.publisher,
                    year = excluded.year,
                    checked_at = excluded.checked_at,
                    is_demo = excluded.is_demo
                """,
                (int(competition_id), indicator, directory_name, organizer_verified,
                 official_info_complete, history_verified, status, evidence,
                 source_url, publisher, year, checked_at, int(is_demo)),
            )

    def list_authority_records(
        self,
        competition_id: int | None = None,
        include_demo: bool = True,
    ) -> list[dict]:
        query = """
            SELECT ar.*, c.name AS competition_name, c.category
            FROM authority_records ar
            JOIN competitions c ON c.id = ar.competition_id
            WHERE (? = 1 OR ar.is_demo = 0)
        """
        params: list = [int(include_demo)]
        if competition_id is not None:
            query += " AND ar.competition_id = ?"
            params.append(int(competition_id))
        query += " ORDER BY c.name, CASE ar.indicator WHEN 'directory' THEN 0 WHEN 'organizer' THEN 1 WHEN 'official_info' THEN 2 ELSE 3 END"
        with self._session() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_authority_records(self, competition_id: int) -> list[dict]:
        return self.list_authority_records(competition_id=competition_id)

    def upsert_popularity_record(
        self,
        competition_id: int,
        participation_scale: float | None = None,
        school_coverage: float | None = None,
        media_attention: float | None = None,
        activity: float | None = None,
        heat_index: float | None = None,
        completeness: float | None = None,
        data_source: str | None = None,
        note: str | None = None,
        is_demo: int = 0,
        updated_at: str | None = None,
    ) -> None:
        timestamp = updated_at or now_text()
        with self._session() as connection:
            existing = connection.execute(
                "SELECT is_demo FROM popularity_records WHERE competition_id = ?", (int(competition_id),)
            ).fetchone()
            if existing is not None and existing["is_demo"] == 0 and is_demo == 1:
                return
            connection.execute(
                """
                INSERT INTO popularity_records
                    (competition_id, participation_scale, school_coverage, media_attention, activity,
                     heat_index, completeness, data_source, note, is_demo, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(competition_id) DO UPDATE SET
                    participation_scale = excluded.participation_scale,
                    school_coverage = excluded.school_coverage,
                    media_attention = excluded.media_attention,
                    activity = excluded.activity,
                    heat_index = excluded.heat_index,
                    completeness = excluded.completeness,
                    data_source = excluded.data_source,
                    note = excluded.note,
                    is_demo = excluded.is_demo,
                    updated_at = excluded.updated_at
                """,
                (int(competition_id), participation_scale, school_coverage, media_attention, activity,
                 heat_index, completeness, data_source, note, int(is_demo), timestamp),
            )

    def update_popularity_result(
        self,
        competition_id: int,
        heat_index: float | None,
        completeness: float | None,
        updated_at: str | None = None,
    ) -> bool:
        with self._session() as connection:
            cursor = connection.execute(
                """
                UPDATE popularity_records
                SET heat_index = ?, completeness = ?, updated_at = ?
                WHERE competition_id = ?
                """,
                (heat_index, completeness, updated_at or now_text(), int(competition_id)),
            )
            return cursor.rowcount > 0

    def list_popularity_records(self, include_demo: bool = True) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT p.*, c.name AS competition_name, c.category, c.organizer
                FROM popularity_records p
                JOIN competitions c ON c.id = p.competition_id
                WHERE (? = 1 OR p.is_demo = 0)
                ORDER BY p.heat_index IS NULL, p.heat_index DESC, c.name
                """,
                (int(include_demo),),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_popularity(self, competition_id: int) -> dict | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM popularity_records WHERE competition_id = ?", (int(competition_id),)
            ).fetchone()
        return dict(row) if row else None

    def replace_reminders(self, rows: list[dict]) -> int:
        created_at = now_text()
        with self._session() as connection:
            connection.execute("DELETE FROM reminders")
            for row in rows:
                connection.execute(
                    """
                    INSERT INTO reminders (competition_id, deadline, remind_date, note, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(competition_id, deadline) DO UPDATE SET
                        remind_date = excluded.remind_date,
                        note = excluded.note,
                        created_at = excluded.created_at
                    """,
                    (int(row["competition_id"]), row["deadline"], row["remind_date"], row.get("note"), created_at),
                )
        return len(rows)

    def list_reminders(self, include_demo: bool = True) -> list[dict]:
        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT r.*, c.name AS competition_name, c.category, s.is_demo AS schedule_is_demo
                FROM reminders r
                JOIN competitions c ON c.id = r.competition_id
                LEFT JOIN schedules s
                    ON s.competition_id = r.competition_id AND s.registration_end = r.deadline
                WHERE (? = 1 OR COALESCE(s.is_demo, 0) = 0)
                ORDER BY r.deadline, c.name
                """,
                (int(include_demo),),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_overview_stats(self) -> dict:
        with self._session() as connection:
            competitions = connection.execute("SELECT COUNT(*) AS count FROM competitions").fetchone()["count"]
            announcements = connection.execute("SELECT COUNT(*) AS count FROM announcements").fetchone()["count"]
            real_announcements = connection.execute(
                "SELECT COUNT(*) AS count FROM announcements WHERE is_demo = 0"
            ).fetchone()["count"]
            demo_announcements = announcements - real_announcements
            sources = connection.execute(
                "SELECT COUNT(*) AS count FROM sources WHERE source_type <> 'demo'"
            ).fetchone()["count"]
            enabled_sources = connection.execute(
                "SELECT COUNT(*) AS count FROM sources WHERE source_type <> 'demo' AND enabled = 1"
            ).fetchone()["count"]
            categories = connection.execute(
                "SELECT COUNT(DISTINCT category) AS count FROM competitions "
                "WHERE category IS NOT NULL AND TRIM(category) <> ''"
            ).fetchone()["count"]
            last_crawl = connection.execute(
                "SELECT MAX(last_crawl_time) AS value FROM sources WHERE source_type <> 'demo'"
            ).fetchone()["value"]
        return {
            "competitions": int(competitions),
            "announcements": int(announcements),
            "real_announcements": int(real_announcements),
            "demo_announcements": int(demo_announcements),
            "sources": int(sources),
            "enabled_sources": int(enabled_sources),
            "categories": int(categories),
            "last_crawl_time": last_crawl,
        }

    def get_demo_counts(self) -> dict[str, int]:
        with self._session() as connection:
            counts = {}
            for table in ("announcements", "schedules", "authority_records", "popularity_records"):
                row = connection.execute(f"SELECT COUNT(*) AS count FROM {table} WHERE is_demo = 1").fetchone()
                counts[table] = int(row["count"])
        return counts

    def has_demo_data(self) -> bool:
        return any(value > 0 for value in self.get_demo_counts().values())

    def clear_demo_data(self) -> dict[str, int]:
        with self._session() as connection:
            counts: dict[str, int] = {}
            for table in ("announcements", "schedules", "authority_records", "popularity_records", "reminders"):
                cursor = connection.execute(f"DELETE FROM {table} WHERE 1 = 1" if table == "reminders" else f"DELETE FROM {table} WHERE is_demo = 1")
                counts[table] = cursor.rowcount
        return counts
