from config.catalog import (
    catalog_by_id,
    load_catalog,
    load_evidence,
    load_sources,
    match_catalog,
    normalize_title,
)


def test_config_files_are_consistent():
    sources = load_sources()
    catalog = load_catalog()
    evidence = load_evidence()
    catalog_ids = [item["id"] for item in catalog]
    assert len(catalog_ids) == len(set(catalog_ids))
    assert {"jsjds", "cumcm", "tzb", "nuedc"} <= set(catalog_ids)
    indexes = catalog_by_id(catalog)
    for source in sources:
        assert source["id"] and source["name"] and source["list_url"]
        if source.get("catalog_hint"):
            assert source["catalog_hint"] in indexes
        assert source["list"]["item"]
        assert source["list"]["title"] and source["list"]["link"]
    for row in evidence:
        assert row["competition_id"] in indexes
        assert row["indicator"] in {"directory", "organizer", "official_info", "history"}
        assert row["status"] in {"verified", "unknown", "not_found", "demo"}
        assert row["evidence"]
        assert row["source_url"]


def test_normalize_title():
    assert normalize_title("“挑战杯”全国大学生竞赛（2026）!") == "挑战杯全国大学生竞赛2026"
    assert normalize_title(None) == ""


def test_match_catalog_by_alias():
    entry = match_catalog("武汉大学关于组织参加2026年高教社杯全国大学生数学建模竞赛的通知")
    assert entry is not None
    assert entry["id"] == "cumcm"


def test_match_catalog_exclusion():
    entry = match_catalog("关于举办2027年美国大学生数学建模竞赛讲座的通知")
    assert entry is not None and entry["id"] == "mcm_icm"
    assert match_catalog("关于举办2027年美国大学生数学建模竞赛讲座的通知", hint_id=None)["name"] == "美国大学生数学建模竞赛"
    entry = match_catalog("关于组织参加第十八届“华中杯”大学生数学建模挑战赛的通知")
    assert entry is not None
    assert entry["id"] == "huazhong"


def test_match_catalog_hint_overrides_title():
    entry = match_catalog("4C2026通知", hint_id="jsjds")
    assert entry is not None
    assert entry["id"] == "jsjds"


def test_match_catalog_gis_and_others():
    entry = match_catalog("关于开展2026年武汉大学大学生GIS应用技能大赛的通知")
    assert entry is not None
    assert entry["id"] == "gis"
    assert match_catalog("关于举办第七届全国高校教师教学创新大赛校赛的通知") is None
    assert match_catalog("") is None
