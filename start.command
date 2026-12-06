#!/bin/zsh
cd "$(dirname "$0")" || exit 1
# Respect explicit activation, then prefer this tool's environment.
if [[ -n "$VIRTUAL_ENV" ]]; then
  candidates=("$VIRTUAL_ENV/bin/python")
elif [[ -n "$CONDA_PREFIX" ]]; then
  candidates=("$CONDA_PREFIX/bin/python")
elif [[ -d .venv ]]; then
  candidates=(.venv/bin/python)
else
  echo 'Set up a venv or Conda environment first using the commands in README.md.'
  read -r '?Press Enter to close.'
  exit 1
fi
for candidate in "${candidates[@]}"; do
  if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
    "$candidate" app.py "$@"
    result=$?
    if [ "$result" -ne 0 ]; then read -r '?Startup failed. Press Enter to close.'; fi
    exit "$result"
  fi
done
echo 'Python 3.10+ is required. The selected environment may be invalid or outdated. See README.md to recreate it; no fallback environment was used.'
read -r '?Press Enter to close.'
exit 1
