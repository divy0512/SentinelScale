"""Status: one verdict for the whole rig, the checks behind it, node usage and tool links."""
from datetime import datetime

import pandas as pd
import streamlit as st

from console import state, ui
from console.checks import (
    CheckResult,
    check_alerts,
    check_metrics_api,
    check_nodes,
    check_pods_ready,
    check_service,
    check_targets,
    unreachable,
    verdict,
)
from console.config import browser_url
from console.formatting import human_bytes, human_cores

st.title("Status")
st.caption("Live health of the local rig: cluster, metrics, monitoring stack and alerts.")


def _collect() -> tuple[list[CheckResult], list, dict]:
    s = state.settings()
    results: list[CheckResult] = []

    nodes, err = ui.load(state.fetch_nodes)
    results.append(unreachable("Nodes", err.detail) if err else check_nodes(nodes, s.expected_nodes))

    usage, err = ui.load(state.fetch_node_usage)
    results.append(unreachable("Metrics API", err.detail) if err else check_metrics_api(usage, nodes or []))

    ns = s.monitoring_namespace
    pods, err = ui.load(state.fetch_pods, ns)
    results.append(unreachable(f"Pods in {ns}", err.detail) if err else check_pods_ready(pods, ns))

    results.append(check_service("Prometheus", *state.fetch_prometheus_ready()))
    targets, err = ui.load(state.fetch_targets)
    results.append(unreachable("Scrape targets", err.detail) if err else check_targets(targets))

    results.append(check_service("Alertmanager", *state.fetch_alertmanager_ready()))
    alerts, err = ui.load(state.fetch_alerts)
    results.append(unreachable("Alerts", err.detail) if err else check_alerts(alerts))

    results.append(check_service("Grafana", *state.fetch_grafana_ready()))
    return results, nodes or [], usage or {}


def render() -> None:
    results, nodes, usage = _collect()
    status, sentence = verdict(results)
    {"ok": st.success, "warn": st.warning, "fail": st.error}[status](sentence)

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Checks")
        for r in results:
            st.markdown(f"{ui.dot(r.status)} **{r.name}**: {r.detail}")
        if status != "ok":
            st.caption("For the same checks with more detail, run `make verify` in Ubuntu.")

    with right:
        st.subheader("Node usage")
        if nodes and usage:
            rows = [
                {
                    "Node": n.name,
                    "Pool": n.pool,
                    "CPU": human_cores(usage[n.name].cpu_cores) if n.name in usage else "n/a",
                    "Memory": human_bytes(usage[n.name].memory_bytes) if n.name in usage else "n/a",
                }
                for n in nodes
            ]
            st.dataframe(pd.DataFrame(rows), hide_index=True)
            st.caption(
                "All kind nodes share your laptop's CPU and RAM, so compare nodes with each other "
                "rather than with machine totals."
            )
        else:
            st.info("Usage appears once the cluster and metrics-server are reachable.")

        st.subheader("Open the tools")
        s = state.settings()
        c1, c2, c3 = st.columns(3)
        c1.link_button("Grafana", browser_url(s.grafana_url))
        c2.link_button("Prometheus", browser_url(s.prometheus_url))
        c3.link_button("Alertmanager", browser_url(s.alertmanager_url))
        st.caption("Grafana login: run `make grafana-password`. Links work while the console is running.")

    st.caption(f"Updated {datetime.now():%H:%M:%S}")


ui.run_live(render)
