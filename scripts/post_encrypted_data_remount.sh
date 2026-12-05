#!/usr/bin/env bash
# Run AFTER remounting the LUKS volume at <local-data-dir>
# (not data-mount). Idempotent where possible.
set -euo pipefail

ROOT="."
WORKTREES="../worktrees"

die() { echo "ERROR: $*" >&2; exit 1; }

if [[ ! -f "$ROOT/main.py" ]]; then
  die "expected repo at $ROOT — is the drive mounted at data-mount (not data-mount)?"
fi

if mountpoint -q <local-data-dir> 2>/dev/null; then
  die "data-mount is still mounted — unmount it first after remounting to data-mount"
fi

echo "=== 1. Remove stale stub mount tree (if any) ==="
if [[ -d <local-data-dir> ]] && ! mountpoint -q <local-data-dir> 2>/dev/null; then
  rmdir <local-data-dir> 2>/dev/null || echo "WARN: could not remove data-mount dir (may need manual cleanup)"
fi

echo "=== 2. Recreate Grafana + Prometheus from correct path ==="
cd "$ROOT/monitoring"
docker compose down 2>/dev/null || true
docker compose up -d
sleep 3
curl -sf http://127.0.0.1:3000/login >/dev/null || die "Grafana not responding on :3000"
curl -sf http://127.0.0.1:9090/-/healthy >/dev/null || die "Prometheus not responding on :9090"
echo "Grafana + Prometheus OK"

echo "=== 3. Reinstall user systemd monitoring unit ==="
bash "$ROOT/scripts/install_paper_soak_monitoring_service.sh"
systemctl --user daemon-reload
systemctl --user enable paper-soak-monitoring.service 2>/dev/null || true
systemctl --user start paper-soak-monitoring.service || true

echo "=== 4. Restart trading soaks ==="
bash "$ROOT/scripts/launch_d1_soak.sh" --skip-qualification
bash "$ROOT/scripts/launch_champion_signal_watcher.sh" start 2>/dev/null || true

cd "$WORKTREES/grc-bear-spot"
./scripts/launch_grc_soak.sh

cd "$WORKTREES/champion-scalp-1m"
MAIN_REPO="$ROOT" ./scripts/launch_capacity_v2_soak.sh

cd "$WORKTREES/opportunity-perception-rthi"
./scripts/launch_rthi_witness_soak.sh start

echo "=== 5. Health check ==="
sleep 10
for name in champion sacred; do
  pidfile="$ROOT/logs/paper_status/${name}.pid"
  if [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    echo "  $name: running pid=$(cat "$pidfile")"
  else
    echo "  $name: NOT RUNNING"
  fi
done

curl -s 'http://127.0.0.1:9090/api/v1/targets' | python3 -c "
import sys, json
for t in json.load(sys.stdin).get('data', {}).get('activeTargets', []):
    print('  prometheus', t['labels'].get('job'), t['health'])
" 2>/dev/null || true

echo ""
echo "Done. Grafana: http://127.0.0.1:3000 (admin/admin)"
echo "Repo: $ROOT"