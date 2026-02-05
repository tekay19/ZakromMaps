#!/usr/bin/env bash
set -euo pipefail

if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi

PROVIDER="${AIES_PROVIDER:-mock}"
INTERVAL="${AIES_INTERVAL_SECONDS:-300}"

python -m app.cli run-loop --interval "${INTERVAL}" --provider "${PROVIDER}"
