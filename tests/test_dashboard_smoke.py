from pathlib import Path

import pytest

from analysis.popularity import refresh_popularity
from config import settings
from database.db_manager import DatabaseManager
from services.demo_seed import seed_demo
from services.pipeline import initialize_database
from services.reminder import refresh_reminders

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def ui_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "ui.db")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    database = DatabaseManager(tmp_path / "ui.db")
    initialize_database(database)
    seed_demo(database)
    refresh_popularity(database)
    refresh_reminders(database)
    return database


def test_dashboard_pages_render(ui_db):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception
    for page in ["竞赛日程与报名提醒", "数据采集与导入", "权威性分析", "热度分析", "参赛辅助", "竞赛大厅"]:
        app.radio[0].set_value(page).run()
        assert not app.exception, [str(error.value) for error in app.exception]
    assert len(app.expander) >= 1

    app.radio[0].set_value("参赛辅助").run()
    app.text_input[0].input("计算机科学与技术").run()
    assert not app.exception, [str(error.value) for error in app.exception]
    assert len(app.dataframe) >= 1

    app.radio[0].set_value("数据采集与导入").run()
    for button in app.button:
        if button.label == "重算热度与提醒":
            button.click().run()
            break
    assert not app.exception, [str(error.value) for error in app.exception]
    assert any("重新计算" in item.value for item in app.success)
