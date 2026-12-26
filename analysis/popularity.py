"""竞赛热门度（热度指数）计算。

基础公式：H = 0.35P + 0.25U + 0.20M + 0.20A，各项得分在 0–100 之间。
如果某项指标缺失或值非法，不把该项当成 0 分，而是只用有效指标并按它们的权重重新归一化，
同时返回数据完整度（有效指标数 / 4）。没有人工录入指标时，使用基于公开采集信息的估算分数。
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping

from config import settings

logger = logging.getLogger("unicompete.analysis.popularity")

METRIC_ORDER = list(settings.HEAT_WEIGHTS.keys())
WEIGHTS = dict(settings.HEAT_WEIGHTS)


def _round_half_up(value: float, digits: int) -> float:
    quantum = Decimal("1").scaleb(-digits)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class HeatResult:
    heat_index: float | None
    completeness: float
    effective_weights: dict[str, float] = field(default_factory=dict)
    valid_metrics: list[str] = field(default_factory=list)
    missing_metrics: list[str] = field(default_factory=list)
    invalid_metrics: list[str] = field(default_factory=list)
    contributions: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "heat_index": self.heat_index,
            "contributions": dict(self.contributions),
            "completeness": self.completeness,
            "effective_weights": dict(self.effective_weights),
            "valid_metrics": list(self.valid_metrics),
            "missing_metrics": list(self.missing_metrics),
            "invalid_metrics": list(self.invalid_metrics),
        }


def _coerce_score(value) -> tuple[float | None, bool]:
    if value is None:
        return None, False
    if isinstance(value, bool):
        return None, True
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isnan(number) or math.isinf(number) or number < 0 or number > 100:
            return None, True
        return number, False
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None, False
        try:
            number = float(text)
        except ValueError:
            return None, True
        if math.isnan(number) or math.isinf(number) or number < 0 or number > 100:
            return None, True
        return number, False
    return None, True


def _resolve_weights(weights: Mapping[str, float] | None) -> dict[str, float]:
    if weights is None:
        return dict(WEIGHTS)
    resolved: dict[str, float] = {}
    for metric in METRIC_ORDER:
        try:
            value = float(weights.get(metric, 0))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"权重必须是数字：{metric}") from exc
        if math.isnan(value) or math.isinf(value) or value < 0:
            raise ValueError(f"权重必须是非负数：{metric}")
        resolved[metric] = value
    if sum(resolved.values()) <= 0:
        raise ValueError("权重之和必须大于 0")
    return resolved


def compute_heat_index(
    scores: Mapping[str, object],
    weights: Mapping[str, float] | None = None,
) -> HeatResult:
    weight_map = _resolve_weights(weights)
    valid: dict[str, float] = {}
    missing: list[str] = []
    invalid: list[str] = []
    for metric in METRIC_ORDER:
        value, is_invalid = _coerce_score(scores.get(metric))
        if is_invalid:
            invalid.append(metric)
        elif value is None:
            missing.append(metric)
        else:
            valid[metric] = value
    total_weight = sum(weight_map[metric] for metric in valid)
    if total_weight <= 0:
        return HeatResult(
            heat_index=None,
            completeness=0.0,
            effective_weights={},
            valid_metrics=[],
            missing_metrics=[m for m in METRIC_ORDER if m in missing],
            invalid_metrics=invalid,
        )
    weighted_sum = sum(weight_map[metric] * value for metric, value in valid.items())
    heat = weighted_sum / total_weight
    # 有效权重 = 该项原始权重 / 所有有效指标权重之和，保证缺失指标时权重相加仍为 1；
    # contributions 是每项指标对最终热度的贡献分，便于解释排名来源。
    effective = {metric: _round_half_up(weight_map[metric] / total_weight, 4) for metric in valid}
    completeness = round(len(valid) / len(METRIC_ORDER), 4)
    contributions = {
        metric: _round_half_up(weight_map[metric] * value / total_weight, 2)
        for metric, value in valid.items()
    }
    return HeatResult(
        heat_index=_round_half_up(heat, 2),
        completeness=completeness,
        effective_weights=effective,
        valid_metrics=[m for m in METRIC_ORDER if m in valid],
        missing_metrics=[m for m in METRIC_ORDER if m in missing],
        invalid_metrics=invalid,
        contributions=contributions,
    )


_HEAT_LEVEL_BOOST = {"S": 25.0, "A+": 22.0, "A": 18.0, "B+": 14.0, "B": 10.0}


def estimate_crawl_heat(
    announcement_count: int = 0,
    has_award: bool = False,
    has_official_site: bool = False,
    has_organizer: bool = False,
    has_official_schedule: bool = False,
    bupt_level: str | None = None,
) -> float:
    """没有官方热度指标时，用已采集的公开信息估算 0~100 的热度参考分。

    估算依据：采集到的相关公告数量、北邮级别、官网/主办单位及赛程是否有官方来源。
    页面会标注“采集估算”，该分数只用于排序参考，不代表真实参赛人数或官方热度。
    """
    count = max(0, int(announcement_count or 0))
    score = 53.0 + _HEAT_LEVEL_BOOST.get(bupt_level or "", 0.0) + min(30.0, count * 5.0)
    if has_official_schedule:
        score += 5.0
    if has_official_site:
        score += 4.0
    if has_organizer:
        score += 3.0
    return round(min(100.0, score), 1)


EQUAL_WEIGHTS: dict[str, float] = {metric: 0.25 for metric in METRIC_ORDER}


def minmax_normalize(values: Mapping[str, object]) -> dict[str, float | None]:
    numeric: dict[str, float] = {}
    for key, raw in values.items():
        if isinstance(raw, bool) or raw is None:
            numeric[key] = None
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            number = float("nan")
        if math.isnan(number) or math.isinf(number) or number < 0:
            numeric[key] = None
        else:
            numeric[key] = number
    valid = {key: value for key, value in numeric.items() if value is not None}
    if not valid:
        return {key: None for key in values}
    low = min(valid.values())
    high = max(valid.values())
    if high == low:
        return {key: (50.0 if key in valid else None) for key in values}
    return {
        key: (round((value - low) / (high - low) * 100, 2) if key in valid else None)
        for key, value in numeric.items()
    }


def refresh_popularity(db) -> list[dict]:
    records = db.list_popularity_records(include_demo=True)
    summaries: list[dict] = []
    for record in records:
        scores = {metric: record.get(metric) for metric in METRIC_ORDER}
        result = compute_heat_index(scores)
        db.update_popularity_result(record["competition_id"], result.heat_index, result.completeness)
        if result.invalid_metrics:
            logger.warning(
                "竞赛 %s 的热度指标包含异常值，已按缺失处理：%s",
                record.get("competition_name"),
                ", ".join(result.invalid_metrics),
            )
        summary = result.as_dict()
        summary.update(
            {
                "competition_id": record["competition_id"],
                "competition_name": record.get("competition_name"),
            }
        )
        summaries.append(summary)
    return summaries
