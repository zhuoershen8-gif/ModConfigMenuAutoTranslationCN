from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QProcess, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .theme import build_qss
from .transfer import (
    IMPORT_MODE_LABELS,
    IMPORT_MODES,
    export_translation_file,
    preview_import,
)
from .transfer_dialog import ImportPreviewDialog
from .widgets import Divider, ModuleRow, StatCard, make_app_icon
from .workspace import (
    EDITION_LABEL,
    KIND_NAMES,
    KINDS,
    PLUGIN_FOLDER,
    PRODUCT,
    Workspace,
    default_eft_root,
    default_settings_file,
    has_han,
    load_manager_settings,
)


SOURCE_NAMES = {
    "base": "内置审校",
    "user": "用户覆盖",
    "auto": "自动待复核",
    "pending": "未翻译",
}
STATUS_NAMES = {"base": "已校对", "user": "用户覆盖", "auto": "待复核", "pending": "待翻译"}
ORIGIN_COLORS = {"base": "#147a66", "user": "#a36a1f", "auto": "#397aa2", "pending": "#8c9995"}
KIND_COLORS = {"section": "#8b5eab", "name": "#2675a4", "description": "#607b74", "option": "#a8722e"}


class MainWindow(QMainWindow):
    def __init__(
        self,
        workspace: Workspace,
        settings_file: Path | None = None,
        *,
        auto_enabled: bool | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.ws = workspace
        self.settings_file = Path(settings_file) if settings_file else default_settings_file()
        self.settings = self._read_settings()
        if auto_enabled is None:
            auto_enabled = bool(self.settings.get("auto_pretranslate", True))
        self.auto_pretranslate = bool(auto_enabled)
        self.translate_proc: QProcess | None = None
        self.translator_running = False
        self.translator_count = 0
        self.translator_error: str | None = None
        self._auto_attempted_pending: tuple[tuple[str, str], ...] | None = None
        self._last_signature = ""
        self._loading_table = False
        self._loading_editor = False
        self._entry_map: dict[tuple[str, str], dict] = {}
        self._module_name_map: dict[str, str] = {}
        self._overview: dict = {}
        self._entries_cache: list[dict] = []
        self._entry_key_by_row: list[tuple[str, str]] = []

        self.module_filter = "all"
        self.module_search = ""
        self.module_installed_scope = "all"
        self.selected_modules: set[str] = set()
        self.catalog_filter = "all"
        self.catalog_search = ""
        self.catalog_kind = "all"
        self.catalog_installed_scope = "all"
        self.catalog_module = "all"
        self._last_import_backup: Path | None = None
        self._last_import_expected_user: dict[tuple[str, str], str] | None = None
        self.active_key: tuple[str, str] | None = None
        self.current_running_state = "idle"

        self.setWindowTitle(f"{PRODUCT}  {__version__}")
        self.setWindowIcon(make_app_icon())
        self.setMinimumSize(1240, 760)
        self.resize(1560, 980)
        stylesheet = build_qss()
        self.setStyleSheet(stylesheet)
        application = QApplication.instance()
        if application is not None:
            # Tooltips, menus and modal dialogs are top-level windows and need
            # the application-level stylesheet to keep readable colours.
            application.setStyleSheet(stylesheet)

        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.hide_toast)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.refresh_catalog_view)
        self.translate_status_timer = QTimer(self)
        self.translate_status_timer.timeout.connect(self.update_translator_footer)
        self.watch_timer = QTimer(self)
        self.watch_timer.setInterval(2000)
        self.watch_timer.timeout.connect(self.poll_environment)

        self._build_ui()
        self._read_settings_into_ui()
        overview = self.ws.module_overview()
        self._overview = overview
        self.active_key = (self.ws.entries[0]["kind"], self.ws.entries[0]["source"]) if self.ws.entries else None
        self.refresh_all(reload=False)
        self._apply_runtime_state(self.ws.running_state())
        self.watch_timer.start()
        QTimer.singleShot(350, self.poll_environment)

    # ------------------------------------------------------------------ settings
    def _read_settings(self) -> dict:
        return load_manager_settings(self.settings_file)

    def _save_settings(self) -> None:
        try:
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "auto_pretranslate": self.auto_pretranslate,
                "version": __version__,
                "eft_root": str(self.ws.eft_root),
                "plugin_dir": str(self.ws.data_dir),
            }
            self.settings_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.settings = payload
        except Exception as exc:
            self.show_toast(f"保存设置失败：{exc}", error=True)

    def _read_settings_into_ui(self) -> None:
        self.auto_switch.setChecked(self.auto_pretranslate)
        self._update_auto_switch_text()
        self.path_root_value.setText(str(self.ws.eft_root))
        self.path_data_value.setText(str(self.ws.data_dir))

    def _update_auto_switch_text(self) -> None:
        self.auto_switch.setText("已开启" if self.auto_pretranslate else "已关闭")

    def on_auto_switch_clicked(self) -> None:
        self.auto_pretranslate = self.auto_switch.isChecked()
        self._update_auto_switch_text()
        self._save_settings()
        if self.auto_pretranslate:
            self._auto_attempted_pending = None
            self.show_toast("已开启新词条自动预翻译：仅在游戏与服务器均关闭时运行")
            QTimer.singleShot(100, self.poll_environment)
        else:
            self.show_toast("已关闭自动预翻译；仍可随时手动点击“离线补译”")
        self.update_controls()

    def reset_settings(self) -> None:
        default_root = default_eft_root()
        if not self._apply_locations(eft_root=default_root, data_dir=self._default_data_dir(default_root)):
            return
        self.auto_pretranslate = True
        self.auto_switch.setChecked(True)
        self._update_auto_switch_text()
        self._save_settings()
        self._auto_attempted_pending = None
        self.show_toast("已恢复默认设置与默认目录")
        QTimer.singleShot(100, self.poll_environment)

    def _default_data_dir(self, eft_root: Path) -> Path:
        return Path(eft_root) / "BepInEx" / "plugins" / PLUGIN_FOLDER

    @staticmethod
    def _same_path(left: Path, right: Path) -> bool:
        try:
            return Path(left).resolve(strict=False) == Path(right).resolve(strict=False)
        except Exception:
            return str(left).casefold() == str(right).casefold()

    def _apply_locations(self, *, eft_root: Path | None = None, data_dir: Path | None = None, message: str = "") -> bool:
        if self.translator_running:
            self.show_toast("离线翻译正在运行，请等待完成后再更改目录", error=True)
            return False
        try:
            self.ws.set_locations(eft_root=eft_root, data_dir=data_dir)
        except Exception as exc:
            self.show_toast(f"切换目录失败：{exc}", error=True)
            return False
        self.active_key = None
        self._auto_attempted_pending = None
        self._last_import_backup = None
        self._last_import_expected_user = None
        if hasattr(self, "undo_import_btn"):
            self.undo_import_btn.setEnabled(False)
            self.undo_import_btn.setToolTip("目录已切换；尚无新的导入")
        self._last_signature = ""
        self.refresh_all()
        self._save_settings()
        if message:
            self.show_toast(message)
        QTimer.singleShot(100, self.poll_environment)
        return True

    def choose_eft_root(self) -> None:
        if self.translator_running:
            self.show_toast("离线翻译正在运行，请等待完成后再更改目录", error=True)
            return
        start = self.ws.eft_root if self.ws.eft_root.is_dir() else Path.home()
        selected = QFileDialog.getExistingDirectory(self, "选择 EFT 游戏目录", str(start))
        if not selected:
            return
        new_root = Path(selected)
        old_root = self.ws.eft_root
        new_data = self.ws.data_dir
        if self._same_path(self.ws.data_dir, self._default_data_dir(old_root)):
            new_data = self._default_data_dir(new_root)
        detected = (new_root / "BepInEx").is_dir() or (new_root / "EscapeFromTarkov.exe").is_file()
        message = "已选择 EFT 游戏目录并重新扫描" + ("" if detected else "（未检测到 BepInEx 或游戏程序）")
        self._apply_locations(eft_root=new_root, data_dir=new_data, message=message)

    def choose_plugin_dir(self) -> None:
        if self.translator_running:
            self.show_toast("离线翻译正在运行，请等待完成后再更改目录", error=True)
            return
        start = self.ws.data_dir if self.ws.data_dir.is_dir() else self.ws.eft_root
        selected = QFileDialog.getExistingDirectory(self, "选择汉化插件目录", str(start))
        if not selected:
            return
        new_data = Path(selected)
        if self._same_path(new_data, self.ws.data_dir):
            self.show_toast("汉化插件目录没有变化")
            return
        self._apply_locations(data_dir=new_data, message="已选择汉化插件目录并重新扫描")

    def _update_path_labels(self) -> None:
        self.path_root_value.setText(str(self.ws.eft_root))
        self.path_data_value.setText(str(self.ws.data_dir))
        ready, _ = self.ws.pretranslation_ready()
        if self.ws.plugin_dll.is_file() and ready:
            self.install_status_value.setText(f"{__version__} 汉化组件已就位 · 可离线补译")
            self.install_status_value.setStyleSheet("color: #11715e; font-weight: 700;")
        elif self.ws.plugin_dll.is_file():
            self.install_status_value.setText("已检测到插件，但离线组件不完整")
            self.install_status_value.setStyleSheet("color: #a36a1f; font-weight: 700;")
        else:
            self.install_status_value.setText(f"当前目录未检测到 {__version__} 汉化插件")
            self.install_status_value.setStyleSheet("color: #a36a1f; font-weight: 700;")

    # ------------------------------------------------------------------ UI shell
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header())
        root_layout.addWidget(self._build_nav())

        content_wrap = QWidget()
        content_wrap.setObjectName("appRoot")
        content_layout = QVBoxLayout(content_wrap)
        content_layout.setContentsMargins(24, 17, 24, 12)
        content_layout.setSpacing(0)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_workbench_page())
        self.pages.addWidget(self._build_catalog_page())
        self.pages.addWidget(self._build_settings_page())
        content_layout.addWidget(self.pages, 1)
        root_layout.addWidget(content_wrap, 1)
        root_layout.addWidget(self._build_footer())

        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast.hide()

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(70)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(12)
        mark = QLabel("汉")
        mark.setObjectName("brandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(mark)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        title = QLabel(PRODUCT)
        title.setObjectName("brandTitle")
        sub = QLabel("CONFIGZH  ·  本地配置翻译工作台")
        sub.setObjectName("brandSub")
        brand_col.addWidget(title)
        brand_col.addWidget(sub)
        layout.addLayout(brand_col)
        layout.addStretch(1)
        self.state_pill = QLabel("● 本地离线 · 自动保存已开启")
        self.state_pill.setObjectName("headerPill")
        layout.addWidget(self.state_pill)
        small = QLabel(f"v{__version__}  ·  {EDITION_LABEL}")
        small.setObjectName("headerPill")
        layout.addWidget(small)
        return header

    def _build_nav(self) -> QFrame:
        nav = QFrame()
        nav.setObjectName("navBar")
        nav.setFixedHeight(50)
        layout = QHBoxLayout(nav)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(6)
        group = QButtonGroup(self)
        group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for index, title in enumerate(("开始 · 模组管理", "审校 · 词库对照", "设置 · 使用帮助")):
            btn = QPushButton(title)
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumWidth(138)
            btn.setMinimumHeight(47)
            group.addButton(btn)
            btn.clicked.connect(lambda checked=False, i=index: self.switch_page(i))
            layout.addWidget(btn)
            self.nav_buttons.append(btn)
        layout.addStretch(1)
        self.nav_hint = QLabel("工作区：正在读取…")
        self.nav_hint.setObjectName("navHint")
        self.nav_hint.setToolTip(str(self.ws.data_dir))
        layout.addWidget(self.nav_hint)
        self.nav_buttons[0].setChecked(True)
        return nav

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("footer")
        footer.setFixedHeight(34)
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(8)
        self.footer_dot = QLabel("●")
        self.footer_dot.setObjectName("statusDot")
        layout.addWidget(self.footer_dot)
        self.footer_text = QLabel("就绪")
        self.footer_text.setObjectName("footerText")
        layout.addWidget(self.footer_text)
        layout.addStretch(1)
        right = QLabel(f"{PRODUCT} v{__version__}  ·  本地离线  ·  配置值只读保护")
        right.setObjectName("footerText")
        layout.addWidget(right)
        return footer

    def switch_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        if index == 1:
            QTimer.singleShot(0, self.populate_catalog)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self._position_toast()

    # ------------------------------------------------------------------ workbench
    def _build_workbench_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        head = QHBoxLayout()
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = QLabel("模组列表")
        title.setObjectName("pageTitle")
        subtitle = QLabel("查看每个模组的汉化覆盖状态；按模组停用只影响配置界面文本，不改配置值，也不卸载任何模组。")
        subtitle.setObjectName("pageSubtitle")
        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        head.addLayout(text_col)
        head.addStretch(1)
        self.rescan_btn = QPushButton("⟳  重新扫描模组")
        self.rescan_btn.setObjectName("secondary")
        self.rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rescan_btn.clicked.connect(self.manual_rescan)
        head.addWidget(self.rescan_btn)
        self.pretranslate_btn = QPushButton("离线补译")
        self.pretranslate_btn.setObjectName("primary")
        self.pretranslate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pretranslate_btn.clicked.connect(lambda: self.start_pretranslation(auto=False))
        head.addWidget(self.pretranslate_btn)
        layout.addLayout(head)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self.module_cards = {
            "modules": StatCard("▦", "已扫描模组", "BepInEx 配置", "#0f8f78"),
            "done": StatCard("✓", "汉化完成", "全部词条已覆盖", "#16836c"),
            "native": StatCard("中", "原生中文", "无需翻译", "#3e7fa4"),
            "incomplete": StatCard("◷", "待补全", "仍缺少译文", "#c18a34"),
            "disabled": StatCard("×", "已停用显示汉化", "可随时恢复", "#7d908b"),
        }
        for key in ("modules", "done", "native", "incomplete", "disabled"):
            cards_row.addWidget(self.module_cards[key], 1)
        layout.addLayout(cards_row)

        toolbar = QFrame()
        toolbar.setObjectName("toolbarCard")
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(11, 9, 11, 9)
        toolbar_layout.setSpacing(7)
        toolbar_row1 = QHBoxLayout()
        toolbar_row1.setSpacing(7)
        self.module_search_edit = QLineEdit()
        self.module_search_edit.setObjectName("search")
        self.module_search_edit.setPlaceholderText("搜索模组名称或 GUID…")
        self.module_search_edit.setClearButtonEnabled(True)
        self.module_search_edit.setMinimumWidth(270)
        self.module_search_edit.setFixedHeight(36)
        self.module_search_edit.textChanged.connect(self.on_module_search_changed)
        toolbar_row1.addWidget(self.module_search_edit)
        self.module_installed_combo = QComboBox()
        self.module_installed_combo.setFixedHeight(36)
        self.module_installed_combo.setMinimumWidth(135)
        self.module_installed_combo.addItem("全部安装状态", "all")
        self.module_installed_combo.addItem("已安装", "installed")
        self.module_installed_combo.addItem("未安装", "uninstalled")
        self.module_installed_combo.setToolTip("以当前 EFT 目录的 BepInEx\\config 中是否有对应配置为准")
        self.module_installed_combo.currentIndexChanged.connect(self.on_module_installed_changed)
        toolbar_row1.addWidget(self.module_installed_combo)
        toolbar_row1.addStretch(1)
        self.selection_label = QLabel("已选 0 个")
        self.selection_label.setObjectName("muted")
        toolbar_row1.addWidget(self.selection_label)
        self.bulk_enable_btn = QPushButton("批量恢复汉化")
        self.bulk_enable_btn.setObjectName("softSuccess")
        self.bulk_enable_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bulk_enable_btn.clicked.connect(lambda: self.bulk_set_enabled(True))
        toolbar_row1.addWidget(self.bulk_enable_btn)
        self.bulk_disable_btn = QPushButton("批量停用汉化")
        self.bulk_disable_btn.setObjectName("softDanger")
        self.bulk_disable_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bulk_disable_btn.clicked.connect(lambda: self.bulk_set_enabled(False))
        toolbar_row1.addWidget(self.bulk_disable_btn)
        toolbar_layout.addLayout(toolbar_row1)

        toolbar_row2 = QHBoxLayout()
        toolbar_row2.setSpacing(7)
        filter_caption = QLabel("汉化状态")
        filter_caption.setObjectName("muted")
        toolbar_row2.addWidget(filter_caption)
        self.module_filter_btns: dict[str, QPushButton] = {}
        self.module_filter_group = QButtonGroup(self)
        self.module_filter_group.setExclusive(True)
        for key, text in (
            ("all", "全部"),
            ("done", "汉化完成"),
            ("native", "原生中文"),
            ("incomplete", "待补全"),
            ("disabled", "已停用"),
        ):
            btn = QPushButton(text)
            btn.setObjectName("filter")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key: self.set_module_filter(k))
            self.module_filter_group.addButton(btn)
            self.module_filter_btns[key] = btn
            toolbar_row2.addWidget(btn)
        self.module_filter_btns["all"].setChecked(True)
        toolbar_row2.addStretch(1)
        self.module_scope_hint = QLabel("顶部数量与筛选计数随当前搜索范围联动")
        self.module_scope_hint.setObjectName("muted")
        toolbar_row2.addWidget(self.module_scope_hint)
        toolbar_layout.addLayout(toolbar_row2)
        layout.addWidget(toolbar)

        table_card = QFrame()
        table_card.setObjectName("tableCard")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(1, 1, 1, 1)
        table_layout.setSpacing(0)
        header = QWidget()
        header.setFixedHeight(38)
        header.setStyleSheet(
            "background: #eff7f4; border-top-left-radius: 13px; border-top-right-radius: 13px;"
        )
        hl = QHBoxLayout(header)
        hl.setContentsMargins(6, 0, 8, 0)
        hl.setSpacing(8)
        prefix = QWidget()
        prefix.setFixedWidth(62)
        prefix.setStyleSheet("background: transparent;")
        hl.addWidget(prefix)
        for text, stretch, width in (
            ("模组名称 / GUID", 5, None),
            ("词条数", 0, 62),
            ("汉化进度", 4, None),
            ("显示状态", 0, 84),
            ("显示汉化", 0, 88),
        ):
            lbl = QLabel(text)
            lbl.setStyleSheet("color: #66827a; font-size: 11px; font-weight: 700; background: transparent;")
            if width is not None:
                lbl.setFixedWidth(width)
            if text == "词条数":
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            elif text in ("显示状态", "显示汉化"):
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if stretch:
                hl.addWidget(lbl, stretch)
            else:
                hl.addWidget(lbl)
        table_layout.addWidget(header)
        self.module_scroll = QScrollArea()
        self.module_scroll.setObjectName("moduleScroll")
        self.module_scroll.setWidgetResizable(True)
        self.module_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.module_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.module_container = QWidget()
        self.module_container.setStyleSheet("background: transparent;")
        self.module_layout = QVBoxLayout(self.module_container)
        self.module_layout.setContentsMargins(1, 1, 4, 2)
        self.module_layout.setSpacing(0)
        self.module_scroll.setWidget(self.module_container)
        table_layout.addWidget(self.module_scroll, 1)
        layout.addWidget(table_card, 1)
        return page

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def on_module_search_changed(self, text: str) -> None:
        self.module_search = text.strip().lower()
        self.selected_modules.clear()
        self.refresh_module_view()

    def on_module_installed_changed(self, index: int) -> None:
        self.module_installed_scope = self.module_installed_combo.itemData(index) or "all"
        self.selected_modules.clear()
        self.refresh_module_view()

    def _module_scope_rows(self) -> list[dict]:
        rows = []
        for module in self._overview.get("rows", []):
            if self.module_search and self.module_search not in module["name"].lower() and self.module_search not in module["guid"].lower():
                continue
            if self.module_installed_scope == "installed" and not module.get("installed", False):
                continue
            if self.module_installed_scope == "uninstalled" and module.get("installed", False):
                continue
            rows.append(module)
        return rows

    def refresh_module_view(self) -> None:
        """Cards and status filter counts follow the active search and install scope."""
        rows = self._module_scope_rows()
        counts = {
            "all": len(rows),
            "done": sum(1 for m in rows if m["state"] == "done"),
            "native": sum(1 for m in rows if m["state"] == "native"),
            "incomplete": sum(1 for m in rows if m["state"] == "incomplete"),
            "disabled": sum(1 for m in rows if m["state"] == "disabled"),
        }
        self.module_cards["modules"].set_value(counts["all"])
        self.module_cards["done"].set_value(counts["done"])
        self.module_cards["native"].set_value(counts["native"])
        self.module_cards["incomplete"].set_value(counts["incomplete"])
        self.module_cards["disabled"].set_value(counts["disabled"])
        filter_labels = {
            "all": "全部", "done": "汉化完成", "native": "原生中文",
            "incomplete": "待补全", "disabled": "已停用",
        }
        for key, base in filter_labels.items():
            if key in self.module_filter_btns:
                self.module_filter_btns[key].setText(f"{base} {counts[key]}")
        self.rebuild_module_rows()

    def set_module_filter(self, key: str) -> None:
        self.module_filter = key
        self.module_filter_btns[key].setChecked(True)
        self.selected_modules.clear()
        self.rebuild_module_rows()

    def rebuild_module_rows(self) -> None:
        self._clear_layout(self.module_layout)
        filtered = [
            m for m in self._module_scope_rows()
            if self.module_filter == "all" or m["state"] == self.module_filter
        ]
        if not filtered:
            empty = QLabel("没有符合筛选条件的模组。\n试试清空搜索或切换到“全部”，也可以重新扫描配置目录。")
            empty.setObjectName("editorEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(230)
            self.module_layout.addWidget(empty)
        else:
            for index, m in enumerate(filtered):
                row = ModuleRow(m, selected=m["guid"] in self.selected_modules)
                row.toggle_requested.connect(self.on_module_toggle)
                row.selection_changed.connect(self.on_module_selection_changed)
                self.module_layout.addWidget(row)
                if index != len(filtered) - 1:
                    self.module_layout.addWidget(Divider())
        self.module_layout.addStretch(1)
        self._update_selection_summary()

    def _update_selection_summary(self) -> None:
        n = len(self.selected_modules)
        self.selection_label.setText(f"已选 {n} 个")
        self.bulk_enable_btn.setEnabled(n > 0)
        self.bulk_disable_btn.setEnabled(n > 0)

    def on_module_selection_changed(self, guid: str, checked: bool) -> None:
        if checked:
            self.selected_modules.add(guid)
        else:
            self.selected_modules.discard(guid)
        self._update_selection_summary()

    def on_module_toggle(self, guid: str) -> None:
        module = next((m for m in self._overview["rows"] if m["guid"] == guid), None)
        if module is None:
            return
        # The row button offers the opposite action of the current state:
        # an enabled module can be disabled, and a disabled module restored.
        enable = bool(module["disabled"])
        self.ws.set_module_enabled(guid, enable)
        self.refresh_all(reload=False)
        name = module["name"]
        if enable:
            self.show_toast(f"已恢复「{name}」的配置汉化显示")
        else:
            self.show_toast(f"已停用「{name}」的配置汉化显示；原文与配置值保持不变")

    def bulk_set_enabled(self, enabled: bool) -> None:
        if not self.selected_modules:
            return
        guids = list(self.selected_modules)
        self.ws.set_modules_enabled(guids, enabled)
        self.selected_modules.clear()
        self.refresh_all(reload=False)
        action = "恢复汉化" if enabled else "停用汉化"
        self.show_toast(f"已为 {len(guids)} 个所选模组{action}；游戏运行时会自动刷新")

    def manual_rescan(self) -> None:
        self.ws.reload()
        self.refresh_all(reload=False)
        pending = len(self.ws.pending)
        if pending:
            self.show_toast(f"重新扫描完成：{len(self.ws.modules)} 个模组，发现 {pending} 条待翻译词条")
        else:
            self.show_toast(f"重新扫描完成：{len(self.ws.modules)} 个模组，当前没有待翻译词条")
        QTimer.singleShot(120, self.poll_environment)

    # ------------------------------------------------------------------ catalog page
    def _build_catalog_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        head = QHBoxLayout()
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = QLabel("词库中英对照")
        title.setObjectName("pageTitle")
        subtitle = QLabel("逐条校对英文原文与中文译文；修改保存到用户词库，不覆盖内置审校。")
        subtitle.setObjectName("pageSubtitle")
        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        head.addLayout(text_col)
        head.addStretch(1)
        self.undo_import_btn = QPushButton("撤销上次导入")
        self.undo_import_btn.setObjectName("secondary")
        self.undo_import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo_import_btn.setToolTip("尚未导入")
        self.undo_import_btn.setEnabled(False)
        self.undo_import_btn.clicked.connect(self.undo_last_import)
        head.addWidget(self.undo_import_btn)
        self.import_btn = QPushButton("导入翻译")
        self.import_btn.setObjectName("softSuccess")
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.setToolTip("从按模板命名的 TSV / 制表符文本导入；导入前逐行预览、核对冲突并自动备份")
        # QPushButton.clicked emits a checked bool.  Connecting it straight to
        # import_translations() would bind that bool to its optional path
        # argument, making Path(False) raise TypeError before the file picker
        # can open.  Drop the signal argument and use the picker path instead.
        self.import_btn.clicked.connect(lambda checked=False: self.import_translations())
        head.addWidget(self.import_btn)
        self.export_btn = QPushButton("导出词表")
        self.export_btn.setObjectName("secondary")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_menu = QMenu(self)
        export_menu.addAction("导出可回导的 TSV 词表（全部）…", self.export_catalog_tsv)
        export_menu.addAction("导出当前筛选结果…", self.export_filtered_catalog)
        export_menu.addAction("仅导出用户覆盖（跨机器迁移用）…", self.export_user_catalog)
        export_menu.addAction("兼容导出旧版 CSV（全部）…", self.export_catalog_csv)
        self.export_menu = export_menu
        self.export_btn.setMenu(export_menu)
        head.addWidget(self.export_btn)
        layout.addLayout(head)

        self.catalog_cards: dict[str, StatCard] = {
            "total": StatCard("≡", "词条总量", "四类字段去重", "#0f8f78"),
            "base": StatCard("✓", "内置审校", "随插件内置", "#16836c"),
            "user": StatCard("✎", "用户覆盖", "优先级最高", "#bd8535"),
            "auto": StatCard("◇", "自动待复核", "本地模型补译", "#3e7fa4"),
            "pending": StatCard("◷", "未翻译", "等待补全", "#7b8d88"),
        }
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        for key in ("total", "base", "user", "auto", "pending"):
            cards_row.addWidget(self.catalog_cards[key], 1)
        layout.addLayout(cards_row)

        toolbar = QFrame()
        toolbar.setObjectName("toolbarCard")
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(11, 9, 11, 9)
        toolbar_layout.setSpacing(7)
        catalog_row1 = QHBoxLayout()
        catalog_row1.setSpacing(7)
        self.catalog_search_edit = QLineEdit()
        self.catalog_search_edit.setObjectName("search")
        self.catalog_search_edit.setPlaceholderText("搜索英文原文或中文译文…")
        self.catalog_search_edit.setClearButtonEnabled(True)
        self.catalog_search_edit.setMinimumWidth(270)
        self.catalog_search_edit.setFixedHeight(36)
        self.catalog_search_edit.textChanged.connect(self.on_catalog_search_changed)
        catalog_row1.addWidget(self.catalog_search_edit, 2)
        self.kind_combo = QComboBox()
        self.kind_combo.setFixedHeight(36)
        self.kind_combo.setMinimumWidth(104)
        self.kind_combo.addItem("全部类型", "all")
        for kind in KINDS:
            self.kind_combo.addItem(KIND_NAMES[kind], kind)
        self.kind_combo.currentIndexChanged.connect(self.on_kind_changed)
        catalog_row1.addWidget(self.kind_combo)
        self.catalog_installed_combo = QComboBox()
        self.catalog_installed_combo.setFixedHeight(36)
        self.catalog_installed_combo.setMinimumWidth(128)
        self.catalog_installed_combo.addItem("全部安装状态", "all")
        self.catalog_installed_combo.addItem("已安装", "installed")
        self.catalog_installed_combo.addItem("未安装", "uninstalled")
        self.catalog_installed_combo.currentIndexChanged.connect(self.on_catalog_installed_changed)
        catalog_row1.addWidget(self.catalog_installed_combo)
        self.catalog_module_combo = QComboBox()
        self.catalog_module_combo.setFixedHeight(36)
        self.catalog_module_combo.setMinimumWidth(165)
        self.catalog_module_combo.setMaximumWidth(240)
        self.catalog_module_combo.addItem("全部模组", "all")
        self.catalog_module_combo.currentIndexChanged.connect(self.on_catalog_module_changed)
        catalog_row1.addWidget(self.catalog_module_combo)
        catalog_row1.addStretch(1)
        self.catalog_scope_hint = QLabel("")
        self.catalog_scope_hint.setObjectName("muted")
        catalog_row1.addWidget(self.catalog_scope_hint)
        toolbar_layout.addLayout(catalog_row1)

        catalog_row2 = QHBoxLayout()
        catalog_row2.setSpacing(7)
        source_caption = QLabel("译文来源")
        source_caption.setObjectName("muted")
        catalog_row2.addWidget(source_caption)
        self.catalog_filter_btns: dict[str, QPushButton] = {}
        self.catalog_filter_group = QButtonGroup(self)
        self.catalog_filter_group.setExclusive(True)
        for key, text in (
            ("all", "全部"),
            ("pending", "未翻译"),
            ("user", "用户覆盖"),
            ("auto", "自动待复核"),
            ("base", "内置审校"),
        ):
            btn = QPushButton(text)
            btn.setObjectName("filter")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key: self.set_catalog_filter(k))
            self.catalog_filter_group.addButton(btn)
            self.catalog_filter_btns[key] = btn
            catalog_row2.addWidget(btn)
        self.catalog_filter_btns["all"].setChecked(True)
        catalog_row2.addStretch(1)
        self.table_count_label = QLabel("显示 0 / 0 条")
        self.table_count_label.setObjectName("muted")
        catalog_row2.addWidget(self.table_count_label)
        toolbar_layout.addLayout(catalog_row2)
        layout.addWidget(toolbar)

        body = QHBoxLayout()
        body.setSpacing(14)
        table_card = QFrame()
        table_card.setObjectName("tableCard")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(1, 1, 1, 1)
        table_layout.setSpacing(0)
        self.entry_table = QTableWidget(0, 6)
        self.entry_table.setHorizontalHeaderLabels(["类型", "所属模组", "英文原文", "中文译文", "来源", "状态"])
        self.entry_table.verticalHeader().setVisible(False)
        self.entry_table.verticalHeader().setDefaultSectionSize(38)
        self.entry_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.entry_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.entry_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.entry_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.entry_table.setShowGrid(False)
        self.entry_table.setAlternatingRowColors(True)
        self.entry_table.setWordWrap(False)
        header = self.entry_table.horizontalHeader()
        header.setHighlightSections(False)
        header.setFixedHeight(38)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.entry_table.setColumnWidth(0, 58)
        self.entry_table.setColumnWidth(1, 156)
        self.entry_table.setColumnWidth(2, 245)
        self.entry_table.setColumnWidth(4, 86)
        self.entry_table.setColumnWidth(5, 74)
        self.entry_table.itemSelectionChanged.connect(self.on_table_selection_changed)
        table_layout.addWidget(self.entry_table)
        body.addWidget(table_card, 1)

        editor = QFrame()
        editor.setObjectName("editorCard")
        editor.setMinimumWidth(350)
        editor.setMaximumWidth(390)
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(18, 16, 18, 16)
        editor_layout.setSpacing(10)
        head_row = QHBoxLayout()
        editor_title = QLabel("人工纠错")
        editor_title.setObjectName("sectionTitle")
        head_row.addWidget(editor_title)
        head_row.addStretch(1)
        self.editor_saved_hint = QLabel("")
        self.editor_saved_hint.setObjectName("editorHint")
        head_row.addWidget(self.editor_saved_hint)
        editor_layout.addLayout(head_row)

        self.editor_empty = QLabel("←  从左侧选择一条词条\n\n即可在这里查看原文并校对中文译文")
        self.editor_empty.setObjectName("editorEmpty")
        self.editor_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.editor_empty.setWordWrap(True)
        self.editor_empty.setMinimumHeight(340)
        editor_layout.addWidget(self.editor_empty, 1)

        self.editor_body = QWidget()
        eb = QVBoxLayout(self.editor_body)
        eb.setContentsMargins(0, 0, 0, 0)
        eb.setSpacing(9)
        module_row = QHBoxLayout()
        self.editor_module = QLabel("")
        self.editor_module.setObjectName("editorModule")
        self.editor_module.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        module_row.addWidget(self.editor_module, 1)
        self.editor_type = QLabel("")
        self.editor_type.setObjectName("editorType")
        module_row.addWidget(self.editor_type)
        eb.addLayout(module_row)
        self.editor_origin = QLabel("")
        self.editor_origin.setObjectName("editorOriginBase")
        self.editor_origin.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        origin_row = QHBoxLayout()
        origin_row.addWidget(self.editor_origin)
        origin_row.addStretch(1)
        eb.addLayout(origin_row)

        source_label = QLabel("英文原文（只读）")
        source_label.setObjectName("fieldLabel")
        eb.addWidget(source_label)
        self.editor_source_text = QTextEdit()
        self.editor_source_text.setObjectName("editorSourceText")
        self.editor_source_text.setReadOnly(True)
        self.editor_source_text.setFixedHeight(82)
        self.editor_source_text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        eb.addWidget(self.editor_source_text)

        trans_label_row = QHBoxLayout()
        trans_label = QLabel("中文译文（可直接修改）")
        trans_label.setObjectName("fieldLabel")
        trans_label_row.addWidget(trans_label)
        trans_label_row.addStretch(1)
        self.editor_char_count = QLabel("")
        self.editor_char_count.setObjectName("editorHint")
        trans_label_row.addWidget(self.editor_char_count)
        eb.addLayout(trans_label_row)
        self.translation_edit = QTextEdit()
        self.translation_edit.setObjectName("translationEditor")
        self.translation_edit.setAcceptRichText(False)
        self.translation_edit.setPlaceholderText("输入中文译文…")
        self.translation_edit.setFixedHeight(108)
        self.translation_edit.setTabChangesFocus(True)
        self.translation_edit.textChanged.connect(self.on_translation_text_changed)
        self.translation_edit.installEventFilter(self)
        eb.addWidget(self.translation_edit)
        self.editor_hint = QLabel("Ctrl + Enter 保存 · 保存后写入用户词库，并优先于内置审校与自动译文。")
        self.editor_hint.setObjectName("editorHint")
        self.editor_hint.setWordWrap(True)
        eb.addWidget(self.editor_hint)
        self.editor_feedback = QLabel("")
        self.editor_feedback.setObjectName("editorHint")
        eb.addWidget(self.editor_feedback)
        eb.addStretch(1)
        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("保存修改")
        self.save_btn.setObjectName("primary")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_current_translation)
        btn_row.addWidget(self.save_btn, 1)
        self.restore_btn = QPushButton("恢复默认")
        self.restore_btn.setObjectName("secondary")
        self.restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.restore_btn.setToolTip("删除此条目的用户覆盖，恢复为内置审校或自动/原文")
        self.restore_btn.clicked.connect(self.restore_current_translation)
        btn_row.addWidget(self.restore_btn)
        eb.addLayout(btn_row)
        editor_layout.addWidget(self.editor_body)
        editor_layout.addStretch(1)
        self.editor_body.hide()
        body.addWidget(editor)
        layout.addLayout(body, 1)
        return page

    def on_catalog_search_changed(self, text: str) -> None:
        self.catalog_search = text.strip().lower()
        self.search_timer.start(160)

    def on_kind_changed(self, index: int) -> None:
        self.catalog_kind = self.kind_combo.itemData(index) or "all"
        self.refresh_catalog_view()

    def on_catalog_installed_changed(self, index: int) -> None:
        self.catalog_installed_scope = self.catalog_installed_combo.itemData(index) or "all"
        self.refresh_catalog_view()

    def on_catalog_module_changed(self, index: int) -> None:
        self.catalog_module = self.catalog_module_combo.itemData(index) or "all"
        self.refresh_catalog_view()

    def _populate_catalog_module_combo(self) -> None:
        if not hasattr(self, "catalog_module_combo"):
            return
        current = self.catalog_module
        self.catalog_module_combo.blockSignals(True)
        self.catalog_module_combo.clear()
        self.catalog_module_combo.addItem("全部模组", "all")
        for module in sorted(self.ws.modules, key=lambda m: m["name"].lower()):
            installed = "" if module.get("installed", False) else "（未安装）"
            self.catalog_module_combo.addItem(f"{module['name']}{installed}", module["guid"])
        position = self.catalog_module_combo.findData(current)
        if position < 0:
            position = 0
            current = "all"
        self.catalog_module_combo.setCurrentIndex(position)
        self.catalog_module_combo.blockSignals(False)
        self.catalog_module = current

    def set_catalog_filter(self, key: str) -> None:
        self.catalog_filter = key
        self.catalog_filter_btns[key].setChecked(True)
        self.populate_catalog()

    def _catalog_scope_entries(self) -> list[dict]:
        """Entries in the active search / type / install / module scope.

        Overview cards and the source-filter counts are calculated from this
        list, so changing the search updates every counter together.
        """
        installed = getattr(self.ws, "installed_guids", set())
        result = []
        for entry in self._entries_cache:
            if self.catalog_kind != "all" and entry["kind"] != self.catalog_kind:
                continue
            if self.catalog_search:
                q = self.catalog_search
                if q not in entry["source"].lower() and q not in (entry["translation"] or "").lower():
                    continue
            if self.catalog_module != "all" and self.catalog_module not in entry["modules"]:
                continue
            if self.catalog_installed_scope != "all":
                is_installed = any(g.casefold() in installed for g in entry["modules"])
                if self.catalog_installed_scope == "installed" and not is_installed:
                    continue
                if self.catalog_installed_scope == "uninstalled" and is_installed:
                    continue
            result.append(entry)
        return result

    def _filtered_entries(self) -> list[dict]:
        result = []
        for entry in self._catalog_scope_entries():
            origin = entry["origin"]
            if self.catalog_filter == "pending" and origin != "pending":
                continue
            if self.catalog_filter == "user" and origin != "user":
                continue
            if self.catalog_filter == "auto" and origin != "auto":
                continue
            if self.catalog_filter == "base" and entry["base"] is None:
                continue
            result.append(entry)
        return result

    def refresh_catalog_view(self) -> None:
        if not hasattr(self, "entry_table"):
            return
        scope = self._catalog_scope_entries()
        counts = {
            "total": len(scope),
            "all": len(scope),
            "base": sum(1 for e in scope if e["base"] is not None),
            "user": sum(1 for e in scope if e["origin"] == "user"),
            "auto": sum(1 for e in scope if e["origin"] == "auto"),
            "pending": sum(1 for e in scope if e["origin"] == "pending"),
        }
        for key in ("total", "base", "user", "auto", "pending"):
            self.catalog_cards[key].set_value(counts[key])
        cat_filter_base = {"all": "全部", "pending": "未翻译", "user": "用户覆盖", "auto": "自动待复核", "base": "内置审校"}
        for key, base in cat_filter_base.items():
            self.catalog_filter_btns[key].setText(f"{base} {counts[key]}")
        self.catalog_scope_hint.setText(f"当前词库范围 {counts['total']} 条")
        self.populate_catalog()

    @staticmethod
    def _single_line(text: str | None) -> str:
        if not text:
            return ""
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ↵ ").replace("\t", " ")

    def _module_display(self, entry: dict) -> tuple[str, str]:
        names = [self._module_name_map.get(g, g) for g in entry["modules"]]
        if not names:
            return "—", "—"
        if len(names) == 1:
            return names[0], names[0]
        return f"{names[0]} +{len(names) - 1}", "\n".join(names)

    def populate_catalog(self) -> None:
        if self._loading_table or not hasattr(self, "entry_table"):
            return
        self._loading_table = True
        table = self.entry_table
        table.blockSignals(True)
        try:
            entries = self._filtered_entries()
            self._entry_key_by_row = []
            table.setUpdatesEnabled(False)
            table.setRowCount(0)
            table.setRowCount(len(entries))
            for row, entry in enumerate(entries):
                key = (entry["kind"], entry["source"])
                self._entry_key_by_row.append(key)
                origin = entry["origin"]
                module_text, module_tip = self._module_display(entry)
                translation = entry["translation"]
                shown_target = self._single_line(translation) if translation is not None else "— 待翻译 —"
                values = [
                    KIND_NAMES.get(entry["kind"], entry["kind"]),
                    module_text,
                    self._single_line(entry["source"]),
                    shown_target,
                    SOURCE_NAMES[origin],
                    STATUS_NAMES[origin],
                ]
                for col, text in enumerate(values):
                    item = QTableWidgetItem(text)
                    item.setData(Qt.ItemDataRole.UserRole, key)
                    if col == 0:
                        item.setForeground(QColor(KIND_COLORS.get(entry["kind"], "#607b74")))
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    elif col == 1:
                        item.setToolTip(module_tip)
                    elif col == 2:
                        item.setToolTip(entry["source"])
                    elif col == 3:
                        item.setToolTip(translation or "尚未翻译")
                        if translation is None:
                            item.setForeground(QColor("#96a5a1"))
                    elif col == 4:
                        item.setForeground(QColor(ORIGIN_COLORS[origin]))
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    elif col == 5:
                        item.setForeground(QColor(ORIGIN_COLORS[origin]))
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    table.setItem(row, col, item)
            target_row = None
            if self.active_key is not None:
                try:
                    target_row = self._entry_key_by_row.index(self.active_key)
                except ValueError:
                    target_row = None
            if target_row is None:
                self.active_key = None
            self.table_count_label.setText(f"显示 {len(entries)} / {len(self._catalog_scope_entries())} 条")
            if target_row is not None:
                table.selectRow(target_row)
                table.scrollToItem(table.item(target_row, 3), QAbstractItemView.ScrollHint.PositionAtCenter)
        finally:
            table.setUpdatesEnabled(True)
            table.blockSignals(False)
            self._loading_table = False
        if self.active_key is not None:
            self._load_editor(self.active_key)
        else:
            self._show_editor_empty()

    def on_table_selection_changed(self) -> None:
        if self._loading_table:
            return
        rows = self.entry_table.selectionModel().selectedRows() if self.entry_table.selectionModel() else []
        if not rows:
            return
        row = rows[0].row()
        if 0 <= row < len(self._entry_key_by_row):
            self.active_key = self._entry_key_by_row[row]
            self._load_editor(self.active_key)

    def _show_editor_empty(self) -> None:
        self.editor_body.hide()
        self.editor_empty.show()
        self.editor_saved_hint.setText("")

    def _repolish(self, widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _load_editor(self, key: tuple[str, str]) -> None:
        entry = self._entry_map.get(key)
        if entry is None:
            self._show_editor_empty()
            return
        self._loading_editor = True
        try:
            origin = entry["origin"]
            module_text, module_tip = self._module_display(entry)
            self.editor_module.setText(module_text)
            self.editor_module.setToolTip(module_tip)
            self.editor_type.setText(KIND_NAMES.get(entry["kind"], entry["kind"]))
            self.editor_origin.setObjectName(f"editorOrigin{origin.capitalize()}")
            self.editor_origin.setText(
                {"base": "来源：内置审校 · 已覆盖", "user": "来源：用户覆盖 · 优先级最高",
                 "auto": "来源：自动待复核 · 可改为用户覆盖", "pending": "来源：尚未翻译"}[origin]
            )
            self._repolish(self.editor_origin)
            self.editor_source_text.setPlainText(entry["source"])
            self.translation_edit.setPlainText(entry["translation"] or "")
            self.editor_char_count.setText(f"{len(entry['translation'] or '')} 字")
            self.save_btn.setEnabled(False)
            self.restore_btn.setEnabled(origin == "user")
            self.editor_feedback.setText("")
            if origin == "pending":
                self.editor_hint.setText("此条尚未翻译。输入中文并保存后，会优先使用“用户覆盖”；Ctrl + Enter 可直接保存。")
            elif origin == "auto":
                self.editor_hint.setText("自动译文仅供辅助，建议人工复核；保存会记为“用户覆盖”，不覆盖内置审校。")
            elif origin == "user":
                self.editor_hint.setText("当前使用你的用户译文。可继续修改；恢复默认会删除此条用户覆盖。")
            else:
                self.editor_hint.setText("Ctrl + Enter 保存 · 修改会写入用户词库，并优先于内置审校与自动译文。")
            self.editor_saved_hint.setText("")
            self.editor_empty.hide()
            self.editor_body.show()
        finally:
            self._loading_editor = False

    def _current_editor_target(self) -> str:
        return self.translation_edit.toPlainText().replace("\r\n", "\n").replace("\r", "\n").strip("\n")

    def on_translation_text_changed(self) -> None:
        if self._loading_editor:
            return
        text = self.translation_edit.toPlainText()
        self.editor_char_count.setText(f"{len(text)} 字")
        entry = self._entry_map.get(self.active_key) if self.active_key else None
        if entry is None:
            return
        original = entry["translation"] or ""
        changed = text.replace("\r\n", "\n").replace("\r", "\n") != original
        self.save_btn.setEnabled(bool(text.strip()) and changed)
        if changed:
            self.editor_feedback.setText("● 有未保存的修改")
            self.editor_saved_hint.setText("未保存")
        else:
            self.editor_feedback.setText("")
            self.editor_saved_hint.setText("")

    def save_current_translation(self) -> bool:
        if self.active_key is None:
            return False
        entry = self._entry_map.get(self.active_key)
        if entry is None:
            return False
        target = self._current_editor_target()
        if not target.strip():
            self.show_toast("译文不能为空；如需停用整组汉化，请到模组列表切换", error=True)
            return False
        key = self.active_key
        try:
            outcome = self.ws.set_translation(key[0], key[1], target)
        except Exception as exc:
            self.show_toast(f"保存失败：{exc}", error=True)
            return False
        self.refresh_all(reload=False)
        self.editor_saved_hint.setText("已保存")
        if outcome == "restored":
            self.show_toast("译文与内置审校一致，已自动移除冗余的用户覆盖")
        else:
            self.show_toast("已保存到用户词库；游戏运行时将自动热刷新")
        return True

    def restore_current_translation(self) -> None:
        if self.active_key is None:
            return
        was_user = self.ws.restore_translation(*self.active_key)
        if not was_user:
            return
        self.refresh_all(reload=False)
        self.show_toast("已恢复默认译文；用户覆盖已删除")

    def eventFilter(self, watched, event) -> bool:
        if (
            getattr(self, "translation_edit", None) is watched
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        ):
            self.save_current_translation()
            return True
        return super().eventFilter(watched, event)

    def export_catalog_csv(self) -> None:
        default = str(Path.home() / "Desktop" / f"{PRODUCT}_词表.csv")
        filename, _ = QFileDialog.getSaveFileName(self, "导出词表", default, "CSV 文件 (*.csv)")
        if not filename:
            return
        try:
            count = self.ws.export_entries_csv(Path(filename))
        except Exception as exc:
            self.show_toast(f"导出失败：{exc}", error=True)
            return
        self.show_toast(f"已导出 {count} 条词条到 {filename}")

    def export_catalog_tsv(self) -> None:
        default = str(Path.home() / "Desktop" / f"{PRODUCT}_翻译词表.tsv")
        filename, _ = QFileDialog.getSaveFileName(
            self, "导出可编辑翻译词表", default, "TSV 表格 (*.tsv);;文本文件 (*.txt)"
        )
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() not in (".tsv", ".txt"):
            path = path.with_suffix(".tsv")
        try:
            count = export_translation_file(path, self._entries_cache)
        except Exception as exc:
            self.show_toast(f"导出失败：{exc}", error=True)
            return
        self.show_toast(f"已导出 {count} 条到 {path.name}；可用 Excel / WPS 编辑，再从这里导入预览")

    def export_filtered_catalog(self) -> None:
        default = str(Path.home() / "Desktop" / f"{PRODUCT}_当前筛选.tsv")
        filename, _ = QFileDialog.getSaveFileName(
            self, "导出当前筛选结果", default, "TSV 表格 (*.tsv);;文本文件 (*.txt)"
        )
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() not in (".tsv", ".txt"):
            path = path.with_suffix(".tsv")
        entries = self._filtered_entries()
        if not entries:
            self.show_toast("当前筛选结果为空，没有可导出的词条", error=True)
            return
        try:
            count = export_translation_file(path, entries)
        except Exception as exc:
            self.show_toast(f"导出失败：{exc}", error=True)
            return
        self.show_toast(f"已导出当前筛选的 {count} 条到 {path.name}")

    def export_user_catalog(self) -> None:
        entries = [e for e in self._entries_cache if e["origin"] == "user"]
        if not entries:
            self.show_toast("当前没有用户覆盖词条可导出")
            return
        default = str(Path.home() / "Desktop" / "translations.user.tsv")
        filename, _ = QFileDialog.getSaveFileName(
            self, "仅导出用户覆盖", default, "TSV 表格 (*.tsv);;文本文件 (*.txt)"
        )
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() not in (".tsv", ".txt"):
            path = path.with_suffix(".tsv")
        try:
            count = export_translation_file(path, entries)
        except Exception as exc:
            self.show_toast(f"导出失败：{exc}", error=True)
            return
        self.show_toast(f"已导出 {count} 条用户覆盖到 {path.name}")

    def import_translations(self, path: str | Path | None = None) -> bool:
        if self.translator_running:
            self.show_toast("离线补译进行中，请等本批完成后再导入", error=True)
            return False
        # Defensive guard for a checked signal delivered by older bindings or
        # programmatic clicks: a bool is never a filesystem path.
        if isinstance(path, bool):
            path = None
        selected = Path(path) if path is not None else None
        if selected is None:
            default = str(Path.home() / "Desktop" / f"{PRODUCT}_翻译词表.tsv")
            filename, _ = QFileDialog.getOpenFileName(
                self,
                "选择要导入的翻译词表",
                default,
                "TSV 表格 (*.tsv *.txt *.csv);;所有文件 (*)",
            )
            if not filename:
                return False
            selected = Path(filename)
        try:
            # Validate once before opening the modal so a malformed file fails immediately.
            preview_import(selected, self._entry_map, "safe")
            dialog = ImportPreviewDialog(selected, self._entry_map, self, mode="safe")
        except Exception as exc:
            self.show_toast(f"无法读取导入文件：{exc}", error=True)
            return False
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        updates = dialog.selected_updates()
        if not updates:
            self.show_toast("预览中没有可导入的变更", error=True)
            return False
        try:
            result = self.ws.apply_imported_updates(updates)
        except Exception as exc:
            self.show_toast(f"导入失败，用户词库已回滚：{exc}", error=True)
            self.refresh_all(reload=False)
            return False
        self._last_import_backup = result["backup"]
        self._last_import_expected_user = dict(self.ws.user)
        self.undo_import_btn.setEnabled(True)
        self.undo_import_btn.setToolTip(f"恢复到导入前状态；备份：{result['backup'].name}")
        self.refresh_all(reload=False)
        self.show_toast(
            f"已导入 {result['imported']} 条到用户词库；已自动备份。游戏运行时将自动热刷新"
        )
        return True

    def undo_last_import(self) -> bool:
        if self._last_import_backup is None:
            return False
        answer = QMessageBox.question(
            self,
            "撤销上次导入",
            "将把 translations.user.tsv 恢复到上次导入之前的状态。\n"
            "导入之后进行的手动词库修改也会一并还原；内置审校、自动词库和配置值不受影响。\n\n继续撤销吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        try:
            self.ws.undo_user_backup(self._last_import_backup)
        except Exception as exc:
            self.show_toast(f"撤销失败：{exc}", error=True)
            return False
        self._last_import_backup = None
        self._last_import_expected_user = None
        self.undo_import_btn.setEnabled(False)
        self.undo_import_btn.setToolTip("已撤销；尚无新的导入")
        self.refresh_all(reload=False)
        self.show_toast("已撤销上次导入并恢复此前的用户词库；游戏运行时将自动热刷新")
        return True

    # ------------------------------------------------------------------ settings page
    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        title = QLabel("设置与使用帮助")
        title.setObjectName("pageTitle")
        subtitle = QLabel("离线运行、本地保存。可手动选择 EFT 游戏目录和汉化插件目录；管理器只改词库文件和模组显示开关，从不写入任何配置值。")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        body = QHBoxLayout()
        body.setSpacing(14)
        left = QFrame()
        left.setObjectName("settingsCard")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(24, 20, 24, 20)
        ll.setSpacing(12)
        st = QLabel("自动补译与本地路径")
        st.setObjectName("sectionTitle")
        ll.addWidget(st)

        auto_row = QHBoxLayout()
        auto_col = QVBoxLayout()
        auto_col.setSpacing(4)
        auto_title = QLabel("自动预翻译新发现的词条")
        auto_title.setObjectName("settingTitle")
        auto_desc = QLabel(
            "扫到新的 BepInEx 配置模组时，只在游戏与 SPT 服务器都未运行时调用本地 CPU 模型补译；"
            "只翻译四类界面文本，不读取也不改动配置值。"
        )
        auto_desc.setObjectName("settingDesc")
        auto_desc.setWordWrap(True)
        auto_col.addWidget(auto_title)
        auto_col.addWidget(auto_desc)
        auto_row.addLayout(auto_col, 1)
        self.auto_switch = QPushButton("已开启")
        self.auto_switch.setObjectName("autoSwitch")
        self.auto_switch.setCheckable(True)
        self.auto_switch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_switch.setFixedWidth(96)
        self.auto_switch.toggled.connect(self.on_auto_switch_clicked)
        auto_row.addWidget(self.auto_switch, 0, Qt.AlignmentFlag.AlignTop)
        ll.addLayout(auto_row)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: #e2ece9; border: none;")
        ll.addWidget(sep)

        for title_text, attr, button_text, callback, open_text in (
            (
                "EFT 游戏目录",
                "path_root_value",
                "选择 EFT 游戏目录",
                self.choose_eft_root,
                "打开游戏目录",
            ),
            (
                "汉化插件目录（词库也保存在这里）",
                "path_data_value",
                "选择汉化插件目录",
                self.choose_plugin_dir,
                "打开插件目录",
            ),
        ):
            lbl = QLabel(title_text)
            lbl.setObjectName("fieldLabel")
            ll.addWidget(lbl)
            value = QLabel("")
            value.setObjectName("fieldValue")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            setattr(self, attr, value)
            ll.addWidget(value)
            pick_row = QHBoxLayout()
            pick_btn = QPushButton(button_text)
            pick_btn.setObjectName("primary")
            pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            pick_btn.clicked.connect(callback)
            open_btn = QPushButton(open_text)
            open_btn.setObjectName("secondary")
            open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            open_btn.clicked.connect(
                lambda checked=False, root_dir=(attr == "path_root_value"): self.open_local_path(
                    self.ws.eft_root if root_dir else self.ws.data_dir
                )
            )
            pick_row.addWidget(pick_btn)
            pick_row.addWidget(open_btn)
            pick_row.addStretch(1)
            ll.addLayout(pick_row)
            if attr == "path_root_value":
                self.choose_root_btn = pick_btn
            else:
                self.choose_data_btn = pick_btn
        install_label = QLabel("组件状态")
        install_label.setObjectName("fieldLabel")
        ll.addWidget(install_label)
        self.install_status_value = QLabel("")
        self.install_status_value.setWordWrap(True)
        self.install_status_value.setObjectName("fieldValue")
        ll.addWidget(self.install_status_value)
        ll.addStretch(1)
        reset_btn = QPushButton("恢复默认设置")
        reset_btn.setObjectName("ghost")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self.reset_settings)
        self.reset_btn = reset_btn
        ll.addWidget(reset_btn, 0, Qt.AlignmentFlag.AlignLeft)
        body.addWidget(left, 5)

        right = QFrame()
        right.setObjectName("settingsCard")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(24, 20, 24, 20)
        rl.setSpacing(12)
        rt = QLabel("使用说明")
        rt.setObjectName("sectionTitle")
        rl.addWidget(rt)
        steps = [
            ("01", "先关游戏再补译", "启动管理器会自动扫描 BepInEx 配置。新模组的自动预翻译只在游戏和服务器都未运行时启动。"),
            ("02", "模组级显示开关", "在工作台点击“停用汉化”只恢复该模组的英文原文显示，不卸载模组、不改配置值；随时可以恢复。"),
            ("03", "词库校对会热刷新", "在词库页修改译文，Ctrl+Enter 保存到用户词库。游戏内 F12 配置界面会自动重建，不需要重启。"),
            ("04", "离线模型补全新文本", "未收录文本由随附的本地 CTranslate2 模型补译并标记“待复核”。它不联网，译文可能生硬，建议校对。"),
        ]
        for num, heading, desc in steps:
            row = QHBoxLayout()
            badge = QLabel(num)
            badge.setFixedSize(34, 34)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(
                "background: #e8f5f1; color: #0e7b67; border-radius: 10px; font-size: 11px; font-weight: 800;"
            )
            row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(2)
            htitle = QLabel(heading)
            htitle.setObjectName("settingTitle")
            hdesc = QLabel(desc)
            hdesc.setObjectName("settingDesc")
            hdesc.setWordWrap(True)
            col.addWidget(htitle)
            col.addWidget(hdesc)
            row.addLayout(col, 1)
            rl.addLayout(row)
        banner = QFrame()
        banner.setObjectName("dropBanner")
        bl = QVBoxLayout(banner)
        bl.setContentsMargins(14, 11, 14, 11)
        bl.setSpacing(4)
        btitle = QLabel("译文优先级")
        btitle.setStyleSheet("font-weight: 700; color: #24594f; background: transparent;")
        bdesc = QLabel("用户覆盖  >  内置人工审校  >  自动词库  >  英文原文\n内置审校始终保留；用户修改只写入 translations.user.tsv。")
        bdesc.setObjectName("dropBannerText")
        bdesc.setWordWrap(True)
        bl.addWidget(btitle)
        bl.addWidget(bdesc)
        rl.addWidget(banner)
        rl.addStretch(1)
        local = QLabel("● 无网络请求  ·  ● 配置值只读  ·  ● 修改本地保存")
        local.setObjectName("muted")
        rl.addWidget(local)
        body.addWidget(right, 6)
        layout.addLayout(body, 1)
        return page

    def open_local_path(self, path: Path) -> None:
        if not Path(path).exists():
            self.show_toast(f"目录尚不存在：{path}", error=True)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # ------------------------------------------------------------------ refresh / env
    def _workspace_signature(self) -> str:
        payload = (
            tuple(
                (m["guid"], len(m.get("candidate_keys", [])), m.get("config_rows", 0), m.get("installed", False))
                for m in self.ws.modules
            ),
            tuple(sorted(self.ws.user.items())),
            tuple(sorted(self.ws.auto.items())),
            tuple(sorted(self.ws.disabled)),
        )
        return hashlib.sha256(repr(payload).encode("utf-8", "surrogatepass")).hexdigest()

    def refresh_all(self, *, reload: bool = True) -> None:
        if reload:
            self.ws.reload()
        self._entries_cache = list(self.ws.entries)
        self._entry_map = {(e["kind"], e["source"]): e for e in self._entries_cache}
        self._module_name_map = {m["guid"]: m["name"] for m in self.ws.modules}
        overview = self.ws.module_overview()
        self._overview = overview
        valid_guids = {m["guid"] for m in self.ws.modules}
        self.selected_modules.intersection_update(valid_guids)
        self.refresh_module_view()
        self._populate_catalog_module_combo()
        self.refresh_catalog_view()
        self._update_path_labels()
        self.update_controls()
        self.nav_hint.setText(f"工作区：{self.ws.data_dir}")
        self.nav_hint.setToolTip(str(self.ws.data_dir))
        self._last_signature = self._workspace_signature()

    def update_controls(self) -> None:
        ready, missing = self.ws.pretranslation_ready()
        pending = len(self.ws.pending)
        for location_button in (self.choose_root_btn, self.choose_data_btn, self.reset_btn):
            location_button.setEnabled(not self.translator_running)
        if self.translator_running:
            self.pretranslate_btn.setText("离线补译中…")
            self.pretranslate_btn.setEnabled(False)
            self.pretranslate_btn.setToolTip("正在本地离线补译，请稍候")
        elif not ready:
            self.pretranslate_btn.setText("补译组件未就位")
            self.pretranslate_btn.setEnabled(False)
            self.pretranslate_btn.setToolTip("未找到：" + missing)
        elif pending == 0:
            self.pretranslate_btn.setText("无需补译")
            self.pretranslate_btn.setEnabled(False)
            self.pretranslate_btn.setToolTip("当前所有已发现词条均已有译文")
        else:
            self.pretranslate_btn.setText(f"离线补译 {pending} 条")
            self.pretranslate_btn.setEnabled(True)
            self.pretranslate_btn.setToolTip("使用随附的本地离线模型补译所有待翻译词条；需要先关闭游戏与服务器")
        self.update_translator_footer()

    def update_translator_footer(self) -> None:
        if self.translator_running and not self.toast.isVisible():
            self.footer_dot.setStyleSheet("color: #d29a3d;")
            self.footer_text.setText(f"离线补译进行中 · 本次请求 {self.translator_count} 条 · 请保持游戏与服务器关闭")
            return
        if self.toast.isVisible():
            return
        self._apply_footer_state(self.current_running_state)

    def _apply_runtime_state(self, state: str) -> None:
        self.current_running_state = state
        if state == "game":
            self.state_pill.setText("● 游戏运行中 · 汉化热刷新就绪")
        elif state == "server":
            self.state_pill.setText("● 服务器运行中 · 自动预翻译已暂停")
        else:
            self.state_pill.setText("● 本地离线 · 自动保存已开启")
        self._apply_footer_state(state)

    def _apply_footer_state(self, state: str) -> None:
        self.current_running_state = state
        if self.translator_running:
            return
        if state == "game":
            self.footer_dot.setStyleSheet("color: #15a58a;")
            self.footer_text.setText("游戏运行中 · 编辑词库或开关后会热刷新配置界面 · F12 打开配置管理器")
        elif state == "server":
            self.footer_dot.setStyleSheet("color: #d29a3d;")
            self.footer_text.setText("服务器运行中 · 自动预翻译已暂停，关闭服务器后继续")
        else:
            ready, _ = self.ws.pretranslation_ready()
            self.footer_dot.setStyleSheet("color: #15a58a;")
            if ready and self.auto_pretranslate:
                self.footer_text.setText("就绪 · 游戏与服务器未运行，检测到新词条时可自动离线补译")
            elif ready:
                self.footer_text.setText("就绪 · 游戏与服务器未运行；自动预翻译已关闭，可手动点击“离线补译”")
            else:
                self.footer_text.setText("就绪 · 当前为词库与配置预览；安装汉化组件后可编辑并热刷新")

    def poll_environment(self) -> None:
        state = self.ws.running_state()
        if state != self.current_running_state:
            self._apply_runtime_state(state)
        elif not self.toast.isVisible():
            self._apply_footer_state(state)
        if self.translator_running:
            return
        try:
            self.ws.reload()
        except Exception:
            return
        if self._workspace_signature() != self._last_signature:
            self.refresh_all(reload=False)
        if (
            self.auto_pretranslate
            and state == "idle"
            and self.ws.pending
            and not self.translator_running
        ):
            ready, _ = self.ws.pretranslation_ready()
            pending_signature = tuple(self.ws.pending)
            if ready and pending_signature != self._auto_attempted_pending:
                self._auto_attempted_pending = pending_signature
                QTimer.singleShot(300, lambda: self.start_pretranslation(auto=True))

    # ------------------------------------------------------------------ offline run
    def start_pretranslation(self, auto: bool = False) -> None:
        if self.translator_running:
            return
        ready, missing = self.ws.pretranslation_ready()
        if not ready:
            if not auto:
                self.show_toast("未找到离线补译组件：" + missing, error=True)
            return
        state = self.ws.running_state()
        if state != "idle":
            if not auto:
                self.show_toast("请先关闭游戏和 SPT 服务器，再运行离线补译（避免同时写词库）", error=True)
            return
        self.ws.reload()
        count = len(self.ws.pending)
        if count == 0:
            if not auto:
                self.show_toast("当前没有待翻译词条")
            self.refresh_all(reload=False)
            return
        self.ws.write_request()
        proc = QProcess(self)
        proc.setProgram(str(self.ws.translator_exe))
        proc.setArguments(self.ws.translator_arguments())
        proc.setWorkingDirectory(str(self.ws.data_dir))
        proc.finished.connect(self.on_translator_finished)
        proc.errorOccurred.connect(self.on_translator_error)
        self.translate_proc = proc
        self.translator_running = True
        self.translator_count = count
        self.translator_error = None
        self.translate_status_timer.start(450)
        self.update_controls()
        self.show_toast(
            ("检测到 " if auto else "已启动离线补译：") + f"{count} 条新文本，正在本地 CPU 上运行…",
            duration=2600,
        )
        try:
            proc.start()
        except Exception as exc:
            self.translator_error = str(exc)
            self._finish_translator(-1, False)

    def on_translator_error(self, error: QProcess.ProcessError) -> None:
        if self.translator_running and error == QProcess.ProcessError.FailedToStart:
            self.translator_error = "离线翻译器启动失败，请检查文件是否完整"
            self._finish_translator(-1, False)

    def on_translator_finished(self, exit_code: int, exit_status) -> None:
        normal = exit_status == QProcess.ExitStatus.NormalExit
        self._finish_translator(exit_code, normal)

    def _finish_translator(self, exit_code: int, normal: bool) -> None:
        if not self.translator_running:
            return
        self.translator_running = False
        self.translate_status_timer.stop()
        if self.translate_proc is not None:
            self.translate_proc.deleteLater()
            self.translate_proc = None
        self.ws.reload()
        self.refresh_all(reload=False)
        status = self.ws.read_status()
        pending_after = len(self.ws.pending)
        if exit_code == 0 and normal and status.state == "done":
            new_entries = status.translated + status.retained
            self._auto_attempted_pending = None if pending_after == 0 else tuple(self.ws.pending)
            if pending_after:
                self.show_toast(
                    f"离线补译完成：处理 {new_entries} 条；仍有 {pending_after} 条未译，可人工编辑或再次补译",
                    duration=5000,
                )
            else:
                self.show_toast(
                    f"离线补译完成：处理 {new_entries} 条（自动译文已标记为待复核）",
                    duration=4200,
                )
        elif self.translator_error:
            self.show_toast(self.translator_error, error=True, duration=5500)
        else:
            reason = status.error or ("翻译器异常退出" if not normal else f"退出码 {exit_code}")
            self.show_toast("离线补译未完成：" + reason, error=True, duration=5500)
        self.update_controls()
        if not self.toast.isVisible():
            self._apply_footer_state(self.ws.running_state())

    # ------------------------------------------------------------------ toast
    def _position_toast(self) -> None:
        self.toast.adjustSize()
        x = (self.width() - self.toast.width()) // 2
        y = self.height() - self.toast.height() - 52
        self.toast.move(max(12, x), max(12, y))

    def show_toast(self, text: str, *, error: bool = False, duration: int = 3800) -> None:
        self.toast.setText(text)
        self.toast.setProperty("tone", "error" if error else "normal")
        self._repolish(self.toast)
        self._position_toast()
        self.toast.show()
        self.toast.raise_()
        self.toast_timer.start(duration)
        self.footer_dot.setStyleSheet("color: #b54a3e;" if error else "color: #15a58a;")
        self.footer_text.setText(text if len(text) < 90 else text[:87] + "…")

    def hide_toast(self) -> None:
        self.toast.hide()
        self.update_translator_footer()

    # ------------------------------------------------------------------ shutdown
    def closeEvent(self, event) -> None:
        if self.translator_running and self.translate_proc is not None:
            reply = QMessageBox.question(
                self,
                PRODUCT,
                "离线补译仍在运行。现在退出会中止本次翻译（已完成的缓存会保留），确定退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.translate_proc.kill()
            self.translate_proc.waitForFinished(1200)
        self.watch_timer.stop()
        self.translate_status_timer.stop()
        self.toast_timer.stop()
        super().closeEvent(event)
