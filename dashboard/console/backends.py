"""HTTP clients for Prometheus, Alertmanager and Grafana."""
from __future__ import annotations

from typing import Any

import httpx

from console.errors import BackendUnavailable, QueryError


class _HttpBackend:
    name = "backend"

    def __init__(self, base_url: str, timeout_s: float = 5.0, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout_s, transport=transport)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        try:
            return self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise BackendUnavailable(self.name, f"no response from {self.base_url} ({exc.__class__.__name__})") from exc

    def _json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self._get(path, params)
        if response.status_code != 200:
            raise BackendUnavailable(self.name, f"HTTP {response.status_code} from {path}")
        try:
            return response.json()
        except ValueError as exc:
            raise BackendUnavailable(self.name, f"invalid JSON from {path}") from exc

    def _probe(self, path: str) -> tuple[bool, str]:
        try:
            response = self._get(path)
        except BackendUnavailable as exc:
            return False, exc.detail
        if response.status_code == 200:
            return True, "ready"
        return False, f"HTTP {response.status_code} from {path}"


class PrometheusClient(_HttpBackend):
    name = "Prometheus"

    def ready(self) -> tuple[bool, str]:
        return self._probe("/-/ready")

    def _api(self, path: str, params: dict[str, Any] | None = None) -> dict:
        response = self._get(path, params)
        try:
            body = response.json()
        except ValueError:
            body = None
        if isinstance(body, dict) and body.get("status") == "error":
            if response.status_code in (400, 422):
                raise QueryError(body.get("error", "query rejected"))
            raise BackendUnavailable(self.name, f"{body.get('errorType', 'error')}: {body.get('error', '')}")
        if response.status_code != 200 or not isinstance(body, dict):
            raise BackendUnavailable(self.name, f"HTTP {response.status_code} from {path}")
        return body["data"]

    def targets(self) -> list[dict]:
        return list(self._api("/api/v1/targets", {"state": "active"}).get("activeTargets", []))

    def query(self, promql: str) -> list[dict]:
        data = self._api("/api/v1/query", {"query": promql})
        if data.get("resultType") in ("scalar", "string"):
            return [{"metric": {}, "value": data["result"]}]
        return list(data.get("result", []))

    def query_range(self, promql: str, start: int, end: int, step: int) -> list[dict]:
        data = self._api("/api/v1/query_range", {"query": promql, "start": start, "end": end, "step": step})
        return list(data.get("result", []))


class AlertmanagerClient(_HttpBackend):
    name = "Alertmanager"

    def ready(self) -> tuple[bool, str]:
        return self._probe("/-/ready")

    def alerts(self) -> list[dict]:
        data = self._json("/api/v2/alerts", {"active": "true", "silenced": "false", "inhibited": "false"})
        return list(data)


class GrafanaClient(_HttpBackend):
    name = "Grafana"

    def ready(self) -> tuple[bool, str]:
        try:
            body = self._json("/api/health")
        except BackendUnavailable as exc:
            return False, exc.detail
        if body.get("database") == "ok":
            return True, f"healthy, version {body.get('version', 'unknown')}"
        return False, f"database status: {body.get('database', 'unknown')}"
