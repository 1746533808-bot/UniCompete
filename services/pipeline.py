from __future__ import annotations

import logging

from config import settings
from config.catalog import (
    catalog_by_id,
    load_catalog,
    load_evidence,
    load_sources,
    match_catalog,
)
from crawler.base import BaseCrawler, CrawlResult
from crawler.official_crawler import OfficialCrawler
from crawler.university_crawler import UniversityCrawler
from database.models import now_text, today_iso
from parser.date_parser import normalize_date
from parser.html_parser import clean_text, normalize_url, url_hash

logger = logging.getLogger("unicompete.pipeline")

CRAWLER_CLASSES = {
    "official": OfficialCrawler,
    "university": UniversityCrawler,
}


def create_crawler(source: dict, **kwargs) -> BaseCrawler:
    crawler_class = CRAWLER_CLASSES.get(source.get("source_type"), BaseCrawler)
    return crawler_class(source, **kwargs)


def ensure_competition_from_catalog(db, entry: dict) -> int:
    return db.upsert_competition(
        name=entry["name"],
        category=entry.get("category"),
        organizer=entry.get("organizer"),
        official_url=entry.get("official_url"),
        catalog_id=entry.get("id"),
        bupt_level=entry.get("bupt_level"),
    )


def sync_catalog(db, catalog: list[dict] | None = None) -> dict[str, int]:
    entries = catalog if catalog is not None else load_catalog()
    mapping: dict[str, int] = {}
    for entry in entries:
        mapping[entry["id"]] = ensure_competition_from_catalog(db, entry)
    return mapping


def sync_evidence(db, evidence: list[dict] | None = None, catalog: list[dict] | None = None) -> int:
    rows = evidence if evidence is not None else load_evidence()
    entries = catalog if catalog is not None else load_catalog()
    index = catalog_by_id(entries)
    count = 0
    for row in rows:
        entry = index.get(row.get("competition_id"))
        if entry is None:
            logger.warning("核验依据引用了未知的竞赛目录编号：%s", row.get("competition_id"))
            continue
        competition_id = ensure_competition_from_catalog(db, entry)
        db.upsert_authority_record(
            competition_id=competition_id,
            indicator=row["indicator"],
            status=row.get("status", "unknown"),
            directory_name=row.get("directory_name"),
            organizer_verified=row.get("organizer_verified"),
            official_info_complete=row.get("official_info_complete"),
            history_verified=row.get("history_verified"),
            evidence=row.get("evidence"),
            source_url=row.get("source_url"),
            publisher=row.get("publisher"),
            year=row.get("year"),
            checked_at=row.get("checked_on") or today_iso(),
            is_demo=int(row.get("is_demo", 0)),
        )
        count += 1
    return count


def initialize_database(
    db,
    sources: list[dict] | None = None,
    catalog: list[dict] | None = None,
    evidence: list[dict] | None = None,
    reset: bool = False,
) -> dict:
    if reset:
        db.drop_all()
    db.initialize()
    source_configs = sources if sources is not None else load_sources()
    catalog_entries = catalog if catalog is not None else load_catalog()
    evidence_rows = evidence if evidence is not None else load_evidence()
    source_count = db.sync_sources(source_configs)
    competition_map = sync_catalog(db, catalog_entries)
    evidence_count = sync_evidence(db, evidence_rows, catalog_entries)
    return {
        "sources": source_count,
        "competitions": len(competition_map),
        "evidence": evidence_count,
        "counts": db.table_counts(),
    }


def clean_schedule_fields(raw_item: dict) -> dict:
    registration_start = normalize_date(raw_item.get("registration_start"))
    registration_end = normalize_date(raw_item.get("registration_end"))
    competition_date = normalize_date(raw_item.get("competition_date"))
    requirements = clean_text(raw_item.get("requirements")) or None
    if registration_start and registration_end and registration_end < registration_start:
        registration_start = None
    return {
        "registration_start": registration_start,
        "registration_end": registration_end,
        "competition_date": competition_date,
        "requirements": requirements,
    }


def ingest_item(
    db,
    raw_item: dict,
    source_config: dict,
    source_row: dict | None,
    catalog: list[dict] | None = None,
    catalog_index: dict[str, dict] | None = None,
    crawl_time: str | None = None,
    threshold: float | None = None,
) -> str:
    entries = catalog if catalog is not None else load_catalog()
    index = catalog_index if catalog_index is not None else catalog_by_id(entries)
    title = clean_text(raw_item.get("title"))
    if not title:
        return "invalid"
    normalized_url = normalize_url(raw_item.get("url"))
    if not normalized_url:
        return "invalid"
    # 先按 URL 哈希去重，再做竞赛目录匹配：同一个链接即使标题改过，也只需要保存一次。
    digest = raw_item.get("url_hash") or url_hash(normalized_url)
    if db.find_announcement_by_hash(digest):
        return "duplicate_url"
    entry = None
    hint = source_config.get("catalog_hint")
    if hint:
        entry = index.get(hint)
    if entry is None:
        entry = match_catalog(title, entries)
    if entry is None:
        return "unmatched"
    competition_id = ensure_competition_from_catalog(db, entry)
    similarity_threshold = settings.TITLE_SIMILARITY_THRESHOLD if threshold is None else threshold
    if db.find_similar_announcement(title, competition_id=competition_id, threshold=similarity_threshold):
        return "duplicate_title"
    publish_date = normalize_date(raw_item.get("publish_date"))
    crawl_time_value = crawl_time or raw_item.get("crawl_time") or now_text()
    source_id = source_row.get("id") if source_row else None
    inserted_id = db.insert_announcement(
        competition_id=competition_id,
        source_id=source_id,
        title=title,
        url=normalized_url,
        url_hash=digest,
        publish_date=publish_date,
        crawl_time=crawl_time_value,
        is_demo=0,
    )
    if inserted_id is None:
        return "duplicate_url"
    schedule = clean_schedule_fields(raw_item)
    if any(value is not None for value in schedule.values()):
        extracted_from_detail = bool(raw_item.get("detail_fetched"))
        db.upsert_schedule(
            competition_id,
            **schedule,
            source_url=normalized_url if extracted_from_detail else None,
            source_note=(
                "根据公告详情页自动提取，建议以官方原文复核" if extracted_from_detail else None
            ),
            is_demo=0,
        )
    return "inserted"


def run_crawl(
    db,
    source_keys: list[str] | None = None,
    max_items: int | None = None,
    sources: list[dict] | None = None,
    catalog: list[dict] | None = None,
    crawler_factory=None,
    respect_robots: bool = True,
    logger_override: logging.Logger | None = None,
) -> list[dict]:
    active_logger = logger_override or logger
    all_sources = sources if sources is not None else load_sources()
    catalog_entries = catalog if catalog is not None else load_catalog()
    catalog_index = catalog_by_id(catalog_entries)
    db.sync_sources(all_sources)
    requested = set(source_keys) if source_keys else None
    if requested:
        selected = [source for source in all_sources if source.get("id") in requested]
    else:
        selected = [source for source in all_sources if source.get("enabled", True)]
    if requested:
        unknown = requested - {source.get("id") for source in all_sources}
        if unknown:
            active_logger.warning("未找到数据源配置：%s", ", ".join(sorted(unknown)))
    summaries: list[dict] = []
    for source in selected:
        source_config = dict(source)
        if max_items is not None:
            source_config["max_items"] = int(max_items)
        source_key = source_config["id"]
        source_row = db.get_source(source_key)
        started = now_text()
        try:
            if crawler_factory is not None:
                crawler = crawler_factory(source_config)
            else:
                crawler = create_crawler(source_config, respect_robots=respect_robots)
            result = crawler.crawl()
        except Exception as exc:
            active_logger.exception("数据源 %s 采集器初始化或运行失败", source_key)
            result = CrawlResult(
                source=source_config,
                status="failed",
                message=f"采集器异常：{type(exc).__name__}: {exc}",
                started_at=started,
                finished_at=now_text(),
            )
        counts = {
            "inserted": 0,
            "duplicate_url": 0,
            "duplicate_title": 0,
            "unmatched": 0,
            "invalid": 0,
            "errors": 0,
        }
        crawl_time = now_text()
        # 按发布日期升序处理，同一竞赛有多条公告时较新的公告会覆盖较旧的赛程
        # （例如同一赛事不同赛道的通知，按最新通知保留截止时间）。
        ordered_items = sorted(
            result.items,
            key=lambda item: item.get("publish_date") or "9999-12-31",
        )
        for raw_item in ordered_items:
            try:
                outcome = ingest_item(
                    db,
                    raw_item,
                    source_config,
                    source_row,
                    catalog_entries,
                    catalog_index,
                    crawl_time,
                )
            except Exception as exc:
                outcome = "errors"
                active_logger.warning(
                    "公告入库失败（来源 %s）：%s；标题：%s",
                    source_key,
                    exc,
                    raw_item.get("title"),
                )
            counts[outcome] = counts.get(outcome, 0) + 1
        finished = result.finished_at or now_text()
        source_id = source_row.get("id") if source_row else None
        source_name = source_config.get("name") or source_key
        db.update_source_crawl(source_key, result.status, result.message, finished)
        db.add_crawl_log(
            source_id=source_id,
            source_name=source_name,
            started_at=result.started_at or started,
            finished_at=finished,
            status=result.status,
            message=result.message,
            items_found=len(result.items),
            items_new=counts["inserted"],
            requests_made=result.requests_made,
        )
        summary = {
            "source_key": source_key,
            "source_name": source_name,
            "status": result.status,
            "message": result.message,
            "items_found": len(result.items),
            "items_new": counts["inserted"],
            "duplicate_url": counts["duplicate_url"],
            "duplicate_title": counts["duplicate_title"],
            "duplicates": counts["duplicate_url"] + counts["duplicate_title"],
            "unmatched": counts["unmatched"],
            "invalid": counts["invalid"],
            "errors": counts["errors"],
            "requests_made": result.requests_made,
        }
        summaries.append(summary)
        active_logger.info(
            "数据源 %s 处理完成：状态=%s，发现=%s，新增=%s，URL去重=%s，标题去重=%s，未匹配=%s，异常=%s",
            source_name,
            result.status,
            summary["items_found"],
            summary["items_new"],
            summary["duplicate_url"],
            summary["duplicate_title"],
            summary["unmatched"],
            summary["errors"],
        )
    return summaries
