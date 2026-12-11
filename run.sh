#!/usr/bin/env bash
set -euo pipefail
# Keep credentials outside the repository and out of shell tracing.
set +x
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ "${PAPERBOT_LIMITED:-0}" != '1' ]]; then
  exec python3 limited.py -- bash run.sh "$@"
fi
config_file="${PAPERBOT_ENV_FILE:-$HOME/.config/paper-bot/openai.env}"
if [[ -f "$config_file" ]]; then
  source "$config_file"
fi
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ "${1:-}" == 'community-sync' ]]; then
  exec python3 community_sync.py
fi
exec python3 paperbot.py "$@"
