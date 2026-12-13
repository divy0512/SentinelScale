"""Small UI helpers shared by all pages."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

import streamlit as st

from console.errors import BackendUnavailable

T = TypeVar("T")

REFRESH_OPTIONS: dict[str, int | None] = {"Off": None, "Every 10 s": 10, "Every 30 s": 30}
DEFAULT_REFRESH = "Every 10 s"

_DOTS = {"ok": ":green[●]", "warn": ":orange[●]", "fail": ":red[●]"}

_HINTS = {
    "Kubernetes": "Check the cluster with `make status`. After a restart of WSL or Docker, run `make cluster-up`.",
    "Metrics API": "metrics-server needs about a minute after start-up. If this persists, run `make verify`.",
    "Prometheus": "The console reaches Prometheus through a port-forward that `make console` keeps alive. "
    "If it stays unreachable, check the monitoring pods on the Nodes and pods page.",
    "Alertmanager": "Reached through a port-forward kept alive by `make console`. Check the monitoring pods.",
    "Grafana": "Reached through a port-forward kept alive by `make console`. Check the monitoring pods.",
}


def dot(status: str) -> str:
    return _DOTS[status]


def load(fn: Callable[..., T], *args: Any) -> tuple[T | None, BackendUnavailable | None]:
    """Call a fetcher; return (value, None) or (None, error) instead of raising."""
    try:
        return fn(*args), None
    except BackendUnavailable as exc:
        return None, exc


def show_unavailable(exc: BackendUnavailable) -> None:
    st.error(f"{exc.backend} is not reachable: {exc.detail}")
    hint = _HINTS.get(exc.backend)
    if hint:
        st.caption(hint)


def refresh_seconds() -> int | None:
    return REFRESH_OPTIONS.get(st.session_state.get("refresh_label", DEFAULT_REFRESH))


def run_live(render: Callable[[], None]) -> None:
    """Run a page body as a fragment that re-runs on the interval chosen in the sidebar."""
    st.fragment(run_every=refresh_seconds())(render)()
