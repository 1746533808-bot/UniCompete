from __future__ import annotations

import html as html_lib
import math
from typing import Callable

import pandas as pd
import streamlit as st

KIND_STYLES: dict[str, tuple[str, str]] = {
    "verified": ("#e6f4ea", "#166534"),
    "not_found": ("#fdecea", "#b3261e"),
    "unknown": ("#fff4e5", "#8a5300"),
    "demo": ("#fff4e5", "#8a5300"),
    "open": ("#e6f4ea", "#166534"),
    "closing": ("#fdecea", "#b3261e"),
    "not_started": ("#e8f0fe", "#1a56db"),
    "closed": ("#f1f3f5", "#475569"),
    "official": ("#e8f0fe", "#1a56db"),
    "university": ("#e6f4ea", "#166534"),
    "real": ("#e6f4ea", "#166534"),
    "demo_data": ("#fff4e5", "#8a5300"),
    "neutral": ("#f1f5f9", "#334155"),
    "failed": ("#fdecea", "#b3261e"),
    "blocked": ("#fdecea", "#b3261e"),
    "skipped": ("#fff4e5", "#8a5300"),
    "empty": ("#f1f5f9", "#475569"),
}

SOURCE_TYPE_LABELS = {
    "official": "官方网站",
    "university": "高校官网",
    "demo": "示例数据",
    "generic": "其他来源",
}

CRAWL_STATUS_LABELS = {
    "ok": "成功",
    "empty": "无匹配公告",
    "failed": "失败",
    "blocked": "访问受限已停止",
    "skipped": "已跳过",
}


def badge_html(label: str, kind: str = "neutral") -> str:
    background, foreground = KIND_STYLES.get(kind, KIND_STYLES["neutral"])
    safe = html_lib.escape(str(label))
    return (
        f'<span style="display:inline-block;padding:2px 10px;border-radius:999px;'
        f'background:{background};color:{foreground};font-size:12px;font-weight:600;'
        f'line-height:20px;white-space:nowrap;">{safe}</span>'
    )


def show_badge(label: str, kind: str = "neutral") -> None:
    st.markdown(badge_html(label, kind), unsafe_allow_html=True)


def has_value(value) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def format_value(value, default: str = "—") -> str:
    if not has_value(value):
        return default
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float):
        text = f"{value:.2f}".rstrip("0").rstrip(".")
        return text or "0"
    return str(value)


def pct_formatter(value) -> str:
    return f"{float(value) * 100:.0f}%"


def one_decimal_formatter(value) -> str:
    return f"{float(value):.1f}"


def rows_to_dataframe(
    rows: list[dict],
    columns: list[tuple[str, str]],
    formatters: dict[str, Callable] | None = None,
) -> pd.DataFrame:
    labels = [label for _, label in columns]
    if not rows:
        return pd.DataFrame(columns=labels)
    frame = pd.DataFrame(rows)
    data: dict[str, list] = {}
    for key, label in columns:
        if key not in frame.columns:
            data[label] = ["—"] * len(frame)
            continue
        values = frame[key].tolist()
        formatter = (formatters or {}).get(key)
        formatted: list[str] = []
        for value in values:
            if not has_value(value):
                formatted.append("—")
            elif formatter is not None:
                formatted.append(formatter(value))
            else:
                formatted.append(format_value(value))
        data[label] = formatted
    return pd.DataFrame(data)


def show_table(
    rows: list[dict],
    columns: list[tuple[str, str]],
    formatters: dict[str, Callable] | None = None,
    empty_text: str = "暂无记录",
    height: int | None = None,
    column_config: dict | None = None,
) -> None:
    if not rows:
        st.info(empty_text)
        return
    dataframe = rows_to_dataframe(rows, columns, formatters)
    options = {"hide_index": True, "width": "stretch", "column_config": column_config}
    if height is not None:
        options["height"] = height
    st.dataframe(dataframe, **options)


def demo_notice(db) -> None:
    if db.has_demo_data():
        st.warning(
            "当前数据库包含示例数据（界面中以“示例数据”标注），仅用于功能演示，不代表真实竞赛信息。"
            "可在“数据管理”页面清除示例数据。"
        )


def source_type_label(source_type: str | None) -> str:
    return SOURCE_TYPE_LABELS.get(source_type or "", source_type or "未知来源")


def crawl_status_label(status: str | None) -> str:
    return CRAWL_STATUS_LABELS.get(status or "", status or "未知")


def crawl_status_kind(status: str | None) -> str:
    if status == "ok":
        return "verified"
    if status in ("failed", "blocked"):
        return "failed"
    if status in ("skipped", "empty"):
        return "skipped"
    return "neutral"


def data_attribute(is_demo) -> str:
    return "示例数据" if int(is_demo or 0) else "真实采集"
