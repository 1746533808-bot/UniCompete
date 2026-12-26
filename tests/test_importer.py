from services import importer


def test_csv_templates_headers():
    assert importer.schedule_template_csv().splitlines() == [",".join(importer.SCHEDULE_IMPORT_FIELDS)]
    assert importer.popularity_template_csv().splitlines() == [",".join(importer.POPULARITY_IMPORT_FIELDS)]


def test_import_schedules_csv_valid_and_invalid_rows(db):
    csv_text = "\ufeff" + "\n".join(
        [
            ",".join(importer.SCHEDULE_IMPORT_FIELDS),
            "新竞赛甲,数学建模,示例学会,2027-03-01,2027年3月20日,2027-05-01,每队3人,https://example.edu/a,教务处通知",
            "坏日期竞赛,数学建模,示例学会,2027-13-40,2027-03-20,,要求,,",
            "倒置日期竞赛,,,2027-05-01,2027-04-01,,要求,,",
            ",数学建模,,,,,,,,",
            "新竞赛甲,,,,,,更新后的要求,,",
            "空字段竞赛,,,,,,,,",
        ]
    )
    summary = importer.import_schedules_csv(db, csv_text)
    assert summary["rows"] == 6
    assert summary["updated"] == 2
    assert summary["created_competitions"] == 1
    assert len(summary["errors"]) == 4
    messages = [error["message"] for error in summary["errors"]]
    assert any("日期格式无效" in message for message in messages)
    assert any("早于" in message for message in messages)
    assert any("competition_name" in message for message in messages)
    assert any("没有可导入的赛程字段" in message for message in messages)
    assert [error["row"] for error in summary["errors"]] == [3, 4, 5, 7]
    competition = db.get_competition_by_name("新竞赛甲")
    assert competition is not None
    assert competition["category"] == "数学建模"
    assert competition["organizer"] == "示例学会"
    schedule = db.get_schedule(competition["id"])
    assert schedule["registration_start"] == "2027-03-01"
    assert schedule["registration_end"] == "2027-03-20"
    assert schedule["competition_date"] == "2027-05-01"
    assert schedule["requirements"] == "更新后的要求"
    assert schedule["source_url"] == "https://example.edu/a"
    assert schedule["source_note"] == "教务处通知"
    assert schedule["is_demo"] == 0
    assert db.get_competition_by_name("坏日期竞赛") is None
    assert db.get_competition_by_name("空字段竞赛") is None


def test_import_schedules_overrides_demo_schedule(db, tmp_path):
    competition_id = db.upsert_competition("全国大学生数学建模竞赛", category="数学建模")
    db.upsert_schedule(
        competition_id,
        registration_start="2026-01-01",
        registration_end="2026-01-10",
        requirements="示例要求",
        source_note="示例",
        is_demo=1,
    )
    csv_text = "\n".join(
        [
            ",".join(importer.SCHEDULE_IMPORT_FIELDS),
            "全国大学生数学建模竞赛,,,2027-03-01,2027-03-20,2027-05-01,真实要求,https://example.edu/notice,教务处",
        ]
    )
    path = tmp_path / "schedules.csv"
    path.write_text(csv_text, encoding="utf-8-sig")
    summary = importer.import_schedules_csv(db, str(path))
    assert summary["updated"] == 1
    assert summary["errors"] == []
    schedule = db.get_schedule(competition_id)
    assert schedule["registration_start"] == "2027-03-01"
    assert schedule["registration_end"] == "2027-03-20"
    assert schedule["requirements"] == "真实要求"
    assert schedule["source_url"] == "https://example.edu/notice"
    assert schedule["source_note"] == "教务处"
    assert schedule["is_demo"] == 0


def test_import_schedules_missing_name_column_and_empty(db):
    missing = importer.import_schedules_csv(db, "name,registration_end\n竞赛,2027-03-01\n")
    assert missing["updated"] == 0
    assert missing["errors"][0]["row"] == 1
    assert "competition_name" in missing["errors"][0]["message"]
    empty = importer.import_schedules_csv(db, "")
    assert empty["rows"] == 0
    assert empty["errors"]
    header_only = importer.import_schedules_csv(db, ",".join(importer.SCHEDULE_IMPORT_FIELDS) + "\n")
    assert header_only == {"rows": 0, "updated": 0, "created_competitions": 0, "errors": []}


def test_import_popularity_csv(db):
    csv_text = "\ufeff" + "\n".join(
        [
            ",".join(importer.POPULARITY_IMPORT_FIELDS),
            ",".join(["统计竞赛甲", "数学建模", "示例学会", "90", "88", "", "95", "官方公开统计", "含缺失关注度"]),
            ",".join(["越界竞赛", "", "", "150", "80", "70", "80", "官方公开统计", ""]),
            ",".join(["全空竞赛", "", "", "", "", "", "", "", ""]),
            ",".join(["非法值竞赛", "", "", "abc", "80", "70", "80", "官方公开统计", ""]),
            ",".join(["统计竞赛丙", "创新创业", "示例学会", "80", "", "", "", "公开统计", ""]),
            ",".join(["", "数学建模", "", "80", "", "", "", "", ""]),
        ]
    )
    summary = importer.import_popularity_csv(db, csv_text)
    assert summary["rows"] == 6
    assert summary["updated"] == 2
    assert summary["created_competitions"] == 2
    assert len(summary["errors"]) == 4
    messages = [error["message"] for error in summary["errors"]]
    assert any("指标取值无效" in message for message in messages)
    assert any("至少填写一项热度指标" in message for message in messages)
    assert any("competition_name" in message for message in messages)
    assert db.get_competition_by_name("越界竞赛") is None
    competition = db.get_competition_by_name("统计竞赛甲")
    assert competition["category"] == "数学建模"
    assert competition["organizer"] == "示例学会"
    record = db.get_popularity(competition["id"])
    assert record["participation_scale"] == 90.0
    assert record["school_coverage"] == 88.0
    assert record["media_attention"] is None
    assert record["activity"] == 95.0
    assert record["heat_index"] == 90.63
    assert record["completeness"] == 0.75
    assert record["data_source"] == "官方公开统计"
    assert record["note"] == "含缺失关注度"
    assert record["is_demo"] == 0
    third = db.get_competition_by_name("统计竞赛丙")
    third_record = db.get_popularity(third["id"])
    assert third_record["heat_index"] == 80.0
    assert third_record["completeness"] == 0.25
    assert third_record["data_source"] == "公开统计"


def test_import_popularity_missing_column_and_reserved_demo(db):
    missing = importer.import_popularity_csv(db, "name,activity\n竞赛,80\n")
    assert missing["updated"] == 0
    assert "competition_name" in missing["errors"][0]["message"]
    empty = importer.import_popularity_csv(db, b"")
    assert empty["errors"]

    competition_id = db.upsert_competition("示例竞赛")
    db.upsert_popularity_record(competition_id, participation_scale=10, is_demo=1, data_source="示例")
    csv_text = ",".join(importer.POPULARITY_IMPORT_FIELDS) + "\n" + "示例竞赛,,,88,,,77,真实数据,\n"
    summary = importer.import_popularity_csv(db, csv_text.encode("utf-8"))
    assert summary["updated"] == 1
    record = db.get_popularity(competition_id)
    assert record["participation_scale"] == 88.0
    assert record["activity"] == 77.0
    assert record["is_demo"] == 0
    assert record["data_source"] == "真实数据"


def test_import_popularity_normalize_mode(db):
    csv_text = "\n".join(
        [
            ",".join(importer.POPULARITY_IMPORT_FIELDS),
            "大竞赛,,,50000,300,,,原始统计,",
            "小竞赛,,,5000,30,,,原始统计,",
        ]
    )
    summary = importer.import_popularity_csv(db, csv_text, normalize=True)
    assert summary["normalized"] is True
    assert summary["updated"] == 2
    big = db.get_popularity(db.get_competition_by_name("大竞赛")["id"])
    small = db.get_popularity(db.get_competition_by_name("小竞赛")["id"])
    assert big["participation_scale"] == 100.0 and big["school_coverage"] == 100.0
    assert small["participation_scale"] == 0.0 and small["school_coverage"] == 0.0
    assert big["heat_index"] == 100.0 and small["heat_index"] == 0.0
    assert big["data_source"] == "原始统计"


def test_import_evidence_csv(db):
    header = ",".join(importer.EVIDENCE_IMPORT_FIELDS)
    csv_text = "\n".join(
        [
            header,
            "新竞赛甲,organizer,verified,,是,,,官网载明主办单位,https://example.edu/e,官网,2026,2026-12-25",
            "新竞赛甲,directory,not_found,某目录,,,,未查到目录,,学会,2026,",
            "新竞赛乙,history,unknown,,,,,待核验,,,,",
            "新竞赛乙,bad_indicator,verified,,,,错误指标,,,,",
            ",".join(["新竞赛乙", "organizer", "verified", "", "", "", "", "", "", "", "", ""]),
            "新竞赛乙,organizer,verified,,,maybe,,错误标记,,,,",
            "新竞赛乙,organizer,verified,,,是,,,,非整数年,abc,",
        ]
    )
    summary = importer.import_evidence_csv(db, csv_text)
    assert summary["updated"] == 3
    assert summary["created_competitions"] == 2
    assert len(summary["errors"]) == 4
    records = db.get_authority_records(db.get_competition_by_name("新竞赛甲")["id"])
    by_indicator = {record["indicator"]: record for record in records}
    assert by_indicator["organizer"]["organizer_verified"] == 1
    assert by_indicator["organizer"]["status"] == "verified"
    assert by_indicator["organizer"]["year"] == 2026
    assert by_indicator["directory"]["directory_name"] == "某目录"
    assert by_indicator["directory"]["status"] == "not_found"
    assert importer.evidence_template_csv().strip() == header
