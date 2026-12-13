"""Health checks behind the Status page. Pure functions over already-fetched data."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from console.models import NodeInfo, PodInfo, Usage

Status = Literal["ok", "warn", "fail"]

# Alerts kube-prometheus-stack keeps firing on purpose (pipeline heartbeat, inhibition helper).
HOUSEKEEPING_ALERTS = frozenset({"Watchdog", "InfoInhibitor"})


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: Status
    detail: str


def unreachable(name: str, detail: str) -> CheckResult:
    return CheckResult(name, "fail", detail)


def check_nodes(nodes: Sequence[NodeInfo], expected: int) -> CheckResult:
    ready = sum(1 for n in nodes if n.ready)
    if ready == expected == len(nodes):
        return CheckResult("Nodes", "ok", f"{ready} of {expected} ready")
    detail = f"{ready} of {expected} ready"
    not_ready = sorted(n.name for n in nodes if not n.ready)
    if not_ready:
        detail += f"; not ready: {', '.join(not_ready)}"
    if len(nodes) != expected:
        detail += f"; cluster has {len(nodes)} nodes"
    return CheckResult("Nodes", "fail", detail)


def check_metrics_api(usage: Mapping[str, Usage], nodes: Sequence[NodeInfo]) -> CheckResult:
    if not usage:
        return CheckResult("Metrics API", "fail", "no node metrics yet; metrics-server may still be starting")
    missing = sorted(n.name for n in nodes if n.name not in usage)
    if missing:
        return CheckResult("Metrics API", "warn", f"no metrics yet for {', '.join(missing)}")
    return CheckResult("Metrics API", "ok", f"reporting usage for {len(usage)} nodes")


def check_pods_ready(pods: Sequence[PodInfo], namespace: str) -> CheckResult:
    name = f"Pods in {namespace}"
    active = [p for p in pods if p.phase != "Succeeded"]
    if not active:
        return CheckResult(name, "fail", f"no pods found in '{namespace}'")
    waiting = sorted(p.name for p in active if not p.ready)
    if waiting:
        shown = ", ".join(waiting[:4])
        more = f" and {len(waiting) - 4} more" if len(waiting) > 4 else ""
        return CheckResult(name, "fail", f"{len(active) - len(waiting)} of {len(active)} ready; waiting on {shown}{more}")
    return CheckResult(name, "ok", f"{len(active)} of {len(active)} ready")


def check_targets(targets: Sequence[Mapping]) -> CheckResult:
    if not targets:
        return CheckResult("Scrape targets", "fail", "Prometheus has no active scrape targets")
    total = len(targets)
    up = sum(1 for t in targets if t.get("health") == "up")
    down = [t for t in targets if t.get("health") == "down"]
    if down:
        jobs = sorted({t.get("labels", {}).get("job", "?") for t in down})
        return CheckResult("Scrape targets", "fail", f"{up} of {total} up; down: {', '.join(jobs)}")
    if up < total:
        return CheckResult("Scrape targets", "warn", f"{up} of {total} up; {total - up} not scraped yet")
    return CheckResult("Scrape targets", "ok", f"{total} of {total} up")


def check_alerts(alerts: Sequence[Mapping]) -> CheckResult:
    names = sorted({a.get("labels", {}).get("alertname", "?") for a in alerts} - HOUSEKEEPING_ALERTS)
    if names:
        return CheckResult("Alerts", "warn", f"{len(names)} firing: {', '.join(names)}")
    return CheckResult("Alerts", "ok", "none firing")


def check_service(name: str, ok: bool, detail: str) -> CheckResult:
    return CheckResult(name, "ok" if ok else "fail", detail)


def verdict(results: Sequence[CheckResult]) -> tuple[Status, str]:
    """One sentence summarising all checks, worst status first."""
    fails = [r.name for r in results if r.status == "fail"]
    warns = [r.name for r in results if r.status == "warn"]
    if fails:
        noun = "check is" if len(fails) == 1 else "checks are"
        return "fail", f"{len(fails)} {noun} failing: {', '.join(fails)}."
    if warns:
        noun = "warning" if len(warns) == 1 else "warnings"
        return "warn", f"Running, with {len(warns)} {noun}: {', '.join(warns)}."
    return "ok", "Everything is running."
