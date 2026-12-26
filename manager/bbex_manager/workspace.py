from __future__ import annotations

import base64
import csv
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable


PRODUCT = "Xymphony的BepInEx汉化"
EDITION_LABEL = "CM 独立版"
PLUGIN_FOLDER = "XymphonyBepInEx.ConfigZh"
KINDS = ("section", "name", "description", "option")
KIND_ORDER = {k: i for i, k in enumerate(KINDS)}
KIND_NAMES = {"section": "分组", "name": "名称", "description": "说明", "option": "选项"}
HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
MODEL_REL = Path("models") / "opus-mt-en-zh-ct2-int8"
GLOSSARY_REL = Path("translator_assets") / "glossary.tsv"


def has_han(text: str) -> bool:
    return bool(HAN.search(text))


def translatable(text: str) -> bool:
    return bool(text) and not has_han(text) and any(ch.isalpha() for ch in text)


def b64e(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def b64d(value: str) -> str:
    return base64.b64decode(value, validate=True).decode("utf-8")


def user_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


def user_unescape(value: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        c = value[i]
        if c == "\\" and i + 1 < len(value):
            i += 1
            n = value[i]
            out.append({"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}.get(n, "\\" + n))
        else:
            out.append(c)
        i += 1
    return "".join(out)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def default_eft_root() -> Path:
    env = os.environ.get("BBEX_EFT_ROOT") or os.environ.get("EFT_ROOT")
    candidates = ([Path(env)] if env else []) + [Path(r"D:\EFT"), Path(r"C:\EFT")]
    for candidate in candidates:
        if (candidate / "BepInEx").is_dir():
            return candidate
    return candidates[0]


def default_settings_file() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return base / "XymphonyBepInExHan" / "manager.settings.json"


def load_manager_settings(settings_file: Path | None = None) -> dict:
    """Read the small manager settings JSON, tolerating absent/corrupt files."""
    path = Path(settings_file) if settings_file else default_settings_file()
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def resource_path(relative: str) -> Path:
    # PyInstaller one-file extraction directory or the development tree.
    import sys

    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def parse_config_module(path: Path) -> dict | None:
    """Best-effort ConfigurationManager cfg parser for modules absent from the snapshot."""
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return None
    guid = ""
    name = path.stem
    for line in lines[:20]:
        m = re.match(r"^##\s*Plugin GUID:\s*(\S+)", line)
        if m:
            guid = m.group(1).strip()
        m = re.match(r"^##\s*Settings file was created by plugin\s+(.+?)\s+v\d", line)
        if m:
            name = m.group(1).strip()
    if not guid:
        return None
    section = ""
    comments: list[str] = []
    candidates: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    rows = 0

    def add(kind: str, value: str) -> None:
        value = value.strip()
        key = (kind, value)
        if translatable(value) and key not in seen:
            seen.add(key)
            candidates.append(key)

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("##"):
            text = line[2:].strip()
            if text and not text.startswith(("Settings file was created", "Plugin GUID:")):
                comments.append(text)
            continue
        if line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            comments = []
            add("section", section)
            continue
        if "=" not in line or line.startswith((";", "//")):
            continue
        key = line.split("=", 1)[0].strip()
        rows += 1
        add("name", key)
        description = "\n".join(comments).strip()
        if description:
            add("description", description)
        comments = []
    return {
        "guid": guid,
        "name": name,
        "candidate_keys": candidates,
        "config_rows": rows,
        "source": "cfg",
    }


@dataclass
class TranslationStatus:
    state: str = "idle"
    total: int = 0
    pending: int = 0
    pending_initial: int = 0
    translated: int = 0
    retained: int = 0
    elapsed_ms: int = 0
    error: str = ""
    updated: str = ""


class Workspace:
    """Owns all writes to the editable TSVs and exposes UI-friendly state."""

    def __init__(
        self,
        eft_root: Path | None = None,
        data_dir: Path | None = None,
        *,
        config_dir: Path | None = None,
        catalog_path: Path | None = None,
        scan_cfg: bool = True,
    ):
        self.eft_root = Path(eft_root) if eft_root else default_eft_root()
        self.data_dir = Path(data_dir) if data_dir else self.eft_root / "BepInEx" / "plugins" / PLUGIN_FOLDER
        self.config_dir = Path(config_dir) if config_dir else self.eft_root / "BepInEx" / "config"
        self.scan_cfg = scan_cfg
        self.catalog_path = Path(catalog_path) if catalog_path else resource_path("data/catalog.json")
        catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        self.catalog = catalog
        self.base_entries: dict[tuple[str, str], str] = {
            (item["kind"], item["source"]): item["translation"] for item in catalog["entries"]
        }
        self.catalog_modules: dict[str, dict] = {item["guid"]: dict(item) for item in catalog["modules"]}
        self.modules: list[dict] = []
        self.entries: list[dict] = []
        self.user: dict[tuple[str, str], str] = {}
        self.auto: dict[tuple[str, str], str] = {}
        self.disabled: set[str] = set()
        self.extras: list[dict] = []
        self.pending: list[tuple[str, str]] = []
        self.installed_guids: set[str] = set()
        self.reload()

    # ---------- paths / asset checks ----------
    @property
    def user_file(self) -> Path:
        return self.data_dir / "translations.user.tsv"

    @property
    def auto_file(self) -> Path:
        return self.data_dir / "translations.auto.tsv"

    @property
    def disabled_file(self) -> Path:
        return self.data_dir / "mods.disabled.tsv"

    @property
    def request_file(self) -> Path:
        return self.data_dir / "translations.request.tsv"

    @property
    def status_file(self) -> Path:
        return self.data_dir / "translations.status.json"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def translator_exe(self) -> Path:
        return self.data_dir / "AutoTranslator" / "ConfigZhTranslator.exe"

    @property
    def plugin_dll(self) -> Path:
        return self.data_dir / "BetterBepInEx.ConfigZh.dll"

    def pretranslation_ready(self) -> tuple[bool, str]:
        missing = []
        if not self.translator_exe.is_file():
            missing.append("离线翻译器")
        if not (self.data_dir / MODEL_REL / "model.bin").is_file():
            missing.append("本地翻译模型")
        if not (self.data_dir / GLOSSARY_REL).is_file():
            missing.append("术语表")
        return (not missing, "、".join(missing))

    # ---------- persistence ----------
    def set_locations(
        self,
        *,
        eft_root: Path | None = None,
        data_dir: Path | None = None,
        config_dir: Path | None = None,
    ) -> None:
        """Apply manually selected locations and reload all derived state.

        If the new location cannot be read, the previous three paths are restored.
        """
        previous = (self.eft_root, self.data_dir, self.config_dir)
        if eft_root is not None:
            self.eft_root = Path(eft_root).expanduser().resolve(strict=False)
            if config_dir is None:
                self.config_dir = self.eft_root / "BepInEx" / "config"
        if data_dir is not None:
            self.data_dir = Path(data_dir).expanduser().resolve(strict=False)
        if config_dir is not None:
            self.config_dir = Path(config_dir).expanduser().resolve(strict=False)
        try:
            self.reload()
        except Exception:
            self.eft_root, self.data_dir, self.config_dir = previous
            try:
                self.reload()
            except Exception:
                pass
            raise

    def reload(self) -> None:
        self.user = self._read_user()
        self.auto = self._read_auto()
        self.disabled = self._read_disabled()
        self._build_index()

    def _read_user(self) -> dict[tuple[str, str], str]:
        result: dict[tuple[str, str], str] = {}
        if not self.user_file.is_file():
            return result
        for raw in self.user_file.read_text(encoding="utf-8-sig").splitlines():
            if not raw or raw.startswith("#"):
                continue
            parts = raw.split("\t")
            if len(parts) != 3:
                continue
            kind = parts[0].strip().lower()
            source, target = user_unescape(parts[1]), user_unescape(parts[2])
            if kind in KINDS and source and target:
                result[(kind, source)] = target
        return result

    def _read_auto(self) -> dict[tuple[str, str], str]:
        result: dict[tuple[str, str], str] = {}
        if not self.auto_file.is_file():
            return result
        for raw in self.auto_file.read_text(encoding="utf-8-sig").splitlines():
            if not raw or raw.startswith("#"):
                continue
            parts = raw.split("\t")
            if len(parts) != 3:
                continue
            try:
                kind = b64d(parts[0]).strip().lower()
                source = b64d(parts[1])
                target = b64d(parts[2])
            except Exception:
                continue
            if kind in KINDS and source and target:
                result[(kind, source)] = target
        return result

    def _read_disabled(self) -> set[str]:
        if not self.disabled_file.is_file():
            return set()
        out: set[str] = set()
        for raw in self.disabled_file.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if line and not line.startswith("#"):
                out.add(line.casefold())
        return out

    def _discover_extras(self) -> list[dict]:
        if not self.scan_cfg or not self.config_dir.is_dir():
            return []
        known = {g.casefold() for g in self.catalog_modules}
        found: dict[str, dict] = {}
        for path in sorted(self.config_dir.glob("*.cfg")):
            parsed = parse_config_module(path)
            if parsed is None:
                continue
            guid = parsed["guid"]
            if guid.casefold() in known:
                continue
            found[guid] = parsed
        palette = ["#0f8f78", "#127b9a", "#2e6fb2", "#5566b8", "#6f58a8", "#b55673"]
        ordered = sorted(found.values(), key=lambda m: (-len(m["candidate_keys"]), m["name"].lower()))
        for i, item in enumerate(ordered):
            item = dict(item)
            item.setdefault("accent", palette[i % len(palette)])
            item.setdefault("config_rows", 0)
            found[item["guid"]] = item
        return list(found.values())

    def _build_index(self) -> None:
        self.extras = self._discover_extras()
        self.installed_guids = {m["guid"].casefold() for m in self.extras}
        if self.scan_cfg and self.config_dir.is_dir():
            for path in self.config_dir.glob("*.cfg"):
                parsed = parse_config_module(path)
                if parsed is not None:
                    self.installed_guids.add(parsed["guid"].casefold())
        modules = []
        for item in self.catalog["modules"]:
            m = dict(item)
            m["source"] = "snapshot"
            m["installed"] = m["guid"].casefold() in self.installed_guids
            modules.append(m)
        for m in self.extras:
            m = dict(m)
            m["installed"] = True
            modules.append(m)
        self.modules = modules

        # Preserve catalog order; add extras in module order/kind order/source.
        ordered_keys: list[tuple[str, str]] = []
        index: dict[tuple[str, str], dict] = {}
        for m in self.modules:
            for kind, source in m["candidate_keys"]:
                key = (kind, source)
                if key not in index:
                    index[key] = {
                        "kind": kind,
                        "source": source,
                        "base": self.base_entries.get(key),
                        "modules": [],
                    }
                    ordered_keys.append(key)
                if m["guid"] not in index[key]["modules"]:
                    index[key]["modules"].append(m["guid"])
        entries: list[dict] = []
        for key in ordered_keys:
            item = index[key]
            if key in self.user:
                item["translation"], item["origin"] = self.user[key], "user"
            elif item["base"] is not None:
                item["translation"], item["origin"] = item["base"], "base"
            elif key in self.auto:
                item["translation"], item["origin"] = self.auto[key], "auto"
            else:
                item["translation"], item["origin"] = None, "pending"
            entries.append(item)
        self.entries = entries
        self.pending = [
            (e["kind"], e["source"]) for e in entries if e["origin"] == "pending"
        ]

    def write_user(self) -> None:
        lines = [
            f"# {PRODUCT} — 用户词库（优先级高于内置审校与自动词库）",
            "# 格式：kind<TAB>英文原文<TAB>中文译文；原文/译文中的反斜杠、制表符、换行按字面转义。",
            "# kind：section / name / description / option。此文件由管理器安全改写。",
        ]
        order = {(e["kind"], e["source"]): i for i, e in enumerate(self.entries)}
        for (kind, source), target in sorted(
            self.user.items(), key=lambda kv: (order.get(kv[0], 10**9), kv[0][0], kv[0][1])
        ):
            lines.append(f"{kind}\t{user_escape(source)}\t{user_escape(target)}")
        atomic_write_text(self.user_file, "\n".join(lines) + "\n")

    def write_disabled(self) -> None:
        canonical = {m["guid"].casefold(): m["guid"] for m in self.modules}
        lines = [f"# {PRODUCT} — 停用显示汉化的模组 GUID（每行一个）"]
        for value in sorted(self.disabled):
            lines.append(canonical.get(value, value))
        atomic_write_text(self.disabled_file, "\n".join(lines) + "\n")

    # ---------- state / mutations ----------
    def refresh(self) -> None:
        self.reload()

    def stats(self) -> dict:
        counts = {"total": len(self.entries), "base": 0, "user": 0, "auto": 0, "pending": 0}
        for entry in self.entries:
            if entry["base"] is not None:
                counts["base"] += 1
            origin = entry["origin"]
            if origin == "user":
                counts["user"] += 1
            elif origin == "auto":
                counts["auto"] += 1
            elif origin == "pending":
                counts["pending"] += 1
        counts["modules"] = len(self.modules)
        counts["disabled"] = self.module_overview()["disabled"]
        counts["done"] = self.module_overview()["done"]
        counts["native"] = self.module_overview()["native"]
        counts["incomplete"] = self.module_overview()["incomplete"]
        return counts

    def module_overview(self) -> dict:
        by_key = {(e["kind"], e["source"]): e for e in self.entries}
        rows = []
        done = incomplete = native = disabled = 0
        for m in self.modules:
            keys = [tuple(x) for x in m["candidate_keys"]]
            covered = sum(1 for k in keys if by_key[k]["origin"] != "pending")
            total = len(keys)
            is_disabled = m["guid"].casefold() in self.disabled
            if is_disabled:
                state, state_text = "disabled", "已停用"
                disabled += 1
            elif total == 0:
                state, state_text = "native", "原生中文"
                native += 1
            elif covered == total:
                state, state_text = "done", "汉化完成"
                done += 1
            else:
                state, state_text = "incomplete", "待补全"
                incomplete += 1
            pct = 100 if total == 0 else round(covered * 100 / total)
            item = dict(m)
            item.update(
                {
                    "total": total,
                    "covered": covered,
                    "pending": total - covered,
                    "pct": pct,
                    "disabled": is_disabled,
                    "state": state,
                    "state_text": state_text,
                    "enabled": not is_disabled,
                }
            )
            rows.append(item)
        rows.sort(key=lambda x: (x["total"] == 0, -x["total"], x["name"].lower()))
        return {
            "rows": rows,
            "all": len(rows),
            "done": done,
            "incomplete": incomplete,
            "native": native,
            "disabled": disabled,
            "enabled": len(rows) - disabled,
        }

    def set_module_enabled(self, guid: str, enabled: bool) -> None:
        key = guid.casefold()
        if enabled:
            self.disabled.discard(key)
        else:
            self.disabled.add(key)
        self.write_disabled()
        self.reload()

    def set_modules_enabled(self, guids: Iterable[str], enabled: bool) -> None:
        for guid in guids:
            if enabled:
                self.disabled.discard(guid.casefold())
            else:
                self.disabled.add(guid.casefold())
        self.write_disabled()
        self.reload()

    def set_enabled_all(self, enabled: bool) -> None:
        if enabled:
            self.disabled.clear()
        else:
            self.disabled = {m["guid"].casefold() for m in self.modules}
        self.write_disabled()
        self.reload()

    def set_translation(self, kind: str, source: str, target: str) -> str:
        if kind not in KINDS:
            raise ValueError("未知词条类型")
        if not target.strip():
            raise ValueError("译文不能为空")
        target = target.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        key = (kind, source)
        if key not in {(e["kind"], e["source"]) for e in self.entries}:
            raise KeyError("词条不在当前词库中")
        if self.base_entries.get(key) == target:
            self.user.pop(key, None)
            outcome = "restored"
        else:
            self.user[key] = target
            outcome = "saved"
        self.write_user()
        self.reload()
        return outcome

    def restore_translation(self, kind: str, source: str) -> bool:
        key = (kind, source)
        if key not in self.user:
            return False
        del self.user[key]
        self.write_user()
        self.reload()
        return True

    # ---------- batch import / undo ----------
    def _backup_user_file(self) -> Path:
        """Snapshot the current user TSV before an import; absent files are marked."""
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        existed = self.user_file.is_file()
        suffix = ".bak.tsv" if existed else ".absent.bak.tsv"
        backup = self.backups_dir / f"translations.user.{stamp}{suffix}"
        counter = 1
        while backup.exists():
            backup = self.backups_dir / f"translations.user.{stamp}-{counter}{suffix}"
            counter += 1
        if existed:
            shutil.copy2(self.user_file, backup)
        else:
            backup.write_bytes(b"")
        return backup

    def apply_imported_updates(self, updates: dict[tuple[str, str], str]) -> dict:
        """Apply a previewed import atomically, keeping a restorable snapshot."""
        known = {(e["kind"], e["source"]) for e in self.entries}
        clean: dict[tuple[str, str], str] = {}
        for key, target in updates.items():
            if key not in known or not target.strip():
                continue
            clean[key] = target.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        backup = self._backup_user_file()
        previous_user = dict(self.user)
        try:
            for key, target in clean.items():
                if self.base_entries.get(key) == target:
                    self.user.pop(key, None)
                else:
                    self.user[key] = target
            self.write_user()
            self.reload()
        except Exception:
            self.user = previous_user
            try:
                if backup.name.endswith(".absent.bak.tsv"):
                    self.user_file.unlink(missing_ok=True)
                else:
                    shutil.copy2(backup, self.user_file)
                self.reload()
            except Exception:
                pass
            raise
        return {"imported": len(clean), "backup": backup}

    def undo_user_backup(self, backup: Path) -> None:
        """Restore the exact user file snapshot taken before an import."""
        backup = Path(backup).resolve()
        if backup.parent != self.backups_dir.resolve() or not backup.is_file():
            raise ValueError("无效的导入备份路径")
        if backup.name.endswith(".absent.bak.tsv"):
            self.user_file.unlink(missing_ok=True)
        else:
            shutil.copy2(backup, self.user_file)
        self.reload()

    def entry(self, kind: str, source: str) -> dict | None:
        return next((e for e in self.entries if e["kind"] == kind and e["source"] == source), None)

    # ---------- pretranslation ----------
    def write_request(self) -> int:
        self.reload()
        order = {(e["kind"], e["source"]): i for i, e in enumerate(self.entries)}
        pending = sorted(self.pending, key=lambda k: order.get(k, 10**9))
        lines = [f"{b64e(kind)}\t{b64e(source)}" for kind, source in pending]
        atomic_write_text(self.request_file, "\n".join(lines) + ("\n" if lines else ""))
        return len(pending)

    def translator_arguments(self) -> list[str]:
        return [
            "--request", str(self.request_file),
            "--cache", str(self.auto_file),
            "--status", str(self.status_file),
            "--model", str(self.data_dir / MODEL_REL),
            "--glossary", str(self.data_dir / GLOSSARY_REL),
        ]

    def read_status(self) -> TranslationStatus:
        try:
            raw = json.loads(self.status_file.read_text(encoding="utf-8-sig"))
        except Exception:
            return TranslationStatus()
        return TranslationStatus(
            state=str(raw.get("state", "idle")),
            total=int(raw.get("total", 0) or 0),
            pending=int(raw.get("pending", 0) or 0),
            pending_initial=int(raw.get("pending_initial", 0) or 0),
            translated=int(raw.get("translated", 0) or 0),
            retained=int(raw.get("retained", 0) or 0),
            elapsed_ms=int(raw.get("elapsed_ms", 0) or 0),
            error=str(raw.get("error", "")),
            updated=str(raw.get("updated", "")),
        )

    def running_state(self) -> str:
        """Return game/server/idle using tasklist (no window and no shell)."""
        if os.name != "nt":
            return "idle"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            cp = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                timeout=4, creationflags=flags,
            )
            text = cp.stdout.decode("utf-8", errors="ignore").lower()
        except Exception:
            return "idle"
        if "escapefromtarkov.exe" in text:
            return "game"
        if "spt.server.exe" in text:
            return "server"
        return "idle"

    def export_entries_csv(self, path: Path) -> int:
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["类型", "英文原文", "中文译文", "来源", "所属模组"])
            for e in self.entries:
                writer.writerow([
                    KIND_NAMES.get(e["kind"], e["kind"]), e["source"], e["translation"] or "",
                    {"base": "内置审校", "user": "用户覆盖", "auto": "自动待复核", "pending": "未翻译"}[e["origin"]],
                    ", ".join(e["modules"]),
                ])
        return len(self.entries)
