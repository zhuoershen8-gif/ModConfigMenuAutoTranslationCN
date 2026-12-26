from __future__ import annotations

import base64
import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bbex_manager.workspace import (  # noqa: E402
    Workspace,
    b64d,
    b64e,
    load_manager_settings,
    user_escape,
    user_unescape,
)


class WorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name) / "XymphonyBepInEx.ConfigZh"
        self.data.mkdir()
        self.ws = Workspace(eft_root=Path(r"D:\EFT"), data_dir=self.data, scan_cfg=False)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_catalog_counts(self) -> None:
        self.assertEqual(len(self.ws.modules), 43)
        self.assertEqual(len(self.ws.entries), 1215)
        counts = self.ws.stats()
        self.assertEqual(counts["base"], 1215)
        self.assertEqual(counts["pending"], 0)
        overview = self.ws.module_overview()
        self.assertEqual(overview["all"], 43)
        self.assertEqual(overview["native"], 5)

    def test_escape_roundtrip(self) -> None:
        raw = "第一行\n第二行\t反斜杠\\与\\t字面量"
        escaped = user_escape(raw)
        self.assertNotIn("\n", escaped)
        self.assertNotIn("\t", escaped)
        self.assertEqual(user_unescape(escaped), raw)

    def test_auto_file_preserves_case(self) -> None:
        kind, source = "name", "Keep 1 Health Selection"
        # A pending key is needed: use a synthetic unknown module through the
        # same on-disk auto format, then verify the exact-case source matches.
        self.ws.auto_file.write_text(
            f"{b64e(kind)}\t{b64e(source)}\t{b64e('案例保留：CASE 123')}\n",
            encoding="utf-8",
        )
        self.ws.reload()
        # This source belongs to the base catalog, so base wins over auto.
        self.assertEqual(self.ws.entry(kind, source)["origin"], "base")

        # A real pending entry from a newly discovered config is resolved by
        # the auto file and retains exact source casing.
        cfg_root = Path(self.temp.name) / "EFT"
        cfg = cfg_root / "BepInEx" / "config"
        cfg.mkdir(parents=True)
        (cfg / "example.cfg").write_text(
            "## Settings file was created by plugin Example Mod v1.0.0\n"
            "## Plugin GUID: com.example.CaseTest\n\n"
            "[General]\n"
            "MixedCaseKey = true\n",
            encoding="utf-8",
        )
        ws2 = Workspace(eft_root=cfg_root, data_dir=self.data, catalog_path=ROOT / "data" / "catalog.json")
        self.assertEqual(len(ws2.modules), 44)
        self.assertEqual(ws2.pending, [("name", "MixedCaseKey")])
        kind2, pending2 = ws2.pending[0]
        self.ws.auto_file.write_text(
            f"{b64e(kind2)}\t{b64e(pending2)}\t{b64e('自动译文 CASE')}\n",
            encoding="utf-8",
        )
        ws2.reload()
        entry = ws2.entry(kind2, pending2)
        self.assertEqual(entry["origin"], "auto")
        self.assertEqual(entry["translation"], "自动译文 CASE")
        self.assertEqual(len(ws2.pending), 0)
        self.assertEqual(b64d(b64e("MixedCaseKey")), "MixedCaseKey")

    def test_user_override_persists_and_restores(self) -> None:
        entry = next(e for e in self.ws.entries if e["kind"] == "description" and "\n" in e["source"])
        key = (entry["kind"], entry["source"])
        target = "第一行说明\n第二行\t带制表符\\路径"
        outcome = self.ws.set_translation(key[0], key[1], target)
        self.assertEqual(outcome, "saved")
        raw = self.ws.user_file.read_text(encoding="utf-8")
        self.assertIn("\\n", raw)
        self.assertIn("\\t", raw)
        ws2 = Workspace(eft_root=Path(r"D:\EFT"), data_dir=self.data, scan_cfg=False)
        self.assertEqual(ws2.user[key], target)
        self.assertEqual(ws2.stats()["user"], 1)
        self.assertEqual(ws2.entry(*key)["origin"], "user")
        self.assertEqual(ws2.entry(*key)["base"], entry["base"])
        self.assertTrue(ws2.restore_translation(*key))
        self.assertEqual(ws2.entry(*key)["origin"], "base")
        self.assertEqual(ws2.stats()["user"], 0)

    def test_identical_base_override_is_pruned(self) -> None:
        entry = next(e for e in self.ws.entries if e["kind"] == "name")
        key = (entry["kind"], entry["source"])
        self.ws.set_translation(*key, "临时改写")
        self.assertEqual(self.ws.stats()["user"], 1)
        outcome = self.ws.set_translation(*key, entry["base"])
        self.assertEqual(outcome, "restored")
        self.assertEqual(self.ws.stats()["user"], 0)

    def test_module_disable_roundtrip(self) -> None:
        guid = self.ws.modules[0]["guid"]
        self.ws.set_module_enabled(guid, False)
        self.assertEqual(self.ws.module_overview()["disabled"], 1)
        self.assertEqual(self.ws.stats()["disabled"], 1)
        self.assertIn(guid, self.ws.disabled_file.read_text(encoding="utf-8"))
        ws2 = Workspace(eft_root=Path(r"D:\EFT"), data_dir=self.data, scan_cfg=False)
        self.assertEqual(ws2.module_overview()["disabled"], 1)
        ws2.set_module_enabled(guid.upper(), True)
        self.assertEqual(ws2.module_overview()["disabled"], 0)

    def test_request_and_export(self) -> None:
        # Use the two real, currently unknown configs to create 16 pending rows.
        ws = Workspace(eft_root=Path(r"D:\EFT"), data_dir=self.data, scan_cfg=True)
        self.assertGreater(len(ws.pending), 0)
        written = ws.write_request()
        self.assertEqual(written, len(ws.pending))
        lines = ws.request_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), written)
        k, s = (b64d(p) for p in lines[0].split("\t"))
        self.assertIn((k, s), ws.pending)
        out = Path(self.temp.name) / "entries.csv"
        n = ws.export_entries_csv(out)
        self.assertEqual(n, len(ws.entries))
        with out.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(len(rows), n + 1)
        self.assertEqual(rows[0][0], "类型")

    def test_manual_locations_reload_and_rollback(self) -> None:
        ws = Workspace(eft_root=Path(r"D:\EFT"), data_dir=self.data, scan_cfg=True)
        temp = Path(self.temp.name)
        new_root = temp / "OtherEFT"
        cfg_dir = new_root / "BepInEx" / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "custom.cfg").write_text(
            "## Settings file was created by plugin Manual Path Test v1.0.0\n"
            "## Plugin GUID: com.example.ManualPath\n\n"
            "[General]\nCustomToggle = true\n",
            encoding="utf-8",
        )
        new_data = temp / "CustomPluginDir"
        new_data.mkdir()
        ws.set_locations(eft_root=new_root, data_dir=new_data)
        self.assertEqual(ws.eft_root, new_root.resolve())
        self.assertEqual(ws.config_dir, cfg_dir.resolve())
        self.assertEqual(ws.data_dir, new_data.resolve())
        self.assertTrue(any(m["guid"] == "com.example.ManualPath" for m in ws.modules))

        before = (ws.eft_root, ws.data_dir, ws.config_dir)
        with patch.object(ws, "reload", side_effect=[RuntimeError("broken"), None]):
            with self.assertRaisesRegex(RuntimeError, "broken"):
                ws.set_locations(eft_root=temp / "BrokenEFT")
        self.assertEqual((ws.eft_root, ws.data_dir, ws.config_dir), before)

    def test_manager_settings_loader_tolerates_bad_json(self) -> None:
        path = Path(self.temp.name) / "manager.settings.json"
        self.assertEqual(load_manager_settings(path), {})
        path.write_text("not json", encoding="utf-8")
        self.assertEqual(load_manager_settings(path), {})
        path.write_text('["not", "a", "dict"]', encoding="utf-8")
        self.assertEqual(load_manager_settings(path), {})
        path.write_text('{"eft_root": "D:\\\\EFT", "plugin_dir": "D:\\\\EFT\\\\p"}', encoding="utf-8")
        saved = load_manager_settings(path)
        self.assertEqual(saved["eft_root"], r"D:\EFT")
        self.assertEqual(saved["plugin_dir"], r"D:\EFT\p")


if __name__ == "__main__":
    unittest.main(verbosity=2)
