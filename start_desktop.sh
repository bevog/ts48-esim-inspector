#!/usr/bin/env bash
# TS.48 eSIM Profile Inspector — desktop GUI (optional; same app as the browser GUI)
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: Python 3.9 or later is not installed or not in PATH."
  exit 1
fi

if ! python3 -c "import openpyxl, docx, pptx, serial, click" >/dev/null 2>&1; then
  echo "Installing dependencies..."
  python3 -m pip install -r requirements.txt
fi

exec python3 -m src.gui
