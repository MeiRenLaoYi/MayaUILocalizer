# -*- coding: utf-8 -*-
"""Visual theme and small UI helpers for the manager window."""
from __future__ import print_function

from .. import compat

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui

QSS = """
QWidget#mylRoot {
    background-color: #0c121a;
    color: #e6edf3;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "PingFang SC", sans-serif;
    font-size: 13px;
}
QWidget { color: #e6edf3; }
QLabel#mylTitle { font-size: 22px; font-weight: 700; color: #f7fafc; }
QLabel#mylSubtitle { font-size: 12px; color: #8ea4bb; }
QLabel#mylSectionTitle { font-size: 15px; font-weight: 600; color: #eaf2fb; }
QLabel#mylMuted { font-size: 12px; color: #8ea4bb; }
QLabel#mylHint { font-size: 12px; color: #7f93a8; }
QLabel#mylStatValue { font-size: 24px; font-weight: 700; color: #7cc4ff; }
QLabel#mylStatLabel { font-size: 12px; color: #8ea4bb; }
QLabel#mylStatSub { font-size: 11px; color: #6f8499; }
QLabel#mylBadgeOn {
    background-color: #103c34; color: #5eead4; border: 1px solid #1f6f60;
    border-radius: 12px; padding: 4px 12px; font-weight: 600; font-size: 12px;
}
QLabel#mylBadgeOff {
    background-color: #3b2b16; color: #fbbf24; border: 1px solid #73501d;
    border-radius: 12px; padding: 4px 12px; font-weight: 600; font-size: 12px;
}
QLabel#mylBadgeInfo {
    background-color: #172b45; color: #7cc4ff; border: 1px solid #28507f;
    border-radius: 12px; padding: 4px 12px; font-weight: 600; font-size: 12px;
}
QFrame#mylCard {
    background-color: #131c27; border: 1px solid #213044; border-radius: 12px;
}
QFrame#mylStatCard {
    background-color: #0f1823; border: 1px solid #1f2f42; border-radius: 10px;
}
QFrame#mylHero {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #14263d, stop:0.55 #132033, stop:1 #112a2c);
    border: 1px solid #2a4765; border-radius: 14px;
}
QFrame#mylDivider { background-color: #223246; max-height: 1px; min-height: 1px; border: none; }
QPushButton {
    background-color: #1a2a3d; color: #dce8f4; border: 1px solid #2c425d;
    border-radius: 8px; padding: 8px 14px; font-weight: 500;
}
QPushButton:hover { background-color: #223853; border-color: #3d5d84; }
QPushButton:pressed { background-color: #16263a; }
QPushButton:disabled { background-color: #141d29; color: #5c6d80; border-color: #1d2a3a; }
QPushButton#mylPrimary { background-color: #2f6fed; border-color: #3b7df5; color: #ffffff; font-weight: 600; }
QPushButton#mylPrimary:hover { background-color: #3d7bf5; }
QPushButton#mylPrimary:pressed { background-color: #255fd0; }
QPushButton#mylSuccess { background-color: #0f766e; border-color: #16a394; color: #ffffff; font-weight: 600; }
QPushButton#mylSuccess:hover { background-color: #128a80; }
QPushButton#mylDanger { background-color: #3a1e24; border-color: #78303d; color: #fca5a5; }
QPushButton#mylDanger:hover { background-color: #4a242c; }
QPushButton#mylGhost { background-color: transparent; border: 1px solid #2a3d54; color: #b9c9da; }
QPushButton#mylGhost:hover { background-color: #172536; }
QPushButton#mylSmall { padding: 4px 10px; font-size: 12px; }
QTabWidget::pane { border: none; background: transparent; top: -1px; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: transparent; color: #8ea4bb; padding: 10px 18px; margin-right: 4px;
    border-bottom: 2px solid transparent; font-weight: 600; font-size: 13px;
}
QTabBar::tab:selected { color: #7cc4ff; border-bottom: 2px solid #4f9cf9; }
QTabBar::tab:hover:!selected { color: #c7d7e8; }
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    background-color: #0d1621; border: 1px solid #25364a; border-radius: 7px;
    padding: 6px 9px; color: #e6edf3; selection-background-color: #2f6fed;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: #4f9cf9;
}
QLineEdit:disabled, QSpinBox:disabled { color: #6f8499; background-color: #101924; }
QCheckBox { color: #d8e4f0; spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; }
QTableWidget {
    background-color: #0e1722; alternate-background-color: #111c29; gridline-color: #1b2a3b;
    border: 1px solid #213044; border-radius: 8px; color: #dce7f3;
    selection-background-color: #1f3c61; selection-color: #ffffff;
}
QTableWidget::item { padding: 5px 7px; }
QHeaderView::section {
    background-color: #152232; color: #9fb4ca; border: none; border-bottom: 1px solid #26384d;
    padding: 7px 8px; font-weight: 600;
}
QTableCornerButton::section { background-color: #152232; border: none; }
QProgressBar {
    background-color: #0d1621; border: 1px solid #25364a; border-radius: 6px;
    text-align: center; color: #dce8f4; height: 16px; font-size: 11px;
}
QProgressBar::chunk { background-color: #2f6fed; border-radius: 5px; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: #0d1621; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #2a3d54; min-height: 28px; border-radius: 5px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #0d1621; height: 10px; }
QScrollBar::handle:horizontal { background: #2a3d54; min-width: 28px; border-radius: 5px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QToolTip { background-color: #172334; color: #e6edf3; border: 1px solid #2d4563; padding: 5px; }
"""


def apply_theme(widget):
    widget.setStyleSheet(QSS)


def label(text, object_name=None, wrap=False):
    lab = QtWidgets.QLabel(text)
    if object_name:
        lab.setObjectName(object_name)
    if wrap:
        lab.setWordWrap(True)
    return lab


def button(text, object_name=None, tooltip=None, callback=None):
    btn = QtWidgets.QPushButton(text)
    if object_name:
        btn.setObjectName(object_name)
    if tooltip:
        btn.setToolTip(tooltip)
    if callback is not None:
        btn.clicked.connect(callback)
    btn.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor if hasattr(QtCore.Qt, "PointingHandCursor") else QtCore.Qt.CursorShape.PointingHandCursor))
    return btn


def card(margins=(18, 16, 18, 16), spacing=10, hero=False):
    frame = QtWidgets.QFrame()
    frame.setObjectName("mylHero" if hero else "mylCard")
    layout = QtWidgets.QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return frame, layout


def divider():
    line = QtWidgets.QFrame()
    line.setObjectName("mylDivider")
    line.setFrameShape(QtWidgets.QFrame.HLine if hasattr(QtWidgets.QFrame, "HLine") else QtWidgets.QFrame.Shape.HLine)
    line.setFixedHeight(1)
    return line


def stat_card(title, initial="0", sub=""):
    frame = QtWidgets.QFrame()
    frame.setObjectName("mylStatCard")
    lay = QtWidgets.QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(3)
    lab_title = label(title, "mylStatLabel")
    lab_value = label(initial, "mylStatValue")
    lab_sub = label(sub, "mylStatSub", wrap=True)
    lay.addWidget(lab_title)
    lay.addWidget(lab_value)
    lay.addWidget(lab_sub)
    return frame, lab_value, lab_sub


def set_badge(label_widget, state, text):
    """state: 'on' | 'off' | 'info'."""
    label_widget.setObjectName({"on": "mylBadgeOn", "off": "mylBadgeOff"}.get(state, "mylBadgeInfo"))
    label_widget.setText(text)
    try:
        label_widget.style().unpolish(label_widget)
        label_widget.style().polish(label_widget)
        label_widget.update()
    except Exception:
        pass


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()


def set_table_headers(table, headers):
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)


def info_box(parent, title, text):
    QtWidgets.QMessageBox.information(parent, title, text)


def warn_box(parent, title, text):
    QtWidgets.QMessageBox.warning(parent, title, text)


def confirm_box(parent, title, text):
    try:
        buttons = QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        res = QtWidgets.QMessageBox.question(parent, title, text, buttons)
        return res == QtWidgets.QMessageBox.StandardButton.Yes
    except Exception:
        res = QtWidgets.QMessageBox.question(parent, title, text, QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
        return res == QtWidgets.QMessageBox.Yes