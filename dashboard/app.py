"""SentinelScale local console. Start it with `make console`, then open http://localhost:8501."""
import streamlit as st

from console import state, ui

st.set_page_config(page_title="SentinelScale console", page_icon=":material/monitoring:", layout="wide")

pages = [
    st.Page("views/status.py", title="Status", icon=":material/health_and_safety:", default=True),
    st.Page("views/cluster.py", title="Nodes and pods", icon=":material/dns:"),
    st.Page("views/targets.py", title="Scrape targets", icon=":material/radar:"),
    st.Page("views/alerts.py", title="Alerts", icon=":material/notifications:"),
    st.Page("views/explorer.py", title="Metrics explorer", icon=":material/query_stats:"),
]
navigation = st.navigation(pages)

with st.sidebar:
    st.selectbox(
        "Refresh",
        list(ui.REFRESH_OPTIONS),
        index=list(ui.REFRESH_OPTIONS).index(ui.DEFAULT_REFRESH),
        key="refresh_label",
    )
    st.caption(f"Cluster context: `{state.settings().kube_context}`")
    st.caption(
        "Live data from your local kind cluster. Pages for SentinelScale's forecasts and "
        "decisions are added as those build steps are completed."
    )

navigation.run()
