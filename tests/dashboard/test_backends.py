import httpx
import pytest

from console.backends import AlertmanagerClient, GrafanaClient, PrometheusClient
from console.errors import BackendUnavailable, QueryError


def client_for(cls, handler):
    return cls("http://prom.test", transport=httpx.MockTransport(handler))


def test_prometheus_ready_and_targets():
    def handler(request):
        if request.url.path == "/-/ready":
            return httpx.Response(200, text="Prometheus Server is Ready.")
        assert request.url.params["state"] == "active"
        return httpx.Response(200, json={"status": "success", "data": {"activeTargets": [{"health": "up"}]}})

    prom = client_for(PrometheusClient, handler)
    assert prom.ready() == (True, "ready")
    assert prom.targets() == [{"health": "up"}]


def test_prometheus_scalar_result_is_normalised():
    def handler(request):
        return httpx.Response(200, json={"status": "success", "data": {"resultType": "scalar", "result": [1, "2"]}})

    assert client_for(PrometheusClient, handler).query("1+1") == [{"metric": {}, "value": [1, "2"]}]


def test_prometheus_bad_query_raises_query_error():
    def handler(request):
        return httpx.Response(400, json={"status": "error", "errorType": "bad_data", "error": "parse error"})

    with pytest.raises(QueryError, match="parse error"):
        client_for(PrometheusClient, handler).query_range("sum(", 0, 60, 10)


def test_connection_failure_is_backend_unavailable():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    prom = client_for(PrometheusClient, handler)
    with pytest.raises(BackendUnavailable) as info:
        prom.targets()
    assert info.value.backend == "Prometheus"
    ready, detail = prom.ready()
    assert ready is False and "ConnectError" in detail


def test_alertmanager_alerts_filters_active():
    def handler(request):
        assert request.url.params["active"] == "true"
        return httpx.Response(200, json=[{"labels": {"alertname": "Watchdog"}}])

    assert client_for(AlertmanagerClient, handler).alerts() == [{"labels": {"alertname": "Watchdog"}}]


def test_grafana_health():
    def healthy(request):
        return httpx.Response(200, json={"database": "ok", "version": "12.0.0"})

    def broken(request):
        return httpx.Response(503, json={"database": "failing"})

    assert client_for(GrafanaClient, healthy).ready() == (True, "healthy, version 12.0.0")
    assert client_for(GrafanaClient, broken).ready()[0] is False
