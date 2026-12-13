"""Nodes and pods, with live usage from the Metrics API."""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from console import state, ui
from console.formatting import age, human_bytes, human_cores

ALL_NAMESPACES = "All namespaces"

st.title("Nodes and pods")
st.caption("What Kubernetes reports right now. Usage comes from metrics-server, the same source the HPA reads.")


def _nodes(now: datetime) -> None:
    nodes, err = ui.load(state.fetch_nodes)
    if err:
        ui.show_unavailable(err)
        return
    usage, usage_err = ui.load(state.fetch_node_usage)
    usage = usage or {}
    rows = []
    for n in nodes:
        u = usage.get(n.name)
        rows.append(
            {
                "Node": n.name,
                "Role": n.role,
                "Pool": n.pool,
                "Ready": n.ready,
                "CPU used": human_cores(u.cpu_cores) if u else "n/a",
                "Memory used": human_bytes(u.memory_bytes) if u else "n/a",
                "Kubelet": n.kubelet_version,
                "Age": age(n.created, now),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, column_config={"Ready": st.column_config.CheckboxColumn()})
    if usage_err:
        st.caption(f"Usage unavailable: {usage_err.detail}")


def _pods(now: datetime) -> None:
    namespaces, err = ui.load(state.fetch_namespaces)
    if err:
        ui.show_unavailable(err)
        return
    options = [ALL_NAMESPACES, *namespaces]
    default = options.index("monitoring") if "monitoring" in options else 0
    c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
    namespace = c1.selectbox("Namespace", options, index=default, key="pods_namespace")
    only_attention = c2.toggle("Only pods that are not ready", key="pods_only_attention")

    pods, err = ui.load(state.fetch_pods, None if namespace == ALL_NAMESPACES else namespace)
    if err:
        ui.show_unavailable(err)
        return
    usage, _ = ui.load(state.fetch_pod_usage)
    usage = usage or {}

    rows = []
    for p in pods:
        completed = p.phase == "Succeeded"
        if only_attention and (completed or p.ready):
            continue
        u = usage.get((p.namespace, p.name))
        rows.append(
            {
                "Namespace": p.namespace,
                "Pod": p.name,
                "Node": p.node,
                "Status": "Completed" if completed else p.phase,
                "Ready": f"{p.ready_containers}/{p.total_containers}",
                "Restarts": p.restarts,
                "CPU used": human_cores(u.cpu_cores) if u else "n/a",
                "Memory used": human_bytes(u.memory_bytes) if u else "n/a",
                "Age": age(p.created, now),
            }
        )
    if not rows:
        if only_attention:
            st.success("Every pod here is ready.")
        else:
            st.info("No pods in this namespace.")
        return
    table = pd.DataFrame(rows)
    if namespace != ALL_NAMESPACES:
        table = table.drop(columns=["Namespace"])
    st.dataframe(table, hide_index=True)
    st.caption(f"{len(rows)} pods")


def render() -> None:
    now = datetime.now(timezone.utc)
    st.subheader("Nodes")
    _nodes(now)
    st.subheader("Pods")
    _pods(now)


ui.run_live(render)
