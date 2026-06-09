#!/bin/bash
# SessionStart hook: make `automated` and its tests runnable in Claude Code on the web.
# Installs the package (PyYAML + console script) and persists PYTHONPATH for the session.
set -euo pipefail

# Persist PYTHONPATH so `python -m automated.cli ...` and the tests import cleanly.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  echo "export PYTHONPATH=\"${CLAUDE_PROJECT_DIR:-$PWD}\"" >> "$CLAUDE_ENV_FILE"
fi

cd "${CLAUDE_PROJECT_DIR:-$PWD}"

# Editable install brings in PyYAML and the `automated` entry point. Idempotent and
# cache-friendly (re-running is a no-op once satisfied).
python -m pip install --quiet --disable-pip-version-check -e . 2>/dev/null \
  || python -m pip install --quiet --disable-pip-version-check PyYAML

echo "session-start: automated dependencies ready"
