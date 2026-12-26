from __future__ import annotations

import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from bbex_manager.main_window import MainWindow  # noqa: E402
from bbex_manager.workspace import Workspace  # noqa: E402


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "preview"
    eft_root = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(os.environ.get("XYMPHONY_EFT_ROOT", r"D:\EFT"))
    auto_enabled = "--auto-off" not in sys.argv[3:]
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    # Read-only preview against the installed workspace, including cfg-only
    # modules discovered by the scanner. Auto-translation is disabled so the
    # screenshot pass never changes the live installation.
    ws = Workspace(eft_root=eft_root, scan_cfg=True)
    window = MainWindow(
        ws,
        settings_file=out_dir / "ui-smoke.settings.json",
        auto_enabled=auto_enabled,
    )
    window.resize(1600, 1000)
    window.show()
    QTest.qWait(300)
    if "--wait-auto" in sys.argv[3:]:
        for _ in range(80):
            if ws.stats()["pending"] == 0:
                break
            QTest.qWait(250)
        QTest.qWait(500)
    window.grab().save(str(out_dir / "v10-a1.png"))

    window.nav_buttons[1].setChecked(True)
    window.switch_page(1)
    window.catalog_search_edit.setText("Keep 1 Health Selection")
    window.catalog_search_edit.setFocus()
    QTest.qWait(450)
    window.entry_table.selectRow(0)
    QTest.qWait(150)
    window.grab().save(str(out_dir / "v10-a2.png"))

    window.catalog_search_edit.clear()
    QTest.qWait(350)
    window.entry_table.selectRow(0)
    window.translation_edit.setFocus()
    window.translation_edit.insertPlainText("。")
    QTest.qWait(120)
    window.grab().save(str(out_dir / "v10-a3-edit.png"))

    window.nav_buttons[2].setChecked(True)
    window.switch_page(2)
    QTest.qWait(200)
    window.grab().save(str(out_dir / "v10-a4-settings.png"))
    window.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
