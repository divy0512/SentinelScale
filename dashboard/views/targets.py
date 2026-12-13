"""Prometheus scrape targets, grouped by job."""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from console import state, ui
from console.formatting import age, parse_rfc3339

st.title("Scrape targets")
st.caption(
    "Every endpoint Prometheus collects metrics from. A target that is down leaves a gap in the "
    "data that forecasts and scaling decisions will rely on."
)


def render() -> None:
    targets, err = ui.load(state.fetch_targets)
    if err:
        ui.show_unavailable(err)
        return
    if not targets:
        st.warning("Prometheus has no active scrape targets. Check the monitoring pods on the Nodes and pods page.")
        return

    now = datetime.now(timezone.utc)
    table = pd.DataFrame(
        [
            {
                "Job": t.get("labels", {}).get("job", "?"),
                "Instance": t.get("labels", {}).get("instance", t.get("scrapeUrl", "")),
                "Health": t.get("health", "unknown"),
                "Last scrape": age(parse_rfc3339(t.get("lastScrape")), now),
                "Duration (ms)": round(float(t.get("lastScrapeDuration", 0)) * 1000, 1),
                "Error": t.get("lastError", ""),
            }
            for t in targets
        ]
    )

    st.subheader("By job")
    summary = (
        table.assign(is_up=table["Health"].eq("up"))
        .groupby("Job", as_index=False)
        .agg(Up=("is_up", "sum"), Total=("is_up", "size"))
    )
    summary["Status"] = [
        "all up" if up == total else f"{total - up} not up" for up, total in zip(summary["Up"], summary["Total"])
    ]
    st.dataframe(summary, hide_index=True)

    st.subheader("All targets")
    only_problems = st.toggle("Only targets that are not up", key="targets_only_problems")
    view = table[table["Health"] != "up"] if only_problems else table
    if view.empty:
        st.success("All targets are up.")
        return
    st.dataframe(
        view.sort_values(["Job", "Instance"]),
        hide_index=True,
        column_config={"Error": st.column_config.TextColumn(width="large")},
    )


ui.run_live(render)
