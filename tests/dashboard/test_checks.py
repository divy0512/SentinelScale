from datetime import datetime, timezone

from console.checks import (
    check_alerts,
    check_metrics_api,
    check_nodes,
    check_pods_ready,
    check_service,
    check_targets,
    verdict,
)
from console.models import NodeInfo, PodInfo, Usage

T0 = datetime(2026, 11, 30, tzinfo=timezone.utc)


def node(name, ready=True):
    return NodeInfo(name, "worker", "workload", ready, "v1.33.1", 8.0, 16e9, T0)


def pod(name, ready=True, phase="Running"):
    return PodInfo("monitoring", name, "n1", phase, ready, int(ready), 1, 0, T0, "ReplicaSet")


def test_nodes_all_ready():
    r = check_nodes([node("a"), node("b"), node("c")], expected=3)
    assert r.status == "ok" and r.detail == "3 of 3 ready"


def test_nodes_one_not_ready_and_count_mismatch():
    r = check_nodes([node("a"), node("b", ready=False)], expected=3)
    assert r.status == "fail"
    assert "not ready: b" in r.detail and "cluster has 2 nodes" in r.detail


def test_metrics_api_states():
    nodes = [node("a"), node("b")]
    assert check_metrics_api({}, nodes).status == "fail"
    assert check_metrics_api({"a": Usage(0.1, 1e8)}, nodes).status == "warn"
    assert check_metrics_api({"a": Usage(0.1, 1e8), "b": Usage(0.2, 2e8)}, nodes).status == "ok"


def test_pods_ignore_completed_jobs():
    r = check_pods_ready([pod("prom"), pod("job-1", ready=False, phase="Succeeded")], "monitoring")
    assert r.status == "ok" and r.detail == "1 of 1 ready"


def test_pods_waiting_lists_names():
    r = check_pods_ready([pod("prom"), pod("grafana", ready=False)], "monitoring")
    assert r.status == "fail" and "waiting on grafana" in r.detail


def test_pods_empty_namespace_fails():
    assert check_pods_ready([], "monitoring").status == "fail"


def test_targets_down_unknown_and_up():
    up = {"health": "up", "labels": {"job": "kubelet"}}
    down = {"health": "down", "labels": {"job": "node-exporter"}}
    unknown = {"health": "unknown", "labels": {"job": "apiserver"}}
    assert check_targets([up, up]).status == "ok"
    assert check_targets([up, unknown]).status == "warn"
    r = check_targets([up, down, unknown])
    assert r.status == "fail" and "down: node-exporter" in r.detail
    assert check_targets([]).status == "fail"


def test_alerts_ignore_housekeeping():
    watchdog = {"labels": {"alertname": "Watchdog"}}
    real = {"labels": {"alertname": "KubePodCrashLooping"}}
    assert check_alerts([watchdog]).status == "ok"
    r = check_alerts([watchdog, real, real])
    assert r.status == "warn" and r.detail == "1 firing: KubePodCrashLooping"


def test_verdict_worst_status_wins():
    ok = check_service("Prometheus", True, "ready")
    bad = check_service("Grafana", False, "no response")
    warn = check_alerts([{"labels": {"alertname": "X"}}])
    assert verdict([ok]) == ("ok", "Everything is running.")
    assert verdict([ok, warn]) == ("warn", "Running, with 1 warning: Alerts.")
    assert verdict([ok, warn, bad]) == ("fail", "1 check is failing: Grafana.")
