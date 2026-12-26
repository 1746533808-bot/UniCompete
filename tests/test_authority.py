from analysis.authority import (
    DISCLAIMER,
    INDICATORS,
    describe_indicator_value,
    evaluate_authority,
    status_label,
)


def test_status_labels():
    assert status_label("verified") == "已核验"
    assert status_label("unknown") == "待核验"
    assert status_label(None) == "暂无记录"
    assert set(INDICATORS) == {"directory", "organizer", "official_info", "history"}


def test_evaluate_authority_empty():
    summary = evaluate_authority([])
    assert summary["verified_count"] == 0
    assert summary["covered_count"] == 0
    assert summary["total_indicators"] == 4
    assert summary["evidence_coverage"] == 0.0
    assert summary["summary"] == "暂无已核验依据"
    assert summary["has_demo"] is False
    assert summary["disclaimer"] == DISCLAIMER
    assert all(item["record"] is None for item in summary["items"])
    assert [item["indicator"] for item in summary["items"]] == ["directory", "organizer", "official_info", "history"]


def test_evaluate_authority_partial_records():
    records = [
        {
            "indicator": "directory",
            "status": "verified",
            "directory_name": "某公开赛事目录",
            "evidence": "目录页面",
            "is_demo": 0,
        },
        {
            "indicator": "organizer",
            "status": "unknown",
            "organizer_verified": None,
            "evidence": "待核验",
            "is_demo": 0,
        },
    ]
    summary = evaluate_authority(records)
    assert summary["verified_count"] == 1
    assert summary["unknown_count"] == 1
    assert summary["covered_count"] == 2
    assert summary["evidence_coverage"] == 0.5
    assert summary["summary"] == "少量指标已核验"
    items = {item["indicator"]: item for item in summary["items"]}
    assert items["directory"]["value"] == "某公开赛事目录"
    assert items["directory"]["status_label"] == "已核验"
    assert items["organizer"]["value"] is None
    assert items["official_info"]["record"] is None
    assert items["history"]["status_label"] == "暂无记录"


def test_evaluate_authority_all_verified_and_demo():
    records = [
        {"indicator": "directory", "status": "verified", "directory_name": "目录 A"},
        {"indicator": "organizer", "status": "verified", "organizer_verified": 1},
        {"indicator": "official_info", "status": "verified", "official_info_complete": 1},
        {"indicator": "history", "status": "verified", "history_verified": 1},
    ]
    summary = evaluate_authority(records)
    assert summary["verified_count"] == 4
    assert summary["evidence_coverage"] == 1.0
    assert summary["summary"] == "四项指标均有公开依据记录"
    assert summary["has_demo"] is False

    demo_records = [{"indicator": "history", "status": "demo", "is_demo": 1}]
    demo_summary = evaluate_authority(demo_records)
    assert demo_summary["demo_count"] == 1
    assert demo_summary["verified_count"] == 0
    assert demo_summary["has_demo"] is True


def test_describe_indicator_value():
    assert describe_indicator_value("directory", {"directory_name": "目录"}) == "目录"
    assert describe_indicator_value("directory", {}) is None
    assert describe_indicator_value("organizer", {"organizer_verified": 1}) == "已核实主办单位信息"
    assert describe_indicator_value("organizer", {"organizer_verified": 0}) == "未能核实主办单位信息"
    assert describe_indicator_value("official_info", {"official_info_complete": 1}) == "官方信息较完整"
    assert describe_indicator_value("history", {"history_verified": 1}) == "存在可核实的历史举办记录"
    assert describe_indicator_value("unknown", {"x": 1}) is None
    assert describe_indicator_value("directory", None) is None
