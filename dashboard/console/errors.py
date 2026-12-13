"""Error types shared by the console's backend clients."""


class BackendUnavailable(RuntimeError):
    """A backend (Kubernetes, Metrics API, Prometheus, Alertmanager, Grafana) could not be reached."""

    def __init__(self, backend: str, detail: str) -> None:
        super().__init__(f"{backend}: {detail}")
        self.backend = backend
        self.detail = detail


class QueryError(ValueError):
    """Prometheus rejected a query, e.g. invalid PromQL."""
