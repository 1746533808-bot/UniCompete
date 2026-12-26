from __future__ import annotations

from crawler.base import BaseCrawler


class OfficialCrawler(BaseCrawler):
    source_type = "official"

    def parse(self, html: str, list_url: str) -> list[dict]:
        records = super().parse(html, list_url)
        for record in records:
            record["source_type"] = self.source_type
        return records
