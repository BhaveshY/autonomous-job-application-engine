"""Job source adapters, including robots.txt-aware HTTP discovery."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from urllib.robotparser import RobotFileParser

from .audit import AuditLogger
from .errors import RobotsDeniedError
from .models import Job, stable_id

DEFAULT_USER_AGENT = "AutonomousJobApplicationEngine/0.1"
MAX_REDIRECTS = 5
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


_NO_REDIRECT_OPENER = build_opener(_NoRedirectHandler)


class JobSource(Protocol):
    def discover(self) -> list[Job]:
        """Return jobs from the source."""


@dataclass
class LocalJSONJobSource:
    path: Path
    source_name: str = "local-json"

    def discover(self) -> list[Job]:
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        return jobs_from_payload(payload, source=self.source_name)


@dataclass
class RobotsPolicy:
    user_agent: str = DEFAULT_USER_AGENT
    timeout: float = 5.0
    allow_if_missing: bool = False
    _cache: dict[str, RobotFileParser | None] = field(default_factory=dict)

    def can_fetch(self, url: str) -> bool:
        parser = self._parser_for(url)
        if parser is None:
            return self.allow_if_missing
        return parser.can_fetch(self.user_agent, url)

    def fetch_text(self, url: str) -> str:
        current_url = url
        for _ in range(MAX_REDIRECTS + 1):
            if not self.can_fetch(current_url):
                raise RobotsDeniedError(f"robots.txt does not allow fetching {current_url}")
            request = Request(current_url, headers={"User-Agent": self.user_agent})
            try:
                with _NO_REDIRECT_OPENER.open(request, timeout=self.timeout) as response:
                    charset = response.headers.get_content_charset() or "utf-8"
                    return response.read().decode(charset, errors="replace")
            except HTTPError as exc:
                if exc.code not in REDIRECT_STATUSES:
                    raise
                location = exc.headers.get("Location")
                if not location:
                    raise
                current_url = urljoin(current_url, location)
        raise RobotsDeniedError(f"redirect limit exceeded while fetching {url}")

    def _parser_for(self, url: str) -> RobotFileParser | None:
        origin = _origin(url)
        if origin in self._cache:
            return self._cache[origin]
        robots_url = urljoin(origin, "/robots.txt")
        request = Request(robots_url, headers={"User-Agent": self.user_agent})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8", errors="replace")
        except Exception:
            self._cache[origin] = None
            return None
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(body.splitlines())
        self._cache[origin] = parser
        return parser


@dataclass
class HTTPJobSource:
    urls: list[str]
    robots_policy: RobotsPolicy = field(default_factory=RobotsPolicy)
    audit: AuditLogger | None = None
    source_name: str = "http"

    def discover(self) -> list[Job]:
        jobs: list[Job] = []
        for url in self.urls:
            try:
                text = self.robots_policy.fetch_text(url)
            except RobotsDeniedError:
                self._record("discovery_skipped", {"url": url, "reason": "robots_denied"})
                continue
            discovered = jobs_from_text(text, url=url, source=self.source_name)
            jobs.extend(discovered)
            self._record("discovery_fetched", {"url": url, "jobs": len(discovered)})
        return jobs

    def _record(self, event_type: str, payload: dict[str, object]) -> None:
        if self.audit:
            self.audit.record(event_type, payload)


def jobs_from_payload(payload: object, *, source: str) -> list[Job]:
    if isinstance(payload, dict) and "jobs" in payload:
        raw_jobs = payload["jobs"]
    elif isinstance(payload, dict):
        raw_jobs = [payload]
    elif isinstance(payload, list):
        raw_jobs = payload
    else:
        raise ValueError(
            "Job payload must be a JSON object, a list, or an object with a 'jobs' list"
        )
    if not isinstance(raw_jobs, list):
        raise ValueError("'jobs' must be a list")
    return [Job.from_dict(item, source=source) for item in raw_jobs if isinstance(item, dict)]


def jobs_from_text(text: str, *, url: str, source: str) -> list[Job]:
    try:
        return jobs_from_payload(json.loads(text), source=source)
    except json.JSONDecodeError:
        return [_job_from_html(text, url=url, source=source)]


def _job_from_html(text: str, *, url: str, source: str) -> Job:
    parser = _HTMLJobParser()
    parser.feed(text)
    title = parser.h1 or parser.title or "Web Discovered Role"
    description = parser.description or _visible_text_snippet(text)
    return Job(
        id=stable_id("job", url),
        title=title,
        company=parser.company or "Unknown Company",
        description=description,
        location=parser.location,
        url=url,
        source=source,
    )


def _origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _visible_text_snippet(text: str) -> str:
    stripped = re.sub(r"<[^>]+>", " ", text)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    return stripped[:1000]


class _HTMLJobParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title: str | None = None
        self.h1: str | None = None
        self.description: str = ""
        self.company: str | None = None
        self.location: str | None = None
        self._capture: str | None = None
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        if tag in {"title", "h1"}:
            self._capture = tag
            self._buffer = []
        if tag == "meta":
            name = attrs_dict.get("name", "").lower()
            prop = attrs_dict.get("property", "").lower()
            content = attrs_dict.get("content", "")
            if name == "description" or prop == "og:description":
                self.description = content.strip()
        itemprop = attrs_dict.get("itemprop", "").lower()
        if itemprop == "hiringorganization":
            self.company = attrs_dict.get("content") or self.company
        if itemprop in {"joblocation", "address"}:
            self.location = attrs_dict.get("content") or self.location

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == self._capture:
            value = " ".join(part.strip() for part in self._buffer if part.strip())
            if tag == "title":
                self.title = value
            if tag == "h1":
                self.h1 = value
            self._capture = None
            self._buffer = []
