#!/usr/bin/env bash
# Installs Docker Engine, kubectl, kind and Helm inside WSL2 Ubuntu (native Ubuntu also works).
# Safe to re-run: tools already at the locked/pinned version are skipped.
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_versions

if ! grep -qi microsoft /proc/version 2>/dev/null; then
  warn "Not running under WSL2. Continuing, since native Ubuntu is also supported."
fi
# shellcheck disable=SC1091
. /etc/os-release
[[ "${ID:-}" == "ubuntu" ]] || die "This script supports Ubuntu only (found '${ID:-unknown}')."

ARCH="$(detect_arch)"
BIN_DIR="/usr/local/bin"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
NEED_RELOGIN=0

# ---------------------------------------------------------------- base packages
log "Installing base packages (sudo password may be requested)"
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl gnupg jq make git openssl python3-venv python3-pip

# ---------------------------------------------------------------- Docker Engine
docker_path="$(command -v docker || true)"
if docker info >/dev/null 2>&1; then
  ok "Docker already running (server $(docker version --format '{{.Server.Version}}')); skipping install"
elif [[ -n "$docker_path" && "$(readlink -f "$docker_path")" == *docker-desktop* ]]; then
  die "Docker Desktop's WSL integration is enabled but Docker Desktop is not running. Start Docker Desktop, or disable its WSL integration for this distro and re-run."
else
  if [[ "$(ps -p 1 -o comm=)" != "systemd" ]]; then
    die "systemd is not running in WSL. Copy windows/wsl.conf.example to /etc/wsl.conf, run 'wsl --shutdown' in PowerShell, reopen Ubuntu and re-run."
  fi
  log "Installing Docker Engine from Docker's apt repository"
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME:-$VERSION_CODENAME} stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin
  sudo systemctl enable --now docker
  if ! id -nG "$USER" | grep -qw docker; then
    sudo usermod -aG docker "$USER"
    NEED_RELOGIN=1
  fi
  ok "Docker Engine installed"
fi

# ---------------------------------------------------------------- kubectl
if [[ -z "${KUBECTL_VERSION:-}" ]]; then
  if command -v kubectl >/dev/null; then
    KUBECTL_VERSION="$(kubectl version --client -o json | jq -r '.clientVersion.gitVersion')"
  else
    KUBECTL_VERSION="$(curl -fsSL https://dl.k8s.io/release/stable.txt)"
  fi
fi
current="$(kubectl version --client -o json 2>/dev/null | jq -r '.clientVersion.gitVersion' || true)"
if [[ "$current" == "$KUBECTL_VERSION" ]]; then
  ok "kubectl ${KUBECTL_VERSION} already installed"
else
  log "Installing kubectl ${KUBECTL_VERSION}"
  base="https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${ARCH}"
  curl -fsSLo "$TMP/kubectl" "${base}/kubectl"
  curl -fsSLo "$TMP/kubectl.sha256" "${base}/kubectl.sha256"
  echo "$(cat "$TMP/kubectl.sha256")  $TMP/kubectl" | sha256sum --check --status || die "kubectl checksum mismatch"
  sudo install -m 0755 "$TMP/kubectl" "$BIN_DIR/kubectl"
  ok "kubectl ${KUBECTL_VERSION} installed"
fi
lock_set KUBECTL_VERSION "$KUBECTL_VERSION"

# ---------------------------------------------------------------- kind
if [[ -z "${KIND_VERSION:-}" ]]; then
  if command -v kind >/dev/null; then
    KIND_VERSION="$(kind version | awk '{print $2}')"
  else
    KIND_VERSION="$(github_latest_tag kubernetes-sigs/kind)"
  fi
fi
current="$(kind version 2>/dev/null | awk '{print $2}' || true)"
if [[ "$current" == "$KIND_VERSION" ]]; then
  ok "kind ${KIND_VERSION} already installed"
else
  log "Installing kind ${KIND_VERSION}"
  url="https://github.com/kubernetes-sigs/kind/releases/download/${KIND_VERSION}/kind-linux-${ARCH}"
  curl -fsSLo "$TMP/kind" "$url"
  curl -fsSLo "$TMP/kind.sha256sum" "${url}.sha256sum"
  echo "$(awk '{print $1}' "$TMP/kind.sha256sum")  $TMP/kind" | sha256sum --check --status || die "kind checksum mismatch"
  sudo install -m 0755 "$TMP/kind" "$BIN_DIR/kind"
  ok "kind ${KIND_VERSION} installed"
fi
lock_set KIND_VERSION "$KIND_VERSION"

# ---------------------------------------------------------------- Helm
if [[ -z "${HELM_VERSION:-}" ]]; then
  if command -v helm >/dev/null; then
    HELM_VERSION="$(helm version --short | cut -d+ -f1)"
  else
    HELM_VERSION="$(github_latest_tag helm/helm)"
  fi
fi
current="$(helm version --short 2>/dev/null | cut -d+ -f1 || true)"
if [[ "$current" == "$HELM_VERSION" ]]; then
  ok "Helm ${HELM_VERSION} already installed"
else
  log "Installing Helm ${HELM_VERSION}"
  tarball="helm-${HELM_VERSION}-linux-${ARCH}.tar.gz"
  curl -fsSLo "$TMP/${tarball}" "https://get.helm.sh/${tarball}"
  curl -fsSLo "$TMP/${tarball}.sha256sum" "https://get.helm.sh/${tarball}.sha256sum"
  (cd "$TMP" && sha256sum --check --status "${tarball}.sha256sum") || die "Helm checksum mismatch"
  tar -xzf "$TMP/${tarball}" -C "$TMP"
  sudo install -m 0755 "$TMP/linux-${ARCH}/helm" "$BIN_DIR/helm"
  ok "Helm ${HELM_VERSION} installed"
fi
lock_set HELM_VERSION "$HELM_VERSION"

# ---------------------------------------------------------------- kernel limits for kind
# Multi-node kind clusters exhaust the default inotify limits ("too many open files").
log "Raising inotify limits for kind"
sudo tee /etc/sysctl.d/99-sentinelscale-kind.conf >/dev/null <<'EOF'
fs.inotify.max_user_watches = 524288
fs.inotify.max_user_instances = 512
EOF
sudo sysctl --system >/dev/null

# ---------------------------------------------------------------- Python (used from Step 2)
if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  ok "Python $(python3 --version | awk '{print $2}') available"
else
  warn "Python 3.11+ recommended; found $(python3 --version). Later steps may need a newer Python."
fi

ok "Prerequisites ready. Versions recorded in versions.lock"
if (( NEED_RELOGIN )); then
  warn "You were added to the 'docker' group. Close this terminal (or run 'wsl --shutdown' in PowerShell) and reopen Ubuntu before 'make up'."
fi
