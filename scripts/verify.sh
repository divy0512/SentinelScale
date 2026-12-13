#!/usr/bin/env bash
# Verifies Step 1: cluster health, metrics API, monitoring stack, scrape targets, Grafana login.
# Exit code 0 only if every check passes.
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_env
require kubectl jq curl

PASS=0
FAIL=0
PF_PIDS=()
cleanup() {
  local p
  for p in "${PF_PIDS[@]}"; do kill "$p" 2>/dev/null || true; done
}
trap cleanup EXIT

check() {
  local desc="$1"; shift
  if "$@"; then
    ok "$desc"; PASS=$((PASS + 1))
  else
    printf '\033[1;31m[ FAIL ]\033[0m %s\n' "$desc"; FAIL=$((FAIL + 1))
  fi
}

# ---------------------------------------------------------------- cluster checks
nodes_ready() {
  local n
  n="$(kubectl get nodes -o json \
    | jq '[.items[] | select(any(.status.conditions[]; .type == "Ready" and .status == "True"))] | length')"
  [[ "$n" -eq 3 ]] || { printf '        expected 3 Ready nodes, found %s\n' "$n"; return 1; }
}

pools_labelled() {
  local obs wl
  obs="$(kubectl get nodes -l sentinelscale.io/pool=observability -o name | wc -l)"
  wl="$(kubectl get nodes -l sentinelscale.io/pool=workload -o name | wc -l)"
  [[ "$obs" -eq 1 && "$wl" -eq 1 ]] || { printf '        observability=%s workload=%s (expected 1 each)\n' "$obs" "$wl"; return 1; }
}

version_skew() {
  local v c s
  v="$(kubectl version -o json 2>/dev/null)"
  c="$(jq -r '.clientVersion.minor' <<<"$v" | tr -dc '0-9')"
  s="$(jq -r '.serverVersion.minor' <<<"$v" | tr -dc '0-9')"
  if (( c - s > 1 || s - c > 1 )); then
    warn "kubectl 1.${c} vs cluster 1.${s}: skew > 1 minor version is unsupported. Pin KUBECTL_VERSION=v1.${s}.x in versions.env and re-run 'make prereqs'."
  else
    ok "kubectl 1.${c} / cluster 1.${s} within supported skew"
  fi
}

metrics_api() {
  local i
  for i in $(seq 1 24); do
    kubectl top nodes >/dev/null 2>&1 && return 0
    sleep 5
  done
  printf '        kubectl top nodes still failing after 120s\n'
  return 1
}

monitoring_pods_ready() {
  local notready
  notready="$(kubectl -n monitoring get pods -o json | jq -r '
    .items[] | select(.status.phase != "Succeeded")
    | select(any(.status.conditions[]?; .type == "Ready" and .status == "True") | not)
    | .metadata.name')"
  [[ -z "$notready" ]] || { printf '        not ready: %s\n' $notready; return 1; }
}

monitoring_on_observability_node() {
  local obs_node misplaced
  obs_node="$(kubectl get nodes -l sentinelscale.io/pool=observability -o jsonpath='{.items[0].metadata.name}')"
  misplaced="$(kubectl -n monitoring get pods -o json | jq -r --arg n "$obs_node" '
    .items[] | select(.status.phase == "Running")
    | select(.metadata.ownerReferences[0].kind != "DaemonSet")
    | select(.spec.nodeName != $n) | .metadata.name')"
  [[ -z "$misplaced" ]] || { printf '        not on %s: %s\n' "$obs_node" $misplaced; return 1; }
}

# ---------------------------------------------------------------- HTTP checks via port-forward
start_pf() {
  kubectl -n monitoring port-forward "svc/$1" "$2:$3" >/dev/null 2>&1 &
  PF_PIDS+=("$!")
}

wait_http() {
  local i
  for i in $(seq 1 30); do
    curl -fsS -o /dev/null "$1" 2>/dev/null && return 0
    sleep 1
  done
  return 1
}

prom_ready()   { wait_http 'http://127.0.0.1:19090/-/ready'; }
am_ready()     { wait_http 'http://127.0.0.1:19093/-/ready'; }
grafana_ready() {
  wait_http 'http://127.0.0.1:13000/api/health' \
    && curl -fsS 'http://127.0.0.1:13000/api/health' | jq -e '.database == "ok"' >/dev/null
}

prom_targets_up() {
  local i json="" down=""
  for i in $(seq 1 12); do
    if json="$(curl -fsS 'http://127.0.0.1:19090/api/v1/targets?state=active')"; then
      down="$(jq -r '.data.activeTargets[] | select(.health != "up")
        | "\(.labels.job)  \(.scrapeUrl)  \(.lastError)"' <<<"$json")"
      [[ -z "$down" ]] && return 0
    fi
    sleep 5
  done
  [[ -n "$down" ]] && sed 's/^/        not up: /' <<<"$down"
  return 1
}

expected_jobs_present() {
  local jobs j missing=""
  jobs="$(curl -fsS 'http://127.0.0.1:19090/api/v1/label/job/values' | jq -r '.data[]')"
  for j in apiserver kubelet node-exporter kube-state-metrics; do
    grep -qx "$j" <<<"$jobs" || missing+="${j} "
  done
  [[ -z "$missing" ]] || { printf '        missing scrape jobs: %s\n' "$missing"; return 1; }
}

cadvisor_metrics() {
  # Per-container CPU usage is what later steps use for workload state and capacity.
  curl -fsS --get 'http://127.0.0.1:19090/api/v1/query' \
    --data-urlencode 'query=count(container_cpu_usage_seconds_total{container!=""})' \
    | jq -e '.data.result | length > 0' >/dev/null
}

grafana_login() {
  curl -fsS -o /dev/null -u "${GRAFANA_ADMIN_USER:-admin}:${GRAFANA_ADMIN_PASSWORD:-}" 'http://127.0.0.1:13000/api/org'
}

show_alerts() {
  local names
  names="$(curl -fsS 'http://127.0.0.1:19093/api/v2/alerts?active=true' \
    | jq -r '[.[].labels.alertname] | unique | map(select(. != "Watchdog" and . != "InfoInhibitor")) | join(", ")')"
  if [[ -n "$names" ]]; then
    warn "Alerts currently firing (informational, not a failure): ${names}"
  else
    ok "No unexpected alerts firing (Watchdog is always firing by design)"
  fi
}

# ---------------------------------------------------------------- run
kubectl config use-context "kind-${CLUSTER_NAME}" >/dev/null 2>&1 \
  || die "kubectl context 'kind-${CLUSTER_NAME}' not found. Run 'make up' first."

log "Cluster"
check "3 nodes Ready" nodes_ready
check "Node pools labelled (observability, workload)" pools_labelled
version_skew
check "Metrics API serving (kubectl top nodes)" metrics_api

log "Monitoring stack"
check "All monitoring pods Ready" monitoring_pods_ready
check "Monitoring pods scheduled on the observability node" monitoring_on_observability_node

start_pf prometheus-operated 19090 9090
start_pf alertmanager-operated 19093 9093
start_pf "$(grafana_service)" 13000 80

check "Prometheus ready" prom_ready
check "All active scrape targets up" prom_targets_up
check "Core scrape jobs present (apiserver, kubelet, node-exporter, kube-state-metrics)" expected_jobs_present
check "cAdvisor container CPU metrics queryable" cadvisor_metrics
check "Alertmanager ready" am_ready
check "Grafana healthy" grafana_ready
check "Grafana login with credentials from .env" grafana_login
show_alerts

echo
if (( FAIL == 0 )); then
  ok "Step 1 verified: ${PASS} checks passed"
else
  die "${FAIL} check(s) failed, ${PASS} passed. Share this output to debug."
fi
