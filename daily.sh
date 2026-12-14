#!/usr/bin/env bash
set -euo pipefail
set +x
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ "${PAPERBOT_LIMITED:-0}" != '1' ]]; then
  exec python3 limited.py -- bash daily.sh "$@"
fi
mkdir -p logs state
exec 9>state/daily.lock
flock -n 9 || { echo 'Another daily run is active'; exit 75; }
log="logs/$(TZ=Asia/Shanghai date +%F).log"
publish_args=()
if [[ "${1:-}" == '--no-publish' ]]; then
  publish_args=(--dry-run)
  shift
fi
pending=0
./run.sh collect 2>&1 | tee -a "$log" || pending=75
./run.sh recover 2>&1 | tee -a "$log" || pending=75
if ./schedule.sh --check-network >>"$log" 2>&1; then
  ./run.sh analyze "$@" 2>&1 | tee -a "$log" || pending=75
else
  echo 'AI offline; queued for a later run' | tee -a "$log"
  pending=75
fi
./run.sh build 2>&1 | tee -a "$log"
./run.sh community-sync 2>&1 | tee -a "$log" || pending=75
python3 publish.py "${publish_args[@]}" 2>&1 | tee -a "$log"
exit "$pending"
