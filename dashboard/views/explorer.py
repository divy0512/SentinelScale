"""Plot any PromQL query over a recent time window."""
import time
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from console import state, ui
from console.errors import BackendUnavailable, QueryError
from console.formatting import pick_step, series_label

PRESETS = {
    "CPU by namespace (cores)": 'sum by (namespace) (rate(container_cpu_usage_seconds_total{container!=""}[1m]))',
    "Memory by namespace (bytes)": 'sum by (namespace) (container_memory_working_set_bytes{container!=""})',
    "CPU by pod in monitoring (cores)": (
        'sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="monitoring", container!=""}[1m]))'
    ),
    "API server requests per second, by verb": "sum by (verb) (rate(apiserver_request_total[1m]))",
    "Scrape duration by job (seconds)": "max by (job) (scrape_duration_seconds)",
    "Samples ingested by Prometheus per second": "rate(prometheus_tsdb_head_samples_appended_total[1m])",
}
CUSTOM = "Write my own query"
WINDOWS = {"15 minutes": 15, "1 hour": 60, "3 hours": 180, "6 hours": 360}
MAX_SERIES = 25

st.title("Metrics explorer")
st.caption("Plot any Prometheus query. The chart updates when you change the query or the time range.")

choice = st.selectbox("Query", [*PRESETS, CUSTOM], key="explorer_choice")
promql = st.text_area("PromQL", value=PRESETS.get(choice, ""), height=90, key=f"explorer_promql_{choice}")
window_label = st.radio("Time range", list(WINDOWS), horizontal=True, key="explorer_window")

if not promql.strip():
    st.error("Enter a PromQL query to plot, for example: up")
    st.stop()

end = int(time.time()) // 10 * 10
start = end - WINDOWS[window_label] * 60
step = pick_step(end - start)

try:
    series = state.fetch_range(promql.strip(), start, end, step)
except QueryError as exc:
    st.error(f"Prometheus rejected the query: {exc}")
    st.stop()
except BackendUnavailable as exc:
    ui.show_unavailable(exc)
    st.stop()

if not series:
    st.info("The query is valid but returned no data in this time range.")
    st.stop()

latest = sorted(series, key=lambda s: float(s["values"][-1][1]) if s["values"] else 0.0, reverse=True)
shown = latest[:MAX_SERIES]
rows = [
    {"time": datetime.fromtimestamp(ts), "value": float(value), "series": series_label(s["metric"])}
    for s in shown
    for ts, value in s["values"]
]
frame = pd.DataFrame(rows)

figure = px.line(frame, x="time", y="value", color="series")
figure.update_layout(
    height=440,
    margin={"l": 8, "r": 8, "t": 8, "b": 8},
    legend={"orientation": "h", "yanchor": "top", "y": -0.15, "title": None},
    xaxis_title=None,
    yaxis_title=None,
)
st.plotly_chart(figure, theme="streamlit")

if len(series) > MAX_SERIES:
    st.caption(f"Showing the {MAX_SERIES} series with the highest latest value out of {len(series)}.")

st.subheader("Latest values")
st.dataframe(
    pd.DataFrame(
        [{"Series": series_label(s["metric"]), "Latest": float(s["values"][-1][1])} for s in latest if s["values"]]
    ),
    hide_index=True,
)
st.caption(f"Step {step} s between points.")
