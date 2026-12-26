from __future__ import annotations

import argparse
import logging
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .main_window import MainWindow
from .theme import ACCENT, TEXT, build_qss
from .widgets import make_app_icon
from .workspace import (
    PRODUCT,
    Workspace,
    default_eft_root,
    default_settings_file,
    load_manager_settings,
    resource_path,
)


def _configure_logging() -> Path:
    base = Path.home() / "AppData" / "Local" / "XymphonyBepInExHan"
    try:
        base.mkdir(parents=True, exist_ok=True)
        log_path = base / "manager.log"
        logging.basicConfig(
            filename=str(log_path),
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
            encoding="utf-8",
        )
        return log_path
    except Exception:
        logging.basicConfig(level=logging.INFO)
        return base / "manager.log"


def parse_arguments(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(
        prog=PRODUCT,
        description="本地离线 BepInEx 配置汉化管理器",
        add_help=True,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--eft-root", type=Path, default=None, help="EFT 目录（默认自动定位 D:\\EFT 或 C:\\EFT）")
    parser.add_argument("--data-dir", type=Path, default=None, help="汉化插件数据目录")
    parser.add_argument("--config-dir", type=Path, default=None, help="BepInEx/config 目录")
    parser.add_argument("--settings", type=Path, default=None, help="管理器设置文件")
    parser.add_argument("--page", choices=("workbench", "catalog", "settings"), default="workbench")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--auto-pretranslate", dest="auto_enabled", action="store_true", default=None)
    group.add_argument("--no-auto-pretranslate", dest="auto_enabled", action="store_false")
    return parser.parse_known_args(argv)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    try:
        args, qt_args = parse_arguments(argv[1:])
    except SystemExit as exc:
        return int(exc.code or 0)

    log_path = _configure_logging()
    logging.info("starting manager %s; args=%r", __version__, vars(args))

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"Xymphony.ConfigZh.Manager.{__version__}")
        except Exception:
            pass

    app = QApplication.instance()
    if app is None:
        app = QApplication([argv[0]] + qt_args)
    app.setApplicationName(PRODUCT)
    app.setApplicationDisplayName(PRODUCT)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Xymphony")
    app.setStyle("Fusion")
    app.setWindowIcon(make_app_icon())
    # Apply the palette at application level as well: top-level QToolTip,
    # menus and modal dialogs do not reliably inherit a window-only stylesheet.
    app.setStyleSheet(build_qss())

    families = set(QFontDatabase.families())
    font_family = "Microsoft YaHei UI" if "Microsoft YaHei UI" in families else (
        "Microsoft YaHei" if "Microsoft YaHei" in families else app.font().family()
    )
    font = QFont(font_family)
    font.setPointSize(10)
    app.setFont(font)

    def excepthook(exc_type, exc_value, exc_tb) -> None:
        detail = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logging.error("unhandled UI error:\n%s", detail)
        try:
            QMessageBox.critical(
                None,
                PRODUCT,
                f"管理器遇到未处理的错误：\n{exc_value}\n\n详细信息已写入：\n{log_path}",
            )
        except Exception:
            pass

    sys.excepthook = excepthook
    try:
        settings_file = args.settings or default_settings_file()
        saved = load_manager_settings(settings_file)
        eft_root = args.eft_root
        if eft_root is None:
            saved_root = saved.get("eft_root")
            eft_root = Path(saved_root) if isinstance(saved_root, str) and saved_root.strip() else default_eft_root()
        data_dir = args.data_dir
        if data_dir is None:
            saved_plugin_dir = saved.get("plugin_dir")
            if isinstance(saved_plugin_dir, str) and saved_plugin_dir.strip():
                data_dir = Path(saved_plugin_dir)
        workspace = Workspace(
            eft_root=eft_root,
            data_dir=data_dir,
            config_dir=args.config_dir,
            catalog_path=resource_path("data/catalog.json"),
        )
        window = MainWindow(
            workspace,
            settings_file=settings_file,
            auto_enabled=args.auto_enabled,
        )
        page_index = {"workbench": 0, "catalog": 1, "settings": 2}[args.page]
        if page_index:
            window.nav_buttons[page_index].setChecked(True)
            window.switch_page(page_index)
        window.show()
        logging.info("window shown; eft=%s data=%s", workspace.eft_root, workspace.data_dir)
    except Exception:
        logging.exception("failed to start manager")
        try:
            QMessageBox.critical(
                None,
                PRODUCT,
                "管理器启动失败。\n\n" + traceback.format_exc(limit=4) + f"\n日志：{log_path}",
            )
        except Exception:
            pass
        return 1

    result = app.exec()
    logging.info("manager exited with %s", result)
    return int(result)


if __name__ == "__main__":
    raise SystemExit(main())
