from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .transfer import IMPORT_MODE_LABELS, IMPORT_MODES, ImportPreview, preview_import


STATUS_TEXT = {
    "new": "新增",
    "update": "更新",
    "same": "相同",
    "conflict": "冲突",
    "invalid": "无效",
}
STATUS_COLORS = {
    "new": "#0e7b66",
    "update": "#2e6f9c",
    "same": "#83958f",
    "conflict": "#a36a1f",
    "invalid": "#ad4d43",
}


def _one_line(value: object) -> str:
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ↵ ").replace("\t", " ")


class ImportPreviewDialog(QDialog):
    """Preview an Excel-editable translation TSV before touching the user file."""

    def __init__(
        self,
        path: Path | str,
        current_map: dict[tuple[str, str], dict],
        parent: QWidget | None = None,
        *,
        mode: str = "safe",
    ):
        super().__init__(parent)
        self.path = Path(path)
        self.current_map = current_map
        self.mode = mode if mode in IMPORT_MODES else "safe"
        self.preview: ImportPreview | None = None
        self.setObjectName("importDialog")
        self.setWindowTitle("导入翻译文件 · 导入前预览")
        self.setModal(True)
        self.resize(1230, 760)
        self.setMinimumSize(1040, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 19, 22, 18)
        root.setSpacing(10)
        title = QLabel("导入前预览")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        self.file_label = QLabel(f"文件：{self.path}")
        self.file_label.setObjectName("muted")
        self.file_label.setWordWrap(True)
        root.addWidget(self.file_label)

        controls = QHBoxLayout()
        controls.setSpacing(9)
        mode_label = QLabel("导入方式")
        mode_label.setObjectName("fieldLabel")
        controls.addWidget(mode_label)
        self.mode_combo = QComboBox()
        self.mode_combo.setFixedHeight(36)
        self.mode_combo.setMinimumWidth(360)
        for key in IMPORT_MODES:
            self.mode_combo.addItem(IMPORT_MODE_LABELS[key], key)
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(self.mode)))
        controls.addWidget(self.mode_combo)
        self.include_warnings_checkbox = QCheckBox("同时导入“需检查”行")
        self.include_warnings_checkbox.setToolTip(
            "默认不导入占位符/颜色标签不一致或重复词条的行；确认无误后才勾选此项。"
        )
        controls.addWidget(self.include_warnings_checkbox)
        controls.addStretch(1)
        root.addLayout(controls)

        self.summary_label = QLabel("")
        self.summary_label.setObjectName("muted")
        self.summary_label.setWordWrap(True)
        root.addWidget(self.summary_label)

        self.preview_table = QTableWidget(0, 7)
        self.preview_table.setHorizontalHeaderLabels(
            ["状态", "行", "类型", "英文原文", "当前译文", "导入译文", "提示"]
        )
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.verticalHeader().setDefaultSectionSize(34)
        self.preview_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.preview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.preview_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.setShowGrid(False)
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setWordWrap(False)
        header = self.preview_table.horizontalHeader()
        header.setHighlightSections(False)
        header.setFixedHeight(36)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.preview_table.setColumnWidth(0, 62)
        self.preview_table.setColumnWidth(1, 42)
        self.preview_table.setColumnWidth(2, 56)
        self.preview_table.setColumnWidth(3, 215)
        self.preview_table.setColumnWidth(6, 265)
        root.addWidget(self.preview_table, 1)

        hint = QLabel(
            "仅写入 translations.user.tsv；不会改写内置词库、自动词库或任何模组配置值。"
            " 导入前会在插件目录的 backups 子目录自动保存可撤销快照。"
        )
        hint.setObjectName("editorHint")
        hint.setWordWrap(True)
        root.addWidget(hint)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_btn)
        self.confirm_btn = QPushButton("确认导入")
        self.confirm_btn.setObjectName("primary")
        self.confirm_btn.setDefault(True)
        self.confirm_btn.clicked.connect(self.accept)
        buttons.addWidget(self.confirm_btn)
        root.addLayout(buttons)

        self.mode_combo.currentIndexChanged.connect(self.refresh_preview)
        self.include_warnings_checkbox.toggled.connect(self.refresh_preview)
        self.refresh_preview()

    def refresh_preview(self, *_args) -> None:
        self.mode = self.mode_combo.currentData() or "safe"
        self.preview = preview_import(self.path, self.current_map, self.mode)
        include_warnings = self.include_warnings_checkbox.isChecked()
        counts = self.preview.summary(include_warnings=include_warnings)
        self.summary_label.setText(
            f"文件共 {self.preview.total_rows} 行 ｜ 新增 {counts['new']} ｜ 更新 {counts['update']} ｜ "
            f"相同 {counts['same']} ｜ 冲突 {counts['conflict']} ｜ 无效 {counts['invalid']} ｜ "
            f"需检查 {counts['warnings']} ｜ 本次可导入 {counts['importable']} 条"
        )
        table = self.preview_table
        table.setUpdatesEnabled(False)
        table.setRowCount(0)
        table.setRowCount(len(self.preview.rows))
        for row_index, row in enumerate(self.preview.rows):
            detail = row["warning"] or row["detail"]
            values = [
                STATUS_TEXT.get(row["status"], row["status"]),
                str(row["line"]),
                row["kind"],
                _one_line(row["source"]),
                _one_line(row["current"]) if row["current"] is not None else "—",
                _one_line(row["target"]),
                ("⚠ " + detail) if row["warning"] else detail,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setForeground(QColor(STATUS_COLORS.get(row["status"], "#607b74")))
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                elif column == 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column == 6 and row["warning"]:
                    item.setForeground(QColor("#9a5f17"))
                if column == 6:
                    item.setToolTip(detail)
                table.setItem(row_index, column, item)
        table.setUpdatesEnabled(True)
        self.confirm_btn.setText(f"确认导入 {counts['importable']} 条")
        self.confirm_btn.setEnabled(counts["importable"] > 0)

    def selected_updates(self) -> dict[tuple[str, str], str]:
        if self.preview is None:
            return {}
        return self.preview.updates(include_warnings=self.include_warnings_checkbox.isChecked())
