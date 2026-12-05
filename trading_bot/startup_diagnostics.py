"""
Startup diagnostics — process context and transparent boot banner.

Infrastructure only: never touches signals, sizing, or risk parameters.
Emits a single greppable block so operators can answer:
  which binary, which git SHA, which config, which mode, which PID.
"""

from __future__ import annotations

import logging
import os
import platform
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

STARTUP_DIAGNOSTICS_VERSION = "1.0.0"


def _run_git(args: list[str], cwd: Optional[Path] = None) -> Optional[str]:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if result.returncode != 0:
            return None
        out = (result.stdout or "").strip()
        return out or None
    except Exception:
        return None


def collect_process_context(
    *,
    project_root: Optional[Path] = None,
    config_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Collect host/process/git identity for audit logs (never raises)."""
    root = project_root or Path.cwd()
    try:
        root = root.resolve()
    except Exception:
        pass

    git_sha = _run_git(["rev-parse", "HEAD"], cwd=root)
    git_short = _run_git(["rev-parse", "--short", "HEAD"], cwd=root)
    git_branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=root)
    git_dirty = _run_git(["status", "--porcelain"], cwd=root)
    dirty = bool(git_dirty) if git_dirty is not None else None

    ctx: Dict[str, Any] = {
        "startup_diagnostics_version": STARTUP_DIAGNOSTICS_VERSION,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "pid": os.getpid(),
        "ppid": os.getppid() if hasattr(os, "getppid") else None,
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "cwd": str(Path.cwd()),
        "project_root": str(root),
        "argv": list(sys.argv),
        "config_path": config_path,
        "user": os.environ.get("USER") or os.environ.get("USERNAME"),
        "git_sha": git_sha,
        "git_sha_short": git_short,
        "git_branch": git_branch,
        "git_dirty": dirty,
        "paper_soak_arm_env": os.environ.get("PAPER_SOAK_ARM"),
        "live_richer_approved": os.environ.get("LIVE_RICHER_APPROVED", "").lower()
        in ("1", "true", "yes"),
    }
    return ctx


def format_startup_banner(
    ctx: Dict[str, Any],
    *,
    mode: Optional[str] = None,
    extra_lines: Optional[list[str]] = None,
) -> str:
    """Human-readable banner for logs and stdout."""
    lines = [
        "=" * 72,
        "[STARTUP DIAGNOSTICS] process / environment identity",
        f"  diagnostics_version: {ctx.get('startup_diagnostics_version')}",
        f"  timestamp_utc: {ctx.get('timestamp_utc')}",
        f"  pid: {ctx.get('pid')}  ppid: {ctx.get('ppid')}",
        f"  hostname: {ctx.get('hostname')}  user: {ctx.get('user')}",
        f"  platform: {ctx.get('platform')}",
        f"  python: {ctx.get('python_version')}  exe: {ctx.get('python_executable')}",
        f"  cwd: {ctx.get('cwd')}",
        f"  project_root: {ctx.get('project_root')}",
        f"  git: {ctx.get('git_branch')}@{ctx.get('git_sha_short')} "
        f"dirty={ctx.get('git_dirty')}  full={ctx.get('git_sha')}",
        f"  config_path: {ctx.get('config_path')}",
        f"  mode: {mode}",
        f"  argv: {ctx.get('argv')}",
        f"  PAPER_SOAK_ARM: {ctx.get('paper_soak_arm_env')}",
        f"  LIVE_RICHER_APPROVED: {ctx.get('live_richer_approved')}",
    ]
    if extra_lines:
        lines.extend(f"  {line}" for line in extra_lines)
    lines.append("=" * 72)
    return "\n".join(lines)


def log_startup_diagnostics(
    *,
    config_path: Optional[str] = None,
    mode: Optional[str] = None,
    project_root: Optional[Path] = None,
    log: Optional[logging.Logger] = None,
    also_print: bool = True,
    extra_lines: Optional[list[str]] = None,
) -> Dict[str, Any]:
    """
    Emit process identity banner. Safe for any entrypoint (main, harness, soak).

    Returns the context dict for optional structured JSONL attachment.
    """
    log = log or logger
    ctx = collect_process_context(
        project_root=project_root, config_path=config_path
    )
    if mode is not None:
        ctx["mode"] = mode
    text = format_startup_banner(ctx, mode=mode, extra_lines=extra_lines)
    try:
        log.info(text)
    except Exception:
        pass
    if also_print:
        try:
            print(text)
        except Exception:
            pass
    return ctx


def write_startup_jsonl(
    ctx: Dict[str, Any],
    *,
    log_dir: str = "logs",
    filename: str = "startup_events.jsonl",
) -> Optional[Path]:
    """Append one JSON startup event for machine grepping. Non-fatal."""
    import json

    try:
        path = Path(log_dir) / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ctx, default=str) + "\n")
        return path
    except Exception as exc:
        logger.warning("Failed to write startup JSONL: %s", exc)
        return None
