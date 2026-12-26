from __future__ import annotations

import html as html_lib
from datetime import date

import streamlit as st

from dashboard import components
from parser.date_parser import parse_iso_date
from services import export as export_service
from services import reminder as reminder_service


def _esc(value) -> str:
    return html_lib.escape("" if value is None else str(value))


def _event_rows(db):
    level_map = {item["id"]: item.get("bupt_level") for item in db.list_competitions()}
    events: list[dict] = []
    for row in db.list_schedules(include_demo=True):
        kind_map = [
            ("报名开始", row.get("registration_start")),
            ("报名截止", row.get("registration_end")),
            ("正式比赛", row.get("competition_date")),
        ]
        for kind, raw in kind_map:
            event_date = parse_iso_date(raw)
            if event_date is None:
                continue
            events.append(
                {
                    "date": event_date,
                    "date_text": event_date.isoformat(),
                    "month": event_date.strftime("%Y-%m"),
                    "kind": kind,
                    "competition_name": row.get("competition_name") or "",
                    "bupt_level": level_map.get(row.get("competition_id")),
                    "category": row.get("category"),
                    "is_previous": int(row.get("is_previous_year") or 0),
                    "attribute": "往年参考" if row.get("is_previous_year") else ("官方采集" if not row.get("is_demo") else "示例"),
                    "source_note": row.get("source_note") or "",
                    "source_url": row.get("source_url") or "",
                }
            )
    return events


def render(db) -> None:
    st.markdown(
        """
        <div class="uc-hero" style="padding:26px 32px">
          <div class="uc-hero-kicker">竞赛日程 · 报名提醒</div>
          <div class="uc-hero-title" style="font-size:1.8rem">别错过报名与比赛时间</div>
          <div class="uc-hero-sub">汇总官方采集的报名/比赛时间与往年参考日程；标注“往年参考”的时间仅供参考，请以当年官方通知为准。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    today = date.today()
    schedules = db.list_schedules(include_demo=True)
    events = _event_rows(db)
    upcoming_events = sorted([event for event in events if event["date"] >= today], key=lambda e: (e["date"], e["competition_name"]))
    past_events = sorted([event for event in events if event["date"] < today], key=lambda e: (e["date"], e["competition_name"]), reverse=True)
    deadlines = reminder_service.list_deadlines(db, days_ahead=120, include_past=False)
    reminders = reminder_service.upcoming_reminders(db)
    closing_count = sum(1 for row in deadlines if row.get("state") == "closing")
    not_started_count = sum(1 for row in deadlines if row.get("state") == "not_started")
    previous_count = sum(1 for row in schedules if row.get("is_previous_year"))

    columns = st.columns(5)
    columns[0].metric("近期截止/可报名", len(deadlines), help="未来 120 天内报名截止或尚未截止的真实赛程")
    columns[1].metric("即将截止（≤7天）", closing_count)
    columns[2].metric("尚未开始报名", not_started_count)
    columns[3].metric("官方采集赛程", len(schedules) - previous_count)
    columns[4].metric("往年参考赛程", previous_count, help="按往届周期整理的参考时间，非当年官方通知")

    action_columns = st.columns([1.2, 1.2, 3])
    with action_columns[0]:
        if st.button("刷新报名提醒", type="primary", width="stretch"):
            count = reminder_service.refresh_reminders(db)
            st.success(f"已刷新 {count} 条报名提醒。")
            st.rerun()
    with action_columns[1]:
        st.download_button(
            "导出 ICS 日历",
            data=export_service.ics_download_bytes(db),
            file_name=f"unicompete_calendar_{today.isoformat()}.ics",
            mime="text/calendar",
            width="stretch",
        )

    st.subheader("报名提示")
    if deadlines:
        for row in deadlines:
            days_left = row.get("days_left")
            state = row.get("state")
            urgent = state in ("closing", "closed")
            days_text = "今天截止" if days_left == 0 else (f"还剩 {days_left} 天" if days_left > 0 else f"已过 {-days_left} 天")
            level = row.get("bupt_level")
            tag = f'<span class="uc-level uc-level-{ {"S":"s","A+":"ap","A":"a","B+":"bp","B":"b"}.get(level, "none") }">{_esc(level)}</span>' if level else ""
            st.markdown(
                f'<div class="uc-reminder {"uc-reminder-urgent" if urgent else ""}">'
                f'<div class="uc-reminder-main">{tag}<span class="uc-reminder-name">{_esc(row.get("competition_name"))}</span>'
                f'<span class="uc-chip">{_esc(row.get("label"))}</span></div>'
                f'<div class="uc-reminder-meta">报名截止：<b>{_esc(row.get("registration_end"))}</b> · {days_text}'
                + (f' · 赛程说明：{_esc(row.get("source_note"))}' if row.get("source_note") else "")
                + (
                    f' · <a href="{_esc(row.get("source_url"))}" target="_blank">查看依据</a>'
                    if row.get("source_url")
                    else ""
                )
                + "</div></div>",
                unsafe_allow_html=True,
            )
    else:
        st.info("目前没有官方公布的近期报名截止赛事。可以在下方查看往年参考日程，提前规划准备。")

    if reminders:
        st.caption("提醒记录")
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
            ],
        )

    st.subheader("近期日程")
    if upcoming_events:
        components.show_table(
            upcoming_events,
            [
                ("date_text", "日期"),
                ("kind", "事项"),
                ("competition_name", "竞赛"),
                ("bupt_level", "北邮级别"),
                ("attribute", "数据属性"),
                ("source_note", "说明"),
            ],
        )
    else:
        st.caption("今天之后暂无官方日程；以下“历史与往年日程”为参考信息。")

    st.subheader("历史与往年日程")
    st.caption("“往年参考”为依据往届比赛周期整理的参考时间，非当年官方安排，请以官方最新通知为准。")
    if not past_events:
        st.caption("暂无历史日程。")
        return
    by_month: dict[str, list[dict]] = {}
    for event in past_events:
        by_month.setdefault(event["month"], []).append(event)
    months = sorted(by_month.keys(), reverse=True)
    for index, month in enumerate(months):
        month_events = sorted(by_month[month], key=lambda e: (e["date"], e["competition_name"]))
        previous_in_month = sum(1 for e in month_events if e["is_previous"])
        title = f"{month} · {len(month_events)} 项日程" + ("（含往年参考）" if previous_in_month else "")
        with st.expander(title, expanded=index == 0):
            components.show_table(
                month_events,
                [
                    ("date_text", "日期"),
                    ("kind", "事项"),
                    ("competition_name", "竞赛"),
                    ("bupt_level", "北邮级别"),
                    ("attribute", "数据属性"),
                    ("source_note", "说明"),
                ],
            )
