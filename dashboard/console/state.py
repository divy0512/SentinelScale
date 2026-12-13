"""Streamlit glue: one cached client per backend, short-lived caches for fetched data.

Data caches expire after 5 s, shorter than the fastest auto-refresh, so every refresh
shows fresh data while several widgets on one page share a single request.
"""
from __future__ import annotations

import streamlit as st

from console.backends import AlertmanagerClient, GrafanaClient, PrometheusClient
from console.config import Settings, load_settings
from console.kube import KubeClient
from console.models import NodeInfo, PodInfo, Usage

TTL_S = 5


@st.cache_resource
def settings() -> Settings:
    return load_settings()


@st.cache_resource
def prometheus() -> PrometheusClient:
    s = settings()
    return PrometheusClient(s.prometheus_url, s.http_timeout_s)


@st.cache_resource
def alertmanager() -> AlertmanagerClient:
    s = settings()
    return AlertmanagerClient(s.alertmanager_url, s.http_timeout_s)


@st.cache_resource
def grafana() -> GrafanaClient:
    s = settings()
    return GrafanaClient(s.grafana_url, s.http_timeout_s)


@st.cache_resource
def kube() -> KubeClient:
    s = settings()
    return KubeClient(s.kube_context, s.http_timeout_s)


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_nodes() -> list[NodeInfo]:
    return kube().nodes()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_namespaces() -> list[str]:
    return kube().namespaces()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_pods(namespace: str | None) -> list[PodInfo]:
    return kube().pods(namespace)


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_node_usage() -> dict[str, Usage]:
    return kube().node_usage()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_pod_usage() -> dict[tuple[str, str], Usage]:
    return kube().pod_usage()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_prometheus_ready() -> tuple[bool, str]:
    return prometheus().ready()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_targets() -> list[dict]:
    return prometheus().targets()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_range(promql: str, start: int, end: int, step: int) -> list[dict]:
    return prometheus().query_range(promql, start, end, step)


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_alertmanager_ready() -> tuple[bool, str]:
    return alertmanager().ready()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_alerts() -> list[dict]:
    return alertmanager().alerts()


@st.cache_data(ttl=TTL_S, show_spinner=False)
def fetch_grafana_ready() -> tuple[bool, str]:
    return grafana().ready()
