#!/usr/bin/env bash
# Shared helpers for SentinelScale scripts. Sourced, not executed.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSIONS_FILE="${REPO_ROOT}/versions.env"
LOCK_FILE="${REPO_ROOT}/versions.lock"
ENV_FILE="${REPO_ROOT}/.env"

log()  { printf '\033[1;34m[ .... ]\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[  OK  ]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[ WARN ]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[ FAIL ]\033[0m %s\n' "$*" >&2; exit 1; }

require() {
  local cmd
  for cmd in "$@"; do
    command -v "$cmd" >/dev/null 2>&1 || die "'${cmd}' not found. Run 'make prereqs' first."
  done
}

# Loads .env (git-ignored) if present and applies defaults.
load_env() {
  if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
  fi
  CLUSTER_NAME="${CLUSTER_NAME:-sentinelscale}"
}

# Version resolution order: explicit pin in versions.env > versions.lock > resolved at install time.
load_versions() {
  local key val
  if [[ -f "$LOCK_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$LOCK_FILE"
  fi
  while IFS='=' read -r key val || [[ -n "$key" ]]; do
    [[ -z "$key" || "$key" == \#* ]] && continue
    val="${val%%#*}"
    val="${val//[[:space:]]/}"
    if [[ -n "$val" ]]; then
      printf -v "$key" '%s' "$val"
    fi
  done < "$VERSIONS_FILE"
  return 0
}

# Records a resolved version in versions.lock so later runs reproduce the same setup.
lock_set() {
  local key="$1" val="$2"
  if [[ ! -f "$LOCK_FILE" ]]; then
    printf '# Resolved tool/chart versions, written by scripts/. Commit this file.\n' > "$LOCK_FILE"
  fi
  if grep -q "^${key}=" "$LOCK_FILE"; then
    sed -i "s|^${key}=.*|${key}=${val}|" "$LOCK_FILE"
  else
    printf '%s=%s\n' "$key" "$val" >> "$LOCK_FILE"
  fi
}

detect_arch() {
  case "$(uname -m)" in
    x86_64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) die "Unsupported CPU architecture: $(uname -m)" ;;
  esac
}

github_latest_tag() {
  local tag
  tag="$(curl -fsSL "https://api.github.com/repos/$1/releases/latest" | jq -r '.tag_name')"
  [[ "$tag" == v* ]] || die "Could not resolve latest release of $1 (GitHub API rate limit?). Pin it in versions.env."
  echo "$tag"
}

# wait_for_pods <namespace> <label-selector> [timeout-seconds]
# Waits until at least one matching pod exists, then until all matching pods are Ready.
# Needed for operator-created pods (Prometheus, Alertmanager) that appear asynchronously.
wait_for_pods() {
  local ns="$1" sel="$2" timeout="${3:-600}" waited=0
  until [[ -n "$(kubectl -n "$ns" get pods -l "$sel" -o name 2>/dev/null)" ]]; do
    if (( waited >= timeout )); then
      die "No pods matching '${sel}' in namespace '${ns}' after ${timeout}s"
    fi
    sleep 5
    waited=$((waited + 5))
  done
  kubectl -n "$ns" wait --for=condition=Ready pod -l "$sel" --timeout="$((timeout - waited))s" >/dev/null \
    || die "Pods matching '${sel}' in namespace '${ns}' did not become Ready"
}

grafana_service() {
  kubectl -n monitoring get svc -l app.kubernetes.io/name=grafana -o jsonpath='{.items[0].metadata.name}'
}

# ensure_venv <requirements-file> <marker-name>
# Creates .venv if missing and (re)installs requirements only when the file changed.
VENV="${REPO_ROOT}/.venv"
ensure_venv() {
  local reqs="$1" marker="${VENV}/.installed-$2.sha256" want have
  if [[ ! -x "${VENV}/bin/python" ]]; then
    log "Creating Python virtualenv at .venv"
    python3 -m venv "$VENV" || die "Could not create .venv. Run 'make prereqs' (installs python3-venv)."
  fi
  want="$(sha256sum "$reqs" | awk '{print $1}')"
  have="$(cat "$marker" 2>/dev/null || true)"
  if [[ "$want" != "$have" ]]; then
    log "Installing Python dependencies from ${reqs#"${REPO_ROOT}/"} (first run takes a minute or two)"
    "${VENV}/bin/python" -m pip install --quiet --upgrade pip
    "${VENV}/bin/python" -m pip install --quiet -r "$reqs"
    echo "$want" > "$marker"
  fi
}
