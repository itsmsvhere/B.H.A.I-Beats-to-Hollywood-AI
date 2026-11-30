#!/bin/sh
# B.H.A.I launcher for macOS and Linux:  ./start.sh   (any run.py options work too, e.g. ./start.sh --port 9000)
# First run: creates a private Python environment in .venv and installs the packages (about a minute).
set -e
cd "$(dirname "$0")"

PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$candidate"; break
  fi
done
if [ -z "$PY" ]; then
  echo "B.H.A.I needs Python 3.10 or newer: https://www.python.org/downloads/"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Setting up B.H.A.I for the first time. This takes about a minute..."
  "$PY" -m venv .venv || {
    echo "Could not create .venv. On Debian/Ubuntu install the venv module first: sudo apt install python3-venv"
    rm -rf .venv; exit 1; }
fi

if ! cmp -s requirements.txt .venv/bhai-requirements.txt; then
  echo "Installing packages..."
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  cp requirements.txt .venv/bhai-requirements.txt
fi

exec .venv/bin/python run.py "$@"
