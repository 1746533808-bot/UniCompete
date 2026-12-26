"""竞赛权威性依据展示与综合评分。

权威性部分不直接给赛事贴“官方等级”，而是按四项指标展示公开证据：
赛事目录收录、主办单位身份、官方信息完整程度、历史举办记录。
页面上的“权威度”分数是项目自设计的综合参考分，由北邮级别、官网、主办单位、
公开核验依据数量、已采集公告数量与官方赛程依据构成，不代表官方认定。
"""
from __future__ import annotations

from typing import Mapping

INDICATORS: dict[str, dict[str, str]] = {
    "directory": {
        "label": "赛事目录收录",
        "field": "directory_name",
        "description": "是否列入相关机构公开发布的赛事目录",
    },
    "organizer": {
        "label": "主办单位身份",
        "field": "organizer_verified",
        "description": "主办单位的组织性质和身份是否可核实",
    },
    "official_info": {
        "label": "官方信息完整程度",
        "field": "official_info_complete",
        "description": "是否具有官方网站、正式公告及赛事章程",
    },
    "history": {
        "label": "历史举办记录",
        "field": "history_verified",
        "description": "是否存在可核实的历届举办记录",
    },
}

STATUS_LABELS: dict[str, str] = {
    "verified": "已核验",
    "not_found": "未查到公开依据",
    "unknown": "待核验",
    "demo": "示例数据",
}

DISCLAIMER = "核验结果仅展示可追溯的公开证据，不将不同赛事目录合并为统一的官方等级，也不构成官方认定。"


def status_label(status: str | None) -> str:
    if not status:
        return "暂无记录"
    return STATUS_LABELS.get(status, status)


def describe_indicator_value(indicator: str, record: Mapping | None) -> str | None:
    if not record:
        return None
    if indicator == "directory":
        value = record.get("directory_name")
        return str(value) if value else None
    if indicator == "organizer":
        value = record.get("organizer_verified")
        if value is None:
            return None
        return "已核实主办单位信息" if int(value) else "未能核实主办单位信息"
    if indicator == "official_info":
        value = record.get("official_info_complete")
        if value is None:
            return None
        return "官方信息较完整" if int(value) else "官方信息不完整"
    if indicator == "history":
        value = record.get("history_verified")
        if value is None:
            return None
        return "存在可核实的历史举办记录" if int(value) else "未查到可核实的历史举办记录"
    return None


_LEVEL_BASE = {"S": 89.0, "A+": 84.0, "A": 79.0, "B+": 74.0, "B": 69.0}


def composite_authority_score(competition: Mapping, verified_count: int = 0) -> float:
    """计算 0~100 的权威度综合参考分，计算结果在页面中标明为“综合评估”。

    计分依据：
    - 北邮竞赛级别基础分：S 89、A+ 84、A 79、B+ 74、B 69，其他 44；
    - 已登记官方网站 +5、已登记主办单位 +3；
    - 每项已核验的公开依据 +5（最多 +10）；
    - 已采集到的相关公告每条 +2（最多 +8）；
    - 有官方赛程依据（详情页提取）+3。
    这些加分项都来自系统中可追溯的公开数据，最后限制在 100 分以内。
    """
    score = _LEVEL_BASE.get(competition.get("bupt_level"), 44.0)
    if competition.get("official_url"):
        score += 5.0
    if competition.get("organizer"):
        score += 3.0
    score += min(10.0, max(0, int(verified_count)) * 5.0)
    score += min(8.0, max(0, int(competition.get("announcement_count") or 0)) * 2.0)
    if competition.get("schedule_source_url"):
        score += 3.0
    return round(min(100.0, score), 1)


def authority_score(records: list[Mapping]) -> float | None:
    if not records:
        return None
    result = evaluate_authority(records)
    return round(result["verified_count"] / result["total_indicators"] * 100, 1)


def evaluate_authority(records: list[Mapping]) -> dict:
    """汇总四项核验指标的状态、证据和覆盖率，供权威性分析页面展示。"""
    by_indicator: dict[str, Mapping] = {}
    for record in records or []:
        indicator = record.get("indicator")
        if indicator in INDICATORS and indicator not in by_indicator:
            by_indicator[indicator] = record
    items: list[dict] = []
    verified_count = 0
    not_found_count = 0
    unknown_count = 0
    demo_count = 0
    for key, meta in INDICATORS.items():
        record = by_indicator.get(key)
        if record is None:
            items.append(
                {
                    "indicator": key,
                    "label": meta["label"],
                    "description": meta["description"],
                    "status": None,
                    "status_label": status_label(None),
                    "value": None,
                    "record": None,
                    "is_demo": False,
                }
            )
            continue
        status = record.get("status") or "unknown"
        if status == "verified":
            verified_count += 1
        elif status == "not_found":
            not_found_count += 1
        elif status == "demo":
            demo_count += 1
        else:
            unknown_count += 1
        items.append(
            {
                "indicator": key,
                "label": meta["label"],
                "description": meta["description"],
                "status": status,
                "status_label": status_label(status),
                "value": describe_indicator_value(key, record),
                "record": dict(record),
                "is_demo": bool(record.get("is_demo")),
            }
        )
    covered_count = sum(1 for item in items if item["record"] is not None)
    total = len(INDICATORS)
    if verified_count == total:
        summary = "四项指标均有公开依据记录"
    elif verified_count >= 2:
        summary = "部分指标已核验"
    elif verified_count == 1:
        summary = "少量指标已核验"
    else:
        summary = "暂无已核验依据"
    return {
        "items": items,
        "verified_count": verified_count,
        "not_found_count": not_found_count,
        "unknown_count": unknown_count,
        "demo_count": demo_count,
        "covered_count": covered_count,
        "total_indicators": total,
        "evidence_coverage": round(covered_count / total, 4),
        "verification_rate": round(verified_count / total, 4),
        "summary": summary,
        "has_demo": any(item["is_demo"] for item in items),
        "disclaimer": DISCLAIMER,
    }
