from __future__ import annotations

import streamlit as st

from analysis import authority as authority_analysis
from dashboard import components
from services import reminder as reminder_service


def _sort_competitions(rows: list[dict], sort_label: str) -> list[dict]:
    if sort_label == "按北邮级别从高到低":
        order = {"S": 0, "A+": 1, "A": 2, "B+": 3, "B": 4}
        return sorted(rows, key=lambda row: (order.get(row.get("bupt_level"), 9), row.get("name") or ""))
    if sort_label == "按热度指数从高到低":
        return sorted(rows, key=lambda row: (-(row.get("heat_index") if row.get("heat_index") is not None else -1), row.get("name") or ""))
    if sort_label == "按报名截止时间由近到远":
        return sorted(rows, key=lambda row: (row.get("registration_end") or "9999-12-31", row.get("name") or ""))
    return rows


def _render_detail(db, competition_row: dict) -> None:
    full = db.get_competition_full(competition_row["id"])
    if not full:
        return
    competition = full["competition"]
    schedule = full.get("schedule") or {}
    popularity = full.get("popularity")
    st.subheader(competition["name"])
    level = competition.get("bupt_level")
    st.caption(
        f"北邮信通学院/人工智能学院加分认定最高级别：{level}" if level
        else "北邮信通学院/人工智能学院加分认定列表：未列入（可参考其他竞赛）"
    )
    info_columns = st.columns(4)
    info_columns[0].markdown(f"**竞赛类别**  \n{competition.get('category') or '未分类'}")
    info_columns[1].markdown(f"**主办单位**  \n{competition.get('organizer') or '以官方公告为准'}")
    official_url = competition.get("official_url")
    if official_url:
        info_columns[2].markdown(f"**官方网站**  \n[{official_url}]({official_url})")
    else:
        info_columns[2].markdown("**官方网站**  \n暂未登记")
    info_columns[3].markdown(f"**公告数量**  \n{len(full['announcements'])} 条")
    if competition.get("award_rate") is not None or competition.get("award_info"):
        st.markdown("**获奖率与获奖情况**")
        award_columns = st.columns([1, 3.2])
        with award_columns[0]:
            rate = competition.get("award_rate")
            st.metric("官方获奖率", "—" if rate is None else f"{rate:g}%")
        with award_columns[1]:
            if competition.get("award_info"):
                st.write(competition["award_info"])
            source_url = competition.get("award_source_url")
            if source_url:
                st.caption(f"数据来源：[{source_url}]({source_url}) · 更新：{competition.get('award_updated_at') or '—'}")
    requirements = schedule.get("requirements")
    st.markdown("**参赛要求**")
    st.write(requirements if requirements else "暂无参赛要求信息，请以官方公告为准。")
    if schedule:
        status = reminder_service.deadline_status(
            schedule.get("registration_start"), schedule.get("registration_end")
        )
        schedule_columns = st.columns(4)
        schedule_columns[0].metric("报名开始", schedule.get("registration_start") or "未公布")
        schedule_columns[1].metric("报名截止", schedule.get("registration_end") or "未公布")
        schedule_columns[2].metric("正式比赛", schedule.get("competition_date") or "未公布")
        with schedule_columns[3]:
            st.caption("报名状态")
            components.show_badge(status["label"], status["state"])
            if schedule.get("is_demo"):
                st.caption("以上赛程为示例数据")
        if schedule.get("source_note") or schedule.get("source_url"):
            source_parts = []
            if schedule.get("source_note"):
                source_parts.append(str(schedule["source_note"]))
            if schedule.get("source_url"):
                source_parts.append(f"[查看依据]({schedule['source_url']})")
            st.caption("赛程依据：" + " · ".join(source_parts))
    else:
        st.caption("尚未采集到该竞赛的报名时间信息。")
    popularity_columns = st.columns(3)
    if popularity and popularity.get("heat_index") is not None:
        popularity_columns[0].metric("热度指数", f"{popularity['heat_index']:.2f}", help="项目自设计的分析指标，不代表官方排名")
        popularity_columns[1].metric("数据完整度", f"{(popularity.get('completeness') or 0) * 100:.0f}%")
        with popularity_columns[2]:
            if popularity.get("is_demo"):
                components.show_badge("示例评分", "demo")
            else:
                components.show_badge("已录入指标", "real")
    else:
        st.caption("暂未录入该竞赛的热度指标，可在“热度分析”页面查看评分说明。")
    authority_records = full.get("authority_records") or []
    if authority_records:
        summary = authority_analysis.evaluate_authority(authority_records)
        st.caption(
            f"公开依据核验：{summary['verified_count']}/{summary['total_indicators']} 项指标已核验，"
            f"{summary['covered_count']}/{summary['total_indicators']} 项有记录（详见“权威性分析”页面）。"
        )
    st.markdown("**相关公告**")
    announcements = full["announcements"]
    if not announcements:
        st.info("暂无相关公告。")
        return
    dataframe = components.rows_to_dataframe(
        announcements,
        [
            ("title", "公告标题"),
            ("publish_date", "发布日期"),
            ("source_name", "信息来源"),
            ("is_demo", "数据属性"),
        ],
        formatters={"is_demo": components.data_attribute},
    )
    dataframe["原文链接"] = [item.get("url") for item in announcements]
    st.dataframe(
        dataframe,
        hide_index=True,
        width="stretch",
        column_config={
            "原文链接": st.column_config.LinkColumn("原文链接", display_text="查看原文"),
        },
    )


def render(db) -> None:
    st.title("竞赛信息库")
    st.caption("按名称、主办单位或学科类别检索竞赛，查看公告、报名时间与官方链接。")
    components.demo_notice(db)
    competitions = db.list_competitions()
    if not competitions:
        st.info("暂无竞赛数据。请先在“数据管理”页面初始化或加载示例数据。")
        return
    filter_columns = st.columns([2.1, 1.1, 1.5, 1.2])
    with filter_columns[0]:
        search = st.text_input("搜索竞赛", placeholder="输入竞赛名称、主办单位或关键词（如 互联网+、大唐杯、蓝桥杯）")
    categories = ["全部"] + [item["category"] for item in db.get_categories()]
    with filter_columns[1]:
        category = st.selectbox("学科类别", categories)
    with filter_columns[2]:
        sort_label = st.selectbox(
            "排序方式",
            ["按类别与名称", "按北邮级别从高到低", "按热度指数从高到低", "按报名截止时间由近到远"],
        )
    with filter_columns[3]:
        level_filter = st.selectbox("北邮级别", ["全部", "S", "A+", "A", "B+", "B", "未列入"])
    rows = db.list_competitions(search=search, category=category)
    if level_filter == "未列入":
        rows = [row for row in rows if not row.get("bupt_level")]
    elif level_filter != "全部":
        rows = [row for row in rows if row.get("bupt_level") == level_filter]
    rows = _sort_competitions(rows, sort_label)
    st.caption(f"共找到 {len(rows)} 项竞赛")
    if not rows:
        st.info("没有符合筛选条件的竞赛，请调整搜索关键词或类别。")
        return
    components.show_table(
        rows,
        [
            ("name", "竞赛名称"),
            ("category", "类别"),
            ("bupt_level", "北邮级别（最高）"),
            ("award_rate", "获奖率"),
            ("organizer", "主办单位"),
            ("registration_end", "报名截止"),
            ("heat_index", "热度指数"),
            ("completeness", "数据完整度"),
            ("announcement_count", "公告数"),
        ],
        formatters={
            "heat_index": components.one_decimal_formatter,
            "completeness": components.pct_formatter,
            "award_rate": lambda value: f"{float(value):g}%",
        },
    )
    st.divider()
    names = [row["name"] for row in rows]
    selected_name = st.selectbox("选择竞赛查看详情", names)
    selected_row = next((row for row in rows if row["name"] == selected_name), None)
    if selected_row is not None:
        _render_detail(db, selected_row)
