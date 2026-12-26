"""Smoke test the frozen manager against the disposable idle EFT mirror."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SELF = Path(__file__).resolve().parents[1]
ROOT = SELF.parents[1]
MANAGER = Path(os.environ.get("XYMPHONY_PACKAGED_MANAGER", SELF))
MIRROR = Path(os.environ.get("XYMPHONY_PACKAGED_MIRROR", ROOT / "build" / "bbex-manager" / "test-mirror" / "EFT"))
DATA = MIRROR / "BepInEx" / "plugins" / "XymphonyBepInEx.ConfigZh"
SETTINGS = Path(os.environ.get("XYMPHONY_PACKAGED_SETTINGS", str(MANAGER / "test-settings-packaged.json")))
LOCAL = ROOT / ".tools" / f"bbex-manager-packaged-local-{MANAGER.name}"
EXE = Path(os.environ.get("XYMPHONY_PACKAGED_EXE", str(MANAGER / "dist_exe" / "XymphonyBepInExHan.exe")))


def main() -> int:
    for name in (
        "translations.auto.tsv",
        "translations.request.tsv",
        "translations.status.json",
        "translations.pending.tsv",
    ):
        (DATA / name).unlink(missing_ok=True)
    SETTINGS.unlink(missing_ok=True)
    shutil.rmtree(LOCAL, ignore_errors=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    (ROOT / "build" / "tmp").mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.update(
        {
            "LOCALAPPDATA": str(LOCAL),
            "TEMP": str(ROOT / "build" / "tmp"),
            "TMP": str(ROOT / "build" / "tmp"),
            "QT_QPA_PLATFORM": "offscreen",
        }
    )
    proc = subprocess.Popen(
        [
            str(EXE),
            "--eft-root",
            str(MIRROR),
            "--settings",
            str(SETTINGS),
            "--auto-pretranslate",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    print(f"started frozen manager pid={proc.pid}", flush=True)
    deadline = time.time() + 35
    auto_entries = -1
    try:
        while time.time() < deadline:
            if proc.poll() is not None:
                print(f"early exit returncode={proc.returncode}", flush=True)
                break
            auto_file = DATA / "translations.auto.tsv"
            if auto_file.exists():
                auto_entries = sum(
                    1
                    for line in auto_file.read_text(encoding="utf-8").splitlines()
                    if line and not line.startswith("#")
                )
            status_file = DATA / "translations.status.json"
            if auto_entries == 16 and status_file.exists():
                break
            time.sleep(0.4)
        status = None
        status_file = DATA / "translations.status.json"
        if status_file.exists():
            status = json.loads(status_file.read_text(encoding="utf-8"))
        settings = (
            json.loads(SETTINGS.read_text(encoding="utf-8"))
            if SETTINGS.exists()
            else None
        )
        log_file = LOCAL / "XymphonyBepInExHan" / "manager.log"
        log_tail = (
            log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-12:]
            if log_file.exists()
            else []
        )
        print(
            json.dumps(
                {
                    "exe_bytes": EXE.stat().st_size,
                    "alive": proc.poll() is None,
                    "auto_entries": auto_entries,
                    "status": status,
                    "settings": settings,
                    "log_tail": log_tail,
                },
                ensure_ascii=False,
                indent=2,
            ),
            flush=True,
        )
        ok = (
            proc.poll() is None
            and auto_entries == 16
            and settings is not None
            and settings.get("auto_pretranslate") is True
            and status is not None
        )
        print("PACKAGED_AUTO_INTEGRATION_OK" if ok else "PACKAGED_AUTO_INTEGRATION_FAILED")
        return 0 if ok else 1
    finally:
        if proc.poll() is None:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                text=True,
            )
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())
