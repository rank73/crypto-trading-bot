# Paper soak monitoring (Prometheus + Grafana)

Sidecar exporters read soak status JSON and expose Prometheus metrics. Champion restart is not required to deploy or restart exporters.

## Quick start

```bash
# 1. Install dependency (once)
pip install prometheus_client

# 2. Start champion exporter (idempotent)
./scripts/launch_metrics_exporter.sh

# 3. Verify
curl -s http://127.0.0.1:9101/metrics | head
./scripts/launch_metrics_exporter.sh --status

# 4. Prometheus + Grafana
cd monitoring
docker compose up -d
```

Grafana reloads provisioned dashboards from `monitoring/grafana/dashboards/` every 30s (no restart needed for JSON edits).

## Port map

| Port | Service | Scrape job | When required |
|------|---------|------------|---------------|
| **9101** | Champion + Sacred metrics & SoakAPI | `champion_soak` | **Always** — production champion soak |
| **9102** | RTHI witness exporter | `rthi_witness` | RTHI / opportunity-perception worktree |
| **9103** | Capacity V2 isolated soak | `capacity_v2_soak` | `champion_micro_15m_cap_v2` experiment |
| **9104** | GRC bear spot isolated soak | `grc_bear_spot` | `grc_bear_spot` research soak |
| **9105** | Breakout dual-TF isolated soak | `breakout_dual_tf_soak` | `breakout_dual_tf_v1` experiment (often down) |
| **9090** | Prometheus | — | Docker compose |
| **3000** | Grafana | — | Docker compose (admin / admin) |

Infinity datasource URLs use `host.docker.internal` from inside the Grafana container.

### HTTP APIs (champion :9101)

| Endpoint | Purpose |
|----------|---------|
| `/metrics` | Prometheus scrape |
| `/api/open_book` | Open positions table |
| `/api/closed_trades` | Closed trade ledger |
| `/api/annotations` | Soak events + regime flips (Grafana annotations) |
| `/api/lookout/watcher` | Signal watcher health |
| `/api/lookout/streams` | Lookout stream index |
| `/api/lookout/signals?limit=50&since_soak=1` | Recent rich signals |
| `/api/lookout/inconsistencies?limit=50` | Inconsistency jsonl tail |

RTHI (:9102): `/metrics`, `/api/opportunities`

## Dashboard matrix

All dashboards provision into the **Paper Soak** Grafana folder unless noted.

### Tier 1 — Daily champion ops (required)

| Dashboard | UID | Port | Role |
|-----------|-----|------|------|
| **Paper Soak Overview** v19 | `paper-soak-overview` | :9101 | **Primary** — health, equity, open book, exits, Wave 1 & Phase F, **decision mining** (edge-valid + paper_rejects), cap hygiene |
| **Champion Lookout & Signal Watcher** | `champion-lookout` | :9101 SoakAPI | Signal/watcher drill-down (linked from overview) |

`Paper Soak Overview` merges the former **Champion Wave 1 Post-Fix** panels (identity, harness path, trail violations, status exit mix). That standalone dashboard was removed in v18.

### Tier 2 — Comparator arm

| Dashboard | UID | Port | Role |
|-----------|-----|------|------|
| **Sacred Soak Overview** | `sacred-soak-overview` | :9101 (`arm=sacred`) | max_volume baseline — **not** a promotion gate |

Do not select `sacred` on the champion overview arm dropdown; use the sacred dashboard.

### Tier 3 — Active parallel soaks (optional)

| Dashboard | UID | Port | Role |
|-----------|-----|------|------|
| **GRC Bear Spot Overview** | `grc-bear-spot-overview` | :9104 | GRC structure research soak |
| **Capacity V2 Paper Soak** | `capacity-v2-soak-overview` | :9103 | Micro 15m capacity experiment (isolated book) |
| **RTHI Witness Overview** | `rthi-witness-overview` | :9102 | Opportunity witness (separate worktree) |

### Tier 4 — Inactive / not in nav

| Dashboard | UID | Port | Notes |
|-----------|-----|------|-------|
| **Breakout Dual-TF Paper Soak** | `breakout-dual-tf-soak-overview` | :9105 | Provisioned; exporter usually down. **Removed from overview nav links.** |

### Navigation (overview header links)

Paper Soak Overview links to: Sacred, Champion Lookout, Capacity V2, GRC Bear Spot, RTHI Witness.

## Environment

| Variable | Default | Purpose |
|----------|---------|---------|
| `METRICS_PORT` | `9101` | Champion HTTP port for `/metrics` |
| `PAPER_STATUS_FILE` | `logs/paper_status/champion_status.json` | Champion snapshot path |
| `METRICS_INCLUDE_SACRED` | `1` | Set `0` to skip sacred arm on :9101 |
| `METRICS_POLL_SECONDS` | `15` | Exporter refresh interval |
| `START_METRICS_EXPORTER` | `1` | Set `0` to skip auto-start from `launch_d1_soak.sh` |

`launch_d1_soak.sh` starts the :9101 exporter unless `START_METRICS_EXPORTER=0`.

RTHI witness (separate worktree):

```bash
./scripts/launch_rthi_exporter.sh      # :9102
./scripts/launch_rthi_witness_soak.sh status
```

## Key metrics (champion :9101)

- `champion_equity`, `champion_drawdown_pct`, `champion_equity_drift_usd`
- `champion_wave1_live`, `champion_harness_execution_path`, `champion_signal_identity_info`, `champion_strategy_preset_info`
- `champion_trailing_config_violations_total`, `champion_exit_mix_canonical_share`
- `champion_open_positions`, `champion_unrealized_pnl`, `champion_realized_pnl`
- `champion_signals_in`, `champion_entries_opened`, `champion_exits_triggered`, `champion_rejections_total`
- `champion_slot_releases`, `champion_cumulative_slot_releases`
- `champion_trades_closed_total{regime,exit_reason,side}` — ledger lifetime exits
- `champion_position_*` per open leg (entry/mark, SL/TP distances, age, hold remaining)
- `champion_signal_watcher_healthy`, `lookout_streams_alive`, `lookout_streams_total`
- `champion_status_age_seconds`, `champion_kill_switch_active`, `champion_loop_errors`

All champion metrics carry `arm` and `config_path` labels where applicable.

## Alerts

`monitoring/alerts.yml` (Prometheus) and `grafana/provisioning/alerting/rules.yml` (Grafana unified) cover exporter down, stale status, kill switch, equity drift, and signal watcher health.

Reload Prometheus rules after edits:

```bash
curl -X POST http://127.0.0.1:9090/-/reload
```

## Regenerating Paper Soak Overview

```bash
python scripts/build_paper_soak_dashboard.py
```

Writes `monitoring/grafana/dashboards/paper_soak_overview.json` (currently v18).

## Stop / restart

```bash
./scripts/launch_metrics_exporter.sh --stop
./scripts/launch_metrics_exporter.sh --restart
cd monitoring && docker compose down
```