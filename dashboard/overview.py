from __future__ import annotations

import streamlit as st

from config import settings
from dashboard import charts, components
from services import reminder as reminder_service

PLOT_CONFIG = {"displaylogo": False}


def _days_text(value) -> str:
    days = int(value)
    if days == 0:
        return "今天截止"
    return f"还差 {days} 天" if days > 0 else f"已过 {-days} 天"


def render(db) -> None:
    st.title("竞赛总览")
    st.caption("汇总竞赛信息、公告动态与近期报名截止情况；热度指数为项目自设计指标，不代表官方排名。")
    components.demo_notice(db)
    if db.count_competitions() == 0:
        st.info("数据库暂无竞赛数据。请先在“数据管理”页面初始化，或运行 `python main.py quickstart` 加载示例数据。")
        return
    stats = db.get_overview_stats()
    upcoming = reminder_service.list_deadlines(db, days_ahead=settings.UPCOMING_DAYS_AHEAD)
    columns = st.columns(5)
    columns[0].metric("竞赛数量", stats["competitions"], help="竞赛目录与已采集公告涉及竞赛的合集")
    columns[1].metric(
        "公告数量",
        stats["announcements"],
        help=f"真实采集 {stats['real_announcements']} 条，示例数据 {stats['demo_announcements']} 条",
    )
    columns[2].metric(
        "启用数据源",
        f"{stats['enabled_sources']} / {stats['sources']}",
        help="已配置的公开数据源中处于启用状态的数量",
    )
    columns[3].metric("学科类别", stats["categories"], help="已标注学科类别的竞赛数量分布")
    columns[4].metric(
        f"{settings.UPCOMING_DAYS_AHEAD} 天内截止",
        len(upcoming),
        help="报名截止日期位于未来 30 天内且尚未截止的竞赛数量",
    )
    st.caption(f"最近采集时间：{stats['last_crawl_time'] or '尚未采集'}")
    left, right = st.columns([1.05, 1])
    with left:
        st.plotly_chart(
            charts.category_distribution_chart(db.get_categories()),
            width="stretch",
            config=PLOT_CONFIG,
        )
    with right:
        st.plotly_chart(
            charts.heat_ranking_chart(db.list_popularity_records(), top_n=8),
            width="stretch",
            config=PLOT_CONFIG,
        )
    st.subheader("近期报名截止")
    components.show_table(
        upcoming,
        [
            ("competition_name", "竞赛名称"),
            ("category", "类别"),
            ("registration_start", "报名开始"),
            ("registration_end", "报名截止"),
            ("days_left", "剩余时间"),
            ("label", "状态"),
            ("is_demo", "数据属性"),
        ],
        formatters={"days_left": _days_text, "is_demo": components.data_attribute},
        empty_text=f"未来 {settings.UPCOMING_DAYS_AHEAD} 天内暂无报名截止的竞赛。",
    )
    left_chart, right_chart = st.columns(2)
    with left_chart:
        st.plotly_chart(
            charts.announcement_trend_chart(db.announcement_month_distribution()),
            width="stretch",
            config=PLOT_CONFIG,
        )
    with right_chart:
        st.plotly_chart(
            charts.source_distribution_chart(db.source_distribution()),
            width="stretch",
            config=PLOT_CONFIG,
        )
    st.subheader("最新公告")
    announcements = db.list_announcements(limit=8)
    if not announcements:
        st.info("暂无公告。可运行 `python main.py crawl` 采集公开公告，或在“数据管理”页面加载示例数据。")
        return
    dataframe = components.rows_to_dataframe(
        announcements,
        [
            ("competition_name", "竞赛"),
            ("title", "公告标题"),
            ("publish_date", "发布日期"),
            ("source_name", "信息来源"),
            ("is_demo", "数据属性"),
        ],
        formatters={"is_demo": components.data_attribute},
    )
    dataframe["原文链接"] = [row.get("url") for row in announcements]
    st.dataframe(
        dataframe,
        hide_index=True,
        width="stretch",
        column_config={
            "原文链接": st.column_config.LinkColumn("原文链接", display_text="查看原文"),
        },
    )
