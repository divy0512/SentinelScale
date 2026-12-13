# SentinelScale

An uncertainty-aware, dependency-aware predictive scaling decision layer for Kubernetes.
SentinelScale decides (PreWarm / FreezeScale / Defer-to-HPA); Kubernetes and the native HPA execute.

**Current state: Step 1**, plus a local web console. Step 1 covers the local cluster, the monitoring stack and health checks.

## Requirements

- Windows 10/11 with WSL2, or native Ubuntu 22.04/24.04
- 16 GB RAM (WSL2 capped at 10 GB), about 30 GB free disk
- Hardware virtualisation enabled in BIOS/UEFI

## One-time Windows setup

1. **Install WSL2 + Ubuntu.** Open PowerShell as Administrator and run:
   ```powershell
   wsl --install -d Ubuntu-24.04
   wsl --update
   ```
   Reboot if prompted, open "Ubuntu 24.04" from the Start menu, and create your Linux user.

2. **Cap WSL2 memory.** Copy `windows/wslconfig.example` to `C:\Users\<you>\.wslconfig`.

3. **Enable systemd** inside Ubuntu (needed for Docker Engine):
   ```bash
   echo -e "[boot]\nsystemd=true" | sudo tee /etc/wsl.conf
   ```
   Then in PowerShell run `wsl --shutdown` and reopen Ubuntu.

4. **Keep the repo inside the Linux filesystem**, e.g. `~/projects/sentinelscale`, not under `/mnt/c/...`.
   Windows-mounted paths are many times slower and break file permissions on scripts.
   From Windows you can still open it in Explorer at `\\wsl$\Ubuntu-24.04\home\<you>\projects`,
   or in VS Code with the "WSL" extension (`code .` from Ubuntu).

**Docker Desktop:** if you already use it with WSL integration enabled, that works too.
`make prereqs` detects a running Docker and skips installing Docker Engine. Don't run both at once.

## Quick start (inside Ubuntu)

```bash
cd ~/projects/sentinelscale
cp .env.example .env
make prereqs        # Docker Engine, kubectl, kind, Helm; writes versions.lock
# If prereqs added you to the docker group: close the terminal, reopen Ubuntu, cd back.
make up             # kind cluster + metrics-server + kube-prometheus-stack (5-10 min first time)
make verify         # all checks should pass
```

Open the UIs (each command blocks; use separate terminals, then open the URL in your Windows browser):

```bash
make grafana        # http://localhost:3000   (credentials: make grafana-password)
make prometheus     # http://localhost:9090
make alertmanager   # http://localhost:9093
```

Other targets: `make status`, `make down` (delete cluster), `make help`.

## Local web console

A browser view of the running rig: one overall status, the checks behind it, nodes and
pods with live usage, Prometheus scrape targets, firing alerts, and a metrics explorer
that plots any PromQL query.

```bash
make console        # first run creates .venv and installs dependencies (needs internet)
```

Open **http://localhost:8501** in your Windows browser. Stop with Ctrl+C.

The script checks the cluster is up, keeps port-forwards to Prometheus (29090),
Alertmanager (29093) and Grafana (23000) alive while it runs (restarting them if a pod
restarts), and records exact Python package versions in `dashboard/requirements.lock`.
The console only reads; it never changes the cluster.

| Page | Shows |
|---|---|
| Status | Overall verdict, each health check, node usage, links to Grafana/Prometheus/Alertmanager |
| Nodes and pods | Nodes with pool, readiness and usage; pods by namespace, filterable to the ones not ready |
| Scrape targets | Targets grouped by job, with errors for any that are down |
| Alerts | Firing alerts with severity, affected object and runbook link |
| Metrics explorer | Preset or custom PromQL plotted over 15 min to 6 h |

Unit tests for the console: `make test`.

## What Step 1 sets up

| Component | Where | Purpose |
|---|---|---|
| kind control-plane | node 1 | Kubernetes API server, scheduler, controllers |
| kind worker `pool=observability` | node 2 | Prometheus, Alertmanager, Grafana, operator, kube-state-metrics, metrics-server |
| kind worker `pool=workload` | node 3 | Reserved for the benchmark app (Step 2) |
| metrics-server | kube-system | Resource metrics API for the native HPA (`kubectl top`) |
| kube-prometheus-stack | monitoring | Prometheus (10s scrape, 7d retention, 6Gi PVC), Alertmanager, Grafana |

Host port `30080` is reserved for the benchmark gateway in Step 2.

## Expected memory use

These are rough estimates; check yours with `docker stats` and `kubectl top pods -A`.
After Step 1, expect roughly 3-4 GB used inside WSL2, leaving headroom for the benchmark app,
SentinelScale and load generation within the 10 GB cap.

## Versions and reproducibility

`versions.env` holds optional pins. On first run, the scripts resolve whatever is unpinned
(latest stable release, or the version already installed) and record exact versions in
`versions.lock`, including the kind node image. Commit `versions.lock`: re-running on
another machine reproduces the same tool, chart and Kubernetes versions.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `permission denied ... docker.sock` | You were just added to the docker group. Reopen Ubuntu (or `wsl --shutdown`). |
| `systemd is not running` | Do step 3 of the Windows setup, then `wsl --shutdown`. |
| kind nodes fail with "too many open files" | `make prereqs` sets inotify limits; re-run it, or recreate the cluster: `make down && make up`. |
| `kubectl top nodes` fails right after install | metrics-server needs about a minute to collect its first samples; `make verify` retries for 2 minutes. |
| Pods stuck `Pending` | Check `kubectl describe pod <name> -n monitoring`. Usually WSL2 memory is too low; confirm `.wslconfig` applied with `free -h`. |
| TLS/certificate errors after laptop sleep | The WSL clock can drift after hibernation. Run `wsl --shutdown` in PowerShell and reopen. |
| `make console` says a port is in use | Another console is still running, or something else uses 8501/29090/29093/23000. Stop it, or run `CONSOLE_PORT=8502 make console` for the web port. |
| Console shows Prometheus unreachable | Its port-forward reconnects automatically within a few seconds after a pod restart. If it persists, check the monitoring pods on the Nodes and pods page. |
| Port 3000/9090 already in use on Windows | Stop the conflicting app, or run the `kubectl port-forward` from the Makefile with a different local port. |
| Version skew warning in `make verify` | Pin `KUBECTL_VERSION` to the cluster's minor version in `versions.env` and re-run `make prereqs`. |
