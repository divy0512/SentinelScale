#!/usr/bin/env bash
# Starts the local console at http://localhost:8501 (open it in your Windows browser).
# Keeps port-forwards to Prometheus, Alertmanager and Grafana alive while it runs,
# restarting them if a pod restarts. Ctrl+C stops everything.
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_env
require kubectl python3 ss curl

CONSOLE_PORT="${CONSOLE_PORT:-8501}"
PROM_PORT=29090
AM_PORT=29093
GRAFANA_PORT=23000

kubectl config use-context "kind-${CLUSTER_NAME}" >/dev/null 2>&1 \
  || die "kubectl context 'kind-${CLUSTER_NAME}' not found. Run 'make up' first."
kubectl get --raw /readyz >/dev/null 2>&1 \
  || die "Kubernetes API is not responding. Is Docker running? Try 'make cluster-up'."

for port in "$CONSOLE_PORT" "$PROM_PORT" "$AM_PORT" "$GRAFANA_PORT"; do
  if ss -ltnH "sport = :${port}" | grep -q .; then
    die "Port ${port} is already in use (another 'make console' running?). Stop it and retry."
  fi
done

ensure_venv "${REPO_ROOT}/dashboard/requirements.txt" console
"${VENV}/bin/python" -m pip freeze > "${REPO_ROOT}/dashboard/requirements.lock"

SUPERVISORS=()
supervise_port_forward() {
  local target="$1" local_port="$2" remote_port="$3"
  (
    while true; do
      kubectl -n monitoring port-forward "$target" "${local_port}:${remote_port}" --address 127.0.0.1 >/dev/null 2>&1
      sleep 2
    done
  ) &
  SUPERVISORS+=("$!")
}

cleanup() {
  local pid children
  for pid in "${SUPERVISORS[@]}"; do
    children="$(pgrep -P "$pid" || true)"
    kill "$pid" 2>/dev/null || true
    # shellcheck disable=SC2086
    [[ -n "$children" ]] && kill $children 2>/dev/null || true
  done
}
trap cleanup EXIT
trap 'exit 130' INT TERM

GRAFANA_SVC="$(grafana_service 2>/dev/null || true)"
[[ -n "$GRAFANA_SVC" ]] || die "Grafana service not found in 'monitoring'. Run 'make monitoring-up'."

supervise_port_forward svc/prometheus-operated "$PROM_PORT" 9090
supervise_port_forward svc/alertmanager-operated "$AM_PORT" 9093
supervise_port_forward "svc/${GRAFANA_SVC}" "$GRAFANA_PORT" 80

wait_ready() {
  local url="$1" i
  for i in $(seq 1 20); do
    curl -fsS -o /dev/null "$url" 2>/dev/null && return 0
    sleep 1
  done
  return 1
}
wait_ready "http://127.0.0.1:${PROM_PORT}/-/ready" || warn "Prometheus port-forward not ready yet; the console will show it as unreachable until it is."
wait_ready "http://127.0.0.1:${AM_PORT}/-/ready" || warn "Alertmanager port-forward not ready yet."
wait_ready "http://127.0.0.1:${GRAFANA_PORT}/api/health" || warn "Grafana port-forward not ready yet."

export CLUSTER_NAME
export KUBE_CONTEXT="kind-${CLUSTER_NAME}"
export PROMETHEUS_URL="http://127.0.0.1:${PROM_PORT}"
export ALERTMANAGER_URL="http://127.0.0.1:${AM_PORT}"
export GRAFANA_URL="http://127.0.0.1:${GRAFANA_PORT}"

ok "Console running at http://localhost:${CONSOLE_PORT}  (Ctrl+C to stop)"
"${VENV}/bin/streamlit" run "${REPO_ROOT}/dashboard/app.py" \
  --server.address 127.0.0.1 \
  --server.port "$CONSOLE_PORT" \
  --server.headless true \
  --browser.gatherUsageStats false
