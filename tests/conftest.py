import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from database.db_manager import DatabaseManager


@pytest.fixture
def db(tmp_path):
    manager = DatabaseManager(tmp_path / "test.db")
    manager.initialize()
    return manager


@pytest.fixture
def sample_source():
    return {
        "id": "sample",
        "name": "示例高校新闻网",
        "source_type": "official",
        "base_url": "https://example.edu/",
        "list_url": "https://example.edu/news/",
        "catalog_hint": None,
        "max_items": 10,
        "crawl_interval": 0,
        "list": {
            "item": "ul.news li",
            "title": {"selector": "a", "attr": None},
            "link": {"selector": "a", "attr": "href"},
            "date": {"selector": "span.date", "attr": None},
            "date_formats": ["%Y-%m-%d"],
        },
        "filters": {"include": [], "exclude": []},
    }
