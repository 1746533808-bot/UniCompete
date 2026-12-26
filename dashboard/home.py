from __future__ import annotations

import html as html_lib

import streamlit as st

from analysis import authority as authority_analysis
from analysis import popularity as popularity_analysis
from config.catalog import load_catalog
from config import settings
from dashboard import components
from services import reminder as reminder_service

LEVEL_ORDER = ["S", "A+", "A", "B+", "B"]
LEVEL_CLASS = {"S": "s", "A+": "ap", "A": "a", "B+": "bp", "B": "b"}
PAGE_SIZE = 12


def _esc(value) -> str:
    return html_lib.escape("" if value is None else str(value))


def _level_badge(level) -> str:
    if not level:
        return '<span class="uc-level uc-level-none">其他</span>'
    cls = LEVEL_CLASS.get(level, "none")
    return f'<span class="uc-level uc-level-{cls}">{_esc(level)}</span>'


def _load_competitions(db):
    catalog_entries = load_catalog()
    alias_map = {entry["id"]: " ".join(entry.get("aliases") or []) for entry in catalog_entries}
    entry_map = {entry["id"]: entry for entry in catalog_entries}
    competitions = db.list_competitions()
    records = db.list_authority_records()
    grouped: dict[int, list[dict]] = {}
    for record in records:
        grouped.setdefault(record["competition_id"], []).append(record)
    for competition in competitions:
        catalog_entry = entry_map.get(competition.get("catalog_id")) or {}
        levels = list(catalog_entry.get("bupt_levels") or ([competition.get("bupt_level")] if competition.get("bupt_level") else []))
        competition["_levels"] = [level for level in levels if level]
        competition["_level_notes"] = catalog_entry.get("level_notes") or {}
        own_records = grouped.get(competition["id"], [])
        evaluation = authority_analysis.evaluate_authority(own_records) if own_records else None
        competition["_auth_eval"] = evaluation
        competition["_auth"] = authority_analysis.composite_authority_score(
            competition, (evaluation or {}).get("verified_count", 0)
        )
        if competition.get("heat_index") is not None:
            competition["_heat"] = float(competition["heat_index"])
            competition["_heat_source"] = "热度模型"
        else:
            competition["_heat"] = popularity_analysis.estimate_crawl_heat(
                competition.get("announcement_count") or 0,
                has_official_site=bool(competition.get("official_url")),
                has_organizer=bool(competition.get("organizer")),
                has_official_schedule=bool(competition.get("schedule_source_url")),
                bupt_level=competition.get("bupt_level"),
            )
            competition["_heat_source"] = "采集估算"
        competition["_deadline"] = reminder_service.deadline_status(
            competition.get("registration_start"), competition.get("registration_end")
        )
        competition["_search"] = " ".join(
            str(item or "")
            for item in (
                competition.get("name"),
                competition.get("organizer"),
                competition.get("category"),
                competition.get("bupt_level"),
                " ".join(competition["_levels"]),
                alias_map.get(competition.get("catalog_id"), ""),
            )
        ).lower()
    return competitions


def _sort_rows(rows: list[dict], sort_label: str) -> list[dict]:
    level_rank = {level: index for index, level in enumerate(LEVEL_ORDER)}
    if sort_label == "按公告数量":
        return sorted(rows, key=lambda r: (-(r.get("announcement_count") or 0), r.get("name") or ""))
    if sort_label == "按名称":
        return sorted(rows, key=lambda r: r.get("name") or "")
    if sort_label == "按获奖率":
        return sorted(rows, key=lambda r: (-(r.get("award_rate") if r.get("award_rate") is not None else -1), level_rank.get(r.get("bupt_level"), 9), r.get("name") or ""))
    if sort_label == "按权威度":
        return sorted(rows, key=lambda r: (-(r.get("_auth") if r.get("_auth") is not None else -1), level_rank.get(r.get("bupt_level"), 9), r.get("name") or ""))
    return sorted(
        rows,
        key=lambda r: (
            level_rank.get(r.get("bupt_level"), 9),
            -(r.get("announcement_count") or 0),
            r.get("name") or "",
        ),
    )


def _status_class(deadline: dict) -> str:
    state = deadline.get("state")
    if state == "closing":
        return "uc-stat-warn"
    if state == "closed":
        return "uc-stat-muted"
    if state == "unknown":
        return "uc-stat-muted"
    return "uc-stat-ok"


def _stat_html(label: str, value: str, sub: str = "", extra_class: str = "") -> str:
    sub_html = f'<div class="uc-stat-sub">{sub}</div>' if sub else '<div class="uc-stat-sub">&nbsp;</div>'
    return (
        f'<div class="uc-stat {extra_class}">'
        f'<div class="uc-stat-label">{label}</div>'
        f'<div class="uc-stat-value">{value}</div>'
        f"{sub_html}</div>"
    )


def _render_detail(db, row: dict) -> None:
    competition = db.get_competition(row["id"])
    if not competition:
        return
    full = db.get_competition_full(row["id"])
    schedule = full.get("schedule") or {}
    popularity = full.get("popularity")
    evaluations = row.get("_auth_eval")
    left, right = st.columns([1.35, 1])
    with left:
        official_url = competition.get("official_url")
        if official_url:
            official_html = f'<a href="{_esc(official_url)}" target="_blank">{_esc(official_url)}</a>'
        else:
            from urllib.parse import quote_plus

            search_url = "https://cn.bing.com/search?q=" + quote_plus(f"{competition.get('name')} 官网")
            official_html = (
                f'<a href="{_esc(search_url)}" target="_blank">搜索官网入口</a>'
                ' <span class="uc-muted">（暂未收录具体网址，点击搜索官方站点）</span>'
            )
        level = competition.get("bupt_level")
        catalog_entry = next((e for e in load_catalog() if e["id"] == competition.get("catalog_id")), {})
        multi_levels = catalog_entry.get("bupt_levels") or ([level] if level else [])
        level_notes = catalog_entry.get("level_notes") or {}
        level_parts = []
        for lv in multi_levels:
            note = level_notes.get(lv, "")
            policy = "全校通用" if lv in ("S", "A+", "B+") else "学院内部遴选"
            level_parts.append(f"{_level_badge(lv)} <span class=\"uc-muted\">{_esc(note + ' · ' if note else '')}{policy}</span>")
        level_html = "<br>".join(level_parts) if level_parts else _level_badge(None)
        prev_note = ' <span class="uc-chip uc-chip-prev">往年参考</span>' if schedule.get("is_previous_year") else ""
        if schedule.get("registration_start") or schedule.get("registration_end"):
            reg_text = f"{_esc(schedule.get('registration_start') or '待公布')} → {_esc(schedule.get('registration_end') or '待公布')}"
        else:
            reg_text = '<span class="uc-muted">待公布</span>'
        comp_text = _esc(schedule.get("competition_date")) if schedule.get("competition_date") else '<span class="uc-muted">待公布</span>'
        rows = [
            ("官方网站", official_html),
            ("主办单位", _esc(competition.get("organizer")) if competition.get("organizer") else '<span class="uc-muted">以官方公告为准</span>'),
            ("学科类别", _esc(competition.get("category") or "未分类")),
            ("北邮级别", level_html),
            ("报名时间", reg_text + prev_note),
            ("比赛时间", comp_text),
            ("公告数量", f"{row.get('announcement_count') or 0} 条"),
        ]
        info_html = "".join(
            f'<div class="uc-kv"><div class="uc-k">{k}</div><div class="uc-v">{v}</div></div>' for k, v in rows
        )
        st.markdown(f'<div class="uc-detail-box">{info_html}</div>', unsafe_allow_html=True)
        st.markdown("**参赛要求**")
        st.caption("以下要求摘自采集到的来源公告，仅代表该来源，不同学校可能不同，北邮学生以本校通知为准：")
        if schedule.get("requirements"):
            st.write(schedule["requirements"])
        else:
            st.caption("暂无参赛要求信息，以官方公告为准。")
        if catalog_entry.get("bupt_note"):
            st.markdown(f'<div class="uc-note">北邮提示：{_esc(catalog_entry["bupt_note"])}</div>', unsafe_allow_html=True)
        if schedule.get("source_note") or schedule.get("source_url"):
            parts = []
            if schedule.get("source_note"):
                parts.append(_esc(schedule["source_note"]))
            if schedule.get("source_url"):
                parts.append(f'<a href="{_esc(schedule["source_url"])}" target="_blank">查看赛程依据</a>')
            st.markdown(f'<div class="uc-note">赛程依据：{" · ".join(parts)}</div>', unsafe_allow_html=True)
    with right:
        st.markdown("**权威度评估**")
        score = row.get("_auth")
        if score is not None:
            verified_note = f"；已有逐项公开核验依据 {evaluations['verified_count']}/4" if evaluations else ""
            st.markdown(
                f'<div class="uc-score-row"><span class="uc-score">{score:g}</span><span class="uc-score-unit">/ 100</span>'
                f'<span class="uc-muted">综合评估（北邮级别、官网/主办单位、已采集公告、获奖与赛程依据{verified_note}），不代表官方等级</span></div>',
                unsafe_allow_html=True,
            )
        if evaluations:
            for item in evaluations["items"]:
                kind = {"verified": "s", "unknown": "bp", "not_found": "none", "demo": "none"}.get(item["status"] or "", "none")
                record = item.get("record") or {}
                link = (
                    f' <a href="{_esc(record["source_url"])}" target="_blank">来源</a>'
                    if record.get("source_url")
                    else ""
                )
                value = item.get("value") or item["status_label"]
                st.markdown(
                    f'<div class="uc-ind"><span class="uc-ind-label">{_esc(item["label"])}</span>'
                    f'<span class="uc-ind-status uc-level-{kind}">{_esc(item["status_label"])}</span>'
                    f'<span class="uc-ind-val">{_esc(value)}{link}</span></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.caption("暂无逐项公开核验记录（综合评分已按北邮级别、官网信息与采集数据计算）。")
        st.markdown("**热门度 / 热度评分**")
        if popularity and popularity.get("heat_index") is not None:
            completeness = f"{(popularity.get('completeness') or 0) * 100:.0f}%"
            st.markdown(
                f'<div class="uc-score-row"><span class="uc-score">{float(popularity["heat_index"]):.1f}</span>'
                f'<span class="uc-score-unit">/ 100</span><span class="uc-muted">数据完整度 {completeness} · 更新 { _esc(popularity.get("updated_at") or "—") }</span></div>',
                unsafe_allow_html=True,
            )
            if popularity.get("note"):
                st.caption(popularity["note"])
        else:
            heat_estimate = float(row.get("_heat") or 0)
            st.markdown(
                f'<div class="uc-score-row"><span class="uc-score">{heat_estimate:.1f}</span>'
                f'<span class="uc-score-unit">/ 100</span>'
                f'<span class="uc-muted">采集信息估算（公告数量、官网/主办单位、获奖与赛程信息），非官方热度</span></div>',
                unsafe_allow_html=True,
            )
    st.markdown("**相关公告**")
    announcements = full.get("announcements") or []
    if not announcements:
        st.caption("暂无已采集的相关公告。")
    else:
        table_rows = [
            {
                "title": item.get("title"),
                "publish_date": item.get("publish_date"),
                "source_name": item.get("source_name"),
            }
            for item in announcements[:12]
        ]
        frame = components.rows_to_dataframe(
            table_rows,
            [("title", "公告标题"), ("publish_date", "发布日期"), ("source_name", "来源")],
        )
        frame["链接"] = [item.get("url") for item in announcements[:12]]
        st.dataframe(
            frame,
            hide_index=True,
            width="stretch",
            column_config={"链接": st.column_config.LinkColumn("原文链接", display_text="打开")},
        )


def _level_policy(level: str | None) -> tuple[str, str, str]:
    if level == "S":
        return (
            "最高奖项条件",
            "school",
            "S 级为最高奖项条件：以下竞赛在获得指定最高奖项（如国家级一等奖及以上、金奖、特等奖、世界总决赛）时可认定为 S 级，在 S 区按 S 标注；其常规获奖等级为 A+，同时也会出现在 A+ 区并按 A+ 标注。",
        )
    if level in ("A+", "B+"):
        return (
            "全校所有专业通用",
            "school",
            "S 级 / A+ 级 / B+ 级竞赛获奖适用于全校所有专业推荐免试研究生加分认定。",
        )
    if level in ("A", "B"):
        return (
            "学院内部遴选",
            "college",
            "A 级和 B 级竞赛获奖适用于相关专业推荐免试研究生加分认定；各学院根据人才培养需要从 A 级和 B 级竞赛中遴选适用于本专业的竞赛（学院内部遴选，具体以所在学院认定列表为准）。",
        )
    return ("未列入北邮加分列表", "muted", "未列入校级推免加分列表的竞赛，仅作信息参考。")


def _render_card(db, row: dict) -> None:
    deadline = row["_deadline"]
    with st.container(border=True):
        count_chip = (
            f'<span class="uc-chip">{row.get("announcement_count") or 0} 条公告</span>'
            if row.get("announcement_count")
            else ""
        )
        prev_chip = '<span class="uc-chip uc-chip-prev">往年参考</span>' if row.get("schedule_is_previous") else ""
        s_cond_chip = ""
        if "S" in row.get("_levels", []) and row.get("bupt_level") != "S":
            s_note = (row.get("_level_notes") or {}).get("S") or "最高奖项"
            s_cond_chip = f'<span class="uc-chip uc-chip-scond">S 级条件：{_esc(s_note)}</span>'
        header = (
            '<div class="uc-card-head">'
            f'<div class="uc-card-title">{_level_badge(row.get("_view_level") or row.get("bupt_level"))}'
            f'<span class="uc-comp-name">{_esc(row.get("name"))}</span></div>'
            '<div class="uc-card-tags">'
            f'<span class="uc-chip">{_esc(row.get("category") or "未分类")}</span>{s_cond_chip}{prev_chip}{count_chip}'
            "</div></div>"
        )
        st.markdown(header, unsafe_allow_html=True)
        stat_columns = st.columns(5)
        reg_start = _esc(row.get("registration_start")) if row.get("registration_start") else "待公布"
        reg_end = _esc(row.get("registration_end")) if row.get("registration_end") else "待公布"
        comp_date = _esc(row.get("competition_date")) if row.get("competition_date") else "待公布"
        deadline_sub = ("往年参考 · " if row.get("schedule_is_previous") else "") + (deadline.get("label") or "")
        heat = row.get("_heat")
        heat_text = f"{float(heat):.1f}" if heat is not None else "待评估"
        auth = row.get("_auth")
        auth_text = f"{auth:g}" if auth is not None else "待评估"
        stat_columns[0].markdown(_stat_html("报名开始", reg_start), unsafe_allow_html=True)
        stat_columns[1].markdown(
            _stat_html("报名截止", reg_end, _esc(deadline_sub), _status_class(deadline)),
            unsafe_allow_html=True,
        )
        stat_columns[2].markdown(_stat_html("比赛时间", comp_date), unsafe_allow_html=True)
        stat_columns[3].markdown(
            _stat_html("热门度", heat_text, row.get("_heat_source") or "", "uc-stat-score" if heat is not None else "uc-stat-muted"),
            unsafe_allow_html=True,
        )
        stat_columns[4].markdown(
            _stat_html("权威度", auth_text, "综合评估", "uc-stat-score" if auth is not None else "uc-stat-muted"),
            unsafe_allow_html=True,
        )
        with st.expander("查看详情 · 官网 / 参赛要求 / 权威依据 / 公告"):
            _render_detail(db, row)


def _render_zone(db, level: str | None, rows: list[dict], sort_label: str, filter_signature: str) -> None:
    if not rows:
        return
    rows = _sort_rows(rows, sort_label)
    title, tag_class, note = _level_policy(level)
    badge = _level_badge(level) if level else '<span class="uc-level uc-level-none">未列入</span>'
    total = len(rows)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    head_left, head_right = st.columns([3.2, 1])
    with head_left:
        st.markdown(
            f'<div class="uc-zone-head">{badge}<span class="uc-zone-title">{_esc(level + " 级竞赛" if level else "未列入北邮加分列表的竞赛")}</span>'
            f'<span class="uc-zone-tag {tag_class}">{_esc(title)}</span>'
            f'<span class="uc-zone-count">{total} 项</span></div>'
            f'<div class="uc-zone-note">{_esc(note)}</div>',
            unsafe_allow_html=True,
        )
    page = 1
    if pages > 1:
        with head_right:
            page = st.selectbox(
                "页码",
                list(range(1, pages + 1)),
                format_func=lambda p: f"第 {p} / {pages} 页",
                key=f"zone_page_{level or 'none'}_{filter_signature}",
                label_visibility="collapsed",
            )
    page_rows = rows[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]
    for row in page_rows:
        row["_view_level"] = level
        _render_card(db, row)
    st.markdown('<div class="uc-zone-gap"></div>', unsafe_allow_html=True)


def render(db) -> None:
    st.markdown(
        """
        <div class="uc-hero">
          <div class="uc-hero-kicker">北京邮电大学 · 学科竞赛信息平台</div>
          <div class="uc-hero-title">发现适合你的竞赛</div>
          <div class="uc-hero-sub">按竞赛等级分区展示北邮推免加分目录，查看报名与比赛时间、热门度、权威度、获奖率与官方来源。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    competitions = _load_competitions(db)
    stats = db.get_overview_stats()
    listed = sum(1 for item in competitions if item.get("bupt_level"))
    st.markdown(
        f'<div class="uc-stat-strip">'
        f'<div><b>{len(competitions)}</b><span>竞赛总数</span></div>'
        f'<div><b>{listed}</b><span>北邮认可竞赛</span></div>'
        f'<div><b>{stats["real_announcements"]}</b><span>真实公告</span></div>'
        f'<div><b>{stats["enabled_sources"]}</b><span>官方来源</span></div>'
        f"</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="uc-policy">
          <div class="uc-policy-title">北邮推免加分级别说明</div>
          <div class="uc-policy-row"><span class="uc-zone-tag school">S 级 / A+ 级 / B+ 级</span>
            <span>S 级、A+ 级、B+ 级竞赛获奖适用于<b>全校所有专业</b>推荐免试研究生加分认定。</span></div>
          <div class="uc-policy-row"><span class="uc-zone-tag college">A 级 / B 级</span>
            <span>适用于<b>相关专业</b>推荐免试研究生加分认定；各学院需根据人才培养需要从 A 级和 B 级竞赛中<b>遴选出适用于本专业的竞赛（学院内部遴选）</b>，具体以所在学院认定列表为准。</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    upcoming = reminder_service.list_deadlines(db, days_ahead=120, include_past=False)
    if upcoming:
        reminder_items = []
        for item in upcoming[:4]:
            days_left = item.get("days_left")
            days_text = "今天截止" if days_left == 0 else (f"还剩 {days_left} 天" if days_left > 0 else f"已过 {-days_left} 天")
            reminder_items.append(
                f'<div class="uc-reminder-item"><span class="uc-reminder-name">{_esc(item.get("competition_name"))}</span>'
                f'<span class="uc-chip">{_esc(item.get("label"))}</span>'
                f'<span class="uc-reminder-meta">报名截止 {_esc(item.get("registration_end"))} · {days_text}</span></div>'
            )
        st.markdown(
            f'<div class="uc-reminders"><div class="uc-reminders-title">报名提示（未来 120 天）</div>{"".join(reminder_items)}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="uc-reminders"><div class="uc-reminders-title">报名提示</div>'
            '<div class="uc-reminder-meta">当前暂无官方公布的近期报名截止赛事；标注“往年参考”的日程可供提前规划，详见“竞赛日程与报名提醒”。</div></div>',
            unsafe_allow_html=True,
        )

    search = st.text_input(
        "搜索竞赛",
        placeholder="搜索竞赛名称、关键词，如：互联网+、大唐杯、蓝桥杯、数学建模、机器人",
        label_visibility="collapsed",
        key="home_search",
    )
    filter_columns = st.columns([1.1, 1.1, 1.15, 1.15])
    with filter_columns[0]:
        level_filter = st.selectbox(
            "竞赛等级分区", ["全部级别"] + LEVEL_ORDER + ["未列入列表"], key="home_level"
        )
    categories = ["全部"] + [item["category"] for item in db.get_categories()]
    with filter_columns[1]:
        category_filter = st.selectbox("学科类别", categories, key="home_category")
    with filter_columns[2]:
        status_options = ["全部", "可报名/未开始", "即将截止", "已截止", "待公布"]
        status_filter = st.selectbox("报名状态", status_options, key="home_status")
    with filter_columns[3]:
        sort_label = st.selectbox("排序", ["按公告数量", "按获奖率", "按权威度", "按名称", "按北邮级别"], key="home_sort")

    query = (search or "").strip().lower()
    rows = competitions
    if query:
        rows = [row for row in rows if query in row["_search"]]
    if category_filter != "全部":
        rows = [row for row in rows if row.get("category") == category_filter]
    if status_filter != "全部":
        def _match(row):
            state = row["_deadline"].get("state")
            if status_filter == "可报名/未开始":
                return state in ("open", "not_started")
            if status_filter == "即将截止":
                return state == "closing"
            if status_filter == "已截止":
                return state == "closed"
            return state == "unknown"
        rows = [row for row in rows if _match(row)]

    if level_filter == "未列入列表":
        zones: list[str | None] = [None]
        rows = [row for row in rows if not row.get("_levels")]
    elif level_filter != "全部级别":
        zones = [level_filter]
        rows = [row for row in rows if level_filter in row.get("_levels", [])]
    else:
        zones = list(LEVEL_ORDER)
        rows = [row for row in rows if row.get("_levels")]

    total = len(rows)
    st.markdown(
        f'<div class="uc-result-count">共 <b>{total}</b> 项竞赛'
        + ("（按 S / A+ / A / B+ / B 五个等级分区展示，多级别竞赛会在对应分区分别出现）" if level_filter == "全部级别" else "")
        + "</div>",
        unsafe_allow_html=True,
    )
    if total == 0:
        st.info("没有找到符合条件的竞赛，试试清空搜索词或放宽筛选条件（如选择“全部级别”与“全部类别”）。")
        return
    filter_signature = f"{len(rows)}_{category_filter}_{status_filter}_{query[:10]}"
    for level in zones:
        if level is None:
            zone_rows = rows
        else:
            zone_rows = [row for row in rows if level in row.get("_levels", [])]
        _render_zone(db, level, zone_rows, sort_label, filter_signature)
    if level_filter == "全部级别":
        st.caption("未列入北邮加分列表的竞赛（其他竞赛）可通过“竞赛等级分区 → 未列入列表”查看。")
