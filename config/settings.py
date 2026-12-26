from __future__ import annotations

import logging
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = Path(os.environ.get("UNICOMPETE_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = Path(os.environ.get("UNICOMPETE_DB", str(DATA_DIR / "unicompete.db")))
EXPORT_DIR = DATA_DIR / "exports"
LOG_FILE = DATA_DIR / "unicompete.log"

SOURCES_FILE = CONFIG_DIR / "sources.json"
CATALOG_FILE = CONFIG_DIR / "catalog.json"
EVIDENCE_FILE = CONFIG_DIR / "evidence.json"

APP_NAME = "UniCompete"
VERSION = "3.0.0"
APP_SUBTITLE = "高校学科竞赛情报分析与参赛辅助系统"

USER_AGENT = "Mozilla/5.0 (compatible; UniCompete/0.1; educational project)"
REQUEST_TIMEOUT = 15
MAX_RETRIES = 3
BACKOFF_FACTOR = 1.6
RETRY_MAX_WAIT = 8.0
REQUEST_INTERVAL = 2.0
MAX_ITEMS_PER_SOURCE = 15
RESPECT_ROBOTS = True

TITLE_SIMILARITY_THRESHOLD = 0.9
PROXY_FALLBACK_ON_ERROR = True

HEAT_WEIGHTS: dict[str, float] = {
    "participation_scale": 0.35,
    "school_coverage": 0.25,
    "media_attention": 0.20,
    "activity": 0.20,
}
HEAT_METRIC_LABELS: dict[str, str] = {
    "participation_scale": "历史参赛规模",
    "school_coverage": "高校覆盖情况",
    "media_attention": "公开资讯关注度",
    "activity": "近期赛事活跃度",
}
HEAT_METRIC_SHORT: dict[str, str] = {
    "participation_scale": "P",
    "school_coverage": "U",
    "media_attention": "M",
    "activity": "A",
}

UPCOMING_DAYS_AHEAD = 30
REMIND_DAYS_AHEAD = 120
REMIND_DAYS_BEFORE = 7

_LOG_CONFIGURED = False


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def setup_logging(level: int = logging.INFO, console: bool = True) -> logging.Logger:
    global _LOG_CONFIGURED
    logger = logging.getLogger("unicompete")
    if _LOG_CONFIGURED:
        return logger
    ensure_dirs()
    logger.setLevel(level)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    logger.propagate = False
    _LOG_CONFIGURED = True
    return logger
