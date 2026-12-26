from __future__ import annotations

import argparse
import subprocess
import sys
import unicodedata
from pathlib import Path

from analysis.popularity import refresh_popularity
from config import settings
from database.db_manager import DatabaseManager
from parser.pdf_parser import parse_pdf
from services import export as export_service
from services import importer
from services.demo_seed import clear_demo_data, seed_demo
from services.pipeline import initialize_database, run_crawl
from services.reminder import list_deadlines, refresh_reminders

CRAWL_STATUS_LABELS = {
    "ok": "成功",
    "empty": "无匹配公告",
    "failed": "失败",
    "blocked": "触发访问限制，已停止",
    "skipped": "robots.txt 不允许或无法读取，已跳过",
}


def _display_width(text) -> int:
    width = 0
    for character in str(text):
        width += 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1
    return width


def _pad(text, width: int) -> str:
    value = str(text)
    return value + " " * max(0, width - _display_width(value))


def print_table(headers: list[str], rows: list[list]) -> None:
    all_rows = [list(map(str, headers))] + [[str(cell) for cell in row] for row in rows]
    widths = [
        max(_display_width(row[index]) for row in all_rows)
        for index in range(len(headers))
    ]
    for row_index, row in enumerate(all_rows):
        line = "  ".join(_pad(cell, widths[index]) for index, cell in enumerate(row))
        print(line.rstrip())
        if row_index == 0:
            print("  ".join("-" * width for width in widths))


def get_db() -> DatabaseManager:
    db = DatabaseManager()
    db.initialize()
    if not db.list_sources():
        initialize_database(db)
    return db


def cmd_init(args) -> int:
    db = DatabaseManager()
    result = initialize_database(db, reset=args.reset)
    print("数据库初始化完成：")
    print(f"  数据源配置：{result['sources']} 个")
    print(f"  竞赛目录：{result['competitions']} 项")
    print(f"  公开核验依据：{result['evidence']} 条")
    counts = result["counts"]
    print_table(["数据表", "记录数"], [[name, counts[name]] for name in counts])
    return 0


def cmd_crawl(args) -> int:
    db = get_db()
    summaries = run_crawl(db, source_keys=args.source, max_items=args.max_items)
    if not summaries:
        print("没有可执行的数据源，请检查 --source 参数或数据源配置。")
        return 1
    rows = []
    for summary in summaries:
        status_label = CRAWL_STATUS_LABELS.get(summary["status"], summary["status"])
        rows.append(
            [
                summary["source_name"],
                status_label,
                summary["items_found"],
                summary["items_new"],
                summary["duplicate_url"],
                summary["duplicate_title"],
                summary["unmatched"],
                summary["requests_made"],
                summary["message"],
            ]
        )
    print_table(
        ["数据源", "状态", "发现", "新增", "URL重复", "标题重复", "未匹配", "请求数", "说明"],
        rows,
    )
    total_new = sum(summary["items_new"] for summary in summaries)
    print(f"采集结束，共新增公告 {total_new} 条。")
    success = any(summary["status"] == "ok" for summary in summaries)
    return 0 if success else 1


def cmd_seed_demo(args) -> int:
    db = get_db()
    counts = seed_demo(db)
    print("示例数据已写入（均带有“示例”标记，仅用于功能演示）：")
    print(f"  示例竞赛：{counts['competitions']} 项")
    print(f"  示例公告新增：{counts['announcements_inserted']} 条")
    print(f"  示例赛程：{counts['schedules']} 条")
    print(f"  示例热度记录：{counts['popularity']} 条")
    print(f"  自动生成提醒：{counts['reminders']} 条")
    return 0


def cmd_clear_demo(args) -> int:
    db = get_db()
    counts = clear_demo_data(db)
    print("示例数据已清除：")
    for key in ("announcements", "schedules", "authority_records", "popularity_records"):
        print(f"  {key}: 删除 {counts.get(key, 0)} 条")
    print(f"  提醒已按现有真实赛程刷新：{counts.get('reminders_refreshed', 0)} 条")
    return 0


def cmd_analytics(args) -> int:
    db = get_db()
    summaries = refresh_popularity(db)
    reminder_count = refresh_reminders(db, include_demo=True)
    print("热度指数重新计算完成：")
    if summaries:
        rows = []
        for item in summaries:
            rows.append(
                [
                    item.get("competition_name") or "",
                    "—" if item["heat_index"] is None else f"{item['heat_index']:.2f}",
                    f"{item['completeness'] * 100:.0f}%",
                    "、".join(item["missing_metrics"]) or "—",
                    "、".join(item["invalid_metrics"]) or "—",
                ]
            )
        print_table(["竞赛", "热度指数", "数据完整度", "缺失指标", "异常指标"], rows)
    else:
        print("  暂无热度记录，可先执行 seed-demo 或导入热度数据。")
    print(f"截止提醒已刷新：{reminder_count} 条。")
    return 0


def cmd_remind(args) -> int:
    db = get_db()
    refresh_reminders(db)
    rows = list_deadlines(db, days_ahead=args.days)
    print(f"未来 {args.days} 天内截止或开放的报名（共 {len(rows)} 项）：")
    if not rows:
        print("  暂无近期截止的竞赛。可先执行 seed-demo 查看演示效果。")
        return 0
    table_rows = []
    for row in rows:
        days_left = row["days_left"]
        table_rows.append(
            [
                row.get("competition_name") or "",
                row.get("registration_start") or "—",
                row.get("registration_end") or "—",
                row.get("label") or "",
                "示例" if row.get("is_demo") else "采集",
            ]
        )
    print_table(["竞赛", "报名开始", "报名截止", "状态", "数据属性"], table_rows)
    return 0


def cmd_export(args) -> int:
    db = get_db()
    include_demo = not args.exclude_demo
    if args.format == "csv":
        target = export_service.export_csv(db, args.output, include_demo=include_demo)
        print(f"CSV 已导出：{target}（大小 {target.stat().st_size} 字节）")
    else:
        target = export_service.export_ics(db, args.output, include_demo=include_demo)
        print(f"ICS 日历已导出：{target}（大小 {target.stat().st_size} 字节）")
    return 0


def cmd_import_schedules(args) -> int:
    db = get_db()
    path = Path(args.path)
    if not path.exists():
        print(f"CSV 文件不存在：{path}")
        return 1
    summary = importer.import_schedules_csv(db, path, previous_year=args.previous_year)
    reminder_count = refresh_reminders(db)
    mode = "往年参考赛程" if args.previous_year else "赛程"
    print(
        f"{mode}导入完成：共 {summary['rows']} 行，成功 {summary['updated']} 行，"
        f"新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行；"
        f"已刷新截止提醒 {reminder_count} 条。"
    )
    for error in summary["errors"]:
        print(f"  第 {error['row']} 行：{error['message']}")
    return 0 if summary["updated"] > 0 or not summary["errors"] else 1


def cmd_import_popularity(args) -> int:
    db = get_db()
    path = Path(args.path)
    if not path.exists():
        print(f"CSV 文件不存在：{path}")
        return 1
    summary = importer.import_popularity_csv(db, path, normalize=args.normalize)
    print(
        f"热度指标导入完成（{'原始量归一化' if args.normalize else '直接评分'}）：共 {summary['rows']} 行，"
        f"成功 {summary['updated']} 行，新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行。"
    )
    for error in summary["errors"]:
        print(f"  第 {error['row']} 行：{error['message']}")
    return 0 if summary["updated"] > 0 or not summary["errors"] else 1


def cmd_import_evidence(args) -> int:
    db = get_db()
    path = Path(args.path)
    if not path.exists():
        print(f"CSV 文件不存在：{path}")
        return 1
    summary = importer.import_evidence_csv(db, path)
    print(
        f"权威性依据导入完成：共 {summary['rows']} 行，成功 {summary['updated']} 行，"
        f"新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行。"
    )
    for error in summary["errors"]:
        print(f"  第 {error['row']} 行：{error['message']}")
    return 0 if summary["updated"] > 0 or not summary["errors"] else 1


def cmd_import_awards(args) -> int:
    db = get_db()
    path = Path(args.path)
    if not path.exists():
        print(f"CSV 文件不存在：{path}")
        return 1
    summary = importer.import_awards_csv(db, path)
    print(
        f"获奖信息导入完成：共 {summary['rows']} 行，成功 {summary['updated']} 行，"
        f"新建竞赛 {summary['created_competitions']} 项，异常 {len(summary['errors'])} 行。"
    )
    for error in summary["errors"]:
        print(f"  第 {error['row']} 行：{error['message']}")
    return 0 if summary["updated"] > 0 or not summary["errors"] else 1


def cmd_status(args) -> int:
    db = get_db()
    stats = db.get_overview_stats()
    counts = db.table_counts()
    demo_counts = db.get_demo_counts()
    print(f"UniCompete v{settings.VERSION} · 数据库位置：{settings.DB_PATH}")
    print(
        f"竞赛 {stats['competitions']} 项，公告 {stats['announcements']} 条"
        f"（真实采集 {stats['real_announcements']} 条，示例 {stats['demo_announcements']} 条），"
        f"数据源 {stats['sources']} 个（启用 {stats['enabled_sources']} 个），"
        f"学科类别 {stats['categories']} 个。"
    )
    print(f"最近采集时间：{stats['last_crawl_time'] or '尚未采集'}")
    if db.has_demo_data():
        print(
            "当前包含示例数据："
            + "，".join(f"{table} {count} 条" for table, count in demo_counts.items() if count)
            + "。示例数据仅用于功能演示。"
        )
    print_table(["数据表", "记录数"], [[name, counts[name]] for name in counts])
    return 0


def cmd_quickstart(args) -> int:
    db = DatabaseManager()
    result = initialize_database(db, reset=args.reset)
    refresh_popularity(db)
    reminder_count = refresh_reminders(db)
    print("快速开始完成：")
    print(f"  竞赛目录 {result['competitions']} 项，公开核验依据 {result['evidence']} 条")
    print(f"  提醒 {reminder_count} 条（未加载任何示例数据）")
    print("下一步：运行 python main.py crawl 采集真实公告，或运行 python main.py dashboard 打开界面。")
    return 0


def cmd_dashboard(args) -> int:
    db = get_db()
    db.initialize()
    app_path = Path(settings.BASE_DIR) / "dashboard" / "app.py"
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path),
        "--server.port",
        str(args.port),
    ]
    print(f"启动 Streamlit 界面：http://localhost:{args.port}")
    try:
        return subprocess.call(command, cwd=str(settings.BASE_DIR))
    except KeyboardInterrupt:
        return 0


def cmd_pdf_text(args) -> int:
    result = parse_pdf(args.path)
    print(f"标题：{result['title'] or '未识别'}")
    print(f"报名开始：{result['registration_start'] or '未识别'}")
    print(f"报名截止：{result['registration_end'] or '未识别'}")
    print(f"参赛要求：{result['requirements'] or '未识别'}")
    print("正文预览：")
    print(result["text"][: args.limit])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="unicompete",
        description="UniCompete 高校学科竞赛情报分析与参赛辅助系统（命令行入口）",
    )
    parser.add_argument("--version", action="version", version=f"UniCompete {settings.VERSION}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="初始化数据库并同步数据源、竞赛目录与公开核验依据")
    init_parser.add_argument("--reset", action="store_true", help="删除已有数据表后重新初始化")
    init_parser.set_defaults(func=cmd_init)

    crawl_parser = subparsers.add_parser("crawl", help="采集已配置公开来源的竞赛公告")
    crawl_parser.add_argument("--source", action="append", help="只采集指定来源编号（可重复使用）")
    crawl_parser.add_argument("--max-items", type=int, default=None, help="每个来源最多处理的公告条数")
    crawl_parser.set_defaults(func=cmd_crawl)

    seed_parser = subparsers.add_parser("seed-demo", help="写入带示例标记的演示数据（赛程、热度等）")
    seed_parser.set_defaults(func=cmd_seed_demo)

    clear_parser = subparsers.add_parser("clear-demo", help="清除带示例标记的演示数据")
    clear_parser.set_defaults(func=cmd_clear_demo)

    analytics_parser = subparsers.add_parser("analytics", help="重新计算热度指数并刷新截止提醒")
    analytics_parser.set_defaults(func=cmd_analytics)

    remind_parser = subparsers.add_parser("remind", help="查看近期报名截止情况")
    remind_parser.add_argument("--days", type=int, default=settings.UPCOMING_DAYS_AHEAD, help="查看未来多少天内的截止赛事")
    remind_parser.set_defaults(func=cmd_remind)

    export_parser = subparsers.add_parser("export", help="导出竞赛数据为 CSV 或 ICS 日历")
    export_parser.add_argument("--format", choices=["csv", "ics"], required=True, help="导出格式")
    export_parser.add_argument("--output", default=None, help="输出文件路径（默认保存到 data/exports）")
    export_parser.add_argument("--exclude-demo", action="store_true", help="导出时不包含示例数据")
    export_parser.set_defaults(func=cmd_export)

    import_schedule_parser = subparsers.add_parser("import-schedules", help="从 CSV 导入/更新竞赛赛程（报名时间、比赛时间、参赛要求等）")
    import_schedule_parser.add_argument("path", help="赛程 CSV 文件路径（UTF-8）")
    import_schedule_parser.add_argument("--previous-year", action="store_true", help="标记为往年参考信息（不会覆盖当年官方赛程，页面会提示往年参考）")
    import_schedule_parser.set_defaults(func=cmd_import_schedules)

    import_popularity_parser = subparsers.add_parser("import-popularity", help="从 CSV 导入竞赛热度指标并计算热度指数")
    import_popularity_parser.add_argument("path", help="热度指标 CSV 文件路径（UTF-8）")
    import_popularity_parser.add_argument("--normalize", action="store_true", help="按各指标在本次导入数据中的最小/最大值归一化到 0–100")
    import_popularity_parser.set_defaults(func=cmd_import_popularity)

    import_evidence_parser = subparsers.add_parser("import-evidence", help="从 CSV 导入权威性核验依据")
    import_evidence_parser.add_argument("path", help="核验依据 CSV 文件路径（UTF-8）")
    import_evidence_parser.set_defaults(func=cmd_import_evidence)

    status_parser = subparsers.add_parser("status", help="查看数据库概况")
    status_parser.set_defaults(func=cmd_status)

    quick_parser = subparsers.add_parser("quickstart", help="一键初始化并加载演示数据（便于离线体验）")
    quick_parser.add_argument("--reset", action="store_true", help="先清空已有数据库")
    quick_parser.set_defaults(func=cmd_quickstart)

    dashboard_parser = subparsers.add_parser("dashboard", help="启动 Streamlit 可视化界面")
    dashboard_parser.add_argument("--port", type=int, default=8501, help="Streamlit 服务端口")
    dashboard_parser.set_defaults(func=cmd_dashboard)

    pdf_parser_command = subparsers.add_parser("pdf-text", help="演示 PDF 公告解析模块")
    pdf_parser_command.add_argument("path", help="PDF 文件路径")
    pdf_parser_command.add_argument("--limit", type=int, default=600, help="正文预览字符数")
    pdf_parser_command.set_defaults(func=cmd_pdf_text)

    return parser


def main(argv: list[str] | None = None) -> int:
    settings.setup_logging()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
