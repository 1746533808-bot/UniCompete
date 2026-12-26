from __future__ import annotations

import streamlit as st

from analysis import popularity as popularity_analysis
from config import settings
from dashboard import charts, components

PLOT_CONFIG = {"displaylogo": False}


def _render_model_explanation(expanded: bool = False) -> None:
    with st.expander("热度模型说明", expanded=expanded):
        st.latex(r"H = 0.35P + 0.25U + 0.20M + 0.20A")
        st.markdown(
            "\n".join(
                f"- {settings.HEAT_METRIC_SHORT[key]}（{settings.HEAT_METRIC_LABELS[key]}）：建议权重 {weight:.0%}"
                for key, weight in settings.HEAT_WEIGHTS.items()
            )
        )
        st.markdown(
            "各项指标需归一化为 0–100 分。某项指标缺失或异常时，不直接按 0 分处理，"
            "而是按剩余有效指标的权重重新归一化；同时展示数据完整度（有效指标数 / 4）与更新时间。"
        )
        st.caption(
            "热度指数为本项目自行设计的分析指标，不代表官方排名或真实报名人数预测；"
            "缺失数据不直接赋予零分，完整度较低的记录应谨慎解读。"
        )


def render(db) -> None:
    st.title("热度分析")
    st.caption("展示竞赛热度指数、各项指标得分、有效权重与数据完整度。")
    components.demo_notice(db)
    records = db.list_popularity_records()
    if not records:
        _render_model_explanation(expanded=True)
        st.info("暂无热度评分记录。可运行 `python main.py seed-demo` 加载演示评分，或向 popularity_records 表录入指标数据。")
        return
    valid = [record for record in records if record.get("heat_index") is not None]
    metric_columns = st.columns(3)
    metric_columns[0].metric("已评分竞赛", len(valid), help="至少有一项有效指标并计算了热度指数的竞赛数量")
    average_heat = sum(float(record["heat_index"]) for record in valid) / len(valid) if valid else 0.0
    metric_columns[1].metric("平均热度指数", f"{average_heat:.1f}" if valid else "—")
    full_completeness = sum(1 for record in records if (record.get("completeness") or 0) >= 0.999)
    metric_columns[2].metric("数据完整度 100% 的竞赛", full_completeness, help="四项指标均有有效得分的竞赛数量")
    _render_model_explanation(expanded=False)
    left, right = st.columns([1.15, 1])
    with left:
        st.plotly_chart(charts.heat_ranking_chart(records, top_n=10), width="stretch", config=PLOT_CONFIG)
    with right:
        st.plotly_chart(charts.category_heat_chart(records), width="stretch", config=PLOT_CONFIG)
    st.subheader("热度评分明细")
    table_rows: list[dict] = []
    rank = 0
    for record in records:
        if record.get("heat_index") is not None:
            rank += 1
            rank_value = rank
        else:
            rank_value = None
        table_rows.append(
            {
                "rank": rank_value,
                "competition_name": record.get("competition_name"),
                "category": record.get("category"),
                "participation_scale": record.get("participation_scale"),
                "school_coverage": record.get("school_coverage"),
                "media_attention": record.get("media_attention"),
                "activity": record.get("activity"),
                "heat_index": record.get("heat_index"),
                "completeness": record.get("completeness"),
                "is_demo": record.get("is_demo"),
                "updated_at": record.get("updated_at"),
            }
        )
    components.show_table(
        table_rows,
        [
            ("rank", "排名"),
            ("competition_name", "竞赛名称"),
            ("category", "类别"),
            ("participation_scale", "P 历史参赛规模"),
            ("school_coverage", "U 高校覆盖"),
            ("media_attention", "M 资讯关注度"),
            ("activity", "A 近期活跃度"),
            ("heat_index", "热度指数"),
            ("completeness", "数据完整度"),
            ("is_demo", "数据属性"),
            ("updated_at", "更新时间"),
        ],
        formatters={
            "completeness": components.pct_formatter,
            "is_demo": components.data_attribute,
        },
    )
    st.subheader("单项竞赛指标分析")
    names = [record["competition_name"] for record in records]
    selected_name = st.selectbox("选择竞赛", names, key="popularity_competition_select")
    record = records[names.index(selected_name)]
    result = popularity_analysis.compute_heat_index(
        {metric: record.get(metric) for metric in popularity_analysis.METRIC_ORDER}
    )
    detail_left, detail_right = st.columns([1.45, 1])
    with detail_left:
        st.plotly_chart(charts.heat_components_chart(record, result), width="stretch", config=PLOT_CONFIG)
    with detail_right:
        st.metric("热度指数", "—" if result.heat_index is None else f"{result.heat_index:.2f}")
        st.metric("数据完整度", f"{result.completeness * 100:.0f}%", help="有效指标数 / 4")
        if result.missing_metrics:
            missing_labels = "、".join(settings.HEAT_METRIC_LABELS[item] for item in result.missing_metrics)
            st.caption(f"缺失指标：{missing_labels}（已按有效指标重新分配权重）")
        if result.invalid_metrics:
            invalid_labels = "、".join(settings.HEAT_METRIC_LABELS[item] for item in result.invalid_metrics)
            st.caption(f"异常指标：{invalid_labels}（已按缺失处理）")
        st.caption(f"数据更新时间：{record.get('updated_at') or '未记录'}")
        st.caption(f"数据来源说明：{record.get('data_source') or '未填写'}")
        if record.get("note"):
            st.caption(record["note"])
        if record.get("is_demo"):
            components.show_badge("示例评分 · 非官方统计", "demo")
    indicator_rows = []
    for metric in popularity_analysis.METRIC_ORDER:
        raw_value = record.get(metric)
        if metric in result.valid_metrics:
            status = "有效"
        elif metric in result.invalid_metrics:
            status = "异常（按缺失处理）"
        else:
            status = "缺失"
        indicator_rows.append(
            {
                "label": f"{settings.HEAT_METRIC_SHORT[metric]} {settings.HEAT_METRIC_LABELS[metric]}",
                "raw": raw_value,
                "base_weight": settings.HEAT_WEIGHTS[metric],
                "effective_weight": result.effective_weights.get(metric),
                "contribution": result.contributions.get(metric),
                "status": status,
            }
        )
    components.show_table(
        indicator_rows,
        [
            ("label", "指标"),
            ("raw", "得分（0–100）"),
            ("base_weight", "基础权重"),
            ("effective_weight", "有效权重"),
            ("contribution", "贡献分（得分×有效权重）"),
            ("status", "状态"),
        ],
        formatters={
            "base_weight": components.pct_formatter,
            "effective_weight": components.pct_formatter,
        },
    )
    st.subheader("权重方案对比")
    st.caption(
        "对比默认权重（35% / 25% / 20% / 20%）与等权方案（各 25%）下的热度指数，"
        "用于检验排名对权重设定的敏感程度；两种方案均按有效指标重新归一化。"
    )
    comparison_rows: list[dict] = []
    for record in records:
        scores = {metric: record.get(metric) for metric in popularity_analysis.METRIC_ORDER}
        default_result = popularity_analysis.compute_heat_index(scores)
        equal_result = popularity_analysis.compute_heat_index(scores, popularity_analysis.EQUAL_WEIGHTS)
        comparison_rows.append(
            {
                "competition_name": record.get("competition_name"),
                "default_heat": default_result.heat_index,
                "equal_heat": equal_result.heat_index,
                "difference": (
                    round(equal_result.heat_index - default_result.heat_index, 2)
                    if default_result.heat_index is not None and equal_result.heat_index is not None
                    else None
                ),
                "completeness": record.get("completeness"),
                "is_demo": record.get("is_demo"),
            }
        )
    comparison_rows.sort(key=lambda row: (row["default_heat"] is None, -(row["default_heat"] or 0)))
    default_rank = {row["competition_name"]: rank for rank, row in enumerate(comparison_rows, start=1)}
    equal_order = sorted(
        comparison_rows,
        key=lambda row: (row["equal_heat"] is None, -(row["equal_heat"] or 0)),
    )
    equal_rank = {row["competition_name"]: rank for rank, row in enumerate(equal_order, start=1)}
    for row in comparison_rows:
        row["default_rank"] = default_rank[row["competition_name"]]
        row["equal_rank"] = equal_rank[row["competition_name"]]
        row["rank_changed"] = "是" if row["default_rank"] != row["equal_rank"] else "否"
    components.show_table(
        comparison_rows,
        [
            ("competition_name", "竞赛名称"),
            ("default_rank", "默认权重排名"),
            ("default_heat", "默认权重热度"),
            ("equal_rank", "等权排名"),
            ("equal_heat", "等权热度"),
            ("difference", "差值（等权−默认）"),
            ("rank_changed", "排名是否变化"),
            ("is_demo", "数据属性"),
        ],
        formatters={
            "default_heat": components.one_decimal_formatter,
            "equal_heat": components.one_decimal_formatter,
            "difference": components.one_decimal_formatter,
            "is_demo": components.data_attribute,
        },
    )
    st.caption(
        "热度指数为项目自行设计的分析指标，不代表官方排名或真实报名人数预测。"
        "不同竞赛的数据完整度可能不同，比较时请结合完整度、数据来源和更新时间综合判断。"
    )
