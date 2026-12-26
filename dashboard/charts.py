from __future__ import annotations

import plotly.graph_objects as go

from config import settings

FONT_FAMILY = "'Microsoft YaHei', 'PingFang SC', 'SimHei', 'Noto Sans CJK SC', sans-serif"
COLORS = ["#2f6f9f", "#5aa9c9", "#3f8f6b", "#f2a65a", "#9b8ecf", "#e07a5f", "#81b29a", "#c9ada7"]
PRIMARY = "#2f6f9f"
DEMO_COLOR = "#f2a65a"
MUTED = "#cbd5e1"

SOURCE_TYPE_LABELS = {
    "official": "官方网站",
    "university": "高校官网",
    "demo": "示例数据",
    "generic": "其他来源",
    "unknown": "未知来源",
}


def _empty_figure(message: str, height: int = 320) -> go.Figure:
    figure = go.Figure()
    figure.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font=dict(family=FONT_FAMILY, size=14, color="#6b7280"),
    )
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    figure.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=10, r=10, t=20, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return figure


def _apply_layout(figure: go.Figure, title: str = "", height: int | None = None) -> go.Figure:
    figure.update_layout(
        template="plotly_white",
        font=dict(family=FONT_FAMILY, size=13, color="#1f2937"),
        title=dict(text=title, x=0.01, xanchor="left", font=dict(size=16, color="#111827")),
        margin=dict(l=10, r=24, t=56 if title else 20, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="#ffffff", font=dict(family=FONT_FAMILY, size=12)),
        showlegend=False,
    )
    if height is not None:
        figure.update_layout(height=height)
    figure.update_xaxes(showgrid=True, gridcolor="#e5e7eb", linecolor="#d1d5db", zeroline=False)
    figure.update_yaxes(showgrid=False, linecolor="#d1d5db")
    return figure


def category_distribution_chart(rows: list[dict]) -> go.Figure:
    if not rows:
        return _empty_figure("暂无竞赛类别数据")
    data = sorted(rows, key=lambda item: item.get("count", 0))
    categories = [item["category"] for item in data]
    counts = [item["count"] for item in data]
    figure = go.Figure(
        go.Bar(
            x=counts,
            y=categories,
            orientation="h",
            marker_color=PRIMARY,
            text=counts,
            textposition="outside",
            hovertemplate="%{y}<br>竞赛数量：%{x} 项<extra></extra>",
            cliponaxis=False,
        )
    )
    height = max(320, 42 * len(categories) + 100)
    _apply_layout(figure, "竞赛类别分布", height=height)
    figure.update_xaxes(title_text="竞赛数量", dtick=1 if max(counts) <= 8 else None)
    figure.update_xaxes(range=[0, max(counts) * 1.2 + 0.5])
    return figure


def source_distribution_chart(rows: list[dict]) -> go.Figure:
    if not rows:
        return _empty_figure("暂无公告来源数据")
    data = sorted(rows, key=lambda item: item.get("count", 0))
    names = [item["source_name"] for item in data]
    counts = [item["count"] for item in data]
    colors = [DEMO_COLOR if item.get("source_type") == "demo" else PRIMARY for item in data]
    custom = [SOURCE_TYPE_LABELS.get(item.get("source_type"), item.get("source_type") or "未知来源") for item in data]
    figure = go.Figure(
        go.Bar(
            x=counts,
            y=names,
            orientation="h",
            marker_color=colors,
            text=counts,
            textposition="outside",
            customdata=custom,
            hovertemplate="%{y}<br>来源类型：%{customdata}<br>公告数量：%{x} 条<extra></extra>",
            cliponaxis=False,
        )
    )
    height = max(300, 46 * len(names) + 100)
    _apply_layout(figure, "公告来源分布", height=height)
    figure.update_xaxes(title_text="公告数量", dtick=1 if max(counts) <= 8 else None, range=[0, max(counts) * 1.25 + 0.5])
    return figure


def announcement_trend_chart(rows: list[dict]) -> go.Figure:
    if not rows:
        return _empty_figure("暂无带发布时间的公告")
    months = [item["month"] for item in rows]
    counts = [item["count"] for item in rows]
    figure = go.Figure(
        go.Bar(
            x=months,
            y=counts,
            marker_color="#5aa9c9",
            text=counts,
            textposition="outside",
            hovertemplate="%{x}<br>公告数量：%{y} 条<extra></extra>",
            cliponaxis=False,
        )
    )
    _apply_layout(figure, "公告发布月度分布", height=320)
    figure.update_xaxes(title_text="")
    figure.update_yaxes(title_text="公告数量", showgrid=True, gridcolor="#e5e7eb")
    figure.update_yaxes(range=[0, max(counts) * 1.25 + 1])
    return figure


def heat_ranking_chart(rows: list[dict], top_n: int = 10) -> go.Figure:
    ranked = [row for row in rows if row.get("heat_index") is not None]
    if not ranked:
        return _empty_figure("暂无热度评分数据")
    data = list(reversed(ranked[:top_n]))
    names = [row.get("competition_name") or "未命名竞赛" for row in data]
    values = [float(row["heat_index"]) for row in data]
    colors = [DEMO_COLOR if row.get("is_demo") else PRIMARY for row in data]
    completeness = [f"{(row.get('completeness') or 0) * 100:.0f}%" for row in data]
    attributes = ["示例数据" if row.get("is_demo") else "已录入指标" for row in data]
    figure = go.Figure(
        go.Bar(
            x=values,
            y=names,
            orientation="h",
            marker_color=colors,
            text=[f"{value:.1f}" for value in values],
            textposition="outside",
            customdata=list(zip(completeness, attributes)),
            hovertemplate="%{y}<br>热度指数：%{x:.2f}<br>数据完整度：%{customdata[0]}<br>数据属性：%{customdata[1]}<extra></extra>",
            cliponaxis=False,
        )
    )
    height = max(320, 42 * len(names) + 100)
    _apply_layout(figure, "竞赛热度指数排行（项目自设计指标）", height=height)
    figure.update_xaxes(title_text="热度指数（0–100）", range=[0, 108])
    return figure


def category_heat_chart(rows: list[dict]) -> go.Figure:
    buckets: dict[str, list[float]] = {}
    for row in rows:
        if row.get("heat_index") is None:
            continue
        category = row.get("category") or "未分类"
        buckets.setdefault(category, []).append(float(row["heat_index"]))
    if not buckets:
        return _empty_figure("暂无热度评分数据")
    summary = sorted(
        (
            {"category": category, "average": sum(values) / len(values), "count": len(values)}
            for category, values in buckets.items()
        ),
        key=lambda item: item["average"],
    )
    categories = [item["category"] for item in summary]
    averages = [round(item["average"], 2) for item in summary]
    texts = [f"{item['average']:.1f}（{item['count']} 项）" for item in summary]
    figure = go.Figure(
        go.Bar(
            x=averages,
            y=categories,
            orientation="h",
            marker_color="#3f8f6b",
            text=texts,
            textposition="outside",
            hovertemplate="%{y}<br>平均热度：%{x:.2f}<extra></extra>",
            cliponaxis=False,
        )
    )
    height = max(300, 42 * len(categories) + 100)
    _apply_layout(figure, "各类别平均热度对比", height=height)
    figure.update_xaxes(title_text="平均热度指数", range=[0, 108])
    return figure


def authority_coverage_chart(rows: list[dict]) -> go.Figure:
    data = sorted(rows, key=lambda item: (item.get("verified_count", 0), item.get("coverage") or 0))
    if not data:
        return _empty_figure("暂无核验记录")
    names = [row.get("competition_name") or "" for row in data]
    verified = [int(row.get("verified_count") or 0) for row in data]
    covered = [round((row.get("coverage") or 0) * 4) for row in data]
    figure = go.Figure()
    figure.add_bar(
        x=verified,
        y=names,
        orientation="h",
        marker_color=PRIMARY,
        name="已核验指标数",
        hovertemplate="%{y}<br>已核验：%{x} / 4<extra></extra>",
    )
    figure.add_bar(
        x=[max(0, c - v) for c, v in zip(covered, verified)],
        y=names,
        orientation="h",
        marker_color="#c7d2fe",
        name="有记录但未核验",
        hovertemplate="%{y}<br>有记录未核验：%{x}<extra></extra>",
    )
    figure.update_layout(barmode="stack", showlegend=True, legend=dict(orientation="h", y=1.12))
    height = max(300, 40 * len(names) + 120)
    _apply_layout(figure, "各项竞赛核验指标覆盖情况（共 4 项指标）", height=height)
    figure.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12))
    figure.update_xaxes(title_text="指标数", range=[0, 4.4], dtick=1)
    return figure


def heat_components_chart(record: dict, result) -> go.Figure:
    labels: list[str] = []
    values: list[float] = []
    colors: list[str] = []
    texts: list[str] = []
    effective = result.effective_weights
    valid = set(result.valid_metrics)
    invalid = set(result.invalid_metrics)
    for metric in reversed(settings.HEAT_METRIC_LABELS.keys()):
        short = settings.HEAT_METRIC_SHORT.get(metric, "")
        label = f"{short} {settings.HEAT_METRIC_LABELS[metric]}"
        labels.append(label)
        raw_value = record.get(metric)
        if metric in valid and raw_value is not None:
            score = float(raw_value)
            weight_share = effective.get(metric, 0.0) * 100
            values.append(score)
            colors.append(PRIMARY)
            texts.append(f"{score:.0f} 分 · 有效权重 {weight_share:.1f}%")
        else:
            values.append(0.0)
            colors.append(MUTED)
            if metric in invalid:
                texts.append("异常值，按缺失处理（权重已重新分配）")
            else:
                texts.append("缺失（权重已重新分配）")
    figure = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker_color=colors,
            text=texts,
            textposition="outside",
            hovertemplate="%{y}<br>%{text}<extra></extra>",
            cliponaxis=False,
        )
    )
    _apply_layout(figure, "各指标得分与有效权重", height=330)
    figure.update_xaxes(title_text="指标得分（0–100）", range=[0, 130])
    return figure
