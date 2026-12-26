from __future__ import annotations

import streamlit as st

from analysis import authority as authority_analysis
from dashboard import charts, components


def render(db) -> None:
    st.title("权威性分析")
    st.caption("以公开证据展示竞赛的组织背景与可核实依据，不将不同赛事目录合并为统一的官方等级。")
    components.demo_notice(db)
    competitions = db.list_competitions()
    if not competitions:
        st.info("暂无竞赛数据。请先在“数据管理”页面初始化或加载示例数据。")
        return
    records = db.list_authority_records()
    grouped: dict[int, list[dict]] = {}
    for record in records:
        grouped.setdefault(record["competition_id"], []).append(record)
    evaluations = [
        (competition, authority_analysis.evaluate_authority(grouped.get(competition["id"], [])))
        for competition in competitions
    ]
    total_verified = sum(evaluation["verified_count"] for _, evaluation in evaluations)
    covered_competitions = sum(1 for _, evaluation in evaluations if evaluation["covered_count"] > 0)
    demo_competitions = sum(1 for _, evaluation in evaluations if evaluation["has_demo"])
    metric_columns = st.columns(3)
    metric_columns[0].metric("已核验指标记录", total_verified, help="四项指标中状态为“已核验”的记录数量")
    metric_columns[1].metric("有公开依据记录的竞赛", covered_competitions, help="至少录入了 1 条核验记录的竞赛数量")
    metric_columns[2].metric("含示例核验记录的竞赛", demo_competitions, help="仅作界面演示、不能作为真实结论的核验记录")
    st.markdown("**核验指标说明**")
    indicator_columns = st.columns(4)
    for column, meta in zip(indicator_columns, authority_analysis.INDICATORS.values()):
        with column:
            st.markdown(f"**{meta['label']}**")
            st.caption(meta["description"])
    st.divider()
    only_with_records = st.toggle("仅显示有公开依据记录的竞赛", value=True)
    table_rows: list[dict] = []
    displayed: list[tuple[dict, dict]] = []
    for competition, evaluation in evaluations:
        if only_with_records and evaluation["covered_count"] == 0:
            continue
        item_by_key = {item["indicator"]: item for item in evaluation["items"]}
        row = {"competition_name": competition["name"], "category": competition.get("category")}
        for key in authority_analysis.INDICATORS:
            item = item_by_key.get(key)
            row[key] = item["status_label"] if item else "暂无记录"
        row["verified_count"] = evaluation["verified_count"]
        row["coverage"] = evaluation["evidence_coverage"]
        if evaluation["has_demo"]:
            row["attribute"] = "含示例记录"
        elif evaluation["covered_count"] > 0:
            row["attribute"] = "公开依据"
        else:
            row["attribute"] = "待补充"
        table_rows.append(row)
        displayed.append((competition, evaluation))
    st.subheader("竞赛核验概况")
    if not table_rows:
        st.info("暂无已录入公开依据的竞赛。")
        return
    components.show_table(
        table_rows,
        [
            ("competition_name", "竞赛名称"),
            ("category", "类别"),
            ("directory", "赛事目录收录"),
            ("organizer", "主办单位身份"),
            ("official_info", "官方信息完整程度"),
            ("history", "历史举办记录"),
            ("verified_count", "已核验指标数"),
            ("coverage", "记录覆盖率"),
            ("attribute", "数据属性"),
        ],
        formatters={"coverage": components.pct_formatter},
    )
    st.plotly_chart(charts.authority_coverage_chart(table_rows), width="stretch", config={"displaylogo": False})
    st.caption("柱形表示四项核验指标中有记录的数量：深色为“已核验”，浅色为“有记录但待核验/未查到”；未显示的竞赛尚无任何核验记录。")
    st.subheader("公开核验依据详情")
    names = [competition["name"] for competition, _ in displayed]
    default_index = next(
        (index for index, (_, evaluation) in enumerate(displayed) if evaluation["covered_count"] > 0),
        0,
    )
    selected_name = st.selectbox("选择竞赛", names, index=default_index)
    selected_index = names.index(selected_name)
    competition, evaluation = displayed[selected_index]
    headline_columns = st.columns([2.4, 1.2, 1.4])
    headline_columns[0].markdown(f"### {competition['name']}")
    with headline_columns[1]:
        summary_kind = "demo" if evaluation["has_demo"] else ("verified" if evaluation["verified_count"] >= 2 else "unknown")
        components.show_badge(evaluation["summary"], summary_kind)
    headline_columns[2].caption(
        f"已核验 {evaluation['verified_count']}/{evaluation['total_indicators']} 项 · "
        f"有记录 {evaluation['covered_count']}/{evaluation['total_indicators']} 项"
    )
    for item in evaluation["items"]:
        with st.container(border=True):
            record = item["record"]
            header_columns = st.columns([2.4, 1.2, 2.0])
            header_columns[0].markdown(f"**{item['label']}**  \n{components.badge_html(item['status_label'], item['status'] or 'unknown')}", unsafe_allow_html=True)
            with header_columns[1]:
                if record is None:
                    st.caption("尚未录入核验记录")
                else:
                    if item["value"]:
                        st.markdown(f"**{item['value']}**")
                    else:
                        st.caption("未填写具体核验内容")
            with header_columns[2]:
                if record is not None:
                    meta_parts = []
                    if record.get("publisher"):
                        meta_parts.append(f"发布机构：{record['publisher']}")
                    if record.get("year"):
                        meta_parts.append(f"年份：{record['year']}")
                    if record.get("checked_at"):
                        meta_parts.append(f"核验日期：{record['checked_at']}")
                    if meta_parts:
                        st.caption(" · ".join(meta_parts))
            if record is not None:
                if record.get("evidence"):
                    st.write(record["evidence"])
                footer_parts = []
                if record.get("source_url"):
                    footer_parts.append(f"[查看来源]({record['source_url']})")
                if record.get("is_demo"):
                    footer_parts.append("该记录为示例数据，仅用于展示字段结构")
                if footer_parts:
                    st.caption(" · ".join(footer_parts))
            else:
                st.caption(item["description"])
    st.caption(evaluation["disclaimer"])
