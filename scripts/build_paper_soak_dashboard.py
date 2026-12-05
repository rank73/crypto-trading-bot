#!/usr/bin/env python3
"""Generate monitoring/grafana/dashboards/paper_soak_overview.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "monitoring" / "grafana" / "dashboards" / "paper_soak_overview.json"

PROM = {"type": "prometheus", "uid": "Prometheus"}
INFINITY = {"type": "yesoreyeram-infinity-datasource", "uid": "soak-api"}
ARM = '$champion_arm'
API = "http://host.docker.internal:9101"


def prom_stat(
    pid: int,
    title: str,
    expr: str,
    *,
    x: int,
    y: int,
    w: int = 3,
    h: int = 4,
    unit: str | None = None,
    decimals: int | None = None,
    thresholds: list | None = None,
    mappings: list | None = None,
    color_mode: str = "value",
    description: str | None = None,
) -> dict:
    defaults: dict = {}
    if unit:
        defaults["unit"] = unit
    if decimals is not None:
        defaults["decimals"] = decimals
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
    if mappings:
        defaults["mappings"] = mappings
    panel = {
        "id": pid,
        "title": title,
        "type": "stat",
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "datasource": PROM,
        "targets": [{"expr": expr, "refId": "A"}],
        "options": {
            "colorMode": color_mode,
            "graphMode": "none",
            "reduceOptions": {"calcs": ["lastNotNull"]},
        },
        "fieldConfig": {"defaults": defaults, "overrides": []},
    }
    if description:
        panel["description"] = description
    return panel


def prom_ts(
    pid: int,
    title: str,
    targets: list[dict],
    *,
    x: int,
    y: int,
    w: int = 12,
    h: int = 8,
    unit: str | None = None,
    description: str | None = None,
    stacking: str | None = None,
    draw_style: str | None = None,
) -> dict:
    defaults: dict = {}
    if unit:
        defaults["unit"] = unit
    custom: dict = {}
    if stacking:
        custom["stacking"] = {"mode": stacking}
    if draw_style:
        custom["drawStyle"] = draw_style
        custom["fillOpacity"] = 80
    if custom:
        defaults["custom"] = custom
    panel = {
        "id": pid,
        "title": title,
        "type": "timeseries",
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "datasource": PROM,
        "targets": targets,
        "options": {"legend": {"displayMode": "table", "placement": "bottom"}},
        "fieldConfig": {"defaults": defaults, "overrides": []},
    }
    if description:
        panel["description"] = description
    return panel


def row(rid: int, title: str, y: int) -> dict:
    return {
        "type": "row",
        "id": rid,
        "title": title,
        "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
        "collapsed": False,
    }


def text_panel(pid: int, title: str, content: str, y: int, h: int = 3) -> dict:
    return {
        "id": pid,
        "title": title,
        "type": "text",
        "gridPos": {"h": h, "w": 24, "x": 0, "y": y},
        "datasource": {"type": "datasource", "uid": "-- Dashboard --"},
        "options": {"mode": "markdown", "content": content},
    }


def infinity_table(
    pid: int,
    title: str,
    url: str,
    columns: list[dict],
    *,
    y: int,
    h: int = 10,
    w: int = 24,
    overrides: list | None = None,
    description: str | None = None,
) -> dict:
    panel = {
        "id": pid,
        "title": title,
        "type": "table",
        "gridPos": {"h": h, "w": w, "x": 0, "y": y},
        "datasource": INFINITY,
        "options": {"showHeader": True, "cellHeight": "sm"},
        "fieldConfig": {
            "defaults": {"custom": {"align": "auto"}},
            "overrides": overrides or [],
        },
        "targets": [
            {
                "refId": "A",
                "type": "json",
                "source": "url",
                "format": "table",
                "parser": "backend",
                "root_selector": "$",
                "url": url,
                "url_options": {"method": "GET"},
                "columns": columns,
            }
        ],
    }
    if description:
        panel["description"] = description
    return panel


def build() -> dict:
    arm = ARM
    panels: list[dict] = []
    y = 0

    panels.append(row(99, f"At a glance ($champion_arm · :9101)", y))
    y += 1
    yes_no = [
        {
            "type": "value",
            "options": {"0": {"text": "NO", "color": "red"}, "1": {"text": "YES", "color": "green"}},
        }
    ]
    panels.extend(
        [
            prom_stat(
                1,
                "Process",
                f'champion_process_up{{arm=~"{arm}"}}',
                x=0,
                y=y,
                mappings=yes_no,
                color_mode="background",
            ),
            prom_stat(
                2,
                "Status age",
                f'champion_status_age_seconds{{arm=~"{arm}"}}',
                x=3,
                y=y,
                unit="s",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 120},
                    {"color": "red", "value": 300},
                ],
            ),
            prom_stat(3, "Equity", f'champion_equity{{arm=~"{arm}"}}', x=6, y=y, unit="currencyUSD", decimals=2),
            prom_stat(
                4,
                "Unrealized",
                f'champion_unrealized_pnl{{arm=~"{arm}"}}',
                x=9,
                y=y,
                unit="currencyUSD",
                decimals=2,
            ),
            prom_stat(
                5,
                "Open legs",
                f'champion_open_positions{{arm=~"{arm}"}}',
                x=12,
                y=y,
                unit="short",
                decimals=0,
            ),
            prom_stat(
                6,
                "Drawdown",
                f'champion_drawdown_pct{{arm=~"{arm}"}}',
                x=15,
                y=y,
                unit="percent",
                decimals=2,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 5},
                    {"color": "red", "value": 10},
                ],
            ),
            prom_stat(
                40,
                "Watcher",
                f'champion_signal_watcher_healthy{{arm=~"{arm}"}}',
                x=18,
                y=y,
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"text": "UNHEALTHY", "color": "red"},
                            "1": {"text": "HEALTHY", "color": "green"},
                        },
                    }
                ],
                color_mode="background",
                description="PID + jsonl path match. Does not require fresh signals.",
            ),
            prom_stat(
                41,
                "Ledger drift",
                f'champion_ledger_status_drift{{arm=~"{arm}"}}',
                x=21,
                y=y,
                mappings=[
                    {"type": "value", "options": {"0": {"text": "OK"}, "1": {"text": "DRIFT"}}}
                ],
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "red", "value": 1},
                ],
            ),
        ]
    )
    y += 4

    panels.append(row(101, "Equity & risk", y))
    y += 1
    panels.extend(
        [
            prom_ts(
                10,
                "Equity curve",
                [{"expr": f'champion_equity{{arm=~"{arm}"}}', "legendFormat": "{{arm}}", "refId": "A"}],
                x=0,
                y=y,
                w=8,
                unit="currencyUSD",
            ),
            prom_ts(
                11,
                "Drawdown",
                [
                    {
                        "expr": f'champion_drawdown_pct{{arm=~"{arm}"}} / 100',
                        "legendFormat": "{{arm}}",
                        "refId": "A",
                    }
                ],
                x=8,
                y=y,
                w=8,
                unit="percentunit",
            ),
            prom_ts(
                12,
                "Equity drift (USD)",
                [{"expr": f'champion_equity_drift_usd{{arm=~"{arm}"}}', "legendFormat": "{{arm}}", "refId": "A"}],
                x=16,
                y=y,
                w=8,
                unit="currencyUSD",
                description="Harness economic equity vs expected. Non-zero after restarts can be normal until reconcile.",
            ),
        ]
    )
    y += 8

    panels.append(row(104, "Soak gates & safety", y))
    y += 1
    panels.extend(
        [
            prom_stat(
                44,
                "Kill switch",
                f'champion_kill_switch_active{{arm=~"{arm}"}}',
                x=0,
                y=y,
                w=4,
                mappings=[{"type": "value", "options": {"0": {"text": "OFF"}, "1": {"text": "ON"}}}],
                thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}],
            ),
            prom_stat(
                45,
                "Daily loss CB",
                f'champion_daily_loss_triggered{{arm=~"{arm}"}}',
                x=4,
                y=y,
                w=4,
                mappings=[{"type": "value", "options": {"0": {"text": "OK"}, "1": {"text": "TRIPPED"}}}],
                thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}],
            ),
            prom_stat(
                42,
                "Equity drift $",
                f'champion_equity_drift_usd{{arm=~"{arm}"}}',
                x=8,
                y=y,
                w=4,
                unit="currencyUSD",
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 1},
                    {"color": "red", "value": 50},
                ],
            ),
            prom_stat(
                43,
                "Session closes",
                f'champion_session_closed_trades{{arm=~"{arm}"}}',
                x=12,
                y=y,
                w=4,
                unit="short",
                description="Closed trades since current process start (ops_counters).",
            ),
            prom_stat(
                50,
                "Signal fresh",
                f'champion_signal_watcher_signals_recent{{arm=~"{arm}"}}',
                x=16,
                y=y,
                w=4,
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"text": "STALE (>30m)", "color": "orange"},
                            "1": {"text": "RECENT", "color": "green"},
                        },
                    }
                ],
                color_mode="background",
                description="Last jsonl signal within 30 minutes. Stale is normal when book is full.",
            ),
            prom_stat(
                51,
                "Max leg age",
                f'champion_max_open_position_age_hours{{arm=~"{arm}"}}',
                x=20,
                y=y,
                w=4,
                unit="h",
                decimals=1,
            ),
        ]
    )
    y += 4

    panels.extend(
        [
            {
                "id": 46,
                "title": "Exit mix (ledger lifetime)",
                "type": "piechart",
                "gridPos": {"h": 8, "w": 12, "x": 0, "y": y},
                "datasource": PROM,
                "targets": [
                    {
                        "expr": f'sum by (exit_reason) (champion_trades_closed_total{{arm=~"{arm}"}})',
                        "legendFormat": "{{exit_reason}}",
                        "refId": "A",
                    }
                ],
                "options": {"legend": {"displayMode": "table", "placement": "right"}},
            },
            prom_ts(
                47,
                "Exits in last 1h (ledger delta)",
                [
                    {
                        "expr": f'sum by (exit_reason) (delta(champion_trades_closed_jsonl_total{{arm=~"{arm}"}}[1h]))',
                        "legendFormat": "{{exit_reason}}",
                        "refId": "A",
                    }
                ],
                x=12,
                y=y,
                w=12,
                draw_style="bars",
                stacking="normal",
                description="delta() on jsonl close counter — activity in rolling 1h window.",
            ),
        ]
    )
    y += 8

    panels.append(
        text_panel(
            48,
            "Exit mix notes",
            "**Ledger lifetime** (pie) vs **last 1h delta** (bars). Post-trailing-fix soak: trailing_stop should stay <10% in active windows. "
            "Red flag: trailing >50% in 24h. Session counters reset on harness restart; cumulative ops/jsonl do not.",
            y,
            h=2,
        )
    )
    y += 2

    panels.append(row(100, "Signals & funnel", y))
    y += 1
    panels.extend(
        [
            prom_stat(
                60,
                "Last signal age",
                (
                    f'((champion_signal_watcher_last_signal_age_seconds{{arm=~"{arm}"}} >= 0)'
                    f' * champion_signal_watcher_last_signal_age_seconds{{arm=~"{arm}"}} / 60)'
                    f' + ((champion_signal_watcher_last_signal_age_seconds{{arm=~"{arm}"}} < 0) * -1)'
                ),
                x=0,
                y=y,
                w=4,
                unit="m",
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "-1": {"text": "No signal today", "color": "orange"},
                        },
                    }
                ],
                color_mode="value",
                description="Minutes since last line in today's paper_signals jsonl. -1 sentinel → no signal today.",
            ),
            prom_stat(
                61,
                "Last confidence",
                f'champion_last_signal_confidence{{arm=~"{arm}"}}',
                x=4,
                y=y,
                w=4,
                unit="percentunit",
                decimals=2,
            ),
            prom_stat(
                62,
                "Signals (jsonl)",
                f'champion_signals_jsonl_total{{arm=~"{arm}"}}',
                x=8,
                y=y,
                w=4,
                unit="short",
                decimals=0,
                description="Cumulative lines in arm-specific paper_signals_*.jsonl files.",
            ),
            prom_stat(
                63,
                "Cumulative entries",
                f'champion_cumulative_entries_opened{{arm=~"{arm}"}}',
                x=12,
                y=y,
                w=4,
                unit="short",
                description="Persisted ops_counters since soak cumulative start.",
            ),
            prom_stat(
                64,
                "Session signals",
                f'champion_session_signals_in{{arm=~"{arm}"}}',
                x=16,
                y=y,
                w=4,
                unit="short",
                description="Signals since current process start. Resets on restart.",
            ),
            {
                "id": 65,
                "title": "Active regime",
                "type": "stat",
                "gridPos": {"h": 4, "w": 4, "x": 20, "y": y},
                "datasource": PROM,
                "description": "Current HMM selector regime.",
                "targets": [
                    {
                        "expr": f'champion_selector_last_regime{{arm=~"{arm}"}} == 1',
                        "legendFormat": "{{regime}}",
                        "refId": "A",
                    }
                ],
                "options": {
                    "colorMode": "none",
                    "graphMode": "none",
                    "textMode": "name",
                    "reduceOptions": {"calcs": ["lastNotNull"]},
                },
                "fieldConfig": {"defaults": {}, "overrides": []},
            },
        ]
    )
    y += 4

    panels.append(
        infinity_table(
            66,
            "Recent signals (since soak start)",
            f"{API}/api/lookout/signals?limit=50&since_soak=1",
            [
                {"selector": "event_time", "text": "Time", "type": "string"},
                {"selector": "side", "text": "Side", "type": "string"},
                {"selector": "symbol", "text": "Symbol", "type": "string"},
                {"selector": "price", "text": "Price", "type": "number"},
                {"selector": "confidence", "text": "Conf", "type": "number"},
                {"selector": "regime", "text": "Regime", "type": "string"},
                {"selector": "strategy", "text": "Strategy", "type": "string"},
                {"selector": "stop_loss", "text": "SL", "type": "number"},
                {"selector": "take_profit", "text": "TP", "type": "number"},
            ],
            y=y,
            h=8,
            w=24,
            overrides=[
                {
                    "matcher": {"id": "byName", "options": "price"},
                    "properties": [{"id": "unit", "value": "currencyUSD"}],
                },
                {
                    "matcher": {"id": "byName", "options": "confidence"},
                    "properties": [{"id": "unit", "value": "percentunit"}],
                },
            ],
            description="Human-readable signal log from jsonl tail. Authoritative for last signal details.",
        )
    )
    y += 8

    panels.extend(
        [
            prom_ts(
                70,
                "Funnel — this process (resets on restart)",
                [
                    {
                        "expr": f'champion_session_signals_in{{arm=~"{arm}"}}',
                        "legendFormat": "session signals",
                        "refId": "A",
                    },
                    {
                        "expr": f'champion_entries_opened{{arm=~"{arm}"}}',
                        "legendFormat": "entries opened",
                        "refId": "B",
                    },
                    {
                        "expr": f'champion_exits_triggered{{arm=~"{arm}"}}',
                        "legendFormat": "exits triggered",
                        "refId": "C",
                    },
                    {
                        "expr": f'champion_rejections_total{{arm=~"{arm}"}}',
                        "legendFormat": "rejections",
                        "refId": "D",
                    },
                ],
                x=0,
                y=y,
                w=12,
            ),
            prom_ts(
                71,
                "Funnel — cumulative (ops_counters)",
                [
                    {
                        "expr": f'champion_cumulative_signals_in{{arm=~"{arm}"}}',
                        "legendFormat": "signals",
                        "refId": "A",
                    },
                    {
                        "expr": f'champion_cumulative_entries_opened{{arm=~"{arm}"}}',
                        "legendFormat": "entries",
                        "refId": "B",
                    },
                    {
                        "expr": f'champion_cumulative_exits_triggered{{arm=~"{arm}"}}',
                        "legendFormat": "exits",
                        "refId": "C",
                    },
                    {
                        "expr": f'champion_cumulative_rejections_total{{arm=~"{arm}"}}',
                        "legendFormat": "rejections",
                        "refId": "D",
                    },
                ],
                x=12,
                y=y,
                w=12,
            ),
        ]
    )
    y += 8

    panels.append(
        prom_ts(
            72,
            "Rejections by reason (session)",
            [
                {"expr": f'champion_rejections_duplicate_side{{arm=~"{arm}"}}', "legendFormat": "dup_side", "refId": "A"},
                {"expr": f'champion_rejections_max_concurrent{{arm=~"{arm}"}}', "legendFormat": "max_conc", "refId": "B"},
                {"expr": f'champion_rejections_low_confidence{{arm=~"{arm}"}}', "legendFormat": "low_conf", "refId": "C"},
                {"expr": f'champion_rejections_risk{{arm=~"{arm}"}}', "legendFormat": "risk", "refId": "D"},
                {"expr": f'champion_rejections_other{{arm=~"{arm}"}}', "legendFormat": "other", "refId": "E"},
            ],
            x=0,
            y=y,
            w=24,
            draw_style="bars",
            stacking="normal",
        )
    )
    y += 8

    panels.append(row(102, "Positions & hold clock", y))
    y += 1
    panels.extend(
        [
            prom_ts(
                80,
                "Open count & max age (hours)",
                [
                    {"expr": f'champion_open_positions{{arm=~"{arm}"}}', "legendFormat": "open count", "refId": "A"},
                    {
                        "expr": f'champion_max_open_position_age_hours{{arm=~"{arm}"}}',
                        "legendFormat": "max age h",
                        "refId": "B",
                    },
                ],
                x=0,
                y=y,
                w=12,
                unit="h",
            ),
            prom_ts(
                81,
                "Hold remaining per leg",
                [
                    {
                        "expr": f'champion_position_hold_remaining_hours{{arm=~"{arm}"}}',
                        "legendFormat": "{{position_id}}",
                        "refId": "A",
                    }
                ],
                x=12,
                y=y,
                w=12,
                unit="h",
            ),
        ]
    )
    y += 8

    panels.append(row(103, "Trades & PnL", y))
    y += 1
    panels.extend(
        [
            prom_ts(
                90,
                "Ledger vs session (opens/closes)",
                [
                    {
                        "expr": f'champion_positions_opened_jsonl_total{{arm=~"{arm}"}}',
                        "legendFormat": "opens ledger (all-time)",
                        "refId": "A",
                    },
                    {
                        "expr": f'champion_trades_closed_jsonl_total{{arm=~"{arm}"}}',
                        "legendFormat": "closes ledger (all-time)",
                        "refId": "B",
                    },
                    {
                        "expr": f'champion_session_closed_trades{{arm=~"{arm}"}}',
                        "legendFormat": "closes session",
                        "refId": "C",
                    },
                ],
                x=0,
                y=y,
                w=12,
                description="Ledger jsonl counts every open/close event. Session closes = current PID only.",
            ),
            prom_ts(
                91,
                "PnL & funding",
                [
                    {"expr": f'champion_realized_pnl{{arm=~"{arm}"}}', "legendFormat": "realized (status)", "refId": "A"},
                    {
                        "expr": f'sum(champion_position_unrealized_pnl{{arm=~"{arm}"}})',
                        "legendFormat": "unrealized (open legs)",
                        "refId": "B",
                    },
                    {
                        "expr": f'champion_trades_realized_pnl_jsonl_total{{arm=~"{arm}"}}',
                        "legendFormat": "realized (ledger)",
                        "refId": "C",
                    },
                    {
                        "expr": f'champion_funding_paid_cumulative{{arm=~"{arm}"}}',
                        "legendFormat": "funding cumulative",
                        "refId": "D",
                    },
                ],
                x=12,
                y=y,
                w=12,
                unit="currencyUSD",
            ),
        ]
    )
    y += 8

    panels.append(row(105, "Open book", y))
    y += 1
    panels.append(
        infinity_table(
            20,
            "Open positions",
            f"{API}/api/open_book",
            [
                {"selector": "position_id", "text": "Position", "type": "string"},
                {"selector": "symbol", "text": "Symbol", "type": "string"},
                {"selector": "side", "text": "Side", "type": "string"},
                {"selector": "regime", "text": "Regime", "type": "string"},
                {"selector": "strategy", "text": "Strategy", "type": "string"},
                {"selector": "entry_timestamp", "text": "Entry Time", "type": "string"},
                {"selector": "entry_price", "text": "Entry", "type": "number"},
                {"selector": "mark_price", "text": "Mark", "type": "number"},
                {"selector": "stop_loss", "text": "SL", "type": "number"},
                {"selector": "take_profit", "text": "TP", "type": "number"},
                {"selector": "notional", "text": "Notional", "type": "number"},
                {"selector": "unrealized_pnl", "text": "Unrealized", "type": "number"},
                {"selector": "confidence", "text": "Conf", "type": "number"},
                {"selector": "age_hours", "text": "Age (h)", "type": "number"},
                {"selector": "hold_left_hours", "text": "Hold Left (h)", "type": "number"},
                {"selector": "sl_dist_pct", "text": "SL Dist %", "type": "number"},
                {"selector": "tp_dist_pct", "text": "TP Dist %", "type": "number"},
                {"selector": "nearest_exit", "text": "Next Exit", "type": "string"},
                {"selector": "nearest_exit_pct", "text": "Next Exit %", "type": "number"},
            ],
            y=y,
            h=10,
            overrides=[
                {
                    "matcher": {"id": "byRegexp", "options": "/entry_price|mark_price|stop_loss|take_profit|notional|unrealized/"},
                    "properties": [{"id": "unit", "value": "currencyUSD"}],
                },
                {
                    "matcher": {"id": "byName", "options": "strategy"},
                    "properties": [{"id": "custom.width", "value": 280}],
                },
            ],
            description="Primary human view. TP/SL frozen at entry. Strategy + entry time from ledger.",
        )
    )
    y += 10

    panels.append(
        prom_ts(
            21,
            "Price ladder (open legs)",
            [
                {"expr": f'last_over_time(champion_position_entry_price{{arm=~"{arm}"}}[5m])', "legendFormat": "{{position_id}} entry", "refId": "A"},
                {"expr": f'last_over_time(champion_position_mark_price{{arm=~"{arm}"}}[5m])', "legendFormat": "{{position_id}} mark", "refId": "B"},
                {"expr": f'last_over_time(champion_position_stop_loss{{arm=~"{arm}"}}[5m])', "legendFormat": "{{position_id}} SL", "refId": "C"},
                {"expr": f'last_over_time(champion_position_take_profit{{arm=~"{arm}"}}[5m])', "legendFormat": "{{position_id}} TP", "refId": "D"},
            ],
            x=0,
            y=y,
            w=12,
            unit="currencyUSD",
            description="last_over_time[5m] drops closed legs so stale lines do not linger.",
        )
    )

    for i, (pid, title, expr, vmax) in enumerate(
        [
            (22, "Cushion to stop (%)", f'last_over_time(champion_position_sl_distance_pct{{arm=~"{arm}"}}[5m])', 8),
            (24, "Distance to TP (%)", f'last_over_time(champion_position_tp_distance_pct{{arm=~"{arm}"}}[5m])', 15),
            (25, "Nearest exit (%)", f'last_over_time(champion_position_nearest_exit_distance_pct{{arm=~"{arm}"}}[5m])', 15),
        ]
    ):
        panels.append(
            {
                "id": pid,
                "title": title,
                "type": "bargauge",
                "gridPos": {"h": 8, "w": 4, "x": 12 + i * 4, "y": y},
                "datasource": PROM,
                "targets": [{"expr": expr, "legendFormat": "{{position_id}}", "refId": "A"}],
                "options": {
                    "displayMode": "gradient",
                    "orientation": "horizontal",
                    "reduceOptions": {"calcs": ["lastNotNull"]},
                    "showUnfilled": True,
                },
                "fieldConfig": {
                    "defaults": {"unit": "percent", "min": 0, "max": vmax},
                    "overrides": [],
                },
            }
        )
    y += 8

    panels.append(
        infinity_table(
            23,
            "Closed trade history",
            f"{API}/api/closed_trades?limit=100",
            [
                {"selector": "position_id", "text": "Position", "type": "string"},
                {"selector": "regime", "text": "Regime", "type": "string"},
                {"selector": "strategy", "text": "Strategy", "type": "string"},
                {"selector": "exit_reason", "text": "Exit", "type": "string"},
                {"selector": "entry_timestamp", "text": "Entry", "type": "string"},
                {"selector": "closed_at", "text": "Closed", "type": "string"},
                {"selector": "entry_price", "text": "Entry $", "type": "number"},
                {"selector": "exit_price", "text": "Exit $", "type": "number"},
                {"selector": "pnl", "text": "Net PnL", "type": "number"},
                {"selector": "return_pct", "text": "Return %", "type": "number"},
                {"selector": "hold_hours", "text": "Hold (h)", "type": "number"},
            ],
            y=y,
            h=8,
            overrides=[
                {
                    "matcher": {"id": "byRegexp", "options": "/entry_price|exit_price|pnl/"},
                    "properties": [{"id": "unit", "value": "currencyUSD"}],
                },
                {
                    "matcher": {"id": "byName", "options": "return_pct"},
                    "properties": [{"id": "unit", "value": "percent"}],
                },
            ],
        )
    )
    y += 8

    panels.append(row(107, "Wave 1 & Phase F gates", y))
    y += 1
    panels.extend(
        [
            prom_stat(
                52,
                "Edge-valid exit share",
                f'max(champion_exit_edge_valid_share{{arm=~"{arm}"}} or champion_exit_mix_canonical_share{{arm=~"{arm}"}})',
                x=0,
                y=y,
                w=6,
                unit="percentunit",
                decimals=2,
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.2},
                    {"color": "green", "value": 0.5},
                ],
                description=(
                    "Decision mining: fraction of closes that are edge-valid only "
                    "(take_profit + stop_loss + max_hold). Do NOT treat all-time PnL as edge. "
                    "Low values mean ops contamination (trail/purge/slot/manual/void)."
                ),
            ),
            prom_stat(
                53,
                "Attempt → open %",
                f'champion_attempt_to_open_pct{{arm=~"{arm}"}}',
                x=6,
                y=y,
                w=6,
                unit="percent",
                decimals=1,
                description="Session funnel: entries opened / signals attempted.",
            ),
            prom_stat(
                54,
                "Deployed entry notional",
                f'champion_deployed_entry_notional{{arm=~"{arm}"}}',
                x=12,
                y=y,
                w=6,
                unit="currencyUSD",
                decimals=2,
                description="Sum of entry notionals for currently open legs.",
            ),
            prom_stat(
                55,
                "Connector errors",
                f'champion_connector_errors{{arm=~"{arm}"}}',
                x=18,
                y=y,
                w=6,
                unit="short",
                decimals=0,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "red", "value": 1},
                ],
                description="Session connector errors — any non-zero value is a red flag.",
            ),
        ]
    )
    y += 4

    panels.append(row(108, "Wave 1 identity & exit governance (status snapshot)", y))
    y += 1
    panels.extend(
        [
            prom_stat(
                76,
                "Wave 1 live",
                f'max(champion_wave1_live{{arm=~"{arm}"}})',
                x=0,
                y=y,
                w=4,
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"text": "NOT LIVE", "color": "red"},
                            "1": {"text": "WAVE1 LIVE", "color": "green"},
                        },
                    }
                ],
                color_mode="background",
            ),
            prom_stat(
                77,
                "Harness path",
                f'max(champion_harness_execution_path{{arm=~"{arm}"}})',
                x=4,
                y=y,
                w=4,
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"text": "OFF", "color": "orange"},
                            "1": {"text": "ON", "color": "green"},
                        },
                    }
                ],
                color_mode="background",
            ),
            prom_stat(
                79,
                "Trailing exits (all-time ledger)",
                f'max(champion_exit_trailing_stop_count{{arm=~"{arm}"}})',
                x=8,
                y=y,
                w=4,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "red", "value": 1},
                ],
                color_mode="background",
            ),
            prom_stat(
                78,
                "Trail-off violations (events)",
                f'max(champion_trailing_config_violations_total{{arm=~"{arm}"}})',
                x=12,
                y=y,
                w=4,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "red", "value": 1},
                ],
                color_mode="background",
                description="soak_events type=trailing_config_violation — should stay 0 with trail disabled.",
            ),
            {
                "id": 80,
                "title": "signal_identity",
                "type": "stat",
                "gridPos": {"h": 4, "w": 4, "x": 16, "y": y},
                "datasource": PROM,
                "targets": [
                    {
                        "expr": f'champion_signal_identity_info{{arm=~"{arm}"}} == 1',
                        "legendFormat": "{{signal_identity}}",
                        "refId": "A",
                    }
                ],
                "options": {
                    "colorMode": "value",
                    "graphMode": "none",
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False},
                    "textMode": "name",
                },
                "fieldConfig": {"defaults": {}, "overrides": []},
            },
            {
                "id": 81,
                "title": "strategy_preset",
                "type": "stat",
                "gridPos": {"h": 4, "w": 4, "x": 20, "y": y},
                "datasource": PROM,
                "targets": [
                    {
                        "expr": f'champion_strategy_preset_info{{arm=~"{arm}"}} == 1',
                        "legendFormat": "{{strategy_preset}}",
                        "refId": "A",
                    }
                ],
                "options": {
                    "colorMode": "value",
                    "graphMode": "none",
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False},
                    "textMode": "name",
                },
                "fieldConfig": {"defaults": {}, "overrides": []},
            },
        ]
    )
    y += 4
    panels.extend(
        [
            prom_ts(
                82,
                "Exit reason counts (gauge from status)",
                [
                    {
                        "expr": f'champion_exit_reason_count{{arm=~"{arm}"}}',
                        "legendFormat": "{{exit_reason}}",
                        "refId": "A",
                    }
                ],
                x=0,
                y=y,
                w=16,
                draw_style="bars",
                stacking="normal",
            ),
            {
                "id": 83,
                "title": "Exit mix bar",
                "type": "bargauge",
                "gridPos": {"h": 8, "w": 8, "x": 16, "y": y},
                "datasource": PROM,
                "targets": [
                    {"expr": f'max(champion_exit_stop_loss_count{{arm=~"{arm}"}})', "legendFormat": "stop_loss", "refId": "A"},
                    {"expr": f'max(champion_exit_take_profit_count{{arm=~"{arm}"}})', "legendFormat": "take_profit", "refId": "B"},
                    {"expr": f'max(champion_exit_max_hold_count{{arm=~"{arm}"}})', "legendFormat": "max_hold", "refId": "C"},
                    {"expr": f'max(champion_exit_trailing_stop_count{{arm=~"{arm}"}})', "legendFormat": "trailing_stop", "refId": "D"},
                    {"expr": f'max(champion_exit_purge_count{{arm=~"{arm}"}})', "legendFormat": "purge", "refId": "E"},
                ],
                "options": {
                    "displayMode": "lcd",
                    "orientation": "horizontal",
                    "reduceOptions": {"calcs": ["lastNotNull"]},
                    "showUnfilled": True,
                },
                "fieldConfig": {"defaults": {"unit": "short"}, "overrides": []},
            },
        ]
    )
    y += 8

    panels.append(row(106, "Cap hygiene", y))
    y += 1
    panels.extend(
        [
            prom_stat(
                30,
                "Slot releases (session)",
                f'champion_slot_releases{{arm=~"{arm}"}}',
                x=0,
                y=y,
                w=6,
                description="Session counter — resets on restart.",
            ),
            prom_stat(
                31,
                "Slot releases (cumulative)",
                f'champion_cumulative_slot_releases{{arm=~"{arm}"}}',
                x=6,
                y=y,
                w=6,
            ),
            prom_stat(
                29,
                "Last cap block ATR %",
                f'champion_last_cap_block_atr_pct{{arm=~"{arm}"}}',
                x=12,
                y=y,
                w=6,
                unit="percent",
            ),
            prom_stat(
                26,
                "Break-even move",
                f'champion_break_even_move_pct{{arm=~"{arm}"}}',
                x=18,
                y=y,
                w=6,
                unit="percent",
            ),
        ]
    )
    y += 4

    panels.append(
        prom_ts(
            28,
            "Entry rejections by reason (session metrics)",
            [
                {
                    "expr": f'champion_rejections_by_reason{{arm=~"{arm}"}}',
                    "legendFormat": "{{reason}}",
                    "refId": "A",
                }
            ],
            x=0,
            y=y,
            w=24,
            draw_style="bars",
            stacking="normal",
        )
    )
    y += 8

    # --- Decision mining / measurement (P1–P5 follow-through) ---
    panels.append(row(109, "Decision mining & measurement", y))
    y += 1
    panels.extend(
        [
            prom_stat(
                80,
                "Edge-valid closes (n)",
                f'max(champion_exit_edge_valid_count{{arm=~"{arm}"}})',
                x=0,
                y=y,
                w=4,
                unit="short",
                decimals=0,
                description="Count of take_profit + stop_loss + max_hold only (not trail/purge/slot/manual).",
            ),
            prom_stat(
                81,
                "Take profit (n)",
                f'max(champion_exit_take_profit_count{{arm=~"{arm}"}})',
                x=4,
                y=y,
                w=4,
                unit="short",
                decimals=0,
            ),
            prom_stat(
                82,
                "Stop loss (n)",
                f'max(champion_exit_stop_loss_count{{arm=~"{arm}"}})',
                x=8,
                y=y,
                w=4,
                unit="short",
                decimals=0,
            ),
            prom_stat(
                83,
                "Trail exits (contam)",
                f'max(champion_exit_trailing_stop_count{{arm=~"{arm}"}})',
                x=12,
                y=y,
                w=4,
                unit="short",
                decimals=0,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "orange", "value": 1},
                    {"color": "red", "value": 5},
                ],
                description="Lifetime trail exits are contamination while trail config is OFF.",
            ),
            prom_stat(
                84,
                "Purge exits (contam)",
                f'max(champion_exit_purge_count{{arm=~"{arm}"}})',
                x=16,
                y=y,
                w=4,
                unit="short",
                decimals=0,
            ),
            prom_stat(
                85,
                "Paper rejects today",
                f'max(champion_paper_rejects_lines_today{{arm=~"{arm}"}})',
                x=20,
                y=y,
                w=4,
                unit="short",
                decimals=0,
                description=(
                    "Lines in today's paper_rejects_YYYYMMDD.jsonl "
                    "(structured measurement stream). 0 until first reject after enable/restart."
                ),
            ),
        ]
    )
    y += 4
    panels.extend(
        [
            prom_stat(
                86,
                "Rejects total (jsonl)",
                f'max(champion_paper_rejects_lines_total{{arm=~"{arm}"}})',
                x=0,
                y=y,
                w=6,
                unit="short",
                decimals=0,
            ),
            prom_stat(
                87,
                "Rejects file age",
                f'max(champion_paper_rejects_file_age_seconds{{arm=~"{arm}"}})',
                x=6,
                y=y,
                w=6,
                unit="s",
                decimals=0,
                thresholds=[
                    {"color": "green", "value": None},
                    {"color": "yellow", "value": 86400},
                    {"color": "orange", "value": 259200},
                ],
                description=(
                    "Age of newest paper_rejects_*.jsonl mtime. "
                    "-1 means no file yet (normal until first reject)."
                ),
            ),
            prom_stat(
                88,
                "Reject stream present",
                f'max(champion_paper_rejects_enabled{{arm=~"{arm}"}})',
                x=12,
                y=y,
                w=6,
                mappings=[
                    {
                        "type": "value",
                        "options": {
                            "0": {"text": "NO FILES", "color": "orange"},
                            "1": {"text": "FILES SEEN", "color": "green"},
                        },
                    }
                ],
                color_mode="background",
                description="1 once any paper_rejects_*.jsonl exists for this arm.",
            ),
            prom_stat(
                89,
                "Edge-valid share",
                f'max(champion_exit_edge_valid_share{{arm=~"{arm}"}})',
                x=18,
                y=y,
                w=6,
                unit="percentunit",
                decimals=2,
                thresholds=[
                    {"color": "red", "value": None},
                    {"color": "yellow", "value": 0.15},
                    {"color": "green", "value": 0.4},
                ],
            ),
        ]
    )
    y += 4
    panels.append(
        prom_ts(
            90,
            "Structured paper_rejects by reason (today file)",
            [
                {
                    "expr": f'champion_paper_rejects_by_reason{{arm=~"{arm}"}}',
                    "legendFormat": "{{reason}}",
                    "refId": "A",
                }
            ],
            x=0,
            y=y,
            w=24,
            draw_style="bars",
            stacking="normal",
        )
    )
    y += 8

    panels.append(
        text_panel(
            75,
            "Operator guide",
            "### Reading this dashboard\n"
            "- **At a glance**: Is the soak process alive and status fresh (<120s)?\n"
            "- **Wave 1 & Phase F**: `champion_wave1_live`, harness path, trail-off violations, "
            "signal_identity / strategy_preset — governance checks post-fix.\n"
            "- **Decision mining**: Edge-valid share/count = TP+SL+max_hold only. "
            "Paper rejects = structured jsonl (measurement). Artifacts on disk: "
            "`logs/champion_decision_mining/` (P1–P5 scoreboards). "
            "Do not claim edge from trail/purge/manual/void/slot_release.\n"
            "- **Signal fresh STALE**: Normal when 4 legs are open and filters block duplicates — check Recent signals table.\n"
            "- **Session vs cumulative**: Left funnel resets on harness restart; right funnel (ops_counters) persists.\n"
            "- **Open book**: Authoritative for TP/SL geometry (frozen at entry). Prometheus bargauges mirror the same legs.\n"
            "- **Sacred arm**: Use [Sacred Soak Overview](/d/sacred-soak-overview/sacred-soak-overview) — do not select `sacred` here.\n"
            "- **Signal detail**: [Champion Lookout](/d/champion-lookout/champion-lookout) for watcher paths and inconsistencies.",
            y,
            h=6,
        )
    )

    return {
        "annotations": {
            "list": [
                {
                    "builtIn": 1,
                    "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                    "enable": True,
                    "hide": True,
                    "name": "Annotations & Alerts",
                    "type": "dashboard",
                },
                {
                    "datasource": INFINITY,
                    "enable": True,
                    "hide": False,
                    "iconColor": "rgba(255, 96, 96, 1)",
                    "name": "Soak Events & Regime Flips",
                    "target": {
                        "columns": [
                            {"selector": "time", "text": "time", "type": "timestamp"},
                            {"selector": "title", "text": "title", "type": "string"},
                            {"selector": "text", "text": "text", "type": "string"},
                            {"selector": "tags", "text": "tags", "type": "string"},
                        ],
                        "format": "table",
                        "parser": "backend",
                        "refId": "anno",
                        "source": "url",
                        "type": "json",
                        "url": f"{API}/api/annotations?from=${{__from}}&to=${{__to}}",
                        "url_options": {"method": "GET"},
                    },
                },
            ]
        },
        "editable": True,
        "fiscalYearStartMonth": 0,
        "graphTooltip": 1,
        "id": None,
        "links": [
            {"title": "Sacred Soak Overview", "type": "link", "url": "/d/sacred-soak-overview/sacred-soak-overview"},
            {"title": "Champion Lookout", "type": "link", "url": "/d/champion-lookout/champion-lookout"},
            {"title": "Capacity V2 Soak", "type": "link", "url": "/d/capacity-v2-soak-overview/capacity-v2-soak-overview"},
            {"title": "GRC Bear Spot Soak", "type": "link", "url": "/d/grc-bear-spot-overview/grc-bear-spot-paper-soak"},
            {"title": "RTHI Witness", "type": "link", "url": "/d/rthi-witness-overview/rthi-witness-overview"},
        ],
        "panels": panels,
        "refresh": "30s",
        "schemaVersion": 39,
        "description": (
            "Champion paper soak — sole live economic SOT (:9101). "
            "Includes Wave 1 identity, Phase F gates, decision-mining edge-valid metrics, "
            "paper_rejects measurement, cap hygiene, open book, and ledger exits."
        ),
        "tags": ["paper-soak", "champion", "wave1", "decision-mining"],
        "templating": {
            "list": [
                {
                    "current": {
                        "selected": True,
                        "text": "champion_bc72h_progress_dynamic",
                        "value": "champion_bc72h_progress_dynamic",
                    },
                    "datasource": PROM,
                    "definition": 'label_values(champion_equity{arm!~"sacred|sacred.*"}, arm)',
                    "hide": 0,
                    "includeAll": False,
                    "label": "Champion arm",
                    "name": "champion_arm",
                    "query": {
                        "query": 'label_values(champion_equity{arm!~"sacred|sacred.*"}, arm)',
                        "refId": "A",
                    },
                    "refresh": 1,
                    "sort": 1,
                    "type": "query",
                }
            ]
        },
        "time": {"from": "now-24h", "to": "now"},
        "timezone": "browser",
        "title": "Paper Soak Overview",
        "uid": "paper-soak-overview",
        "version": 19,
    }


def main() -> None:
    payload = build()
    OUT.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote {OUT} ({len(payload['panels'])} panels)")


if __name__ == "__main__":
    main()