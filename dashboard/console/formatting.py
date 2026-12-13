"""Parsing and formatting helpers. Pure functions with no Streamlit or network imports."""
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from datetime import datetime, timezone

_CPU_SUFFIXES = {"n": 1e-9, "u": 1e-6, "m": 1e-3}
_BINARY_SUFFIXES = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40, "Pi": 2**50, "Ei": 2**60}
_DECIMAL_SUFFIXES = {"k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "P": 1e15, "E": 1e18}
_FRACTION = re.compile(r"\.(\d+)")


def parse_cpu(quantity: str) -> float:
    """Kubernetes CPU quantity to cores: '250m' -> 0.25, '2' -> 2.0, '1500000n' -> 0.0015."""
    q = quantity.strip()
    if not q:
        raise ValueError("empty CPU quantity")
    if q[-1] in _CPU_SUFFIXES:
        return float(q[:-1]) * _CPU_SUFFIXES[q[-1]]
    return float(q)


def parse_memory(quantity: str) -> float:
    """Kubernetes memory quantity to bytes: '512Mi', '1Gi', '128974848', '129e6', '1G'."""
    q = quantity.strip()
    if not q:
        raise ValueError("empty memory quantity")
    if q[-2:] in _BINARY_SUFFIXES:
        return float(q[:-2]) * _BINARY_SUFFIXES[q[-2:]]
    if q[-1] in _DECIMAL_SUFFIXES:
        return float(q[:-1]) * _DECIMAL_SUFFIXES[q[-1]]
    if q[-1] == "m":
        return float(q[:-1]) / 1000
    return float(q)


def human_bytes(n: float) -> str:
    if n is None or math.isnan(n) or n < 0:
        return "n/a"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return "n/a"  # unreachable; keeps type checkers satisfied


def human_cores(cores: float) -> str:
    """Cores in Kubernetes notation: 0.25 -> '250m', 1.5 -> '1.50'."""
    if cores is None or math.isnan(cores) or cores < 0:
        return "n/a"
    if cores < 1:
        return f"{cores * 1000:.0f}m"
    return f"{cores:.2f}"


def age(ts: datetime | None, now: datetime) -> str:
    """Compact age like kubectl: '42s', '5m', '3h', '2d'. None means it never happened."""
    if ts is None:
        return "never"
    seconds = max(0, int((now - ts).total_seconds()))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def parse_rfc3339(value: str | None) -> datetime | None:
    """Parse Prometheus/Alertmanager timestamps (nanosecond precision, 'Z' suffix).

    Returns None for empty values and for Go's zero time (year 1), which Prometheus
    reports for targets that have never been scraped.
    """
    if not value:
        return None
    v = value.strip().replace("Z", "+00:00")
    v = _FRACTION.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), v, count=1)
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if dt.year < 1971:
        return None
    return dt


def series_label(metric: Mapping[str, str]) -> str:
    """Readable legend label for a Prometheus series: 'job=kubelet, node=x'."""
    labels = {k: v for k, v in metric.items() if k != "__name__"}
    if not labels:
        return metric.get("__name__", "value")
    return ", ".join(f"{k}={v}" for k, v in sorted(labels.items()))


def pick_step(range_seconds: int, max_points: int = 240, min_step: int = 10) -> int:
    """Query step for a range: at most max_points points, never finer than the scrape interval."""
    if range_seconds <= 0:
        raise ValueError("range must be positive")
    return max(min_step, math.ceil(range_seconds / max_points))
