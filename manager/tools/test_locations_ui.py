from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from bbex_manager import __version__  # noqa: E402
from bbex_manager.main_window import MainWindow  # noqa: E402
from bbex_manager.workspace import PLUGIN_FOLDER, Workspace, load_manager_settings  # noqa: E402


class LocationPickerUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root_a = self.make_root("EFT-A", "com.example.Alpha", "AlphaOnlyKey")
        self.root_b = self.make_root("EFT-B", "com.example.Beta", "BetaOnlyKey")
        self.default_data_a = self.root_a / "BepInEx" / "plugins" / PLUGIN_FOLDER
        self.default_data_b = self.root_b / "BepInEx" / "plugins" / PLUGIN_FOLDER
        self.custom_data = self.make_plugin_dir(self.base / "选中的汉化插件")
        self.old_env = os.environ.get("BBEX_EFT_ROOT")
        os.environ["BBEX_EFT_ROOT"] = str(self.root_a)
        self.settings_file = self.base / "manager.settings.json"
        self.settings_file.write_text(json.dumps({"auto_pretranslate": True, "version": "1.0.0"}), encoding="utf-8")
        self.ws = Workspace(eft_root=self.root_a, data_dir=self.default_data_a, scan_cfg=True)
        self.window = MainWindow(self.ws, self.settings_file, auto_enabled=False)

    def tearDown(self) -> None:
        self.window.watch_timer.stop()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        if self.old_env is None:
            os.environ.pop("BBEX_EFT_ROOT", None)
        else:
            os.environ["BBEX_EFT_ROOT"] = self.old_env
        self.temp.cleanup()

    def make_plugin_dir(self, path: Path) -> Path:
        path.mkdir(parents=True)
        (path / "BetterBepInEx.ConfigZh.dll").write_bytes(b"placeholder dll")
        (path / "AutoTranslator").mkdir()
        (path / "AutoTranslator" / "ConfigZhTranslator.exe").write_bytes(b"placeholder exe")
        model = path / "models" / "opus-mt-en-zh-ct2-int8"
        model.mkdir(parents=True)
        (model / "model.bin").write_bytes(b"placeholder model")
        (path / "translator_assets").mkdir()
        (path / "translator_assets" / "glossary.tsv").write_text("a\tb\n", encoding="utf-8")
        return path

    def make_root(self, name: str, guid: str, option: str) -> Path:
        root = self.base / name
        data = root / "BepInEx" / "plugins" / PLUGIN_FOLDER
        self.make_plugin_dir(data)
        cfg = root / "BepInEx" / "config" / "example.cfg"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            "## Settings file was created by plugin Example Mod v1.0.0\n"
            f"## Plugin GUID: {guid}\n\n"
            "[General]\n"
            f"{option} = true\n",
            encoding="utf-8",
        )
        return root

    def source_set(self) -> set[str]:
        return {source for _, source in self.ws.pending}

    def test_buttons_are_present_following_and_persisted(self) -> None:
        self.assertEqual(self.window.choose_root_btn.text(), "选择 EFT 游戏目录")
        self.assertEqual(self.window.choose_data_btn.text(), "选择汉化插件目录")
        self.assertTrue(self.window.choose_root_btn.isEnabled())

        with patch("bbex_manager.main_window.QFileDialog.getExistingDirectory", return_value=str(self.root_b)):
            self.window.choose_eft_root()
        self.assertEqual(self.ws.eft_root, self.root_b.resolve())
        self.assertEqual(self.ws.data_dir, self.default_data_b.resolve())
        self.assertEqual(self.ws.config_dir, (self.root_b / "BepInEx" / "config").resolve())
        self.assertIn("BetaOnlyKey", self.source_set())
        self.assertNotIn("AlphaOnlyKey", self.source_set())
        self.assertEqual(self.window.path_root_value.text(), str(self.root_b.resolve()))
        self.assertEqual(self.window.path_data_value.text(), str(self.default_data_b.resolve()))
        saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], __version__)
        self.assertEqual(saved["eft_root"], str(self.root_b.resolve()))
        self.assertEqual(saved["plugin_dir"], str(self.default_data_b.resolve()))
        self.assertEqual(load_manager_settings(self.settings_file), saved)
        self.assertTrue(self.window.choose_root_btn.isEnabled())

        with patch("bbex_manager.main_window.QFileDialog.getExistingDirectory", return_value=str(self.custom_data)):
            self.window.choose_plugin_dir()
        self.assertEqual(self.ws.eft_root, self.root_b.resolve())
        self.assertEqual(self.ws.data_dir, self.custom_data.resolve())
        self.assertEqual(self.ws.config_dir, (self.root_b / "BepInEx" / "config").resolve())
        self.assertIn("BetaOnlyKey", self.source_set())
        saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["plugin_dir"], str(self.custom_data.resolve()))

        # A manual plug-in directory is intentionally retained when the game root changes.
        with patch("bbex_manager.main_window.QFileDialog.getExistingDirectory", return_value=str(self.root_a)):
            self.window.choose_eft_root()
        self.assertEqual(self.ws.eft_root, self.root_a.resolve())
        self.assertEqual(self.ws.data_dir, self.custom_data.resolve())
        self.assertEqual(self.window.path_root_value.text(), str(self.root_a.resolve()))

    def test_reset_restores_default_paths_and_auto(self) -> None:
        with patch("bbex_manager.main_window.QFileDialog.getExistingDirectory", return_value=str(self.root_b)):
            self.window.choose_eft_root()
        self.window.auto_pretranslate = False
        self.window.auto_switch.setChecked(False)
        self.window.reset_settings()
        self.assertEqual(self.ws.eft_root, self.root_a.resolve())
        self.assertEqual(self.ws.data_dir, self.default_data_a.resolve())
        self.assertTrue(self.window.auto_pretranslate)
        saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["eft_root"], str(self.root_a.resolve()))
        self.assertEqual(saved["plugin_dir"], str(self.default_data_a.resolve()))
        self.assertTrue(saved["auto_pretranslate"])

    def test_dialog_cancel_and_translating_lock(self) -> None:
        before = (self.ws.eft_root, self.ws.data_dir)
        with patch("bbex_manager.main_window.QFileDialog.getExistingDirectory", return_value=""):
            self.window.choose_plugin_dir()
        self.assertEqual((self.ws.eft_root, self.ws.data_dir), before)
        self.window.translator_running = True
        self.window.update_controls()
        self.assertFalse(self.window.choose_root_btn.isEnabled())
        self.assertFalse(self.window.choose_data_btn.isEnabled())
        with patch("bbex_manager.main_window.QFileDialog.getExistingDirectory") as dialog:
            self.window.choose_eft_root()
            dialog.assert_not_called()
        self.assertEqual((self.ws.eft_root, self.ws.data_dir), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
