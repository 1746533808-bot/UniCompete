from __future__ import annotations

import logging
import os
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin, urlparse, urlsplit
from urllib.robotparser import RobotFileParser

import requests

from config import settings
from parser.html_parser import extract_detail_info, extract_records

_ENV_PROXY_KEYS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class CrawlError(Exception):
    pass


class AccessDeniedError(CrawlError):
    pass


class RobotsDisallowedError(CrawlError):
    pass


@dataclass
class CrawlResult:
    source: dict
    items: list[dict] = field(default_factory=list)
    status: str = "ok"
    message: str = ""
    started_at: str = ""
    finished_at: str = ""
    requests_made: int = 0


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def resolve_system_proxies() -> dict[str, str]:
    # Windows 注册表有时会把本机 HTTP 代理写成 https://127.0.0.1:端口，
    # requests 会把它当成 TLS 代理从而握手失败；只对本地地址把 scheme 修正为 http。
    raw = urllib.request.getproxies()
    proxies: dict[str, str] = {}
    for scheme in ("http", "https"):
        value = raw.get(scheme)
        if not value:
            continue
        if value.lower().startswith("https://") and (urlsplit(value).hostname or "") in _LOCAL_HOSTS:
            value = "http://" + value[len("https://"):]
        proxies[scheme] = value
    return proxies


class BaseCrawler:
    """通用爬虫基类：统一处理会话配置、robots.txt、请求间隔、超时重试与访问受限判断。"""

    source_type = "generic"

    def __init__(
        self,
        source: dict,
        session: requests.Session | None = None,
        logger: logging.Logger | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        interval: float | None = None,
        respect_robots: bool | None = None,
        sleep_func=None,
    ):
        self.source = source
        self.logger = logger or logging.getLogger("unicompete.crawler")
        self.timeout = float(source.get("timeout", timeout if timeout is not None else settings.REQUEST_TIMEOUT))
        self.max_retries = int(source.get("max_retries", max_retries if max_retries is not None else settings.MAX_RETRIES))
        self.interval = float(source.get("crawl_interval", interval if interval is not None else settings.REQUEST_INTERVAL))
        self.max_items = int(source.get("max_items", settings.MAX_ITEMS_PER_SOURCE))
        self.respect_robots = settings.RESPECT_ROBOTS if respect_robots is None else bool(respect_robots)
        self._sleep = sleep_func or time.sleep
        self._auto_proxy_active = False
        if session is not None:
            self.session = session
        else:
            self.session = self._build_session()
        self.requests_made = 0
        self._last_request_at = 0.0
        self._robots_cache: dict[str, RobotFileParser] = {}

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": settings.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
            }
        )
        if any(os.environ.get(key) for key in _ENV_PROXY_KEYS):
            session.trust_env = True
        else:
            session.trust_env = False
            proxies = resolve_system_proxies()
            if proxies:
                session.proxies.update(proxies)
                self._auto_proxy_active = True
        return session

    def _wait_between_requests(self) -> None:
        if self.interval <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        remaining = self.interval - elapsed
        if remaining > 0:
            self._sleep(remaining)

    def _send(self, url: str):
        # 只处理“本机代理配置异常”这种情况：代理连不上时清空代理直连重试一次。
        # 如果直接请求收到 403/429，仍按访问受限处理，不做其他绕过。
        try:
            return self.session.get(url, timeout=self.timeout)
        except requests.exceptions.ProxyError:
            if not (self._auto_proxy_active and settings.PROXY_FALLBACK_ON_ERROR):
                raise
            self.logger.warning("本地系统代理连接失败，改为直连重试：%s", url)
            self.session.proxies.clear()
            self._auto_proxy_active = False
            return self.session.get(url, timeout=self.timeout)

    def _get_robots(self, origin: str) -> RobotFileParser:
        robots_url = urljoin(origin + "/", "robots.txt")
        parser = RobotFileParser()
        parser.set_url(robots_url)
        self._wait_between_requests()
        self._last_request_at = time.monotonic()
        self.requests_made += 1
        try:
            response = self._send(robots_url)
        except requests.RequestException as exc:
            self.logger.warning("读取 robots.txt 失败（%s），按保守策略暂不采集该来源：%s", robots_url, exc)
            parser.disallow_all = True
            return parser
        status = response.status_code
        # robots.txt 404 说明网站没有限制，可正常访问；
        # 401/403、5xx 或读取失败时采用保守策略，暂时不采集该来源。
        if status in (401, 403) or status >= 500:
            parser.disallow_all = True
        elif status >= 400:
            parser.allow_all = True
        else:
            parser.parse(str(response.text).splitlines())
        return parser

    def can_fetch(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            self._robots_cache[origin] = self._get_robots(origin)
        return self._robots_cache[origin].can_fetch(settings.USER_AGENT, url)

    @staticmethod
    def _decode(response) -> str:
        encoding = getattr(response, "encoding", None)
        content = getattr(response, "content", None)
        if content is not None:
            if not encoding or encoding.lower() in ("iso-8859-1", "ascii"):
                encoding = getattr(response, "apparent_encoding", None) or "utf-8"
            try:
                return content.decode(encoding, errors="replace")
            except (LookupError, TypeError):
                return content.decode("utf-8", errors="replace")
        return str(getattr(response, "text", ""))

    def fetch(self, url: str) -> str:
        if not self.can_fetch(url):
            raise RobotsDisallowedError(f"robots.txt 不允许采集：{url}")
        last_error = ""
        # 只对网络异常、超时和 5xx 做退避重试；403/429 说明对方限制了访问，
        # 直接抛出 AccessDeniedError 停止该来源，不重试也不绕过。
        for attempt in range(self.max_retries + 1):
            self._wait_between_requests()
            self._last_request_at = time.monotonic()
            self.requests_made += 1
            try:
                response = self._send(url)
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    delay = min(settings.RETRY_MAX_WAIT, 0.8 * (settings.BACKOFF_FACTOR ** attempt))
                    self.logger.warning("请求失败，%.1f 秒后重试（%s/%s）：%s", delay, attempt + 1, self.max_retries, url)
                    self._sleep(delay)
                    continue
                raise CrawlError(f"请求失败：{last_error}") from exc
            status = response.status_code
            if status in (403, 429):
                raise AccessDeniedError(f"目标网站限制访问（HTTP {status}），已停止采集该来源")
            if status >= 500:
                last_error = f"HTTP {status}"
                if attempt < self.max_retries:
                    delay = min(settings.RETRY_MAX_WAIT, 0.8 * (settings.BACKOFF_FACTOR ** attempt))
                    self.logger.warning("服务器返回 %s，%.1f 秒后重试（%s/%s）：%s", status, delay, attempt + 1, self.max_retries, url)
                    self._sleep(delay)
                    continue
                raise CrawlError(f"服务器错误：HTTP {status}")
            if status >= 400:
                raise CrawlError(f"HTTP {status}")
            configured = self.source.get("encoding")
            if configured:
                content = getattr(response, "content", None)
                if content is not None:
                    try:
                        return content.decode(configured, errors="replace")
                    except LookupError:
                        pass
            return self._decode(response)
        raise CrawlError(f"请求失败：{last_error}")

    def parse(self, html: str, list_url: str) -> list[dict]:
        return extract_records(html, self.source, list_url=list_url)

    def _enrich_with_details(self, records: list[dict], detail_config: dict) -> None:
        max_details = int(detail_config.get("max_items", 0) or 0)
        if max_details <= 0:
            return
        # 详情页只用于补充报名时间和参赛要求；某条详情抓取失败时保留列表页结果继续处理。
        for record in records[:max_details]:
            try:
                detail_html = self.fetch(record["url"])
            except AccessDeniedError as exc:
                self.logger.warning("详情页访问受限，停止继续抓取详情：%s", exc)
                break
            except CrawlError as exc:
                self.logger.warning("详情页抓取失败（%s）：%s", record.get("url"), exc)
                continue
            default_year = None
            publish_date = record.get("publish_date")
            if publish_date and len(str(publish_date)) >= 4:
                try:
                    default_year = int(str(publish_date)[:4])
                except ValueError:
                    default_year = None
            info = extract_detail_info(detail_html, self.source, default_year=default_year)
            record["registration_start"] = info.get("registration_start")
            record["registration_end"] = info.get("registration_end")
            record["requirements"] = info.get("requirements")
            record["detail_fetched"] = True

    def crawl(self) -> CrawlResult:
        result = CrawlResult(source=self.source, started_at=_now_text())
        list_url = self.source.get("list_url") or self.source.get("base_url")
        if not list_url:
            result.status = "failed"
            result.message = "数据源未配置 list_url"
            result.finished_at = _now_text()
            return result
        try:
            html = self.fetch(list_url)
            records = self.parse(html, list_url)
            if self.max_items > 0:
                records = records[: self.max_items]
            detail_config = self.source.get("detail") or {}
            if detail_config.get("enabled") and records:
                self._enrich_with_details(records, detail_config)
            result.items = records
            if records:
                result.status = "ok"
                result.message = f"解析到 {len(records)} 条公告"
            else:
                result.status = "empty"
                result.message = "页面可访问，但未解析到符合规则的公告（可能页面结构已变化）"
        except RobotsDisallowedError as exc:
            result.status = "skipped"
            result.message = str(exc)
        except AccessDeniedError as exc:
            result.status = "blocked"
            result.message = str(exc)
        except CrawlError as exc:
            result.status = "failed"
            result.message = str(exc)
        except Exception as exc:
            result.status = "failed"
            result.message = f"解析异常：{type(exc).__name__}: {exc}"
        result.finished_at = _now_text()
        result.requests_made = self.requests_made
        if result.status == "ok":
            self.logger.info("来源 %s 采集完成：%s", self.source.get("name"), result.message)
        else:
            self.logger.warning("来源 %s 采集未成功（%s）：%s", self.source.get("name"), result.status, result.message)
        return result
