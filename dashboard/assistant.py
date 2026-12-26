from __future__ import annotations

from datetime import date

import streamlit as st

from analysis.recommendation import eligibility_hint, recommend_competitions, split_extra_keywords
from dashboard import components
from services import export as export_service
from services import reminder as reminder_service


def _days_text(value) -> str:
    days = int(value)
    if days == 0:
        return "今天截止"
    return f"还差 {days} 天" if days > 0 else f"已过 {-days} 天"


def _render_major_match(db) -> None:
    st.markdown("输入专业名称，系统会按学科类别与关键词规则匹配竞赛，并给出匹配分与依据。")
    major = st.text_input(
        "专业名称",
        placeholder="例如：计算机科学与技术、会计学、自动化、英语、视觉传达设计",
        key="assistant_major_input",
    )
    extra_raw = st.text_input(
        "兴趣关键词（可选）",
        placeholder="例如：人工智能，数据可视化；多个关键词用逗号分隔",
        key="assistant_extra_keywords",
    )
    st.caption(
        "支持常见专业方向：计算机与信息、数学与统计、电子信息与自动化、机械材料与工程、经济管理、外语、"
        "艺术设计、生物医药与农林、物理、地理测绘、法学与社会科学等。"
    )
    if not major.strip():
        st.info("请输入专业名称开始匹配。")
        return
    competitions = db.list_competitions()
    if not competitions:
        st.info("暂无竞赛数据，无法进行匹配。请先在“数据管理”页面初始化或加载示例数据。")
        return
    results = recommend_competitions(
        major, competitions, top_n=8, extra_keywords=split_extra_keywords(extra_raw)
    )
    if not results:
        st.info("未找到匹配的竞赛，请尝试输入更通用的专业名称，例如“计算机”“数学”“会计”“电子”。")
        return
    table_rows: list[dict] = []
    for index, item in enumerate(results, start=1):
        status = reminder_service.deadline_status(item.get("registration_start"), item.get("registration_end"))
        row = dict(item)
        row["rank"] = index
        row["reason_text"] = "；".join(item.get("reasons") or [])
        row["deadline_label"] = status["label"]
        table_rows.append(row)
    st.subheader("匹配结果")
    components.show_table(
        table_rows,
        [
            ("rank", "推荐序"),
            ("name", "竞赛名称"),
            ("bupt_level", "北邮级别"),
            ("match_score", "匹配分"),
            ("reason_text", "匹配依据"),
            ("heat_index", "热度指数"),
            ("registration_end", "报名截止"),
            ("deadline_label", "报名状态"),
        ],
        formatters={"match_score": components.one_decimal_formatter, "heat_index": components.one_decimal_formatter},
    )
    st.subheader("重点推荐")
    for index, item in enumerate(results[:3], start=1):
        with st.container(border=True):
            columns = st.columns([2.5, 1, 1, 1.3])
            columns[0].markdown(
                f"**{index}. {item.get('name')}**  \n{item.get('category') or '未分类'}"
                + (f" · 北邮级别 {item['bupt_level']}" if item.get("bupt_level") else "")
            )
            columns[1].metric("匹配分", f"{item['match_score']:.0f}")
            heat = item.get("heat_index")
            columns[2].metric("热度指数", "—" if heat is None else f"{heat:.1f}")
            status = reminder_service.deadline_status(item.get("registration_start"), item.get("registration_end"))
            with columns[3]:
                st.caption("报名状态")
                components.show_badge(status["label"], status["state"])
            reasons = item.get("reasons") or []
            st.caption("匹配依据：" + ("；".join(reasons) if reasons else "未命中明确规则"))
            if item.get("requirements"):
                st.caption(f"参赛要求：{item['requirements']}")
                hint = eligibility_hint(item["requirements"])
                if hint:
                    st.caption(f"参赛对象提示：{hint}（以官方通知为准）")
            if item.get("registration_end"):
                st.caption(f"报名截止：{item['registration_end']}（{status['label']}）")
    st.caption("匹配结果基于专业名称、竞赛类别、竞赛名称与参赛要求的规则和关键词匹配，不使用复杂机器学习模型，仅作选赛参考。")


def _render_deadlines(db) -> None:
    controls = st.columns([1.3, 1.2, 1.4])
    with controls[0]:
        days = st.selectbox("查看未来多少天内截止", [7, 14, 30, 60, 90], index=2)
    with controls[1]:
        st.write("")
        if st.button("刷新截止提醒", width="stretch"):
            count = reminder_service.refresh_reminders(db)
            st.success(f"已刷新 {count} 条截止提醒。")
    with controls[2]:
        st.write("")
        st.download_button(
            "导出 ICS 日历",
            data=export_service.ics_download_bytes(db),
            file_name=f"unicompete_deadlines_{date.today().isoformat()}.ics",
            mime="text/calendar",
            width="stretch",
        )
    deadlines = reminder_service.list_deadlines(db, days_ahead=days)
    st.subheader(f"未来 {days} 天内截止或开放的报名")
    components.show_table(
        deadlines,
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
        empty_text=f"未来 {days} 天内暂无报名截止的竞赛。",
    )
    st.subheader("截止提醒列表")
    reminders = reminder_service.upcoming_reminders(db)
    reminder_rows = []
    for item in reminders:
        row = dict(item)
        row["due_label"] = "已到提醒日" if item.get("due") else "未到提醒日"
        reminder_rows.append(row)
    components.show_table(
        reminder_rows,
        [
            ("competition_name", "竞赛名称"),
            ("deadline", "截止日期"),
            ("remind_date", "提醒日期"),
            ("days_left", "剩余天数"),
            ("due_label", "提醒状态"),
            ("note", "提醒说明"),
        ],
        empty_text="暂无待提醒的截止事项。",
    )
    st.caption("可将导出的 ICS 文件导入系统日历；所有时间以官方公告为准，示例数据不会代表真实赛程。")


def render(db) -> None:
    st.title("参赛辅助")
    st.caption("按专业方向匹配竞赛，集中查看报名截止时间并导出日历提醒。")
    components.demo_notice(db)
    match_tab, deadline_tab = st.tabs(["专业匹配", "报名截止与提醒"])
    with match_tab:
        _render_major_match(db)
    with deadline_tab:
        _render_deadlines(db)
