#!/usr/bin/env bash
# Lifecycle entry point: launch once, including after a Codespace resumes.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python ]]; then bash scripts/setup.sh; fi
mkdir -p .cyvora
# Only reuse a listener if it really is CYVORA v0.6.0. Never kill an
# unrelated application. A failed startup is visible in the lifecycle log.
if .venv/bin/python -m scripts.smoke --health-only >/dev/null 2>&1; then
  echo "CYVORA is already running on port 8000."
  exit 0
fi
nohup bash scripts/run.sh > .cyvora/server.log 2>&1 < /dev/null &
pid=$!
echo "$pid" > .cyvora/server.pid
for _ in $(seq 1 45); do
  if .venv/bin/python -m scripts.smoke --health-only >/dev/null 2>&1; then
    echo "CYVORA is running. Open the Ports tab and select port 8000."
    exit 0
  fi
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 1
done
echo "CYVORA could not start. Read .cyvora/server.log or run bash scripts/run.sh." >&2
tail -40 .cyvora/server.log >&2
exit 1
