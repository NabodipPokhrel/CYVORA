#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -c 'import sys; assert sys.version_info[:2] == (3, 12), "Use Python 3.12."'
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -c 'import sys; assert sys.version_info[:2] == (3, 12), "Use a Python 3.12 virtual environment."'
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
if [[ ! -f .env ]]; then cp .env.example .env; fi
.venv/bin/python -m pip check
echo "CYVORA dependencies ready."
