"""Read-only Kubernetes client: nodes, pods and resource usage from the Metrics API."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

import urllib3
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
from kubernetes.config.config_exception import ConfigException

from console.errors import BackendUnavailable
from console.formatting import parse_cpu, parse_memory
from console.models import NodeInfo, PodInfo, Usage

POOL_LABEL = "sentinelscale.io/pool"
CONTROL_PLANE_LABEL = "node-role.kubernetes.io/control-plane"


class KubeClient:
    def __init__(self, context: str, timeout_s: float = 5.0) -> None:
        try:
            api_client = config.new_client_from_config(context=context)
        except (ConfigException, FileNotFoundError) as exc:
            raise BackendUnavailable("Kubernetes", f"cannot load kubeconfig context '{context}': {exc}") from exc
        self.context = context
        self._timeout = timeout_s
        self._core = client.CoreV1Api(api_client)
        self._custom = client.CustomObjectsApi(api_client)

    def _call(self, backend: str, fn: Callable[..., Any], *args: Any) -> Any:
        try:
            return fn(*args, _request_timeout=self._timeout)
        except ApiException as exc:
            raise BackendUnavailable(backend, f"API returned {exc.status} {exc.reason}") from exc
        except (urllib3.exceptions.HTTPError, OSError) as exc:
            raise BackendUnavailable(backend, f"API server unreachable ({exc.__class__.__name__})") from exc

    def nodes(self) -> list[NodeInfo]:
        result = []
        for n in self._call("Kubernetes", self._core.list_node).items:
            labels = n.metadata.labels or {}
            alloc = n.status.allocatable or {}
            result.append(
                NodeInfo(
                    name=n.metadata.name,
                    role="control-plane" if CONTROL_PLANE_LABEL in labels else "worker",
                    pool=labels.get(POOL_LABEL, "none"),
                    ready=any(c.type == "Ready" and c.status == "True" for c in (n.status.conditions or [])),
                    kubelet_version=n.status.node_info.kubelet_version if n.status.node_info else "unknown",
                    cpu_allocatable=parse_cpu(alloc.get("cpu", "0")),
                    memory_allocatable=parse_memory(alloc.get("memory", "0")),
                    created=n.metadata.creation_timestamp,
                )
            )
        return sorted(result, key=lambda node: (node.role != "control-plane", node.name))

    def namespaces(self) -> list[str]:
        return sorted(ns.metadata.name for ns in self._call("Kubernetes", self._core.list_namespace).items)

    def pods(self, namespace: str | None = None) -> list[PodInfo]:
        if namespace is None:
            items = self._call("Kubernetes", self._core.list_pod_for_all_namespaces).items
        else:
            items = self._call("Kubernetes", self._core.list_namespaced_pod, namespace).items
        result = []
        for p in items:
            statuses = p.status.container_statuses or []
            owners = p.metadata.owner_references or []
            result.append(
                PodInfo(
                    namespace=p.metadata.namespace,
                    name=p.metadata.name,
                    node=p.spec.node_name or "unscheduled",
                    phase=p.status.phase or "Unknown",
                    ready=any(c.type == "Ready" and c.status == "True" for c in (p.status.conditions or [])),
                    ready_containers=sum(1 for s in statuses if s.ready),
                    total_containers=len(p.spec.containers or []),
                    restarts=sum(s.restart_count or 0 for s in statuses),
                    created=p.metadata.creation_timestamp,
                    owner_kind=owners[0].kind if owners else "none",
                )
            )
        return sorted(result, key=lambda pod: (pod.namespace, pod.name))

    def node_usage(self) -> dict[str, Usage]:
        data = self._call("Metrics API", self._custom.list_cluster_custom_object, "metrics.k8s.io", "v1beta1", "nodes")
        return {
            item["metadata"]["name"]: Usage(parse_cpu(item["usage"]["cpu"]), parse_memory(item["usage"]["memory"]))
            for item in data.get("items", [])
        }

    def pod_usage(self) -> dict[tuple[str, str], Usage]:
        data = self._call("Metrics API", self._custom.list_cluster_custom_object, "metrics.k8s.io", "v1beta1", "pods")
        usage = {}
        for item in data.get("items", []):
            containers = item.get("containers", [])
            usage[(item["metadata"]["namespace"], item["metadata"]["name"])] = Usage(
                sum(parse_cpu(c["usage"]["cpu"]) for c in containers),
                sum(parse_memory(c["usage"]["memory"]) for c in containers),
            )
        return usage
