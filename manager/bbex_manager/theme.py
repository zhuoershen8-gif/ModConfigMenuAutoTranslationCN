from __future__ import annotations

from pathlib import Path


ACCENT = "#0f8f78"
ACCENT_DARK = "#0b6f5e"
ACCENT_SOFT = "#e6f5f1"
TEXT = "#173b34"
MUTED = "#6d867f"
BORDER = "#dce9e5"
SUCCESS = "#16836c"
WARN = "#bf852e"
DANGER = "#b55449"


def _asset(name: str) -> str:
    import sys

    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return (base / "assets" / name).as_posix()


def build_qss() -> str:
    check = _asset("check.svg")
    return f"""
* {{ font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, QWidget#appRoot {{ background: #f2f6f5; }}
QDialog#importDialog {{ background: #f2f6f5; }}
QToolTip {{ background-color: #123a34; color: #ffffff; border: 1px solid #42bca7; padding: 6px 9px; font-size: 12px; }}
QFrame#header {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #083e37, stop:0.62 #0a5148, stop:1 #073b38); border: none; }}
QFrame#header QLabel {{ color: #eaf8f4; background: transparent; }}
QLabel#brandMark {{ background: #19a58c; color: white; border-radius: 12px; font-size: 22px; font-weight: 800; min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px; }}
QLabel#brandTitle {{ font-size: 17px; font-weight: 700; color: #ffffff; }}
QLabel#brandSub {{ font-size: 11px; color: #a9d9d0; }}
QLabel#headerPill {{ background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.17); border-radius: 14px; padding: 6px 13px; font-size: 11px; color: #e8f8f5; }}
QPushButton#navButton {{ background: transparent; color: {TEXT}; border: none; border-bottom: 3px solid transparent; padding: 10px 6px 8px 6px; font-size: 14px; font-weight: 500; }}
QPushButton#navButton:hover {{ color: {ACCENT_DARK}; }}
QPushButton#navButton:checked {{ color: {ACCENT_DARK}; border-bottom: 3px solid #3bb9a4; font-weight: 700; }}
QLabel#navHint {{ color: #8fc5bb; font-size: 11px; }}
QLabel#pageTitle {{ font-size: 27px; font-weight: 800; color: {TEXT}; }}
QLabel#pageSubtitle {{ color: {MUTED}; font-size: 12px; }}
QLabel#sectionTitle {{ font-size: 16px; font-weight: 700; color: {TEXT}; }}
QLabel#muted, QLabel#fieldLabel {{ color: {MUTED}; font-size: 12px; }}
QLabel#fieldLabel {{ font-weight: 600; padding-top: 3px; }}
QLabel#fieldValue {{ font-size: 13px; font-weight: 600; }}
QFrame#card, QFrame#toolbarCard, QFrame#tableCard, QFrame#editorCard, QFrame#settingsCard {{ background: #ffffff; border: 1px solid {BORDER}; border-radius: 15px; }}
QFrame#statCard {{ background: #ffffff; border: 1px solid {BORDER}; border-radius: 14px; }}
QLabel#statValue {{ font-size: 28px; font-weight: 800; color: {TEXT}; }}
QLabel#statLabel {{ font-size: 12px; color: {MUTED}; font-weight: 600; }}
QLabel#statHint {{ font-size: 10px; color: #91a7a1; }}
QLabel#statIcon {{ font-size: 17px; background: #eef7f4; border-radius: 10px; min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; }}
QPushButton {{ border-radius: 9px; padding: 8px 15px; font-weight: 600; font-size: 13px; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: 1px solid {ACCENT}; }}
QPushButton#primary:hover {{ background: {ACCENT_DARK}; border-color: {ACCENT_DARK}; }}
QPushButton#primary:disabled {{ background: #b9d7d0; border-color: #b9d7d0; color: #f3fbf9; }}
QPushButton#secondary {{ background: white; color: #28574e; border: 1px solid #cbded8; }}
QPushButton#secondary:hover {{ background: #f1f8f6; border-color: #9fc9be; }}
QPushButton#secondary:disabled {{ color: #a7bab5; border-color: #e4eeeb; }}
QPushButton#ghost {{ background: transparent; color: #477069; border: none; padding: 7px 10px; }}
QPushButton#ghost:hover {{ background: #edf7f4; color: {ACCENT_DARK}; }}
QPushButton#softDanger {{ background: #fff5f3; color: #a44c43; border: 1px solid #f1d5d0; padding: 7px 13px; }}
QPushButton#softDanger:hover {{ background: #ffebe7; border-color: #eba79d; }}
QPushButton#softSuccess {{ background: #eff9f6; color: #14725f; border: 1px solid #bfe2d9; padding: 7px 13px; }}
QPushButton#softSuccess:hover {{ background: #e1f4ee; border-color: #8fcdbf; }}
QPushButton#rowDisable {{ background: #fffafa; color: #a35249; border: 1px solid #efdad6; padding: 6px 10px; font-size: 12px; }}
QPushButton#rowDisable:hover {{ background: #ffefeb; }}
QPushButton#rowEnable {{ background: #f0faf7; color: #11715e; border: 1px solid #bfe2d9; padding: 6px 10px; font-size: 12px; }}
QPushButton#rowEnable:hover {{ background: #e3f5ef; }}
QPushButton#seg {{ background: transparent; color: #607b74; border: 1px solid transparent; border-radius: 9px; padding: 7px 13px; font-weight: 500; }}
QPushButton#seg:hover {{ background: #f1f8f6; }}
QPushButton#seg:checked {{ background: {ACCENT_SOFT}; color: #096a59; border-color: #b9dfd6; font-weight: 700; }}
QPushButton#filter {{ background: transparent; color: #6b837d; border: 1px solid transparent; border-radius: 15px; padding: 6px 13px; font-size: 12px; }}
QPushButton#filter:hover {{ background: #f1f8f6; }}
QPushButton#filter:checked {{ background: #e4f5f0; color: #0c6f5e; border-color: #c2e4db; font-weight: 700; }}
QLineEdit, QComboBox {{ background: #f8fbfa; border: 1px solid #d4e5e0; border-radius: 9px; padding: 8px 11px; color: {TEXT}; selection-background-color: #bfeae0; }}
QLineEdit:focus, QComboBox:focus {{ border-color: #50b6a1; background: #ffffff; }}
QLineEdit#search {{ padding-left: 13px; }}
QComboBox::drop-down {{ border: none; width: 25px; }}
QComboBox QAbstractItemView {{ background: white; border: 1px solid #cfe2dc; selection-background-color: #e3f5f0; selection-color: {TEXT}; outline: none; padding: 4px; }}
QCheckBox {{ spacing: 0px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #b4cdc6; border-radius: 4px; background: white; }}
QCheckBox::indicator:hover {{ border-color: #54ad9a; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{check}"); }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QWidget#moduleRow {{ background: #ffffff; border-radius: 8px; }}
QWidget#moduleRow:hover {{ background: #f4faf8; }}
QWidget#moduleRow[disabled="true"] {{ background: #f7f9f8; }}
QLabel#rowName {{ font-size: 14px; font-weight: 700; color: #183d35; }}
QLabel#rowGuid {{ font-size: 10px; color: #829891; }}
QLabel#rowMuted {{ color: #8aa099; }}
QLabel#rowCount {{ font-size: 12px; color: #385d54; }}
QLabel#progressText {{ font-size: 12px; color: #315a50; font-weight: 600; }}
QProgressBar {{ background: #e6efec; border: none; border-radius: 4px; max-height: 7px; min-height: 7px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QFrame#rowDivider {{ background: #edf3f1; border: none; max-height: 1px; min-height: 1px; }}
QLabel#badgeDone {{ background: #e6f5ef; color: #0d7662; border-radius: 10px; padding: 4px 10px; font-size: 11px; }}
QLabel#badgeWarn {{ background: #fff6e7; color: #a96f1f; border-radius: 10px; padding: 4px 10px; font-size: 11px; }}
QLabel#badgeOff {{ background: #eceeed; color: #7c8b88; border-radius: 10px; padding: 4px 10px; font-size: 11px; }}
QLabel#badgeNative {{ background: #ebf4fb; color: #3c7194; border-radius: 10px; padding: 4px 10px; font-size: 11px; }}
QTableWidget {{ background: #ffffff; alternate-background-color: #f8fbfa; border: none; gridline-color: transparent; outline: none; selection-background-color: #e3f5ef; selection-color: {TEXT}; font-size: 12px; }}
QTableWidget::item {{ padding: 7px 8px; border: none; }}
QTableWidget::item:selected {{ background: #e3f5ef; color: {TEXT}; }}
QHeaderView::section {{ background: #eff7f5; color: #69847c; border: none; padding: 10px 8px; font-size: 11px; font-weight: 700; }}
QTableCornerButton::section {{ background: #eff7f5; border: none; }}
QTextEdit#translationEditor {{ background: #fbfdfc; border: 1px solid #afd4c8; border-radius: 10px; padding: 10px; font-size: 14px; selection-background-color: #c7ebe2; }}
QTextEdit#translationEditor:focus {{ border-color: #3eaa95; background: white; }}
QLabel#editorModule {{ background: #e7f5f1; color: #0c6e5d; border-radius: 8px; padding: 6px 10px; font-size: 12px; font-weight: 600; }}
QLabel#editorType {{ background: #eef4f2; color: #506d66; border-radius: 7px; padding: 4px 8px; font-size: 11px; }}
QLabel#editorOriginBase {{ background: #e8f6f0; color: #0c7661; border-radius: 8px; padding: 5px 9px; font-size: 11px; }}
QLabel#editorOriginUser {{ background: #fff2d9; color: #986619; border-radius: 8px; padding: 5px 9px; font-size: 11px; }}
QLabel#editorOriginAuto {{ background: #eaf4fc; color: #356f96; border-radius: 8px; padding: 5px 9px; font-size: 11px; }}
QLabel#editorOriginPending {{ background: #f3f1f0; color: #7f7774; border-radius: 8px; padding: 5px 9px; font-size: 11px; }}
QLabel#editorSource {{ background: #f4f8f7; border: 1px solid #e1ece8; border-radius: 9px; padding: 10px; color: #365950; font-size: 13px; }}
QTextEdit#editorSourceText {{ background: #f5f9f8; border: 1px solid #e0ece8; border-radius: 9px; padding: 9px; color: #365950; font-size: 13px; }}
QLabel#editorHint {{ font-size: 11px; color: #80968f; }}
QLabel#editorEmpty {{ font-size: 14px; color: #7c938d; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 1px; }}
QScrollBar::handle:vertical {{ background: #c6dcd5; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #9cc8bd; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #c6dcd5; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}
QWidget#footer {{ background: #e9f2ef; border-top: 1px solid #d7e7e1; }}
QLabel#footerText {{ color: #638079; font-size: 11px; }}
QLabel#statusDot {{ color: #0c8972; font-size: 14px; }}
QLabel#toast {{ background: #124e44; color: #ffffff; border-radius: 10px; padding: 9px 16px; font-size: 12px; }}
QLabel#toast[tone="error"] {{ background: #8b3e35; color: white; }}
QFrame#dropBanner {{ background: #eff8f5; border: 1px dashed #afd7cd; border-radius: 12px; }}
QLabel#dropBannerText {{ color: #3f6e63; font-size: 12px; }}
QFrame#settingsCard QLabel#settingTitle {{ font-size: 14px; font-weight: 700; }}
QFrame#settingsCard QLabel#settingDesc {{ color: {MUTED}; font-size: 12px; }}
QPushButton#autoSwitch {{ background: #e7efed; border: 1px solid #c9ddd7; color: #6a847d; border-radius: 16px; padding: 4px 14px; font-size: 11px; }}
QPushButton#autoSwitch:checked {{ background: #0f8f78; border-color: #0f8f78; color: white; }}
QFrame#navBar {{ background: #ffffff; border-bottom: 1px solid #dbe9e5; }}
"""
