from __future__ import annotations

from datetime import date

import streamlit as st

from analysis.popularity import refresh_popularity
from config import settings
from dashboard import components
from services import export as export_service
from services import importer
from services.demo_seed import clear_demo_data, seed_demo
from services.pipeline import initialize_database, run_crawl
from services.reminder import refresh_reminders


def _flash(message: str) -> None:
    st.session_state["dm_flash"] = message


def _render_csv_import(db) -> None:
    st.subheader("CSV 数据导入")
    st.caption("支持补充真实赛程与热度指标；导入成功的数据按非示例数据处理，赛程导入后会自动刷新截止提醒。")
    schedule_tab, popularity_tab, evidence_tab = st.tabs(["导入赛程", "导入热度指标", "导入核验依据"])
    with schedule_tab:
        st.caption(
            "必需列：competition_name；可选列："
            + "、".join(importer.SCHEDULE_IMPORT_FIELDS[1:])
            + "。日期支持 2027-03-01 或 2027年3月1日。"
        )
        st.download_button(
            "下载赛程 CSV 模板",
            data=importer.schedule_template_csv().encode("utf-8-sig"),
            file_name="schedules_template.csv",
            mime="text/csv",
            key="download_schedule_template",
        )
        upload = st.file_uploader("上传赛程 CSV", type=["csv"], key="schedule_csv_upload")
        previous_flag = st.checkbox(
            "标记为往年参考赛程（页面会提示“往年参考”，且不会覆盖当年官方赛程）",
            value=False,
            key="schedule_previous_year_flag",
        )
        if upload is not None and st.button("导入赛程数据", type="primary", key="import_schedule_button"):
            with st.spinner("正在导入赛程数据..."):
                summary = importer.import_schedules_csv(db, upload.getvalue(), previous_year=previous_flag)
                reminder_count = refresh_reminders(db)
            st.session_state["dm_import_errors"] = summary["errors"]
            _flash(
                f"赛程导入完成：共 {summary['rows']} 行，成功 {summary['updated']} 行，"
                f"新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行；"
                f"已刷新提醒 {reminder_count} 条。"
            )
            st.rerun()
    with popularity_tab:
        st.caption(
            "必需列：competition_name，以及 participation_scale（P）、school_coverage（U）、"
            "media_attention（M）、activity（A）中至少一项（0–100 分）；可选列：category、organizer、data_source、note。"
        )
        st.download_button(
            "下载热度指标 CSV 模板",
            data=importer.popularity_template_csv().encode("utf-8-sig"),
            file_name="popularity_template.csv",
            mime="text/csv",
            key="download_popularity_template",
        )
        upload = st.file_uploader("上传热度指标 CSV", type=["csv"], key="popularity_csv_upload")
        normalize = st.checkbox(
            "按原始量归一化（各指标按本次导入数据的最小/最大值转换到 0–100）",
            value=False,
            key="popularity_normalize_flag",
        )
        if upload is not None and st.button("导入热度指标", type="primary", key="import_popularity_button"):
            with st.spinner("正在导入热度指标..."):
                summary = importer.import_popularity_csv(db, upload.getvalue(), normalize=normalize)
            st.session_state["dm_import_errors"] = summary["errors"]
            _flash(
                f"热度指标导入完成（{'原始量归一化' if normalize else '直接评分'}）：共 {summary['rows']} 行，"
                f"成功 {summary['updated']} 行，新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行。"
            )
            st.rerun()
    with evidence_tab:
        st.caption(
            "字段：competition_name、indicator（directory/organizer/official_info/history）、"
            "status（verified/not_found/unknown）、directory_name、organizer_verified、official_info_complete、"
            "history_verified（1/0/是/否）、evidence、source_url、publisher、year、checked_on。"
        )
        st.download_button(
            "下载核验依据 CSV 模板",
            data=importer.evidence_template_csv().encode("utf-8-sig"),
            file_name="evidence_template.csv",
            mime="text/csv",
            key="download_evidence_template",
        )
        upload = st.file_uploader("上传核验依据 CSV", type=["csv"], key="evidence_csv_upload")
        if upload is not None and st.button("导入核验依据", type="primary", key="import_evidence_button"):
            with st.spinner("正在导入核验依据..."):
                summary = importer.import_evidence_csv(db, upload.getvalue())
            st.session_state["dm_import_errors"] = summary["errors"]
            _flash(
                f"核验依据导入完成：共 {summary['rows']} 行，成功 {summary['updated']} 行，"
                f"新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行。"
            )
            st.rerun()
    errors = st.session_state.get("dm_import_errors") or []
    if errors:
        preview = "；".join(f"第 {item['row']} 行：{item['message']}" for item in errors[:5])
        st.warning(f"最近一次导入有 {len(errors)} 行异常：{preview}")


def render(db) -> None:
    st.title("数据管理")
    st.caption("查看数据来源与采集记录，执行采集、数据维护、示例数据管理与导出操作。")
    flash = st.session_state.pop("dm_flash", None)
    if flash:
        st.success(flash)
    components.demo_notice(db)
    stats = db.get_overview_stats()
    columns = st.columns(4)
    columns[0].metric("启用数据源", f"{stats['enabled_sources']} / {stats['sources']}")
    columns[1].metric("真实采集公告", stats["real_announcements"])
    columns[2].metric("示例公告", stats["demo_announcements"])
    columns[3].metric("最近采集时间", stats["last_crawl_time"] or "尚未采集")
    st.subheader("采集与维护")
    sources = db.list_sources()
    selectable_sources = [
        source for source in sources if source.get("source_type") != "demo" and source.get("enabled")
    ]
    name_to_key = {source["source_name"]: source["source_key"] for source in selectable_sources}
    selected_names = st.multiselect(
        "选择要采集的数据源（不选择时采集全部启用来源）",
        options=list(name_to_key.keys()),
        default=[],
        help="采集请求会遵守 robots.txt、访问频率限制与超时重试规则；遇到 403/429 时停止该来源。",
    )
    action_columns = st.columns(4)
    if action_columns[0].button("采集公告", type="primary", width="stretch"):
        selected_keys = [name_to_key[name] for name in selected_names] or None
        with st.spinner("正在采集公开来源，请稍候（受 robots.txt 与访问频率限制）..."):
            summaries = run_crawl(db, source_keys=selected_keys)
        st.session_state["dm_last_crawl"] = summaries
        total_new = sum(summary["items_new"] for summary in summaries)
        added = sum(summary["items_new"] for summary in summaries if summary["status"] == "ok")
        _flash(f"采集完成：新增公告 {total_new} 条（成功来源新增 {added} 条）。")
        st.rerun()
    if action_columns[1].button("重算热度与提醒", width="stretch"):
        with st.spinner("正在重新计算热度指数并刷新提醒..."):
            summaries = refresh_popularity(db)
            reminder_count = refresh_reminders(db)
        _flash(f"已重新计算 {len(summaries)} 条热度记录，刷新 {reminder_count} 条截止提醒。")
        st.rerun()
    if action_columns[2].button("刷新截止提醒", width="stretch"):
        reminder_count = refresh_reminders(db)
        _flash(f"已刷新 {reminder_count} 条截止提醒。")
        st.rerun()
    if action_columns[3].button("同步目录与核验依据", width="stretch"):
        with st.spinner("正在同步数据源配置、竞赛目录与公开核验依据..."):
            result = initialize_database(db)
        _flash(
            f"同步完成：数据源 {result['sources']} 个，竞赛目录 {result['competitions']} 项，"
            f"公开核验依据 {result['evidence']} 条。"
        )
        st.rerun()
    summaries = st.session_state.get("dm_last_crawl") or []
    if summaries:
        st.markdown("**最近一次采集结果**")
        rows = []
        for summary in summaries:
            row = dict(summary)
            row["status_label"] = components.crawl_status_label(summary["status"])
            rows.append(row)
        components.show_table(
            rows,
            [
                ("source_name", "数据源"),
                ("status_label", "状态"),
                ("items_found", "发现公告"),
                ("items_new", "新增"),
                ("duplicates", "重复跳过"),
                ("unmatched", "未匹配"),
                ("requests_made", "请求数"),
                ("message", "说明"),
            ],
        )
    st.subheader("示例数据")
    demo_counts = db.get_demo_counts()
    if db.has_demo_data():
        st.caption(
            "当前示例数据："
            + "，".join(f"{label} {demo_counts[key]} 条" for key, label in [
                ("announcements", "公告"),
                ("schedules", "赛程"),
                ("popularity_records", "热度记录"),
                ("authority_records", "核验记录"),
            ])
            + "。示例数据均以“示例”标记，不代表真实竞赛信息。"
        )
        if st.button("清除示例数据"):
            with st.spinner("正在清除示例数据并刷新提醒..."):
                counts = clear_demo_data(db)
            _flash(
                f"已清除示例公告 {counts.get('announcements', 0)} 条、示例赛程 {counts.get('schedules', 0)} 条、"
                f"示例热度记录 {counts.get('popularity_records', 0)} 条，并刷新提醒 {counts.get('reminders_refreshed', 0)} 条。"
            )
            st.session_state.pop("dm_last_crawl", None)
            st.rerun()
    else:
        st.caption("当前没有示例数据。系统只展示真实采集或通过 CSV 导入并注明来源的数据。")
    _render_csv_import(db)
    st.subheader("数据导出")
    export_frame = export_service.build_export_dataframe(db)
    st.caption(f"导出数据集共 {len(export_frame)} 行、{len(export_service.EXPORT_FIELDS)} 列，字段包括竞赛基本信息、公告、报名时间、热度指数与数据完整度。")
    export_columns = st.columns(2)
    with export_columns[0]:
        st.download_button(
            "下载竞赛数据 CSV",
            data=export_service.csv_download_bytes(db),
            file_name=f"unicompete_competitions_{date.today().isoformat()}.csv",
            mime="text/csv",
            width="stretch",
        )
    with export_columns[1]:
        st.download_button(
            "下载报名截止 ICS 日历",
            data=export_service.ics_download_bytes(db),
            file_name=f"unicompete_deadlines_{date.today().isoformat()}.ics",
            mime="text/calendar",
            width="stretch",
        )
    st.subheader("数据来源")
    source_rows = []
    for source in sources:
        row = dict(source)
        row["type_label"] = components.source_type_label(source.get("source_type"))
        row["status_label"] = (
            components.crawl_status_label(source.get("last_status")) if source.get("last_status") else "尚未采集"
        )
        row["enabled_label"] = "启用" if int(source.get("enabled") or 0) else "停用"
        source_rows.append(row)
    components.show_table(
        source_rows,
        [
            ("source_name", "来源名称"),
            ("type_label", "来源类型"),
            ("source_url", "来源地址"),
            ("enabled_label", "状态"),
            ("last_crawl_time", "最近采集时间"),
            ("status_label", "采集结果"),
            ("last_message", "说明"),
        ],
    )
    st.subheader("最近采集记录")
    logs = db.list_crawl_logs(limit=20)
    log_rows = []
    for log in logs:
        row = dict(log)
        row["status_label"] = components.crawl_status_label(log.get("status"))
        log_rows.append(row)
    components.show_table(
        log_rows,
        [
            ("finished_at", "完成时间"),
            ("source_name", "数据源"),
            ("status_label", "状态"),
            ("items_found", "发现公告"),
            ("items_new", "新增"),
            ("requests_made", "请求数"),
            ("message", "说明"),
        ],
        empty_text="暂无采集记录。",
    )
    st.subheader("数据表概况")
    counts = db.table_counts()
    components.show_table(
        [{"table": table, "count": count} for table, count in counts.items()],
        [("table", "数据表"), ("count", "记录数")],
    )
    st.caption(f"数据库文件：{settings.DB_PATH} · 采集日志：{settings.LOG_FILE}")
