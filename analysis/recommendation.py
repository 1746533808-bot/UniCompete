from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Mapping

from config.catalog import normalize_title


@dataclass(frozen=True)
class MajorProfile:
    key: str
    name: str
    aliases: tuple[str, ...]
    categories: tuple[str, ...]
    keywords: tuple[str, ...]


PROFILES: tuple[MajorProfile, ...] = (
    MajorProfile(
        key="computer",
        name="计算机与信息类",
        aliases=("计算机", "软件", "人工智能", "数据科学", "大数据", "信息安全", "网络空间安全", "网络工程", "物联网", "数字媒体技术", "智能科学"),
        categories=("计算机与程序设计", "计算机与网络安全", "电子信息", "机器人", "数学建模"),
        keywords=("计算机", "软件", "程序", "算法", "人工智能", "大数据", "数据", "信息安全", "网络", "芯片", "嵌入式", "物联网", "机器人", "数学建模"),
    ),
    MajorProfile(
        key="math",
        name="数学与统计类",
        aliases=("数学", "统计", "信息与计算科学", "数据科学"),
        categories=("数学建模", "数学基础", "计算机与程序设计"),
        keywords=("数学建模", "建模", "数学", "统计", "数据", "算法"),
    ),
    MajorProfile(
        key="electronic",
        name="电子信息与自动化类",
        aliases=("电子", "通信", "自动化", "电气", "微电子", "集成电路", "光电", "信息工程", "测控", "仪器"),
        categories=("电子信息", "机器人", "计算机与程序设计"),
        keywords=("电子设计", "电子", "嵌入式", "芯片", "集成电路", "机器人", "通信", "自动化", "物联网"),
    ),
    MajorProfile(
        key="mechanical",
        name="机械材料与工程类",
        aliases=("机械", "材料", "车辆", "能源", "动力", "航空", "航天", "船舶", "土木", "水利", "测绘", "地质", "环境工程", "环境科学", "化工", "冶金", "工业工程"),
        categories=("机械与材料", "能源动力", "测绘地理", "地理信息", "土木水利", "力学", "机器人"),
        keywords=("机械", "材料", "金相", "能源", "节能减排", "测绘", "GIS", "机器人", "工程", "车辆", "环境", "化工"),
    ),
    MajorProfile(
        key="business",
        name="经济管理类",
        aliases=("经济", "管理", "会计", "金融", "工商", "市场营销", "电子商务", "物流", "财务", "国贸", "贸易", "人力资源", "审计", "保险"),
        categories=("创新创业", "经济管理"),
        keywords=("创业", "电子商务", "商业", "管理", "会计", "金融", "市场", "经济", "挑战杯", "三创赛"),
    ),
    MajorProfile(
        key="foreign",
        name="外语类",
        aliases=("英语", "外语", "翻译", "日语", "德语", "法语", "俄语", "西班牙语", "语言", "文学", "新闻", "传播"),
        categories=("外语",),
        keywords=("英语", "外语", "跨文化", "翻译"),
    ),
    MajorProfile(
        key="design",
        name="艺术设计类",
        aliases=("视觉传达", "工业设计", "数字媒体艺术", "艺术", "美术", "音乐", "动画", "建筑", "设计"),
        categories=("艺术设计",),
        keywords=("数字艺术", "艺术设计", "视觉", "动漫", "动画", "美术", "音乐", "建筑", "未来设计师", "NCDA", "工业设计"),
    ),
    MajorProfile(
        key="bio_med",
        name="生物医药与农林类",
        aliases=("生物", "医学", "药学", "护理", "生命", "临床", "口腔", "公共卫生", "食品", "农学", "农业", "生态"),
        categories=("生物医药",),
        keywords=("生物", "医学", "药学", "生命", "合成生物", "食品", "农业", "生态", "健康"),
    ),
    MajorProfile(
        key="science",
        name="物理与基础学科类",
        aliases=("物理", "天文", "核工程", "力学"),
        categories=("数学建模", "电子信息", "物理"),
        keywords=("物理", "数学建模", "建模"),
    ),
    MajorProfile(
        key="geo",
        name="地理与测绘类",
        aliases=("地理", "测绘", "遥感", "城乡规划"),
        categories=("测绘地理", "地理信息"),
        keywords=("测绘", "GIS", "地理", "遥感", "环境"),
    ),
    MajorProfile(
        key="law",
        name="法学与社会科学类",
        aliases=("法学", "法律", "政治", "行政管理", "社会学", "哲学", "历史", "教育"),
        categories=("创新创业",),
        keywords=("法学", "法律", "辩论", "创业", "社会"),
    ),
)

CATEGORY_SCORE = 40.0
KEYWORD_SCORE = 12.0
MAX_KEYWORD_HITS = 4


@dataclass(frozen=True)
class MatchResult:
    score: float
    matched_categories: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    profile_names: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "score": self.score,
            "matched_categories": list(self.matched_categories),
            "matched_keywords": list(self.matched_keywords),
            "reasons": list(self.reasons),
            "profile_names": list(self.profile_names),
        }


MAJOR_ALIASES: dict[str, str] = {
    "计科": "计算机",
    "软工": "软件工程",
    "数院": "数学",
    "数统": "统计",
    "电信": "电子信息",
    "通信工程": "通信",
    "机电": "机械",
    "财管": "财务管理",
    "会院": "会计",
    "电商": "电子商务",
    "数媒": "数字媒体",
    "信安": "信息安全",
    "网安": "网络空间安全",
    "英专": "英语",
    "土木": "土木",
}

_ELIGIBILITY_TERMS = (
    "博士研究生",
    "硕士研究生",
    "研究生",
    "本科生",
    "专科生",
    "高职高专",
    "来华留学生",
    "在校大学生",
    "在校学生",
    "高校学生",
)


def expand_major_alias(major: str | None) -> str:
    expanded = normalize_major(major)
    for alias, target in MAJOR_ALIASES.items():
        if alias in expanded:
            expanded = expanded.replace(alias, target)
    return expanded


def eligibility_hint(requirements: str | None) -> str | None:
    text = str(requirements or "")
    present = [term for term in _ELIGIBILITY_TERMS if term in text]
    specific = [term for term in present if not any(term != other and term in other for other in present)]
    ordered = sorted(specific, key=lambda term: text.find(term))
    return "、".join(ordered) if ordered else None


def normalize_major(major: str | None) -> str:
    return re.sub(r"\s+", "", (major or "").lower())


def resolve_major(major: str | None) -> tuple[list[str], list[str], list[str]]:
    normalized = expand_major_alias(major)
    categories: list[str] = []
    keywords: list[str] = []
    names: list[str] = []
    if normalized:
        for profile in PROFILES:
            if any(normalize_major(alias) in normalized for alias in profile.aliases):
                names.append(profile.name)
                for category in profile.categories:
                    if category not in categories:
                        categories.append(category)
                for keyword in profile.keywords:
                    if keyword not in keywords:
                        keywords.append(keyword)
    if not names:
        tokens = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", major or "")
        keywords = [token for token in tokens if len(token) >= 2]
        if len(normalized) >= 2 and normalized not in keywords:
            keywords.append(normalized)
    return categories, keywords, names


def split_extra_keywords(text: str | None) -> list[str]:
    tokens = re.split(r"[,，、;；\s]+", (text or "").strip())
    return [token for token in tokens if token]


def score_competition(major: str | None, competition: Mapping, extra_keywords: list[str] | None = None) -> MatchResult:
    categories, keywords, profile_names = resolve_major(major)
    keywords = keywords + [keyword for keyword in (extra_keywords or []) if keyword not in keywords]
    name = str(competition.get("name") or "")
    category = str(competition.get("category") or "")
    requirements = str(competition.get("requirements") or "")
    searchable = normalize_title(" ".join([name, category, requirements]))
    reasons: list[str] = []
    score = 0.0
    matched_categories = [item for item in categories if item and item == category]
    if matched_categories:
        score += CATEGORY_SCORE
        reasons.append("学科类别匹配：" + "、".join(matched_categories))
    matched_keywords: list[str] = []
    for keyword in keywords:
        token = normalize_title(keyword)
        if token and token in searchable and keyword not in matched_keywords:
            matched_keywords.append(keyword)
    if matched_keywords:
        effective_hits = matched_keywords[:MAX_KEYWORD_HITS]
        score += len(effective_hits) * KEYWORD_SCORE
        reasons.append("关键词命中：" + "、".join(effective_hits))
    return MatchResult(
        score=min(100.0, round(score, 1)),
        matched_categories=matched_categories,
        matched_keywords=matched_keywords,
        reasons=reasons,
        profile_names=profile_names,
    )


def recommend_competitions(
    major: str | None,
    competitions: list[Mapping],
    top_n: int = 5,
    extra_keywords: list[str] | None = None,
) -> list[dict]:
    if not (major or "").strip():
        return []
    results: list[dict] = []
    for competition in competitions:
        result = score_competition(major, competition, extra_keywords)
        if result.score <= 0:
            continue
        item = dict(competition)
        item["match_score"] = result.score
        item["matched_categories"] = result.matched_categories
        item["matched_keywords"] = result.matched_keywords
        item["reasons"] = result.reasons
        item["profile_names"] = result.profile_names
        results.append(item)

    def sort_key(item: Mapping):
        heat = item.get("heat_index")
        if heat is None or (isinstance(heat, float) and math.isnan(heat)):
            heat = -1.0
        return (-float(item["match_score"]), -float(heat), str(item.get("name") or ""))

    results.sort(key=sort_key)
    return results[:top_n]
