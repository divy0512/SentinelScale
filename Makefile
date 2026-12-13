# SentinelScale — run all targets from WSL2 Ubuntu inside the repository root.
SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

.PHONY: help prereqs cluster-up monitoring-up up verify status down grafana prometheus alertmanager grafana-password console test

help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

prereqs: ## Install Docker Engine, kubectl, kind and Helm (Ubuntu / WSL2)
	@bash scripts/install-prereqs.sh

cluster-up: ## Create the 3-node kind cluster
	@bash scripts/cluster-up.sh

monitoring-up: ## Install metrics-server and kube-prometheus-stack
	@bash scripts/monitoring-up.sh

up: cluster-up monitoring-up ## Create the cluster and install monitoring

verify: ## Run Step 1 health checks
	@bash scripts/verify.sh

status: ## Show nodes and monitoring pods
	@kubectl get nodes -L sentinelscale.io/pool
	@echo
	@kubectl -n monitoring get pods -o wide

down: ## Delete the kind cluster (all in-cluster data is lost)
	@bash scripts/cluster-down.sh

grafana: ## Port-forward Grafana to http://localhost:3000
	@source scripts/lib.sh && kubectl -n monitoring port-forward "svc/$$(grafana_service)" 3000:80

prometheus: ## Port-forward Prometheus to http://localhost:9090
	@kubectl -n monitoring port-forward svc/prometheus-operated 9090:9090

alertmanager: ## Port-forward Alertmanager to http://localhost:9093
	@kubectl -n monitoring port-forward svc/alertmanager-operated 9093:9093

grafana-password: ## Print Grafana admin credentials from .env
	@grep -E '^GRAFANA_ADMIN_(USER|PASSWORD)=' .env

console: ## Start the local web console at http://localhost:8501
	@bash scripts/console.sh

test: ## Run unit tests (pass extra pytest args with ARGS=...)
	@bash scripts/test.sh $(ARGS)
