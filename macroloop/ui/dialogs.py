"""Formulários de ação e de atalhos."""
from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .. import keys
from ..actions import MAX_MS, Action


def ms_box(value, maximum=MAX_MS):
    box = QSpinBox()
    box.setRange(0, maximum)
    box.setSingleStep(50)
    box.setSuffix(" ms")
    box.setGroupSeparatorShown(True)
    box.setValue(int(value))
    return box


class KeyField(QPushButton):
    """Clique e pressione a tecla (ou combinação) desejada."""
    _event = Signal(str, bool)

    def __init__(self, hub, combo="", generic=False):
        super().__init__()
        self.hub, self.combo, self.generic = hub, combo, generic
        self._tokens, self._active = [], False
        self._event.connect(self._on_key)
        self.clicked.connect(self._begin)
        self._refresh()

    def _refresh(self):
        self.setText("Pressione a tecla ou combinação…" if self._active else
                     keys.combo_label(self.combo) or "Clique para definir")

    def _begin(self):
        if self._active:
            return
        self._tokens, self._active = [], True
        self.hub.capture = self._event.emit
        self.grabKeyboard()
        self._refresh()

    def _end(self):
        if self._active:
            self._active = False
            self.hub.capture = None
            self.releaseKeyboard()
            self._refresh()

    def _on_key(self, token, pressed):
        if not self._active:
            return
        if self.generic:
            token = keys.generic(token)
        if pressed:
            if token not in self._tokens:
                self._tokens.append(token)
        elif self._tokens:
            self.combo = " ".join(sorted(self._tokens, key=lambda t: not keys.is_modifier(t)))
            self._end()

    def event(self, e):
        if self._active and e.type() in (QEvent.KeyPress, QEvent.KeyRelease,
                                         QEvent.ShortcutOverride):
            e.accept()
            return True
        return super().event(e)

    def focusOutEvent(self, e):
        self._end()
        super().focusOutEvent(e)

    def hideEvent(self, e):
        self._end()
        super().hideEvent(e)


class PointField(QWidget):
    def __init__(self, backend, x, y):
        super().__init__()
        self.backend = backend
        self.x, self.y = QSpinBox(), QSpinBox()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        for box, name, value in ((self.x, "X ", x), (self.y, "Y ", y)):
            box.setRange(-100000, 100000)
            box.setPrefix(name)
            box.setValue(value)
            row.addWidget(box)
        self.button = QPushButton("Capturar")
        self.button.setToolTip("Leve o cursor até o ponto desejado; a posição é lida em 3 segundos")
        self.button.clicked.connect(self._start)
        row.addWidget(self.button)
        self.timer = QTimer(self, interval=50)
        self.timer.timeout.connect(self._tick)

    def _start(self):
        self.left = 3000
        self.button.setEnabled(False)
        self.timer.start()

    def _tick(self):
        self.left -= 50
        x, y = self.backend.position()
        self.x.setValue(int(x))
        self.y.setValue(int(y))
        self.button.setText(f"{self.left / 1000:.1f} s".replace(".", ","))
        if self.left <= 0:
            self.timer.stop()
            self.button.setEnabled(True)
            self.button.setText("Capturar")


class ActionDialog(QDialog):
    """Formulário montado a partir dos campos declarados no tipo da ação."""

    def __init__(self, parent, action, hub, backend):
        super().__init__(parent)
        self.action, self.spec = action, action.spec
        self.setWindowTitle(self.spec.label)
        self.setMinimumWidth(460)
        self.form = QFormLayout()
        self.form.setVerticalSpacing(11)
        self.form.setHorizontalSpacing(16)
        self.inputs = {}
        p = action.params
        if self.spec.id == "path":
            self._path_fields(p)
        else:
            for f in self.spec.fields:
                self._add(f, p, hub, backend)
        self.delay = ms_box(action.delay)
        self.comment = QLineEdit(action.comment)
        self.form.addRow("Espera antes da ação", self.delay)
        self.form.addRow("Comentário", self.comment)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 20, 20, 16)
        box.setSpacing(18)
        box.addLayout(self.form)
        box.addWidget(buttons)
        if "here" in self.inputs:
            here, point = self.inputs["here"], self.inputs["point"]
            here.toggled.connect(lambda on: point.setEnabled(not on))
            point.setEnabled(not here.isChecked())

    def _add(self, f, p, hub, backend):
        value = p.get(f.name)
        if f.kind == "bool":
            w = QCheckBox(f.label)
            w.setChecked(bool(value))
            self.form.addRow("", w)
        else:
            if f.kind == "ms":
                w = ms_box(value, f.max)
            elif f.kind == "int":
                w = QSpinBox()
                w.setRange(f.min, f.max)
                w.setValue(value)
            elif f.kind == "choice":
                w = QComboBox()
                for key, text in f.choices.items():
                    w.addItem(text, key)
                w.setCurrentIndex(w.findData(value))
            elif f.kind == "key":
                w = KeyField(hub, value)
            elif f.kind == "text":
                w = QPlainTextEdit(value)
                w.setFixedHeight(110)
                w.setTabChangesFocus(True)
            elif f.kind == "point":
                w = PointField(backend, p["x"], p["y"])
            self.form.addRow(f"{f.label} ({f.hint})" if f.hint else f.label, w)
        self.inputs[f.name] = w

    def _path_fields(self, p):
        pts = p["points"]
        self.total = sum(t for t, _, _ in pts)
        self.start = [QSpinBox(), QSpinBox()]
        row = QHBoxLayout()
        for box, name, v in zip(self.start, ("X ", "Y "), pts[0][1:] if pts else (0, 0)):
            box.setRange(-100000, 100000)
            box.setPrefix(name)
            box.setValue(v)
            row.addWidget(box)
        self.duration = ms_box(self.total)
        self.form.addRow("Início do trajeto", row)
        self.form.addRow("Duração total", self.duration)
        note = QLabel("Mudar o início desloca o trajeto inteiro, mantendo o desenho.")
        note.setObjectName("muted")
        self.form.addRow("", note)

    def _params(self):
        if self.spec.id == "path":
            pts = self.action.params["points"]
            if not pts:
                return self.action.params
            dx, dy = (b.value() - v for b, v in zip(self.start, pts[0][1:]))
            new = self.duration.value()
            if new == int(self.total):
                times = [t for t, _, _ in pts]
            elif self.total:
                times = [t * new / self.total for t, _, _ in pts]
            else:
                times = [0] + [new / max(1, len(pts) - 1)] * (len(pts) - 1)
            return {"points": [[round(t, 1), x + dx, y + dy]
                               for t, (_, x, y) in zip(times, pts)]}
        out = {}
        for f in self.spec.fields:
            w = self.inputs[f.name]
            if f.kind == "point":
                out.update(x=w.x.value(), y=w.y.value())
            elif f.kind in ("int", "ms"):
                out[f.name] = w.value()
            elif f.kind == "bool":
                out[f.name] = w.isChecked()
            elif f.kind == "choice":
                out[f.name] = w.currentData()
            elif f.kind == "key":
                out[f.name] = w.combo
            else:
                out[f.name] = w.toPlainText()
        return out

    def accept(self):
        params = self._params()
        for f in self.spec.fields:
            if f.kind in ("key", "text") and not params[f.name]:
                QMessageBox.warning(self, self.spec.label, f"Preencha o campo “{f.label}”.")
                return
        self.result_action = Action(self.spec.id, params, self.delay.value(),
                                    self.action.enabled, self.comment.text().strip())
        super().accept()


class HotkeyDialog(QDialog):
    NAMES = {"record": "Gravar / terminar gravação", "play": "Reproduzir / pausar",
             "stop": "Parar tudo"}

    def __init__(self, parent, hub, combos):
        super().__init__(parent)
        self.setWindowTitle("Atalhos globais")
        self.setMinimumWidth(440)
        form = QFormLayout()
        form.setVerticalSpacing(11)
        self.fields = {}
        for name, text in self.NAMES.items():
            self.fields[name] = KeyField(hub, combos[name], generic=True)
            form.addRow(text, self.fields[name])
        note = QLabel("Funcionam com qualquer janela em foco e nunca entram na gravação.")
        note.setObjectName("muted")
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 20, 20, 16)
        box.setSpacing(16)
        box.addLayout(form)
        box.addWidget(note)
        box.addWidget(buttons)

    def combos(self):
        return {name: f.combo for name, f in self.fields.items()}

    def accept(self):
        combos = [frozenset(c.split()) for c in self.combos().values()]
        if len(set(combos)) < len(combos):
            QMessageBox.warning(self, "Atalhos", "Cada função precisa de um atalho diferente.")
            return
        if any(all(keys.is_modifier(t) for t in c) for c in combos):
            QMessageBox.warning(self, "Atalhos",
                                "Use pelo menos uma tecla além de Ctrl, Shift, Alt ou Win.")
            return
        super().accept()
