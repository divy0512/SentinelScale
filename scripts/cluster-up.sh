#!/usr/bin/env bash
# Creates the 3-node kind cluster (idempotent).
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_env
load_versions
require docker kind kubectl

docker info >/dev/null 2>&1 || die "Docker daemon not reachable. Is it running, and is your user in the 'docker' group?"

if (( $(sysctl -n fs.inotify.max_user_instances) < 512 )); then
  log "Raising fs.inotify.max_user_instances to 512"
  sudo sysctl -w fs.inotify.max_user_instances=512 >/dev/null
  sudo sysctl -w fs.inotify.max_user_watches=524288 >/dev/null
fi

if kind get clusters 2>/dev/null | grep -qx "$CLUSTER_NAME"; then
  ok "kind cluster '${CLUSTER_NAME}' already exists"
else
  args=(create cluster --name "$CLUSTER_NAME" --config "${REPO_ROOT}/deploy/kind/cluster.yaml" --wait 180s)
  if [[ -n "${KIND_NODE_IMAGE:-}" ]]; then
    args+=(--image "$KIND_NODE_IMAGE")
    log "Creating kind cluster '${CLUSTER_NAME}' with node image ${KIND_NODE_IMAGE}"
  else
    log "Creating kind cluster '${CLUSTER_NAME}' with kind's default node image"
  fi
  kind "${args[@]}"
fi

kubectl config use-context "kind-${CLUSTER_NAME}" >/dev/null
kubectl wait --for=condition=Ready node --all --timeout=180s >/dev/null
lock_set KIND_NODE_IMAGE "$(docker inspect -f '{{.Config.Image}}' "${CLUSTER_NAME}-control-plane")"

ok "Cluster ready"
kubectl get nodes -L sentinelscale.io/pool
