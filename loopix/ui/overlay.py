"""Barrinha flutuante exibida durante a gravação e a reprodução."""
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from . import theme


class Overlay(QWidget):
    stop = Signal()
    pause = Signal()

    def __init__(self):
        # Não recebe foco: a janela que está sendo automatizada continua ativa.
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("overlay")
        self.setStyleSheet(f"QWidget#overlay {{ background: {theme.PANEL}; "
                           f"border: 1px solid {theme.LINE}; }}")
        self.setAttribute(Qt.WA_StyledBackground)
        self.dot = QLabel()
        self.text = QLabel()
        self.text.setMinimumWidth(205)
        self.pause_button = QPushButton(theme.icon("pause"), "")
        self.pause_button.setToolTip("Pausar ou continuar")
        self.stop_button = QPushButton(theme.icon("stop", theme.RED), "Parar")
        for b in (self.pause_button, self.stop_button):
            b.setFocusPolicy(Qt.NoFocus)
        self.pause_button.clicked.connect(self.pause)
        self.stop_button.clicked.connect(self.stop)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 8, 8)
        for w in (self.dot, self.text, self.pause_button, self.stop_button):
            row.addWidget(w)
        self._grab = None
        self._placed = False

    def open(self, recording):
        name, color = ("record", theme.RED) if recording else ("play", theme.GREEN)
        self.dot.setPixmap(theme.icon(name, color).pixmap(16, 16))
        self.pause_button.setVisible(not recording)
        self.show()
        self.adjustSize()
        area = QGuiApplication.primaryScreen().availableGeometry()
        if not self._placed:
            self.move(area.right() - self.width() - 16, area.bottom() - self.height() - 16)
            self._placed = True
        # Com o botão de pausa a barra fica mais larga; não deixa passar da borda.
        area = self.screen().availableGeometry()
        self.move(max(area.left(), min(self.x(), area.right() - self.width() - 16)), self.y())

    def set_paused(self, paused):
        self.pause_button.setIcon(theme.icon("play" if paused else "pause"))

    def mousePressEvent(self, e):
        self._grab = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._grab is not None:
            self.move(QPoint(e.globalPosition().toPoint() - self._grab))

    def mouseReleaseEvent(self, e):
        self._grab = None
