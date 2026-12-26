from __future__ import annotations

import os
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from bbex_manager.main_window import MainWindow  # noqa: E402
from bbex_manager.theme import build_qss  # noqa: E402
from bbex_manager.transfer import (  # noqa: E402
    export_translation_file,
    placeholder_tokens,
    placeholder_warnings,
    preview_import,
)
from bbex_manager.workspace import Workspace, user_escape  # noqa: E402


CFG_SOURCE = (
    "## Settings file was created by plugin Example Mod v1.0.0\n"
    "## Plugin GUID: com.example.ReleaseFix\n\n"
    "[General]\nMixedCaseKey = true\n"
)


class _ManagedTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / "EFT"
        self.data = self.root / "BepInEx" / "plugins" / "XymphonyBepInEx.ConfigZh"
        cfg = self.root / "BepInEx" / "config" / "example.cfg"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(CFG_SOURCE, encoding="utf-8")
        self.ws = Workspace(eft_root=self.root, data_dir=self.data, scan_cfg=True)
        self.assertEqual(len(self.ws.pending), 1)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _current_map(self) -> dict[tuple[str, str], dict]:
        return {(e["kind"], e["source"]): e for e in self.ws.entries}


class TransferWorkflowTests(_ManagedTestCase):
    def test_export_preview_apply_and_undo_pending(self) -> None:
        entries = deepcopy(self.ws.entries)
        pending = next(e for e in entries if e["origin"] == "pending")
        pending["translation"] = "用户补全译文"
        exported = self.base / "roundtrip.tsv"
        export_translation_file(exported, entries)
        self.assertEqual(len(exported.read_text(encoding="utf-8-sig").splitlines()), len(entries) + 1)
        preview = preview_import(exported, self._current_map(), "safe")
        summary = preview.summary()
        self.assertEqual(summary["new"], 1)
        self.assertEqual(summary["invalid"], 0)
        # Some base texts contain trailing line breaks that the importer
        # intentionally normalises, so those rows are safe-mode conflicts.
        self.assertEqual(summary["same"] + summary["conflict"] + summary["new"], len(entries))
        updates = preview.updates()
        self.assertIn((pending["kind"], pending["source"]), updates)
        result = self.ws.apply_imported_updates(updates)
        self.assertEqual(result["imported"], 1)
        self.assertTrue(result["backup"].is_file())
        item = self.ws.entry(pending["kind"], pending["source"])
        self.assertEqual(item["origin"], "user")
        self.assertEqual(item["translation"], "用户补全译文")
        self.assertEqual(len(self.ws.pending), 0)
        self.ws.undo_user_backup(result["backup"])
        restored = self.ws.entry(pending["kind"], pending["source"])
        self.assertEqual(restored["origin"], "pending")
        self.assertEqual(len(self.ws.pending), 1)

    def test_reviewed_mode_and_warning_opt_in(self) -> None:
        entries = deepcopy(self.ws.entries)
        ordinary = next(e for e in entries if e["origin"] == "base" and e["kind"] == "name")
        ordinary["translation"] = "覆盖内置审校的测试译文"
        placeholder = next(e for e in entries if placeholder_tokens(e["source"]))
        placeholder["translation"] = "故意遗漏全部占位符的译文"
        exported = self.base / "conflicts.tsv"
        export_translation_file(exported, entries)
        cmap = self._current_map()
        safe = preview_import(exported, cmap, "safe")
        rows = {(r["kind"], r["source"]): r for r in safe.rows}
        self.assertEqual(rows[(ordinary["kind"], ordinary["source"])]["status"], "conflict")
        reviews = preview_import(exported, cmap, "reviewed")
        rows = {(r["kind"], r["source"]): r for r in reviews.rows}
        ordinary_row = rows[(ordinary["kind"], ordinary["source"])]
        warning_row = rows[(placeholder["kind"], placeholder["source"])]
        self.assertEqual(ordinary_row["status"], "update")
        self.assertEqual(ordinary_row["warning"], "")
        self.assertEqual(warning_row["status"], "update")
        self.assertIn("占位符/颜色标签不一致", warning_row["warning"])
        self.assertNotIn((placeholder["kind"], placeholder["source"]), reviews.updates(False))
        self.assertIn((placeholder["kind"], placeholder["source"]), reviews.updates(True))
        self.assertGreaterEqual(reviews.summary()["warnings"], 1)
        self.assertEqual(reviews.summary()["importable"], reviews.summary()["update"] - reviews.summary()["warnings"])

    def test_duplicate_warning_marks_last_row_and_earlier_is_invalid(self) -> None:
        entry = next(e for e in self.ws.entries if e["origin"] == "base" and e["kind"] == "name")
        text = (
            "类型\t英文原文\t中文译文\n"
            f"名称\t{user_escape(entry['source'])}\t第一版译文\n"
            f"名称\t{user_escape(entry['source'])}\t第二版译文\n"
        )
        path = self.base / "duplicate.tsv"
        path.write_text(text, encoding="utf-8")
        preview = preview_import(path, self._current_map(), "reviewed")
        self.assertEqual(len(preview.rows), 2)
        self.assertEqual(preview.rows[0]["status"], "invalid")
        self.assertIn("重复词条", preview.rows[0]["detail"])
        self.assertEqual(preview.rows[1]["status"], "update")
        self.assertIn("文件内重复词条", preview.rows[1]["warning"])
        self.assertEqual(preview.updates(True)[(entry["kind"], entry["source"])], "第二版译文")

    def test_placeholder_helper(self) -> None:
        self.assertTrue(placeholder_tokens("Press {0} and %s with <color=red>x</color>"))
        warning = placeholder_warnings("Press {0} and %s with <color=red>x</color>", "按 {0} 操作")
        self.assertIn("缺少", warning)
        self.assertEqual(placeholder_warnings("Press {0}", "按 {0} 操作"), "")


class ManagerUiRegressionTests(_ManagedTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        super().setUp()
        self.window = MainWindow(
            self.ws, self.base / "manager.settings.json", auto_enabled=False
        )
        self.window.show()
        QTest.qWait(80)

    def tearDown(self) -> None:
        self.window.watch_timer.stop()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        super().tearDown()

    def card(self, key: str) -> str:
        return self.window.module_cards[key].value_label.text()

    def cat_card(self, key: str) -> str:
        return self.window.catalog_cards[key].value_label.text()

    def test_module_button_disables_and_restores(self) -> None:
        row = next(m for m in self.window._overview["rows"] if m["state"] == "done")
        guid = row["guid"]
        self.window.on_module_toggle(guid)
        QTest.qWait(50)
        changed = next(m for m in self.window._overview["rows"] if m["guid"] == guid)
        self.assertTrue(changed["disabled"])
        self.assertEqual(self.card("disabled"), "1")
        self.assertIn("已停用", self.window.toast.text())
        self.assertIn(guid, self.ws.disabled_file.read_text(encoding="utf-8"))
        self.window.on_module_toggle(guid)
        QTest.qWait(50)
        restored = next(m for m in self.window._overview["rows"] if m["guid"] == guid)
        self.assertFalse(restored["disabled"])
        self.assertEqual(self.card("disabled"), "0")
        self.assertIn("已恢复", self.window.toast.text())

    def test_module_search_updates_cards_and_filter_labels(self) -> None:
        before_total = self.card("modules")
        self.assertEqual(before_total, str(len(self.ws.modules)))
        self.window.module_search_edit.setText("Amands")
        QTest.qWait(400)
        scope = self.window._module_scope_rows()
        self.assertGreater(len(scope), 0)
        self.assertLess(len(scope), len(self.ws.modules))
        self.assertEqual(self.card("modules"), str(len(scope)))
        self.assertEqual(self.card("done"), str(sum(m["state"] == "done" for m in scope)))
        self.assertEqual(self.window.module_filter_btns["all"].text(), f"全部 {len(scope)}")
        self.window.module_search_edit.clear()
        QTest.qWait(400)
        self.assertEqual(self.card("modules"), before_total)

    def test_catalog_search_kind_installed_and_module_scope_counts(self) -> None:
        window = self.window
        before = self.cat_card("total")
        self.assertEqual(before, str(len(self.ws.entries)))
        window.catalog_search_edit.setText("Keep 1 Health Selection")
        QTest.qWait(420)
        self.assertEqual(self.cat_card("total"), "1")
        self.assertEqual(self.cat_card("base"), "1")
        self.assertEqual(self.cat_card("pending"), "0")
        self.assertIn("当前词库范围 1 条", window.catalog_scope_hint.text())
        self.assertIn("显示 1 / 1 条", window.table_count_label.text())
        self.assertIn("全部 1", window.catalog_filter_btns["all"].text())
        self.assertEqual(window.entry_table.rowCount(), 1)
        # A Chinese search uses the same scope and inverts the zero-result state correctly.
        window.catalog_search_edit.setText("绝不可能出现的词条文本")
        QTest.qWait(420)
        self.assertEqual(self.cat_card("total"), "0")
        self.assertEqual(window.entry_table.rowCount(), 0)
        window.catalog_search_edit.clear()
        QTest.qWait(420)
        self.assertEqual(self.cat_card("total"), before)

        # All 43 snapshot modules are installed once their cfg is discovered;
        # an installed-only filter must still agree with the card totals.
        window.catalog_installed_combo.setCurrentIndex(window.catalog_installed_combo.findData("installed"))
        QTest.qWait(80)
        installed_total = int(self.cat_card("total"))
        self.assertGreater(installed_total, 0)
        expected = len({(e["kind"], e["source"]) for e in self.ws.entries
                        if any(g.casefold() in self.ws.installed_guids for g in e["modules"])})
        self.assertEqual(installed_total, expected)
        window.catalog_installed_combo.setCurrentIndex(window.catalog_installed_combo.findData("uninstalled"))
        QTest.qWait(80)
        self.assertEqual(int(self.cat_card("total")) + installed_total, len(self.ws.entries))
        window.catalog_installed_combo.setCurrentIndex(0)
        QTest.qWait(80)

        module = next(m for m in self.ws.modules if m["guid"] == "com.rdprint.DadGamerMode")
        expected_module = len({(k, s) for k, s in module["candidate_keys"]})
        idx = window.catalog_module_combo.findData(module["guid"])
        self.assertGreater(idx, 0)
        window.catalog_module_combo.setCurrentIndex(idx)
        QTest.qWait(80)
        self.assertEqual(int(self.cat_card("total")), expected_module)
        window.catalog_module_combo.setCurrentIndex(0)
        QTest.qWait(80)
        self.assertEqual(self.cat_card("total"), before)

    def test_import_button_flow_and_undo(self) -> None:
        window = self.window
        entries = deepcopy(self.ws.entries)
        pending = next(e for e in entries if e["origin"] == "pending")
        pending["translation"] = "界面流程导入译文"
        path = self.base / "ui-import.tsv"
        export_translation_file(path, entries)
        key = (pending["kind"], pending["source"])
        from bbex_manager.transfer import preview_import as _preview
        update = {key: _preview(path, self._current_map(), "safe").updates()[key]}
        with patch("bbex_manager.main_window.preview_import", return_value=_preview(path, self._current_map(), "safe")), \
                patch("bbex_manager.main_window.ImportPreviewDialog.exec", return_value=QDialog.DialogCode.Accepted), \
                patch("bbex_manager.main_window.ImportPreviewDialog.selected_updates", return_value=update):
            self.assertTrue(window.import_translations(path))
        self.assertEqual(self.ws.entry(*key)["origin"], "user")
        self.assertEqual(self.ws.entry(*key)["translation"], "界面流程导入译文")
        self.assertTrue(window.undo_import_btn.isEnabled())
        self.assertEqual(len(self.ws.pending), 0)
        with patch("bbex_manager.main_window.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(window.undo_last_import())
        self.assertEqual(self.ws.entry(*key)["origin"], "pending")
        self.assertFalse(window.undo_import_btn.isEnabled())

    def test_import_button_signal_passes_picker_path_not_checked_bool(self) -> None:
        # Regression: QPushButton.clicked(bool) was passed directly to
        # import_translations(path=None), so clicking raised Path(False).
        window = self.window
        window.switch_page(1)
        QTest.qWait(40)
        entries = deepcopy(self.ws.entries)
        pending = next(e for e in entries if e["origin"] == "pending")
        pending["translation"] = "真实按钮导入译文"
        path = self.base / "click-import.tsv"
        export_translation_file(path, entries)
        key = (pending["kind"], pending["source"])
        preview = preview_import(path, self._current_map(), "safe")
        update = {key: preview.updates()[key]}
        with patch(
            "bbex_manager.main_window.QFileDialog.getOpenFileName",
            return_value=(str(path), "TSV 表格 (*.tsv)"),
        ), patch(
            "bbex_manager.main_window.ImportPreviewDialog.exec",
            return_value=QDialog.DialogCode.Accepted,
        ), patch(
            "bbex_manager.main_window.ImportPreviewDialog.selected_updates",
            return_value=update,
        ):
            window.import_btn.click()
            QTest.qWait(60)
        self.assertEqual(self.ws.entry(*key)["origin"], "user")
        self.assertEqual(self.ws.entry(*key)["translation"], "真实按钮导入译文")
        self.assertIn("已导入 1 条", window.toast.text())
        self.assertTrue(window.undo_import_btn.isEnabled())

    def test_tooltip_stylesheet_is_opaque_high_contrast_and_app_level(self) -> None:
        qss = build_qss()
        self.assertIn("QToolTip", qss)
        self.assertIn("background-color: #123a34", qss)
        self.assertIn("color: #ffffff", qss)
        app_qss = self.app.styleSheet()
        self.assertIn("QToolTip", app_qss)
        self.assertIn("background-color: #123a34", app_qss)
        self.assertIn("color: #ffffff", app_qss)


if __name__ == "__main__":
    unittest.main(verbosity=2)
