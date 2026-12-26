from __future__ import annotations

import json
import re
from typing import Any

from config import settings


def load_json(path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        if default is not None:
            return default
        raise


def load_sources() -> list[dict]:
    return load_json(settings.SOURCES_FILE, [])


def load_catalog() -> list[dict]:
    return load_json(settings.CATALOG_FILE, [])


def load_evidence() -> list[dict]:
    return load_json(settings.EVIDENCE_FILE, [])


def catalog_by_id(catalog: list[dict] | None = None) -> dict[str, dict]:
    entries = catalog if catalog is not None else load_catalog()
    return {entry["id"]: entry for entry in entries}


def normalize_title(text: str | None) -> str:
    if not text:
        return ""
    lowered = str(text).lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", lowered)


def match_catalog(
    title: str,
    catalog: list[dict] | None = None,
    hint_id: str | None = None,
) -> dict | None:
    entries = catalog if catalog is not None else load_catalog()
    if hint_id:
        for entry in entries:
            if entry.get("id") == hint_id:
                return entry
    normalized = normalize_title(title)
    if not normalized:
        return None
    best: dict | None = None
    best_length = 0
    for entry in entries:
        excluded = any(normalize_title(word) in normalized for word in entry.get("exclude", []))
        if excluded:
            continue
        aliases = entry.get("aliases") or [entry.get("name") or ""]
        for alias in aliases:
            token = normalize_title(alias)
            if token and token in normalized and len(token) > best_length:
                best = entry
                best_length = len(token)
    return best
