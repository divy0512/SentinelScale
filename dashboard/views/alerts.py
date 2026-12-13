"""Alerts currently firing in Alertmanager."""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from console import state, ui
from console.checks import HOUSEKEEPING_ALERTS
from console.formatting import age, parse_rfc3339

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2, "none": 3}

st.title("Alerts")
st.caption("Alerts firing in Alertmanager. In a later build step, SentinelScale receives these as input signals too.")


def render() -> None:
    hide_housekeeping = st.toggle(
        "Hide always-on alerts (Watchdog, InfoInhibitor)", value=True, key="alerts_hide_housekeeping"
    )
    alerts, err = ui.load(state.fetch_alerts)
    if err:
        ui.show_unavailable(err)
        return

    now = datetime.now(timezone.utc)
    rows = []
    for a in alerts:
        labels = a.get("labels", {})
        annotations = a.get("annotations", {})
        name = labels.get("alertname", "?")
        if hide_housekeeping and name in HOUSEKEEPING_ALERTS:
            continue
        rows.append(
            {
                "Alert": name,
                "Severity": labels.get("severity", "none"),
                "Namespace": labels.get("namespace", ""),
                "Affects": labels.get("pod") or labels.get("deployment") or labels.get("node") or labels.get("job", ""),
                "Firing for": age(parse_rfc3339(a.get("startsAt")), now),
                "Summary": annotations.get("summary") or annotations.get("description", ""),
                "Runbook": annotations.get("runbook_url", ""),
            }
        )

    if not rows:
        st.success("No alerts are firing.")
        if hide_housekeeping:
            st.caption("Watchdog fires all the time by design: it proves the alerting pipeline works end to end.")
        return

    table = pd.DataFrame(rows)
    table = table.sort_values(by="Severity", key=lambda col: col.map(lambda s: SEVERITY_ORDER.get(s, 9)))
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "Summary": st.column_config.TextColumn(width="large"),
            "Runbook": st.column_config.LinkColumn(display_text="Open"),
        },
    )


ui.run_live(render)
