#!/usr/bin/env bash
# Runs the unit tests in .venv. Extra arguments are passed to pytest, e.g. 'make test ARGS=-k formatting'.
# shellcheck source=scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
require python3
ensure_venv "${REPO_ROOT}/dashboard/requirements-dev.txt" dev
cd "$REPO_ROOT"
"${VENV}/bin/python" -m pytest "$@"
