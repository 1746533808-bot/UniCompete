from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from config import settings
from dashboard import assistant, authority, calendar, data_management, home, popularity
from database.db_manager import DatabaseManager
from services.pipeline import initialize_database

settings.setup_logging()

st.set_page_config(
    page_title="UniCompete · 北邮学科竞赛信息平台",
    page_icon="UC",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
:root {
  --uc-ink: #0f172a;
  --uc-muted: #64748b;
  --uc-primary: #215a8c;
  --uc-primary-soft: #e8f1f9;
  --uc-border: #e2e8f0;
  --uc-bg: #f3f6fa;
  --uc-card: #ffffff;
}
html, body, .stApp { color-scheme: light; }
.stApp {
  background: radial-gradient(1200px 500px at 15% -10%, #e3effa 0%, transparent 60%),
              linear-gradient(180deg, #f6f9fc 0%, #eef3f8 100%);
  color: var(--uc-ink);
  font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
}
header[data-testid="stHeader"] { display: none; }
.block-container { padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1460px; }
h1, h2, h3, h4 { color: var(--uc-ink); letter-spacing: -0.01em; }
p, li, label, span { color: inherit; }
a { color: #1d5f9f; text-decoration: none; }
a:hover { text-decoration: underline; }

/* Sidebar */
[data-testid="stSidebar"] {
  background: #ffffff;
  border-right: 1px solid var(--uc-border);
}
[data-testid="stSidebar"] > div { padding-top: 1.2rem; }
.uc-brand {
  font-size: 1.65rem; font-weight: 800; letter-spacing: -0.02em;
  background: linear-gradient(90deg, #17456f, #2f7fbf);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.uc-subtitle { color: #64748b !important; font-size: 0.82rem; margin: -0.2rem 0 1rem; }
[data-testid="stSidebar"] div[role="radiogroup"] { gap: 4px; }
[data-testid="stSidebar"] div[role="radiogroup"] label {
  padding: 8px 12px; border-radius: 10px; transition: background .15s ease;
}
[data-testid="stSidebar"] div[role="radiogroup"] label:hover { background: #eff6fc; }
[data-testid="stSidebar"] div[role="radiogroup"] label p { font-weight: 600; color: #1e293b; font-size: 0.95rem; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color: #475569; }
[data-testid="stSidebar"] [data-testid="stAlert"] { border-radius: 10px; }

/* Hero */
.uc-hero {
  background: linear-gradient(120deg, #123a61 0%, #215a8c 55%, #3a86c8 100%);
  border-radius: 20px; padding: 30px 34px 26px; color: #ffffff;
  box-shadow: 0 12px 32px rgba(18, 58, 97, 0.22); margin-bottom: 18px;
}
.uc-hero-kicker { font-size: 0.82rem; letter-spacing: 0.14em; color: #b9dcf7 !important; font-weight: 600; margin-bottom: 8px; }
.uc-hero-title { font-size: 2.15rem; font-weight: 800; color: #ffffff !important; letter-spacing: -0.02em; margin-bottom: 8px; }
.uc-hero-sub { color: #d9ecfb !important; font-size: 0.98rem; max-width: 780px; line-height: 1.65; }
.uc-stat-strip { display: flex; gap: 12px; margin: 4px 0 18px; flex-wrap: wrap; }
.uc-stat-strip > div {
  flex: 1 1 140px; background: #ffffff; border: 1px solid var(--uc-border);
  border-radius: 14px; padding: 12px 16px; display: flex; flex-direction: column; gap: 2px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.uc-stat-strip b { font-size: 1.5rem; color: #123a61 !important; font-weight: 800; line-height: 1.2; }
.uc-stat-strip span { font-size: 0.8rem; color: #64748b !important; }

/* Inputs */
[data-testid="stTextInput"] input {
  background: #ffffff !important; color: var(--uc-ink) !important;
  border: 1px solid #cbd5e1 !important; border-radius: 12px !important;
  padding: 12px 14px !important; font-size: 1rem !important;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
[data-testid="stTextInput"] input:focus { border-color: #2f7fbf !important; box-shadow: 0 0 0 3px rgba(47, 127, 191, .15) !important; }
[data-baseweb="select"] > div {
  background: #ffffff !important; border-color: #cbd5e1 !important; border-radius: 10px !important; color: var(--uc-ink) !important;
}
[data-baseweb="select"] span { color: var(--uc-ink) !important; }
[data-baseweb="popover"], [data-baseweb="menu"] { background: #ffffff !important; }
[data-baseweb="menu"] li { color: var(--uc-ink) !important; }

/* Cards */
div[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--uc-card) !important;
  border: 1px solid var(--uc-border) !important;
  border-radius: 16px !important;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.045);
  padding: 4px 4px 2px;
  margin-bottom: 10px;
}
.uc-result-count { color: #475569 !important; font-size: 0.92rem; padding: 4px 2px 8px; }
.uc-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.uc-card-title { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.uc-comp-name { font-size: 1.12rem; font-weight: 700; color: #0f172a !important; }
.uc-card-tags { display: flex; gap: 6px; flex-wrap: wrap; }
.uc-chip {
  display: inline-block; padding: 2px 9px; border-radius: 999px;
  background: #f1f5f9; color: #475569 !important; font-size: 12px; font-weight: 500; white-space: nowrap;
}
.uc-chip-award { background: #fff7e6; color: #9a5b00 !important; }
.uc-level {
  display: inline-block; padding: 2px 9px; border-radius: 7px; font-size: 12px; font-weight: 800;
  letter-spacing: 0.02em; line-height: 20px; color: #ffffff !important; min-width: 30px; text-align: center;
}
.uc-level-s { background: #b42318; }
.uc-level-ap { background: #c2410c; }
.uc-level-a { background: #1d5fa8; }
.uc-level-bp { background: #0f766e; }
.uc-level-b { background: #64748b; }
.uc-level-none { background: #e2e8f0; color: #475569 !important; }

.uc-stat {
  background: #f8fafc; border: 1px solid #e8eef5; border-radius: 11px;
  padding: 9px 12px; min-height: 66px;
}
.uc-stat-label { font-size: 0.74rem; color: #7c8ba1 !important; font-weight: 600; letter-spacing: .02em; }
.uc-stat-value { font-size: 0.98rem; font-weight: 700; color: #0f172a !important; margin-top: 2px; }
.uc-stat-sub { font-size: 0.72rem; color: #64748b !important; margin-top: 2px; }
.uc-stat-warn { background: #fff5f3; border-color: #fecdc7; }
.uc-stat-warn .uc-stat-sub { color: #b42318 !important; font-weight: 600; }
.uc-stat-ok .uc-stat-sub { color: #166534 !important; }
.uc-stat-muted { background: #f8fafc; }
.uc-stat-score .uc-stat-value { font-size: 1.12rem; color: #123a61 !important; }

/* Detail */
[data-testid="stExpander"] { border: 1px solid #e8eef5 !important; border-radius: 11px !important; background: #fbfdff; margin-top: 8px; }
[data-testid="stExpander"] summary { font-weight: 600; color: #215a8c !important; }
.uc-detail-box { display: grid; gap: 7px; background: #f8fafc; border: 1px solid #e8eef5; border-radius: 11px; padding: 12px 14px; margin-bottom: 10px; }
.uc-kv { display: flex; gap: 10px; align-items: baseline; }
.uc-k { width: 82px; flex: none; color: #64748b !important; font-size: 0.82rem; }
.uc-v { color: #0f172a !important; font-size: 0.9rem; word-break: break-all; }
.uc-muted { color: #94a3b8 !important; font-size: 0.85rem; }
.uc-note { color: #64748b !important; font-size: 0.82rem; margin: 4px 0 8px; }
.uc-award { background: #fffaf0; border: 1px solid #fde4b4; border-radius: 11px; padding: 12px 14px; margin: 6px 0 8px; }
.uc-award-head { font-weight: 700; color: #7a4700 !important; }
.uc-award-rate { font-size: 1.35rem; font-weight: 800; color: #b45309 !important; }
.uc-award-info { color: #475569 !important; font-size: 0.85rem; line-height: 1.65; margin-top: 5px; }
.uc-award-src { font-size: 0.78rem; color: #94a3b8 !important; margin-top: 6px; }
.uc-score-row { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; margin: 4px 0 8px; }
.uc-score { font-size: 1.8rem; font-weight: 800; color: #123a61 !important; line-height: 1; }
.uc-score-unit { color: #64748b !important; font-size: 0.85rem; }
.uc-ind { display: flex; gap: 8px; align-items: baseline; padding: 5px 0; border-bottom: 1px dashed #e2e8f0; font-size: 0.84rem; }
.uc-ind-label { width: 124px; flex: none; color: #334155 !important; font-weight: 600; }
.uc-ind-val { color: #475569 !important; flex: 1; word-break: break-word; }
.uc-ind-status { padding: 1px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; color: #fff !important; white-space: nowrap; }

/* Buttons & tabs */
.stButton > button, .stDownloadButton > button {
  border-radius: 10px !important; border: 1px solid #cbd5e1 !important; font-weight: 600;
}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: #215a8c !important; color: #ffffff !important; border-color: #215a8c !important;
}
.stTabs [data-baseweb="tab"] { font-weight: 600; }
[data-testid="stAlert"] { border-radius: 12px; }
[data-testid="stDataFrame"] { border-radius: 12px; }

/* Policy & level zones */
.uc-policy {
  background: #ffffff; border: 1px solid var(--uc-border); border-radius: 14px;
  padding: 13px 18px; margin: 0 0 16px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.uc-policy-title { font-weight: 800; color: #123a61 !important; font-size: 0.95rem; margin-bottom: 7px; }
.uc-policy-row { display: flex; gap: 10px; align-items: flex-start; margin: 4px 0; font-size: 0.86rem; color: #334155 !important; line-height: 1.6; }
.uc-policy-row b { color: #0f172a !important; }
.uc-zone-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
.uc-zone-title { font-size: 1.25rem; font-weight: 800; color: #123a61 !important; letter-spacing: -0.01em; }
.uc-zone-tag { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; white-space: nowrap; }
.uc-zone-tag.school { background: #e6f4ea; color: #166534 !important; }
.uc-zone-tag.college { background: #fff1e6; color: #b45309 !important; }
.uc-zone-tag.muted { background: #f1f5f9; color: #64748b !important; }
.uc-zone-count { font-size: 0.82rem; color: #64748b !important; margin-left: auto; }
.uc-zone-note { color: #64748b !important; font-size: 0.84rem; line-height: 1.6; margin: 4px 0 10px; }
.uc-zone-gap { height: 14px; }
.uc-college-note { color: #b45309 !important; font-size: 0.8rem; font-weight: 600; }
.uc-chip-prev { background: #eef2ff; color: #3730a3 !important; }
.uc-chip-scond { background: #fee2e2; color: #991b1b !important; }
.uc-reminders {
  background: #ffffff; border: 1px solid var(--uc-border); border-left: 4px solid #2f7fbf;
  border-radius: 12px; padding: 10px 16px; margin: 0 0 14px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.uc-reminders-title { font-weight: 800; color: #123a61 !important; font-size: 0.9rem; margin-bottom: 4px; }
.uc-reminder-item, .uc-reminder { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 5px 0; }
.uc-reminder { background: #ffffff; border: 1px solid var(--uc-border); border-radius: 12px; padding: 10px 14px; margin-bottom: 8px; display: block; }
.uc-reminder-urgent { border-left: 4px solid #b45309; background: #fffaf0; }
.uc-reminder-main { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 3px; }
.uc-reminder-name { font-weight: 700; color: #0f172a !important; font-size: 0.95rem; }
.uc-reminder-meta { color: #64748b !important; font-size: 0.84rem; line-height: 1.6; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

PAGES = {
    "竞赛大厅": home.render,
    "竞赛日程与报名提醒": calendar.render,
    "数据采集与导入": data_management.render,
    "权威性分析": authority.render,
    "热度分析": popularity.render,
    "参赛辅助": assistant.render,
}


def get_database() -> DatabaseManager:
    database = DatabaseManager()
    database.initialize()
    if not database.list_sources():
        initialize_database(database)
    return database


db = get_database()

with st.sidebar:
    st.markdown('<div class="uc-brand">UniCompete</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="uc-subtitle">北京邮电大学 · 学科竞赛信息平台</div>',
        unsafe_allow_html=True,
    )
    selected_page = st.radio("页面导航", list(PAGES.keys()), label_visibility="collapsed")
    st.divider()
    sidebar_stats = db.get_overview_stats()
    st.caption(f"竞赛 {sidebar_stats['competitions']} 项 · 公告 {sidebar_stats['announcements']} 条")
    st.caption(f"启用数据源 {sidebar_stats['enabled_sources']} 个")
    if db.has_demo_data():
        st.warning("当前包含示例标记数据，请以真实采集为准。")
    st.divider()
    st.caption("数据来自公开官方页面，仅采集公开信息，不采集个人信息。热门度/权威度为项目自设计参考指标，不代表官方结论。")

PAGES[selected_page](db)
