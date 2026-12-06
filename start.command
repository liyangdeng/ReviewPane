#!/bin/zsh
cd "$(dirname "$0")" || exit 1
# Prefer this tool's environment; ignore obsolete Python installations.
for candidate in .venv/bin/python python3 python3.14 python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
    "$candidate" app.py "$@"
    result=$?
    if [ "$result" -ne 0 ]; then read -r '?Startup failed. Press Enter to close.'; fi
    exit "$result"
  fi
done
echo 'Python 3.10 or later is required. Install Python, then reopen this launcher. See README.md.'
read -r '?Press Enter to close.'
exit 1
