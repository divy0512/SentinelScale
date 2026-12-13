"""Console settings, read from environment variables set by scripts/console.sh."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    prometheus_url: str
    alertmanager_url: str
    grafana_url: str
    kube_context: str
    monitoring_namespace: str
    expected_nodes: int
    http_timeout_s: float


def load_settings() -> Settings:
    cluster = os.environ.get("CLUSTER_NAME", "sentinelscale")
    return Settings(
        prometheus_url=os.environ.get("PROMETHEUS_URL", "http://127.0.0.1:29090"),
        alertmanager_url=os.environ.get("ALERTMANAGER_URL", "http://127.0.0.1:29093"),
        grafana_url=os.environ.get("GRAFANA_URL", "http://127.0.0.1:23000"),
        kube_context=os.environ.get("KUBE_CONTEXT", f"kind-{cluster}"),
        monitoring_namespace=os.environ.get("MONITORING_NAMESPACE", "monitoring"),
        expected_nodes=int(os.environ.get("EXPECTED_NODES", "3")),
        http_timeout_s=float(os.environ.get("CONSOLE_HTTP_TIMEOUT_S", "5")),
    )


def browser_url(url: str) -> str:
    """The console talks to 127.0.0.1; a Windows browser reaches WSL through 'localhost'."""
    return url.replace("://127.0.0.1", "://localhost")
