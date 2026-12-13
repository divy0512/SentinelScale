from datetime import datetime, timedelta, timezone

import pytest

from console.formatting import (
    age,
    human_bytes,
    human_cores,
    parse_cpu,
    parse_memory,
    parse_rfc3339,
    pick_step,
    series_label,
)


def test_parse_cpu_units():
    assert parse_cpu("250m") == pytest.approx(0.25)
    assert parse_cpu("2") == 2.0
    assert parse_cpu("1500000n") == pytest.approx(0.0015)
    assert parse_cpu("12000u") == pytest.approx(0.012)


def test_parse_cpu_rejects_empty():
    with pytest.raises(ValueError):
        parse_cpu("  ")


def test_parse_memory_units():
    assert parse_memory("512Mi") == 512 * 2**20
    assert parse_memory("1Gi") == 2**30
    assert parse_memory("1000Ki") == 1000 * 1024
    assert parse_memory("1G") == 1e9
    assert parse_memory("129e6") == 129e6
    assert parse_memory("128974848") == 128974848


def test_human_bytes():
    assert human_bytes(512) == "512 B"
    assert human_bytes(1536) == "1.5 KiB"
    assert human_bytes(3 * 2**30) == "3.0 GiB"
    assert human_bytes(float("nan")) == "n/a"


def test_human_cores():
    assert human_cores(0.25) == "250m"
    assert human_cores(1.5) == "1.50"
    assert human_cores(-1) == "n/a"


def test_age_buckets():
    now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    assert age(now - timedelta(seconds=42), now) == "42s"
    assert age(now - timedelta(minutes=5), now) == "5m"
    assert age(now - timedelta(hours=3), now) == "3h"
    assert age(now - timedelta(days=2), now) == "2d"
    assert age(now + timedelta(seconds=5), now) == "0s"
    assert age(None, now) == "never"


def test_parse_rfc3339_nanoseconds_and_zero_time():
    dt = parse_rfc3339("2026-11-30T08:01:02.123456789Z")
    assert dt == datetime(2026, 11, 30, 8, 1, 2, 123456, tzinfo=timezone.utc)
    assert parse_rfc3339("2026-11-30T08:01:02+05:30").utcoffset() == timedelta(hours=5, minutes=30)
    assert parse_rfc3339("0001-01-01T00:00:00Z") is None
    assert parse_rfc3339("") is None
    assert parse_rfc3339("not a time") is None


def test_series_label():
    assert series_label({"__name__": "up", "job": "kubelet", "instance": "a"}) == "instance=a, job=kubelet"
    assert series_label({"__name__": "up"}) == "up"
    assert series_label({}) == "value"


def test_pick_step():
    assert pick_step(15 * 60) == 10
    assert pick_step(6 * 3600) == 90
    with pytest.raises(ValueError):
        pick_step(0)
