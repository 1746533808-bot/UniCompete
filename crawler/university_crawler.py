from __future__ import annotations

from crawler.base import BaseCrawler

COMPETITION_MARKERS = ("竞赛", "大赛", "挑战杯", "数学建模", "创新创业", "选拔赛")


class UniversityCrawler(BaseCrawler):
    source_type = "university"

    def parse(self, html: str, list_url: str) -> list[dict]:
        records = super().parse(html, list_url)
        include_rules = (self.source.get("filters") or {}).get("include") or []
        selected: list[dict] = []
        for record in records:
            record["source_type"] = self.source_type
            title = record.get("title", "")
            if include_rules or any(marker in title for marker in COMPETITION_MARKERS):
                selected.append(record)
        return selected
