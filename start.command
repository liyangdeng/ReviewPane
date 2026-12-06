#!/bin/zsh
cd "$(dirname "$0")"
if command -v conda >/dev/null 2>&1; then
  conda run --no-capture-output -n verbosity python app.py
else
  python3 app.py
fi
