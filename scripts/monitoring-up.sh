#!/usr/bin/env bash
# Installs metrics-server (for HPA) and kube-prometheus-stack (Prometheus, Alertmanager,
# Grafana, kube-state-metrics, node-exporter). Idempotent: re-running upgrades in place.
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_env
load_versions
require kubectl helm jq openssl

kubectl config use-context "kind-${CLUSTER_NAME}" >/dev/null 2>&1 \
  || die "kubectl context 'kind-${CLUSTER_NAME}' not found. Run 'make cluster-up' first."

# ---------------------------------------------------------------- Helm repositories
log "Adding/updating Helm repositories"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update >/dev/null
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/ --force-update >/dev/null
helm repo update >/dev/null

resolve_chart() {
  helm search repo "$1" -o json | jq -r --arg n "$1" '.[] | select(.name == $n) | .version' | head -n1
}
if [[ -z "${KPS_CHART_VERSION:-}" ]]; then
  KPS_CHART_VERSION="$(resolve_chart prometheus-community/kube-prometheus-stack)"
fi
if [[ -z "${METRICS_SERVER_CHART_VERSION:-}" ]]; then
  METRICS_SERVER_CHART_VERSION="$(resolve_chart metrics-server/metrics-server)"
fi
[[ -n "$KPS_CHART_VERSION" ]] || die "Could not resolve kube-prometheus-stack chart version"
[[ -n "$METRICS_SERVER_CHART_VERSION" ]] || die "Could not resolve metrics-server chart version"

# ---------------------------------------------------------------- Grafana credentials
# The chart's default Grafana password is public, so we supply our own via a Secret.
if [[ -z "${GRAFANA_ADMIN_PASSWORD:-}" ]]; then
  GRAFANA_ADMIN_PASSWORD="$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-24)"
  [[ -f "$ENV_FILE" ]] || cp "${REPO_ROOT}/.env.example" "$ENV_FILE"
  if grep -q '^GRAFANA_ADMIN_PASSWORD=' "$ENV_FILE"; then
    sed -i "s|^GRAFANA_ADMIN_PASSWORD=.*|GRAFANA_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD}|" "$ENV_FILE"
  else
    printf 'GRAFANA_ADMIN_PASSWORD=%s\n' "$GRAFANA_ADMIN_PASSWORD" >> "$ENV_FILE"
  fi
  log "Generated a Grafana admin password and saved it to .env (git-ignored)"
fi
chmod 600 "$ENV_FILE" 2>/dev/null || true

kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl -n monitoring create secret generic grafana-admin \
  --from-literal=admin-user="${GRAFANA_ADMIN_USER:-admin}" \
  --from-literal=admin-password="${GRAFANA_ADMIN_PASSWORD}" \
  --dry-run=client -o yaml | kubectl apply -f - >/dev/null

# ---------------------------------------------------------------- metrics-server
log "Installing metrics-server chart ${METRICS_SERVER_CHART_VERSION}"
helm upgrade --install metrics-server metrics-server/metrics-server \
  --namespace kube-system \
  --version "$METRICS_SERVER_CHART_VERSION" \
  -f "${REPO_ROOT}/deploy/helm-values/metrics-server.yaml" >/dev/null
kubectl -n kube-system rollout status deploy/metrics-server --timeout=300s >/dev/null
ok "metrics-server ready"

# ---------------------------------------------------------------- kube-prometheus-stack
log "Installing kube-prometheus-stack chart ${KPS_CHART_VERSION} (first install pulls several images; allow a few minutes)"
helm upgrade --install kps prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --version "$KPS_CHART_VERSION" \
  -f "${REPO_ROOT}/deploy/helm-values/kube-prometheus-stack.yaml" >/dev/null

log "Waiting for Deployments (operator, Grafana, kube-state-metrics)"
kubectl -n monitoring wait --for=condition=Available deploy --all --timeout=600s >/dev/null \
  || die "Monitoring Deployments did not become Available. Inspect: kubectl -n monitoring get pods"
log "Waiting for node-exporter, Prometheus and Alertmanager pods"
wait_for_pods monitoring app.kubernetes.io/name=prometheus-node-exporter 300
wait_for_pods monitoring app.kubernetes.io/name=prometheus 600
wait_for_pods monitoring app.kubernetes.io/name=alertmanager 300

lock_set KPS_CHART_VERSION "$KPS_CHART_VERSION"
lock_set METRICS_SERVER_CHART_VERSION "$METRICS_SERVER_CHART_VERSION"

ok "Monitoring stack ready"
cat <<EOF

  Grafana:      make grafana       -> http://localhost:3000  (user: ${GRAFANA_ADMIN_USER:-admin}, password in .env)
  Prometheus:   make prometheus    -> http://localhost:9090
  Alertmanager: make alertmanager  -> http://localhost:9093

  Next: make verify
EOF
