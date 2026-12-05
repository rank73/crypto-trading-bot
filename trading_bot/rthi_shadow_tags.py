"""
L1 RTHI shadow co-tags for Champion trades (observe-only).

Does **not** change entries, exits, or sizing. Reads RTHI opportunity jsonl
from a configurable directory and attaches co-occurrence labels around a
Champion open/close timestamp for later A/B slicing.

Default off: enable via config ``rthi_shadow_tags.enabled`` or env ``RTHI_SHADOW_TAGS=1``.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

DEFAULT_WINDOW_MINUTES = 30.0
DEFAULT_OPP_GLOB = "paper_opportunities_*.jsonl"

# Prefer live worktree path; fall back to empty (no tags).
_DEFAULT_OPP_DIRS = (
    Path("../worktrees/opportunity-perception-rthi")
    / "logs"
    / "paper_rich"
    / "champion_rthi_witness",
)


def shadow_tags_enabled(config: Any = None) -> bool:
    env = os.environ.get("RTHI_SHADOW_TAGS", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    if config is None:
        return False
    raw = getattr(config, "RTHI_SHADOW_TAGS", None)
    if raw is None:
        yaml_cfg = getattr(config, "_yaml_config", None) or {}
        block = yaml_cfg.get("rthi_shadow_tags") or {}
        if isinstance(block, dict):
            return bool(block.get("enabled", False))
        return False
    return bool(raw)


def resolve_opportunities_dir(config: Any = None) -> Optional[Path]:
    env = os.environ.get("RTHI_OPPORTUNITIES_DIR", "").strip()
    if env:
        p = Path(env)
        return p if p.is_dir() else None
    if config is not None:
        yaml_cfg = getattr(config, "_yaml_config", None) or {}
        block = yaml_cfg.get("rthi_shadow_tags") or {}
        if isinstance(block, dict) and block.get("opportunities_dir"):
            p = Path(str(block["opportunities_dir"]))
            return p if p.is_dir() else None
    for d in _DEFAULT_OPP_DIRS:
        if d.is_dir():
            return d
    return None


def resolve_window_minutes(config: Any = None) -> float:
    env = os.environ.get("RTHI_SHADOW_WINDOW_MINUTES", "").strip()
    if env:
        try:
            return max(0.0, float(env))
        except ValueError:
            pass
    if config is not None:
        yaml_cfg = getattr(config, "_yaml_config", None) or {}
        block = yaml_cfg.get("rthi_shadow_tags") or {}
        if isinstance(block, dict) and block.get("window_minutes") is not None:
            return max(0.0, float(block["window_minutes"]))
    return DEFAULT_WINDOW_MINUTES


def _parse_ts(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        dt = raw
    else:
        s = str(raw).strip()
        if not s:
            return None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            try:
                import pandas as pd

                ts = pd.Timestamp(s)
                if ts.tzinfo is None:
                    ts = ts.tz_localize("UTC")
                else:
                    ts = ts.tz_convert("UTC")
                return ts.to_pydatetime()
            except Exception:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_opportunity_events(
    opportunities_dir: Path,
    *,
    glob_pat: str = DEFAULT_OPP_GLOB,
) -> List[Dict[str, Any]]:
    """Load all opportunity rows from daily jsonl files (sorted by mtime)."""
    events: List[Dict[str, Any]] = []
    paths = sorted(opportunities_dir.glob(glob_pat))
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec, dict):
                continue
            ts = _parse_ts(rec.get("event_time") or rec.get("timestamp"))
            if ts is None:
                continue
            rec = dict(rec)
            rec["_event_dt"] = ts
            events.append(rec)
    events.sort(key=lambda r: r["_event_dt"])
    return events


def _analog_wr(rec: Dict[str, Any]) -> Optional[float]:
    ha = rec.get("historical_analog") or {}
    if isinstance(ha, dict) and ha.get("analog_win_rate") is not None:
        try:
            return float(ha["analog_win_rate"])
        except (TypeError, ValueError):
            return None
    return None


def _bucket_wr(rec: Dict[str, Any]) -> Optional[float]:
    hb = rec.get("historical_bucket") or {}
    if isinstance(hb, dict) and hb.get("bucket_wr") is not None:
        try:
            return float(hb["bucket_wr"])
        except (TypeError, ValueError):
            return None
    return None


def _meta_edge(rec: Dict[str, Any]) -> Optional[float]:
    if rec.get("meta_edge") is not None:
        try:
            return float(rec["meta_edge"])
        except (TypeError, ValueError):
            return None
    return _analog_wr(rec)


def co_tag_for_timestamp(
    t0: datetime,
    events: Sequence[Dict[str, Any]],
    *,
    window_minutes: float = DEFAULT_WINDOW_MINUTES,
    symbol: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build co-occurrence tag dict for a single timestamp (entry or exit).

    Window is ±window_minutes around t0.
    """
    if t0.tzinfo is None:
        t0 = t0.replace(tzinfo=timezone.utc)
    else:
        t0 = t0.astimezone(timezone.utc)

    half = abs(float(window_minutes)) * 60.0
    types: List[str] = []
    nearest_type: Optional[str] = None
    nearest_min: Optional[float] = None
    max_meta: Optional[float] = None
    max_analog: Optional[float] = None
    max_bucket: Optional[float] = None
    n = 0
    nearest_rec: Optional[Dict[str, Any]] = None

    for rec in events:
        dt = rec.get("_event_dt")
        if not isinstance(dt, datetime):
            continue
        if symbol:
            rs = str(rec.get("symbol") or "").replace("/", "").upper()
            ss = str(symbol).replace("/", "").upper()
            if rs and ss and rs not in ss and ss not in rs:
                # BTCUSDT vs BTC/USDT
                if rs.replace("USDT", "") != ss.replace("USDT", ""):
                    continue
        delta_s = abs((dt - t0).total_seconds())
        if delta_s > half:
            continue
        n += 1
        ot = str(rec.get("opportunity_type") or "unknown")
        types.append(ot)
        mins = delta_s / 60.0
        if nearest_min is None or mins < nearest_min:
            nearest_min = mins
            nearest_type = ot
            nearest_rec = rec
        me = _meta_edge(rec)
        if me is not None and (max_meta is None or me > max_meta):
            max_meta = me
        aw = _analog_wr(rec)
        if aw is not None and (max_analog is None or aw > max_analog):
            max_analog = aw
        bw = _bucket_wr(rec)
        if bw is not None and (max_bucket is None or bw > max_bucket):
            max_bucket = bw

    uniq_types = sorted(set(types))
    return {
        "rthi_co_event": n > 0,
        "rthi_events_in_window": n,
        "rthi_types": uniq_types,
        "rthi_nearest_type": nearest_type,
        "rthi_nearest_minutes": round(nearest_min, 3) if nearest_min is not None else None,
        "rthi_max_meta_edge": max_meta,
        "rthi_max_analog_wr": max_analog,
        "rthi_max_bucket_wr": max_bucket,
        "rthi_window_minutes": float(window_minutes),
        "rthi_nearest_reasons": (nearest_rec or {}).get("reasons"),
        "rthi_nearest_hmm_regime": (nearest_rec or {}).get("hmm_regime"),
        "rthi_nearest_local_regime": (nearest_rec or {}).get("local_regime"),
    }


def build_trade_shadow_record(
    trade: Dict[str, Any],
    *,
    kind: str,
    events: Sequence[Dict[str, Any]],
    window_minutes: float = DEFAULT_WINDOW_MINUTES,
    anchor: str = "entry",
) -> Dict[str, Any]:
    """
    Tag a Champion open/close record.

    ``anchor``: ``entry`` (default), ``exit``, or ``both`` (union window around entry and exit).
    """
    entry_ts = _parse_ts(trade.get("entry_timestamp") or trade.get("timestamp"))
    exit_ts = _parse_ts(
        trade.get("exit_timestamp") or trade.get("closed_at") or trade.get("exit_time")
    )
    symbol = trade.get("symbol")

    if anchor == "exit" and exit_ts is not None:
        tag = co_tag_for_timestamp(
            exit_ts, events, window_minutes=window_minutes, symbol=str(symbol) if symbol else None
        )
        tag_anchor = "exit"
    elif anchor == "both" and entry_ts is not None and exit_ts is not None:
        t_entry = co_tag_for_timestamp(
            entry_ts, events, window_minutes=window_minutes, symbol=str(symbol) if symbol else None
        )
        t_exit = co_tag_for_timestamp(
            exit_ts, events, window_minutes=window_minutes, symbol=str(symbol) if symbol else None
        )
        # Union types; prefer entry for "nearest" if both
        types = sorted(set(t_entry.get("rthi_types") or []) | set(t_exit.get("rthi_types") or []))
        tag = {
            "rthi_co_event": bool(t_entry.get("rthi_co_event") or t_exit.get("rthi_co_event")),
            "rthi_events_in_window": int(t_entry.get("rthi_events_in_window") or 0)
            + int(t_exit.get("rthi_events_in_window") or 0),
            "rthi_types": types,
            "rthi_nearest_type": t_entry.get("rthi_nearest_type") or t_exit.get("rthi_nearest_type"),
            "rthi_nearest_minutes": t_entry.get("rthi_nearest_minutes")
            if t_entry.get("rthi_co_event")
            else t_exit.get("rthi_nearest_minutes"),
            "rthi_max_meta_edge": _max_opt(
                t_entry.get("rthi_max_meta_edge"), t_exit.get("rthi_max_meta_edge")
            ),
            "rthi_max_analog_wr": _max_opt(
                t_entry.get("rthi_max_analog_wr"), t_exit.get("rthi_max_analog_wr")
            ),
            "rthi_max_bucket_wr": _max_opt(
                t_entry.get("rthi_max_bucket_wr"), t_exit.get("rthi_max_bucket_wr")
            ),
            "rthi_window_minutes": float(window_minutes),
            "rthi_entry_co_event": t_entry.get("rthi_co_event"),
            "rthi_exit_co_event": t_exit.get("rthi_co_event"),
        }
        tag_anchor = "both"
    elif entry_ts is not None:
        tag = co_tag_for_timestamp(
            entry_ts, events, window_minutes=window_minutes, symbol=str(symbol) if symbol else None
        )
        tag_anchor = "entry"
    else:
        tag = {
            "rthi_co_event": False,
            "rthi_events_in_window": 0,
            "rthi_types": [],
            "rthi_nearest_type": None,
            "rthi_nearest_minutes": None,
            "rthi_max_meta_edge": None,
            "rthi_max_analog_wr": None,
            "rthi_max_bucket_wr": None,
            "rthi_window_minutes": float(window_minutes),
        }
        tag_anchor = "none"

    rec = {
        "kind": kind,
        "tagged_at": datetime.now(timezone.utc).isoformat(),
        "tag_anchor": tag_anchor,
        "position_id": trade.get("position_id") or trade.get("id"),
        "symbol": trade.get("symbol"),
        "side": trade.get("side"),
        "entry_timestamp": trade.get("entry_timestamp"),
        "exit_timestamp": trade.get("exit_timestamp") or trade.get("closed_at"),
        "exit_reason": trade.get("exit_reason"),
        "regime": trade.get("regime")
        if not isinstance(trade.get("regime"), dict)
        else (trade.get("regime") or {}).get("regime"),
        "confidence": trade.get("confidence"),
        "net_pnl": trade.get("net_pnl", trade.get("pnl")),
        "return_pct": trade.get("return_pct"),
        "hold_hours": trade.get("hold_hours"),
        "strategy": trade.get("strategy"),
        **tag,
    }
    return rec


def _max_opt(a: Any, b: Any) -> Optional[float]:
    vals = []
    for x in (a, b):
        if x is None:
            continue
        try:
            vals.append(float(x))
        except (TypeError, ValueError):
            continue
    return max(vals) if vals else None


def append_shadow_tag(path: Path, record: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")


# Cached events for live hot path (invalidated by mtime of dir)
_EVENTS_CACHE: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}


def get_cached_events(opportunities_dir: Path) -> List[Dict[str, Any]]:
    key = str(opportunities_dir.resolve())
    try:
        mtime = max(
            (p.stat().st_mtime for p in opportunities_dir.glob(DEFAULT_OPP_GLOB)),
            default=0.0,
        )
    except OSError:
        mtime = 0.0
    hit = _EVENTS_CACHE.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    events = load_opportunity_events(opportunities_dir)
    _EVENTS_CACHE[key] = (mtime, events)
    return events


def maybe_tag_trade_live(
    trade: Dict[str, Any],
    *,
    kind: str,
    config: Any = None,
    tags_path: Optional[Path] = None,
    project_root: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """
    If shadow tags enabled, write a co-tag record. Never raises into trading path.
    """
    try:
        if not shadow_tags_enabled(config):
            return None
        opp_dir = resolve_opportunities_dir(config)
        if opp_dir is None:
            logger.debug("[RthiShadow] opportunities dir missing; skip tag")
            return None
        window = resolve_window_minutes(config)
        events = get_cached_events(opp_dir)
        yaml_cfg = getattr(config, "_yaml_config", None) or {} if config else {}
        block = yaml_cfg.get("rthi_shadow_tags") if isinstance(yaml_cfg, dict) else {}
        anchor = "entry"
        if isinstance(block, dict) and block.get("anchor"):
            anchor = str(block["anchor"])
        rec = build_trade_shadow_record(
            trade, kind=kind, events=events, window_minutes=window, anchor=anchor
        )
        if tags_path is None:
            root = project_root or Path(".")
            arm = "champion"
            if config is not None:
                arm = str(
                    getattr(config, "PAPER_SOAK_ARM", None)
                    or (yaml_cfg.get("paper_soak_arm") if isinstance(yaml_cfg, dict) else None)
                    or "champion"
                )
            # normalize champion_* arms
            if arm.startswith("champion") and "rthi" not in arm:
                arm = "champion"
            tags_path = root / "logs" / "paper_status" / "ledger" / f"{arm}_rthi_shadow_tags.jsonl"
        append_shadow_tag(tags_path, rec)
        return rec
    except Exception as exc:
        logger.debug("[RthiShadow] tag failed (non-fatal): %s", exc)
        return None
