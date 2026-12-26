"""CSV 导入工具。

支持导入赛程、热度指标和权威性核验依据。每一行独立校验，出错的行跳过并在结果中记录行号和原因，
其余正常行继续导入；往年参考赛程会用 is_previous_year=1 标记，避免覆盖官方采集到的当年数据。
"""
from __future__ import annotations

import csv
import io
import math
from pathlib import Path

from analysis.popularity import compute_heat_index, minmax_normalize
from database.models import now_text
from parser.date_parser import normalize_date
from parser.html_parser import clean_text

SCHEDULE_IMPORT_FIELDS = [
    "competition_name",
    "category",
    "organizer",
    "registration_start",
    "registration_end",
    "competition_date",
    "requirements",
    "source_url",
    "source_note",
]

POPULARITY_IMPORT_FIELDS = [
    "competition_name",
    "category",
    "organizer",
    "participation_scale",
    "school_coverage",
    "media_attention",
    "activity",
    "data_source",
    "note",
]

SCORE_FIELDS = [
    "participation_scale",
    "school_coverage",
    "media_attention",
    "activity",
]


def _read_text(source) -> str:
    if isinstance(source, (bytes, bytearray)):
        return bytes(source).decode("utf-8-sig", errors="replace")
    if isinstance(source, Path):
        return source.read_text(encoding="utf-8-sig")
    if isinstance(source, str):
        if source.strip() and "\n" not in source and "\r" not in source and Path(source).exists():
            return Path(source).read_text(encoding="utf-8-sig")
        return source.lstrip("\ufeff")
    if hasattr(source, "getvalue"):
        data = source.getvalue()
    else:
        data = source.read()
    if isinstance(data, (bytes, bytearray)):
        return bytes(data).decode("utf-8-sig", errors="replace")
    return str(data).lstrip("\ufeff")


def read_csv_rows(source) -> list[dict[str, str]]:
    text = _read_text(source)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 为空或缺少表头")
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        if raw_row is None:
            continue
        cleaned = {
            (key or "").strip(): (value or "").strip()
            for key, value in raw_row.items()
            if isinstance(value, str) or value is None
        }
        if any(value for key, value in cleaned.items() if key):
            rows.append(cleaned)
    return rows


def _get_or_create_competition(db, row: dict[str, str]) -> tuple[int, bool]:
    name = clean_text(row.get("competition_name"))
    category = clean_text(row.get("category")) or None
    organizer = clean_text(row.get("organizer")) or None
    existing = db.get_competition_by_name(name)
    competition_id = db.upsert_competition(
        name,
        category=category,
        organizer=organizer,
    )
    return competition_id, existing is None


def import_schedules_csv(db, source, previous_year: bool = False) -> dict:
    try:
        rows = read_csv_rows(source)
    except ValueError as exc:
        return {"rows": 0, "updated": 0, "created_competitions": 0, "errors": [{"row": 0, "message": str(exc)}]}
    if rows and "competition_name" not in rows[0]:
        return {
            "rows": len(rows),
            "updated": 0,
            "created_competitions": 0,
            "errors": [{"row": 1, "message": "CSV 缺少必需列：competition_name"}],
        }
    summary = {"rows": len(rows), "updated": 0, "created_competitions": 0, "errors": []}
    for row_number, row in enumerate(rows, start=2):
        name = clean_text(row.get("competition_name"))
        if not name:
            summary["errors"].append({"row": row_number, "message": "缺少 competition_name"})
            continue
        date_values = {
            "registration_start": row.get("registration_start", ""),
            "registration_end": row.get("registration_end", ""),
            "competition_date": row.get("competition_date", ""),
        }
        parsed: dict[str, str | None] = {}
        date_error = None
        for field, raw in date_values.items():
            if not raw.strip():
                parsed[field] = None
                continue
            normalized = normalize_date(raw)
            if normalized is None:
                date_error = f"日期格式无效：{field}={raw.strip()}"
                break
            parsed[field] = normalized
        if date_error:
            summary["errors"].append({"row": row_number, "message": date_error})
            continue
        start = parsed["registration_start"]
        end = parsed["registration_end"]
        if start and end and end < start:
            summary["errors"].append({"row": row_number, "message": "registration_end 早于 registration_start"})
            continue
        requirements = clean_text(row.get("requirements")) or None
        source_url = clean_text(row.get("source_url")) or None
        source_note = clean_text(row.get("source_note")) or None
        if not any([start, end, parsed["competition_date"], requirements]):
            summary["errors"].append({"row": row_number, "message": "没有可导入的赛程字段"})
            continue
        competition_id, created = _get_or_create_competition(db, row)
        if created:
            summary["created_competitions"] += 1
        if previous_year:
            # 往年参考数据统一带上“往年参考”标记，并保存在 is_previous_year=1 的记录里；
            # 数据库层保证它不会覆盖已经采集到的当年官方赛程。
            if source_note and not source_note.startswith("往年参考"):
                source_note = "往年参考：" + source_note
            elif not source_note:
                source_note = "往年参考信息（非当年官方，具体以官方通知为准）"
        existing_schedule = db.get_schedule(competition_id)
        if (not previous_year) and source_note is None and (
            existing_schedule is None
            or existing_schedule.get("is_demo")
            or not existing_schedule.get("source_note")
        ):
            source_note = "CSV 导入"
        db.upsert_schedule(
            competition_id,
            registration_start=start,
            registration_end=end,
            competition_date=parsed["competition_date"],
            requirements=requirements,
            source_url=source_url,
            source_note=source_note,
            is_demo=0,
            is_previous_year=1 if previous_year else 0,
        )
        summary["updated"] += 1
    return summary


def _parse_score(raw: str | None, limit: bool = True) -> tuple[float | None, bool]:
    text = "" if raw is None else str(raw).strip()
    if not text:
        return None, True
    try:
        number = float(text)
    except ValueError:
        return None, False
    if math.isnan(number) or math.isinf(number) or number < 0 or (limit and number > 100):
        return None, False
    return number, True


def import_popularity_csv(db, source, normalize: bool = False) -> dict:
    try:
        rows = read_csv_rows(source)
    except ValueError as exc:
        return {"rows": 0, "updated": 0, "created_competitions": 0, "errors": [{"row": 0, "message": str(exc)}]}
    summary = {"rows": len(rows), "updated": 0, "created_competitions": 0, "errors": [], "normalized": bool(normalize)}
    if rows and "competition_name" not in rows[0]:
        summary["errors"].append({"row": 1, "message": "CSV 缺少必需列：competition_name"})
        return summary
    pending: list[tuple[int, dict, dict]] = []
    for row_number, row in enumerate(rows, start=2):
        name = clean_text(row.get("competition_name"))
        if not name:
            summary["errors"].append({"row": row_number, "message": "缺少 competition_name"})
            continue
        scores: dict[str, float | None] = {}
        invalid_fields: list[str] = []
        for field in SCORE_FIELDS:
            value, valid = _parse_score(row.get(field), limit=not normalize)
            if not valid:
                invalid_fields.append(field)
            scores[field] = value
        if invalid_fields:
            summary["errors"].append(
                {
                    "row": row_number,
                    "message": (
                        "指标取值无效（需为非负数）：" if normalize else "指标取值无效（需为 0–100 的数字）："
                    )
                    + "、".join(invalid_fields),
                }
            )
            continue
        if not any(value is not None for value in scores.values()):
            summary["errors"].append({"row": row_number, "message": "至少填写一项热度指标"})
            continue
        pending.append((row_number, row, scores))
    if normalize and pending:
        for metric in SCORE_FIELDS:
            normalized = minmax_normalize({index: scores[metric] for index, (_, _, scores) in enumerate(pending)})
            pending = [
                (row_number, row, {**scores, metric: normalized[index]})
                for index, (row_number, row, scores) in enumerate(pending)
            ]
    for _, row, scores in pending:
        competition_id, created = _get_or_create_competition(db, row)
        if created:
            summary["created_competitions"] += 1
        result = compute_heat_index(scores)
        db.upsert_popularity_record(
            competition_id,
            participation_scale=scores["participation_scale"],
            school_coverage=scores["school_coverage"],
            media_attention=scores["media_attention"],
            activity=scores["activity"],
            heat_index=result.heat_index,
            completeness=result.completeness,
            data_source=clean_text(row.get("data_source")) or ("CSV 导入（原始量归一化）" if normalize else "CSV 导入"),
            note=clean_text(row.get("note")) or None,
            is_demo=0,
            updated_at=now_text(),
        )
        summary["updated"] += 1
    return summary


EVIDENCE_IMPORT_FIELDS = [
    "competition_name",
    "indicator",
    "status",
    "directory_name",
    "organizer_verified",
    "official_info_complete",
    "history_verified",
    "evidence",
    "source_url",
    "publisher",
    "year",
    "checked_on",
]

EVIDENCE_STATUSES = {"verified", "not_found", "unknown"}


def _parse_flag(raw: str | None) -> int | None:
    text = (raw or "").strip().lower()
    if not text:
        return None
    if text in {"1", "是", "true", "yes", "y"}:
        return 1
    if text in {"0", "否", "false", "no", "n"}:
        return 0
    raise ValueError(f"取值无法识别：{raw.strip()}")


def import_evidence_csv(db, source) -> dict:
    from analysis.authority import INDICATORS
    from database.models import today_iso

    try:
        rows = read_csv_rows(source)
    except ValueError as exc:
        return {"rows": 0, "updated": 0, "created_competitions": 0, "errors": [{"row": 0, "message": str(exc)}]}
    summary = {"rows": len(rows), "updated": 0, "created_competitions": 0, "errors": []}
    for row_number, row in enumerate(rows, start=2):
        name = clean_text(row.get("competition_name"))
        indicator = clean_text(row.get("indicator"))
        status = clean_text(row.get("status")).lower() or "unknown"
        evidence = clean_text(row.get("evidence"))
        if not name:
            summary["errors"].append({"row": row_number, "message": "缺少 competition_name"})
            continue
        if indicator not in INDICATORS:
            summary["errors"].append(
                {"row": row_number, "message": "indicator 需为 directory/organizer/official_info/history"}
            )
            continue
        if status not in EVIDENCE_STATUSES:
            summary["errors"].append({"row": row_number, "message": "status 需为 verified/not_found/unknown"})
            continue
        if not evidence:
            summary["errors"].append({"row": row_number, "message": "status 为已核验/未查到时必须填写 evidence"})
            continue
        flags: dict[str, int | None] = {}
        try:
            for field in ("organizer_verified", "official_info_complete", "history_verified"):
                flags[field] = _parse_flag(row.get(field))
        except ValueError as exc:
            summary["errors"].append({"row": row_number, "message": str(exc)})
            continue
        year_text = clean_text(row.get("year"))
        year: int | None = None
        if year_text:
            try:
                year = int(year_text)
            except ValueError:
                summary["errors"].append({"row": row_number, "message": f"year 需为整数：{year_text}"})
                continue
        competition_id, created = _get_or_create_competition(db, row)
        if created:
            summary["created_competitions"] += 1
        db.upsert_authority_record(
            competition_id,
            indicator,
            status=status,
            directory_name=clean_text(row.get("directory_name")) or None,
            organizer_verified=flags["organizer_verified"],
            official_info_complete=flags["official_info_complete"],
            history_verified=flags["history_verified"],
            evidence=evidence,
            source_url=clean_text(row.get("source_url")) or None,
            publisher=clean_text(row.get("publisher")) or None,
            year=year,
            checked_at=clean_text(row.get("checked_on")) or today_iso(),
            is_demo=0,
        )
        summary["updated"] += 1
    return summary


AWARD_IMPORT_FIELDS = [
    "competition_name",
    "award_rate",
    "award_info",
    "award_source_url",
]


def import_awards_csv(db, source) -> dict:
    try:
        rows = read_csv_rows(source)
    except ValueError as exc:
        return {"rows": 0, "updated": 0, "created_competitions": 0, "errors": [{"row": 0, "message": str(exc)}]}
    if rows and "competition_name" not in rows[0]:
        return {"rows": len(rows), "updated": 0, "created_competitions": 0,
                "errors": [{"row": 1, "message": "CSV 缺少必需列：competition_name"}]}
    summary = {"rows": len(rows), "updated": 0, "created_competitions": 0, "errors": []}
    for row_number, row in enumerate(rows, start=2):
        name = clean_text(row.get("competition_name"))
        if not name:
            summary["errors"].append({"row": row_number, "message": "缺少 competition_name"})
            continue
        rate_text = clean_text(row.get("award_rate")).rstrip("%")
        rate: float | None = None
        if rate_text:
            try:
                rate = float(rate_text)
            except ValueError:
                summary["errors"].append({"row": row_number, "message": f"award_rate 需为数字：{row.get('award_rate')}"})
                continue
            if math.isnan(rate) or math.isinf(rate) or rate < 0 or rate > 100:
                summary["errors"].append({"row": row_number, "message": "award_rate 需在 0–100 之间"})
                continue
        info = clean_text(row.get("award_info")) or None
        source_url = clean_text(row.get("award_source_url")) or None
        if rate is None and not info:
            summary["errors"].append({"row": row_number, "message": "至少填写 award_rate 或 award_info"})
            continue
        competition_id, created = _get_or_create_competition(db, row)
        if created:
            summary["created_competitions"] += 1
        db.update_competition_awards(competition_id, rate, info, source_url, now_text())
        summary["updated"] += 1
    return summary


def awards_template_csv() -> str:
    return ",".join(AWARD_IMPORT_FIELDS) + "\n"


def schedule_template_csv() -> str:
    return ",".join(SCHEDULE_IMPORT_FIELDS) + "\n"


def popularity_template_csv() -> str:
    return ",".join(POPULARITY_IMPORT_FIELDS) + "\n"


def evidence_template_csv() -> str:
    return ",".join(EVIDENCE_IMPORT_FIELDS) + "\n"


