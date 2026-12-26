#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python ]]; then bash scripts/setup.sh; fi
# Lock the Codespaces deployment origin to the host allocated by GitHub.
# Keep proxy headers disabled. Internal links are relative and HTTPS cookies
# are based on the configured mode, not an untrusted request header.
if [[ "${CODESPACES:-}" == "true" ]]; then
  : "${CODESPACE_NAME:?Codespace name is unavailable}"
  : "${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:?Codespace port domain is unavailable}"
  if [[ ! "$CODESPACE_NAME" =~ ^[a-zA-Z0-9-]+$ || ! "$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN" =~ ^[a-zA-Z0-9.-]+$ ]]; then
    echo "Invalid Codespaces hostname configuration." >&2
    exit 1
  fi
  public_host="${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
  export APP_ENV=codespaces
  export PUBLIC_BASE_URL="https://${public_host}"
  export ALLOWED_HOSTS="127.0.0.1,localhost,${public_host}"
  echo "Open port 8000 in GitHub Codespaces: ${PUBLIC_BASE_URL}"
  exec .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
else
  exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
fi
