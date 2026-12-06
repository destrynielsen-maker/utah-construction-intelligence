from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..models import Permit


DEFAULT_HEADERS = {
    "User-Agent": "UtahConstructionIntelligence/0.2 (+public-permit-research; respectful polling)",
}


@dataclass
class CollectionResult:
    source: str
    permits: list[Permit]
    source_url: str
    note: str = ""
    # Identifies a material change in what a collector intentionally returns.
    # Source-health volume comparisons are only meaningful inside the same scope.
    scope_id: str | None = None
    issuance_error: str | None = None
    coverage_metadata: dict = field(default_factory=dict)


class Collector(Protocol):
    name: str

    def collect(self, session: requests.Session | None = None) -> CollectionResult:
        ...


class _CollectorSession(requests.Session):
    def request(self, method, url, **kwargs):
        timeout = kwargs.get("timeout")
        if isinstance(timeout, (int, float)):
            kwargs["timeout"] = (min(timeout, 12), timeout)
        return super().request(method, url, **kwargs)


def new_session() -> requests.Session:
    session = _CollectorSession()
    session.headers.update(DEFAULT_HEADERS)
    retry = Retry(
        total=3,
        connect=1,
        read=3,
        status=3,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "HEAD"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session
