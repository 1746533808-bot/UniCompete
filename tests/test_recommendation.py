from analysis.recommendation import (
    recommend_competitions,
    resolve_major,
    score_competition,
)

COMPETITIONS = [
    {
        "name": "全国大学生数学建模竞赛",
        "category": "数学建模",
        "requirements": None,
        "heat_index": 91.85,
    },
    {
        "name": "中国大学生计算机设计大赛",
        "category": "计算机与程序设计",
        "requirements": None,
        "heat_index": 78.25,
    },
    {
        "name": "“挑战杯”全国大学生系列科技学术竞赛",
        "category": "创新创业",
        "requirements": None,
        "heat_index": 90.62,
    },
    {
        "name": "全国大学生英语竞赛",
        "category": "外语",
        "requirements": None,
        "heat_index": 81.7,
    },
    {
        "name": "全国大学生电子设计竞赛",
        "category": "电子信息",
        "requirements": None,
        "heat_index": 77.0,
    },
]


def test_resolve_major_profiles():
    categories, keywords, names = resolve_major("计算机科学与技术")
    assert "计算机与信息类" in names
    assert "计算机与程序设计" in categories
    assert "算法" in keywords


def test_resolve_major_multi_profile():
    categories, _, names = resolve_major("数据科学与大数据技术")
    assert "计算机与信息类" in names
    assert "数学与统计类" in names
    assert "数学建模" in categories


def test_resolve_unknown_major_falls_back_to_keywords():
    categories, keywords, names = resolve_major("星际航行学")
    assert names == []
    assert categories == []
    assert "星际航行学" in keywords
    assert resolve_major(None) == ([], [], [])


def test_score_computer_major():
    result = score_competition("计算机科学与技术", COMPETITIONS[1])
    assert result.score >= 60
    assert "计算机与程序设计" in result.matched_categories
    assert any(keyword in result.matched_keywords for keyword in ("计算机", "程序"))
    assert any("学科类别匹配" in reason for reason in result.reasons)


def test_score_math_major():
    result = score_competition("数学与应用数学", COMPETITIONS[0])
    assert result.score >= 70
    assert "数学建模" in result.matched_categories
    assert "数学建模" in result.matched_keywords


def test_score_unrelated_major():
    result = score_competition("会计学", COMPETITIONS[1])
    assert result.score < 40


def test_recommend_competitions_ranking_and_limit():
    results = recommend_competitions("计算机科学与技术", COMPETITIONS, top_n=3)
    assert len(results) <= 3
    assert results
    assert results == sorted(results, key=lambda item: (-item["match_score"], -(item["heat_index"] or -1), item["name"]))
    assert results[0]["name"] == "中国大学生计算机设计大赛"
    assert "match_score" in results[0]
    assert "reasons" in results[0]


def test_recommend_competitions_empty_or_no_match():
    assert recommend_competitions("", COMPETITIONS) == []
    assert recommend_competitions("   ", COMPETITIONS) == []
    assert recommend_competitions("zzzz", COMPETITIONS) == []


def test_recommend_competitions_uses_requirements_text():
    competitions = [
        {
            "name": "某创新挑战赛",
            "category": "创新创业",
            "requirements": "面向计算机科学与技术、软件工程专业学生",
            "heat_index": None,
        }
    ]
    results = recommend_competitions("软件工程", competitions)
    assert len(results) == 1
    assert results[0]["match_score"] > 0
    assert "软件" in results[0]["matched_keywords"]


def test_extra_keywords_and_split():
    from analysis.recommendation import split_extra_keywords

    assert split_extra_keywords("人工智能，数据可视化; 机器学习 、AI") == ["人工智能", "数据可视化", "机器学习", "AI"]
    assert split_extra_keywords(None) == []
    competitions = [
        {"name": "某创新挑战赛", "category": "创新创业", "requirements": "面向对区块链与数据可视化感兴趣的同学", "heat_index": None}
    ]
    without = recommend_competitions("会计学", competitions, extra_keywords=[])[0]["match_score"]
    with_extra = recommend_competitions("会计学", competitions, extra_keywords=["区块链", "数据可视化"])[0]
    assert with_extra["match_score"] > without
    assert "区块链" in with_extra["matched_keywords"]


def test_major_aliases_expand_abbreviations():
    from analysis.recommendation import expand_major_alias

    categories, _, names = resolve_major("计科")
    assert "计算机与信息类" in names
    assert "计算机与程序设计" in categories
    assert "电子信息与自动化类" in resolve_major("电信")[2]
    assert expand_major_alias("软工") == "软件工程"
    assert expand_major_alias("数媒") == "数字媒体"


def test_eligibility_hint_extracts_student_levels():
    from analysis.recommendation import eligibility_hint

    assert eligibility_hint("参赛对象：在校本科生、硕士研究生或外籍留学生。") == "本科生、硕士研究生"
    assert eligibility_hint("全日制在校本科生和硕士研究生") == "本科生、硕士研究生"
    assert eligibility_hint("博士研究生、研究生均可") == "博士研究生"
    assert eligibility_hint("专业不限，组队报名") is None
    assert eligibility_hint(None) is None
