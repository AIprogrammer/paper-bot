#!/usr/bin/env bash
set -euo pipefail
set +x
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ "${PAPERBOT_LIMITED:-0}" != '1' ]]; then
  exec python3 limited.py -- bash schedule.sh "$@"
fi
config_file="${PAPERBOT_ENV_FILE:-$HOME/.config/paper-bot/openai.env}"
if [[ -f "$config_file" ]]; then source "$config_file"; fi
exec python3 scheduled.py "$@"
