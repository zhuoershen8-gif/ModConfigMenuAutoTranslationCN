from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


def make_app_icon() -> QIcon:
    icon = QIcon()
    for size in (32, 48, 64, 128):
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, size, size)
        gradient.setColorAt(0, QColor("#16ad91"))
        gradient.setColorAt(1, QColor("#086657"))
        p.setBrush(gradient)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(1, 1, size - 2, size - 2, size * 0.24, size * 0.24)
        p.setPen(QColor("#ffffff"))
        font = QFont("Microsoft YaHei UI")
        font.setBold(True)
        font.setPixelSize(int(size * 0.56))
        p.setFont(font)
        p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "汉")
        p.end()
        icon.addPixmap(pix)
    return icon


class StatCard(QFrame):
    def __init__(self, icon: str, label: str, hint: str = "", accent: str = "#0f8f78"):
        super().__init__()
        self.setObjectName("statCard")
        self.setMinimumHeight(82)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)
        icon_label = QLabel(icon)
        icon_label.setObjectName("statIcon")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setStyleSheet(f"background: {accent}1c; color: {accent};")
        layout.addWidget(icon_label)
        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self.value_label = QLabel("0")
        self.value_label.setObjectName("statValue")
        self.name_label = QLabel(label)
        self.name_label.setObjectName("statLabel")
        text_col.addWidget(self.value_label)
        text_col.addWidget(self.name_label)
        if hint:
            hint_label = QLabel(hint)
            hint_label.setObjectName("statHint")
            text_col.addWidget(hint_label)
        layout.addLayout(text_col)
        layout.addStretch(1)

    def set_value(self, value: int | str) -> None:
        self.value_label.setText(str(value))


class ModuleRow(QWidget):
    toggle_requested = Signal(str)
    selection_changed = Signal(str, bool)

    def __init__(self, module: dict, selected: bool = False):
        super().__init__()
        self.guid = module["guid"]
        self.setObjectName("moduleRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("disabled", module["disabled"])
        self.setFixedHeight(60)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 8, 6)
        layout.setSpacing(8)

        self.checkbox = QCheckBox()
        self.checkbox.setChecked(selected)
        self.checkbox.setFixedWidth(22)
        self.checkbox.setToolTip("选择此模组以批量操作")
        self.checkbox.toggled.connect(lambda value: self.selection_changed.emit(self.guid, value))
        layout.addWidget(self.checkbox)

        badge = QLabel(module["name"][:1].upper() or "?")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(32, 32)
        badge.setStyleSheet(
            f"background: {module['accent']}; color: white; border-radius: 9px;"
            "font-size: 16px; font-weight: 800;"
        )
        layout.addWidget(badge)

        names = QVBoxLayout()
        names.setContentsMargins(0, 0, 0, 0)
        names.setSpacing(1)
        title = QLabel(module["name"])
        title.setObjectName("rowName")
        title.setMaximumWidth(370)
        title.setToolTip(module["name"])
        if module["disabled"]:
            title.setStyleSheet("color: #8da19c;")
        guid = QLabel(module["guid"])
        guid.setObjectName("rowGuid")
        guid.setToolTip(module["guid"])
        names.addWidget(title)
        names.addWidget(guid)
        layout.addLayout(names, 5)

        count = QLabel(str(module["total"]))
        count.setObjectName("rowCount")
        count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        count.setFixedWidth(62)
        count.setToolTip(f"{module['total']} 个去重后的可翻译词条")
        layout.addWidget(count)

        progress_col = QVBoxLayout()
        progress_col.setContentsMargins(0, 0, 0, 0)
        progress_col.setSpacing(4)
        progress_head = QHBoxLayout()
        progress_head.setContentsMargins(0, 0, 0, 0)
        progress_head.setSpacing(6)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(module["pct"])
        bar.setTextVisible(False)
        bar.setFixedHeight(7)
        color = "#9eb4ad" if module["disabled"] else ("#16836c" if module["pct"] == 100 else "#d59a3c")
        bar.setStyleSheet(
            "QProgressBar { background: #e7efed; border: none; border-radius: 4px; }"
            f"QProgressBar::chunk {{ background: {color}; border-radius: 4px; }}"
        )
        progress_head.addWidget(bar, 1)
        pct = QLabel(f"{module['pct']}%")
        pct.setObjectName("progressText")
        pct.setFixedWidth(42)
        pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        progress_head.addWidget(pct)
        progress_col.addWidget(bar)
        detail = QLabel(
            "原生中文，无需翻译" if module["total"] == 0 else f"{module['covered']} / {module['total']} 已覆盖"
        )
        detail.setObjectName("muted")
        detail.setStyleSheet("font-size: 10px; color: #849a94;")
        progress_col.addWidget(detail)
        layout.addLayout(progress_col, 4)

        badge_names = {
            "done": "badgeDone", "incomplete": "badgeWarn", "disabled": "badgeOff", "native": "badgeNative",
        }
        state = QLabel(module["state_text"])
        state.setObjectName(badge_names[module["state"]])
        state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        state.setFixedWidth(84)
        layout.addWidget(state)

        toggle = QPushButton("恢复汉化" if module["disabled"] else "停用汉化")
        toggle.setObjectName("rowEnable" if module["disabled"] else "rowDisable")
        toggle.setFixedWidth(88)
        toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        toggle.setToolTip("仅切换配置界面的汉化显示；不卸载模组，不改配置值")
        toggle.clicked.connect(lambda: self.toggle_requested.emit(self.guid))
        layout.addWidget(toggle)


class Divider(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("rowDivider")
