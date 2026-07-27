from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LIVE_DIR = ROOT / "outputs" / "live"
PID_PATH = LIVE_DIR / "runner.pid"
HEARTBEAT_PATH = LIVE_DIR / "heartbeat.json"
LOG_PATH = LIVE_DIR / "runner_stdout.log"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if sys.platform == "win32":
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            SYNCHRONIZE = 0x00100000
            handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
            if handle:
                kernel32.CloseHandle(handle)
                return True
            return False
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def read_managed_pid() -> int | None:
    if not PID_PATH.exists():
        return None
    try:
        pid = int(PID_PATH.read_text(encoding="utf-8").strip())
    except Exception:
        return None
    if _pid_alive(pid):
        return pid
    try:
        PID_PATH.unlink(missing_ok=True)
    except Exception:
        pass
    return None


def managed_status() -> dict[str, Any]:
    pid = read_managed_pid()
    return {
        "managed": pid is not None,
        "pid": pid,
        "pid_file": str(PID_PATH.relative_to(ROOT)) if PID_PATH.exists() else None,
    }


def start_live_runner() -> dict[str, Any]:
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    existing = read_managed_pid()
    if existing is not None:
        return {
            "ok": False,
            "error": f"Live runner already running (pid={existing})",
            "pid": existing,
        }

    # Also refuse if an unmanaged runner is freshly heartbeating
    if HEARTBEAT_PATH.exists():
        try:
            hb = json.loads(HEARTBEAT_PATH.read_text(encoding="utf-8"))
            ts = datetime.fromisoformat(str(hb.get("ts", "")).replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - ts).total_seconds()
            if age <= 90 and hb.get("running") and hb.get("pid"):
                hb_pid = int(hb["pid"])
                if _pid_alive(hb_pid):
                    return {
                        "ok": False,
                        "error": f"Another live runner appears active (pid={hb_pid})",
                        "pid": hb_pid,
                    }
        except Exception:
            pass

    python = sys.executable
    script = ROOT / "scripts" / "run_live.py"
    if not script.exists():
        return {"ok": False, "error": f"Missing {script}", "pid": None}

    log_f = open(LOG_PATH, "a", encoding="utf-8")
    log_f.write(
        f"\n==== start {datetime.now(timezone.utc).isoformat()} ====\n"
    )
    log_f.flush()

    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]

    proc = subprocess.Popen(
        [python, str(script)],
        cwd=str(ROOT),
        stdout=log_f,
        stderr=subprocess.STDOUT,
        creationflags=creationflags,
        env=os.environ.copy(),
    )
    PID_PATH.write_text(str(proc.pid), encoding="utf-8")

    # Brief wait to catch immediate crash
    time.sleep(1.2)
    if proc.poll() is not None:
        PID_PATH.unlink(missing_ok=True)
        return {
            "ok": False,
            "error": f"Runner exited immediately (code={proc.returncode}). See outputs/live/runner_stdout.log",
            "pid": None,
        }

    return {
        "ok": True,
        "pid": proc.pid,
        "message": "Live runner started",
        "log": str(LOG_PATH.relative_to(ROOT)),
    }


def stop_live_runner() -> dict[str, Any]:
    pid = read_managed_pid()
    if pid is None:
        # Try heartbeat pid as fallback
        if HEARTBEAT_PATH.exists():
            try:
                hb = json.loads(HEARTBEAT_PATH.read_text(encoding="utf-8"))
                cand = int(hb.get("pid") or 0)
                if cand and _pid_alive(cand):
                    pid = cand
            except Exception:
                pid = None
    if pid is None:
        return {"ok": False, "error": "No managed live runner PID found", "pid": None}

    try:
        if sys.platform == "win32":
            # CTRL_BREAK_EVENT for process group, then terminate
            try:
                os.kill(pid, signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
                time.sleep(1.0)
            except Exception:
                pass
            if _pid_alive(pid):
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                )
        else:
            os.kill(pid, signal.SIGTERM)
            time.sleep(1.0)
            if _pid_alive(pid):
                os.kill(pid, signal.SIGKILL)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "pid": pid}

    PID_PATH.unlink(missing_ok=True)
    # Mark heartbeat stopped
    try:
        hb = {}
        if HEARTBEAT_PATH.exists():
            hb = json.loads(HEARTBEAT_PATH.read_text(encoding="utf-8"))
        hb["running"] = False
        hb["ts"] = datetime.now(timezone.utc).isoformat()
        hb["stopped_via"] = "api"
        HEARTBEAT_PATH.write_text(json.dumps(hb, indent=2), encoding="utf-8")
    except Exception:
        pass

    return {"ok": True, "pid": pid, "message": "Live runner stop requested"}
