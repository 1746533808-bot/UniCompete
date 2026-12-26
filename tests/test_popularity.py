import pytest

from analysis.popularity import (
    EQUAL_WEIGHTS,
    compute_heat_index,
    minmax_normalize,
    refresh_popularity,
)


def test_compute_heat_full_metrics():
    result = compute_heat_index(
        {"participation_scale": 95, "school_coverage": 92, "media_attention": 88, "activity": 90}
    )
    assert result.heat_index == pytest.approx(91.85)
    assert result.completeness == 1.0
    assert result.effective_weights == {
        "participation_scale": 0.35,
        "school_coverage": 0.25,
        "media_attention": 0.2,
        "activity": 0.2,
    }
    assert result.valid_metrics == ["participation_scale", "school_coverage", "media_attention", "activity"]
    assert result.missing_metrics == []
    assert result.invalid_metrics == []


def test_compute_heat_renormalizes_missing_weights():
    result = compute_heat_index(
        {"participation_scale": 90, "school_coverage": 88, "media_attention": None, "activity": 95}
    )
    assert result.heat_index == pytest.approx(90.625, abs=0.01)
    assert result.completeness == 0.75
    assert result.missing_metrics == ["media_attention"]
    assert result.effective_weights == {
        "participation_scale": 0.4375,
        "school_coverage": 0.3125,
        "activity": 0.25,
    }
    assert sum(result.effective_weights.values()) == pytest.approx(1.0)


def test_compute_heat_all_missing():
    result = compute_heat_index({})
    assert result.heat_index is None
    assert result.completeness == 0.0
    assert result.valid_metrics == []
    assert result.effective_weights == {}
    assert len(result.missing_metrics) == 4


def test_compute_heat_invalid_values_treated_as_missing():
    result = compute_heat_index(
        {"participation_scale": 150, "school_coverage": "abc", "media_attention": -5, "activity": "80"}
    )
    assert result.valid_metrics == ["activity"]
    assert result.invalid_metrics == ["participation_scale", "school_coverage", "media_attention"]
    assert result.heat_index == pytest.approx(80.0)
    assert result.completeness == 0.25
    assert result.effective_weights == {"activity": 1.0}


def test_compute_heat_accepts_numeric_strings_and_bool_invalid():
    result = compute_heat_index(
        {"participation_scale": "85.5", "school_coverage": True, "media_attention": float("nan"), "activity": 70}
    )
    assert result.invalid_metrics == ["school_coverage", "media_attention"]
    assert result.valid_metrics == ["participation_scale", "activity"]
    expected = (0.35 * 85.5 + 0.2 * 70) / (0.35 + 0.2)
    assert result.heat_index == pytest.approx(expected, abs=0.01)
    assert result.completeness == 0.5


def test_minmax_normalize():
    normalized = minmax_normalize({"a": 10, "b": 20, "c": None, "d": "bad", "e": 20, "f": -1})
    assert normalized["a"] == 0.0
    assert normalized["b"] == 100.0
    assert normalized["e"] == 100.0
    assert normalized["c"] is None
    assert normalized["d"] is None
    assert normalized["f"] is None


def test_minmax_normalize_constant_and_empty():
    assert minmax_normalize({"a": 5, "b": 5}) == {"a": 50.0, "b": 50.0}
    assert minmax_normalize({"a": None, "b": "bad"}) == {"a": None, "b": None}
    assert minmax_normalize({}) == {}


def test_refresh_popularity_updates_database(db):
    first = db.upsert_competition("甲竞赛")
    second = db.upsert_competition("乙竞赛")
    third = db.upsert_competition("丙竞赛")
    db.upsert_popularity_record(first, participation_scale=95, school_coverage=92, media_attention=88, activity=90)
    db.upsert_popularity_record(second, participation_scale=90, school_coverage=88, media_attention=None, activity=95)
    db.upsert_popularity_record(third, participation_scale=150, school_coverage=None, media_attention=None, activity=None)
    summaries = refresh_popularity(db)
    assert len(summaries) == 3
    records = {record["competition_name"]: record for record in db.list_popularity_records()}
    assert records["甲竞赛"]["heat_index"] == pytest.approx(91.85)
    assert records["甲竞赛"]["completeness"] == 1.0
    assert records["乙竞赛"]["heat_index"] == pytest.approx(90.625, abs=0.01)
    assert records["乙竞赛"]["completeness"] == 0.75
    assert records["丙竞赛"]["heat_index"] is None
    assert records["丙竞赛"]["completeness"] == 0.0
    ordered = db.list_popularity_records()
    assert [record["competition_name"] for record in ordered] == ["甲竞赛", "乙竞赛", "丙竞赛"]


def test_heat_contributions_sum_to_heat_index():
    result = compute_heat_index({"participation_scale": 90, "school_coverage": 88, "media_attention": None, "activity": 95})
    assert set(result.contributions) == {"participation_scale", "school_coverage", "activity"}
    assert result.contributions["participation_scale"] == pytest.approx(39.375, abs=0.01)
    assert sum(result.contributions.values()) == pytest.approx(result.heat_index, abs=0.05)
    assert "contributions" in result.as_dict()


def test_custom_and_equal_weights():
    scores = {"participation_scale": 100, "school_coverage": 50, "media_attention": 50, "activity": 50}
    default = compute_heat_index(scores)
    equal = compute_heat_index(scores, EQUAL_WEIGHTS)
    assert default.heat_index == pytest.approx(67.5)
    assert equal.heat_index == pytest.approx(62.5)
    assert set(equal.effective_weights.values()) == {0.25}
    assert sum(equal.contributions.values()) == pytest.approx(62.5, abs=0.05)
    custom = compute_heat_index(scores, {"participation_scale": 1, "school_coverage": 0, "media_attention": 0, "activity": 0})
    assert custom.heat_index == 100.0
    with pytest.raises(ValueError):
        compute_heat_index(scores, {"participation_scale": -1, "school_coverage": 1, "media_attention": 1, "activity": 1})
    with pytest.raises(ValueError):
        compute_heat_index(scores, {"participation_scale": 0, "school_coverage": 0, "media_attention": 0, "activity": 0})
