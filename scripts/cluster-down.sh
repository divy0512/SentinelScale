#!/usr/bin/env bash
# Deletes the kind cluster. All in-cluster data (including Prometheus history) is lost.
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_env
require kind

if kind get clusters 2>/dev/null | grep -qx "$CLUSTER_NAME"; then
  log "Deleting kind cluster '${CLUSTER_NAME}'"
  kind delete cluster --name "$CLUSTER_NAME"
  ok "Cluster deleted"
else
  warn "No kind cluster named '${CLUSTER_NAME}'"
fi
