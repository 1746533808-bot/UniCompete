from datetime import date

from parser.date_parser import (
    days_until,
    extract_deadline,
    extract_registration_window,
    normalize_date,
    offset_date,
    parse_date_range,
    parse_iso_date,
)


def test_normalize_date_common_formats():
    assert normalize_date("2026-09-14") == "2026-09-14"
    assert normalize_date("2026年3月5日") == "2026-03-05"
    assert normalize_date("２０２６／３／５") == "2026-03-05"
    assert normalize_date("发布时间：[2026.07.02]") == "2026-07-02"
    assert normalize_date("2026-09-14 10:30") == "2026-09-14"
    assert normalize_date("20260914") == "2026-09-14"
    assert normalize_date("14/09/2026", formats=["%d/%m/%Y"]) == "2026-09-14"


def test_normalize_date_with_spaces_inside_digits():
    assert normalize_date("202 6 年 3 月 5 日") == "2026-03-05"
    assert normalize_date("202 6-0 3-0 5") == "2026-03-05"
    assert normalize_date("202 6 年 12 月 22 日24:00前") == "2026-12-22"


def test_normalize_date_invalid_and_empty():
    assert normalize_date(None) is None
    assert normalize_date("") is None
    assert normalize_date("暂无日期") is None
    assert normalize_date("2026-02-30") is None
    assert normalize_date("2026年13月1日") is None


def test_normalize_date_accepts_date_objects():
    assert normalize_date(date(2026, 9, 14)) == "2026-09-14"


def test_parse_date_range_full_and_short():
    assert parse_date_range("报名时间：2026年3月1日至3月20日", default_year=2026) == (
        "2026-03-01",
        "2026-03-20",
    )
    assert parse_date_range("2026年3月1日-2026年3月20日") == ("2026-03-01", "2026-03-20")
    assert parse_date_range("3.16—4.30", default_year=2026) == ("2026-03-16", "2026-04-30")
    assert parse_date_range("没有日期信息") == (None, None)
    assert parse_date_range("只有一个日期 2026-03-01") == (None, None)


def test_parse_date_range_year_rollover():
    assert parse_date_range("2026年12月20日至1月5日") == ("2026-12-20", "2027-01-05")


def test_extract_registration_window_basic():
    window = extract_registration_window("报名时间：2026年3月1日至2026年3月20日", default_year=2026)
    assert window == {"start": "2026-03-01", "end": "2026-03-20"}


def test_extract_registration_window_infers_year_from_publish_date():
    text = "发布时间：2026-03-18。五、时间节点：（1）报名与初筛阶段：3月16日至4月30日公开报名。"
    window = extract_registration_window(text, default_year=2026)
    assert window == {"start": "2026-03-16", "end": "2026-04-30"}


def test_extract_registration_window_deadline_only():
    assert extract_registration_window("报名截止时间：2026年4月10日") == {
        "start": None,
        "end": "2026-04-10",
    }
    assert extract_deadline("请于2026年4月10日前提交材料") == "2026-04-10"
    assert extract_deadline("截止日期：2026-04-10") == "2026-04-10"


def test_extract_registration_window_scu_split_digit_notices():
    water = "四、日程安排及报名方法 （一）报名阶段 报名时间： 202 6 年 12月22日24:00前 请报名同学登录系统报名。"
    assert extract_registration_window(water, default_year=2026) == {
        "start": None,
        "end": "2026-12-22",
    }
    math_contest = "五、报名方式 我校各学院学生请于 即日起至 10月8日下午17：00 期间登录 竞赛管理系统进行在线报名。"
    assert extract_registration_window(math_contest, default_year=2026) == {
        "start": None,
        "end": "2026-10-08",
    }
    ai_edu = "具体时间安排如下： 报名阶段：2026年 8月31日 —10月15日 预赛阶段：2026年10月16日—10月31日"
    assert extract_registration_window(ai_edu, default_year=2026) == {
        "start": "2026-08-31",
        "end": "2026-10-15",
    }
    phrase = "参赛选手须于2026年9月17日晚23点59分前完成作品提交。"
    assert extract_deadline(phrase, default_year=2026) == "2026-09-17"


def test_extract_deadline_phrases_without_registration_keyword():
    assert extract_deadline("请各团队于 2026 年 5 月 6 日 17:00 之前提交材料", default_year=2026) == "2026-05-06"
    assert extract_deadline("报名不受理，另行通知") is None


def test_extract_registration_window_start_only():
    assert extract_registration_window("报名时间：2026年4月1日开始") == {
        "start": "2026-04-01",
        "end": None,
    }


def test_extract_registration_window_no_dates():
    assert extract_registration_window("本通知没有报名时间") == {"start": None, "end": None}
    assert extract_registration_window(None) == {"start": None, "end": None}


def test_extract_registration_window_ignores_unrelated_leading_date():
    text = "2026-01-01 发布。报名时间：2026年3月1日至3月20日。"
    assert extract_registration_window(text) == {"start": "2026-03-01", "end": "2026-03-20"}


def test_parse_iso_and_helpers():
    assert parse_iso_date("2026-12-25") == date(2026, 12, 25)
    assert parse_iso_date("2026-12-25 10:00:00") == date(2026, 12, 25)
    assert parse_iso_date("不是日期") is None
    assert days_until("2026-12-30", today=date(2026, 12, 25)) == 5
    assert days_until(None) is None
    assert offset_date(3, base=date(2026, 12, 25)) == "2026-12-28"
