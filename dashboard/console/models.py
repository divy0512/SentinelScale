"""Plain data records returned by the Kubernetes client (no Kubernetes imports, so they are testable)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class NodeInfo:
    name: str
    role: str
    pool: str
    ready: bool
    kubelet_version: str
    cpu_allocatable: float
    memory_allocatable: float
    created: datetime | None


@dataclass(frozen=True)
class PodInfo:
    namespace: str
    name: str
    node: str
    phase: str
    ready: bool
    ready_containers: int
    total_containers: int
    restarts: int
    created: datetime | None
    owner_kind: str


@dataclass(frozen=True)
class Usage:
    cpu_cores: float
    memory_bytes: float
