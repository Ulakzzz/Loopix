"""Cores, folha de estilo e ícones."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

BG, PANEL, LINE, TEXT, MUTED = "#16181d", "#1e2128", "#2f343e", "#e6e8ec", "#98a0ad"
ACCENT, RED, GREEN = "#5b9dff", "#ff5c5c", "#4fcf86"

_ICONS = {
    "click": '<path d="M7 7l5 13 2-5 5-2z"/><path d="M4 2v2M2 4h2M9 3L8 4M3 9l1-1"/>',
    "move": '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
    "path": '<circle cx="5" cy="19" r="2"/><circle cx="19" cy="5" r="2"/><path d="M7 19c10 0 0-14 10-14"/>',
    "down": '<path d="M12 3v11M7 10l5 5 5-5M4 20h16"/>',
    "up": '<path d="M12 15V4M7 9l5-5 5 5M4 20h16"/>',
    "scroll": '<rect x="7" y="2" width="10" height="20" rx="5"/><path d="M12 6v4"/>',
    "key": '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.1M10 10h.1M14 10h.1M18 10h.1M8 14h8"/>',
    "text": '<path d="M5 7V4h14v3M12 4v16M9 20h6"/>',
    "wait": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "loop": '<path d="M17 2l4 4-4 4M3 11V9a3 3 0 013-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 01-3 3H3"/>',
    "record": '<circle cx="12" cy="12" r="7" fill="COLOR"/>',
    "play": '<path d="M7 4l13 8-13 8z" fill="COLOR"/>',
    "pause": '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1" fill="COLOR"/>',
    "undo": '<path d="M9 14L4 9l5-5M4 9h10a6 6 0 010 12h-3"/>',
    "redo": '<path d="M15 14l5-5-5-5M20 9H10a6 6 0 000 12h3"/>',
    "open": '<path d="M3 19V5h6l2 3h10v11z"/>',
    "save": '<path d="M4 4h13l3 3v13H4zM8 4v5h7V4M8 20v-6h8v6"/>',
    "new": '<path d="M6 2h8l5 5v15H6zM14 2v5h5"/>',
}


@lru_cache(maxsize=None)
def icon(name, color=TEXT):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="COLOR" '
           'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
           + _ICONS[name] + "</svg>").replace("COLOR", color)
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return QIcon(pix)


def apply(app):
    app.setStyle("Fusion")
    p = QPalette()
    for role, color in ((QPalette.Window, BG), (QPalette.Base, "#2a2f39"), (QPalette.Button, "#3a404c"),
                        (QPalette.AlternateBase, PANEL), (QPalette.WindowText, TEXT),
                        (QPalette.Text, TEXT), (QPalette.ButtonText, TEXT),
                        (QPalette.Highlight, "#2b5fae"), (QPalette.HighlightedText, TEXT),
                        (QPalette.PlaceholderText, MUTED)):
        p.setColor(role, QColor(color))
    app.setPalette(p)
    app.setStyleSheet(STYLE)


STYLE = f"""
* {{ font-size: 13px; color: {TEXT}; }}
QMainWindow, QDialog, QMessageBox {{ background: {BG}; }}
QToolTip {{ background: {PANEL}; border: 1px solid {LINE}; padding: 4px; }}
QMenuBar, QMenu, QStatusBar {{ background: {PANEL}; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {LINE}; }}
QMenu {{ border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 26px 6px 10px; }}
QMenu::item:disabled {{ color: #646b77; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px; }}
QStatusBar, QStatusBar QLabel {{ color: {MUTED}; }}
QFrame#panel {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; }}
QLabel#title {{ font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#empty {{ color: {MUTED}; font-size: 15px; }}
QPushButton {{ background: #282c35; border: 1px solid {LINE}; border-radius: 6px; padding: 7px 11px; }}
QPushButton:hover {{ background: #323742; }}
QPushButton:pressed {{ background: #21242b; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #646b77; background: #1c1f25; }}
QPushButton#add {{ text-align: left; padding: 7px 8px; }}
QPushButton#big {{ font-weight: 600; padding: 9px 15px; }}
QPushButton:default {{ background: #2b5fae; border-color: #3a74c9; }}
QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit, QPlainTextEdit {{
  background: {BG}; border: 1px solid {LINE}; border-radius: 6px; padding: 5px 7px;
  selection-background-color: #2b5fae; }}
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {{
  border-color: {ACCENT}; }}
QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: #646b77; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: 0; }}
QComboBox QAbstractItemView {{ background: {PANEL}; border: 1px solid {LINE};
  selection-background-color: #2b5fae; }}
QTableView {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px;
  gridline-color: transparent; selection-background-color: #29456f; outline: 0; }}
QTableView::item {{ padding: 0 6px; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: 0;
  border-bottom: 1px solid {LINE}; padding: 7px 6px; }}
QScrollBar:vertical {{ background: transparent; width: 11px; }}
QScrollBar::handle:vertical {{ background: #3d434f; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
"""
