"""Janela principal."""
import os
import time

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, keys
from ..actions import MAX_MS, TYPES, BlockError, make, match_blocks, ms_text
from ..backend import Backend, InputHub
from ..macro import Macro, Playback
from ..player import Player
from ..recorder import Recorder
from . import theme
from .dialogs import ActionDialog, HotkeyDialog, ms_box
from .model import DELAY, COMMENT, NUM, ActionModel, ActionTable
from .overlay import Overlay

FILTER = "Macros do MacroLoop (*.macro)"
DEFAULT_HOTKEYS = {"record": "f9", "play": "f10", "stop": "f8"}


class MainWindow(QMainWindow):
    # Chegam das threads de captura e reprodução; o Qt entrega na thread da janela.
    hotkey = Signal(str)
    play_done = Signal(object, str, str)

    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or QSettings(APP_NAME, APP_NAME)
        self.path = None
        self.player = None
        self.recorder = None
        self.progress = (-1, 0)
        self.clipboard = []
        self.undo_stack, self.redo_stack = [], []
        self.saved_state = None

        self.backend = Backend()
        self.hub = InputHub(self.backend, self.hotkey.emit)
        self.hotkeys = {n: self.settings.value(f"hotkeys/{n}", d)
                        for n, d in DEFAULT_HOTKEYS.items()}
        self.hub.set_hotkeys(self.hotkeys)
        self.hotkey.connect(self._on_hotkey)
        self.play_done.connect(self._on_play_done)

        self.model = ActionModel()
        self.model.edited.connect(self._on_edited)
        self.table = ActionTable(self.model)
        self.table.moved.connect(self._move_to)
        self.table.doubleClicked.connect(self._on_double_click)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._refresh())

        self.overlay = Overlay()
        self.overlay.stop.connect(lambda: self.stop(from_button=True))
        self.overlay.pause.connect(self.toggle_pause)
        self.ticker = QTimer(self, interval=60)
        self.ticker.timeout.connect(self._tick)

        self.setWindowIcon(theme.icon("record", theme.RED))
        self.resize(1220, 780)
        self._build_menu()
        self._build_body()
        self._load_macro(Macro(), None)
        self._show_hotkeys()

    # ------------------------------------------------------------- construção
    def _act(self, menu, text, slot, shortcut=None, icon=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if icon:
            a.setIcon(theme.icon(icon))
        a.triggered.connect(lambda *_: slot())
        menu.addAction(a)
        return a

    def _build_menu(self):
        m = self.menuBar().addMenu("Arquivo")
        self.file_actions = [
            self._act(m, "Nova macro", self.new, "Ctrl+N", "new"),
            self._act(m, "Abrir…", self.open, "Ctrl+O", "open"),
            self._act(m, "Salvar", self.save, "Ctrl+S", "save"),
            self._act(m, "Salvar como…", self.save_as, "Ctrl+Shift+S")]
        m.addSeparator()
        self._act(m, "Sair", self.close)

        e = self.edit_menu = self.menuBar().addMenu("Editar")
        self.a_undo = self._act(e, "Desfazer", self.undo, "Ctrl+Z", "undo")
        self.a_redo = self._act(e, "Refazer", self.redo, "Ctrl+Y", "redo")
        e.addSeparator()
        self.row_actions = [
            self._act(e, "Editar ação…", self.edit_selected, "Return"),
            self._act(e, "Mover para cima", lambda: self._shift(-1), "Alt+Up"),
            self._act(e, "Mover para baixo", lambda: self._shift(1), "Alt+Down"),
            self._act(e, "Recortar", self.cut, "Ctrl+X"),
            self._act(e, "Copiar", self.copy, "Ctrl+C")]
        self.a_paste = self._act(e, "Colar", self.paste, "Ctrl+V")
        self.row_actions += [
            self._act(e, "Duplicar", self.duplicate, "Ctrl+D"),
            self._act(e, "Excluir", self.delete, "Delete")]
        e.addSeparator()
        self.row_actions += [
            self._act(e, "Ativar / desativar", self.toggle_enabled, "Ctrl+E"),
            self._act(e, "Definir espera antes…", self.set_delays, "Ctrl+T"),
            self._act(e, "Repetir seleção…", self.wrap_repeat, "Ctrl+R")]
        self.a_all = self._act(e, "Selecionar tudo", self.table.selectAll, "Ctrl+A")
        self.menuBar().addMenu("Opções").addAction("Atalhos…", self.edit_hotkeys)
        # Atalhos só valem na tabela, para não atrapalhar os campos de texto.
        for a in (*self.row_actions, self.a_paste, self.a_all):
            a.setShortcutContext(Qt.WidgetShortcut)
            self.table.addAction(a)

    def _build_body(self):
        self.b_record = self._big("Gravar", "record", theme.RED, self.toggle_record)
        self.b_play = self._big("Reproduzir", "play", theme.GREEN, self.toggle_play)
        self.b_once = self._big("Testar uma vez", "play", theme.TEXT,
                                lambda: self.play(once=True))
        self.b_undo = self._tool("undo", "Desfazer (Ctrl+Z)", self.undo)
        self.b_redo = self._tool("redo", "Refazer (Ctrl+Y)", self.redo)
        self.b_open = self._tool("open", "Abrir (Ctrl+O)", self.open)
        self.b_save = self._tool("save", "Salvar (Ctrl+S)", self.save)
        top = QHBoxLayout()
        top.setSpacing(8)
        for w in (self.b_record, self.b_play, self.b_once):
            top.addWidget(w)
        top.addStretch()
        for w in (self.b_undo, self.b_redo, self.b_open, self.b_save):
            top.addWidget(w)

        side = QVBoxLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(12)
        side.addWidget(self._add_panel())
        side.addWidget(self._playback_panel())
        side.addWidget(self._options_panel())
        side.addStretch()
        holder = QWidget()
        holder.setLayout(side)
        scroll = QScrollArea()
        scroll.setWidget(holder)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(330)
        self.side = scroll

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.table, 1)
        body.addWidget(scroll)
        root = QVBoxLayout()
        root.setContentsMargins(14, 12, 14, 8)
        root.setSpacing(12)
        root.addLayout(top)
        root.addLayout(body, 1)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)
        self.summary = QLabel()
        self.statusBar().addPermanentWidget(self.summary)

    def _big(self, text, icon, color, slot):
        b = QPushButton(theme.icon(icon, color), text)
        b.setObjectName("big")
        b.clicked.connect(lambda: slot())
        return b

    def _tool(self, icon, tip, slot):
        b = QPushButton(theme.icon(icon), "")
        b.setToolTip(tip)
        b.clicked.connect(lambda: slot())
        return b

    def _panel(self, title):
        frame = QFrame()
        frame.setObjectName("panel")
        box = QVBoxLayout(frame)
        box.setContentsMargins(12, 10, 12, 12)
        box.setSpacing(9)
        label = QLabel(title)
        label.setObjectName("title")
        box.addWidget(label)
        return frame, box

    def _add_panel(self):
        frame, box = self._panel("Adicionar ação")
        grid = QGridLayout()
        grid.setSpacing(6)
        types = [t for t in TYPES.values() if t.addable and t.id != "repeat_end"]
        for i, t in enumerate(types):
            text = "Repetição" if t.id == "repeat" else t.label
            b = QPushButton(theme.icon(t.icon, theme.ACCENT), text)
            b.setObjectName("add")
            b.clicked.connect(lambda _=False, tid=t.id: self.add(tid))
            grid.addWidget(b, i // 2, i % 2)
        box.addLayout(grid)
        return frame

    def _playback_panel(self):
        frame, box = self._panel("Reprodução")
        form = QFormLayout()
        form.setVerticalSpacing(8)
        self.p_mode = QComboBox()
        for key, text in (("count", "Número de vezes"), ("infinite", "Sem parar"),
                          ("time", "Por um tempo")):
            self.p_mode.addItem(text, key)
        self.p_count = QSpinBox()
        self.p_count.setRange(1, 1000000)
        self.p_minutes = QDoubleSpinBox()
        self.p_minutes.setRange(0.1, 100000)
        self.p_minutes.setDecimals(1)
        self.p_minutes.setSuffix(" min")
        self.p_interval = ms_box(0)
        self.p_speed = QDoubleSpinBox()
        self.p_speed.setRange(0.1, 20)
        self.p_speed.setSingleStep(0.1)
        self.p_speed.setSuffix(" ×")
        form.addRow("Repetir", self.p_mode)
        form.addRow("Vezes", self.p_count)
        form.addRow("Tempo", self.p_minutes)
        form.addRow("Entre repetições", self.p_interval)
        form.addRow("Velocidade", self.p_speed)
        self.p_form = form
        self.p_mode.currentIndexChanged.connect(self._sync_mode)
        for w in (self.p_count, self.p_minutes, self.p_interval, self.p_speed):
            w.valueChanged.connect(lambda *_: self._refresh())
        self.o_mouse = QCheckBox("Parar se eu mexer no mouse")
        self.o_mouse.setChecked(self.settings.value("stop_on_mouse", False, type=bool))
        self.o_mouse.toggled.connect(lambda v: self.settings.setValue("stop_on_mouse", v))
        box.addLayout(form)
        box.addWidget(self.o_mouse)
        return frame

    def _options_panel(self):
        frame, box = self._panel("Gravação")
        self.o_move = QCheckBox("Gravar o movimento do mouse")
        self.o_move.setToolTip("Desligado, só cliques, rolagens e teclas são gravados")
        self.o_move.setChecked(self.settings.value("record_movement", True, type=bool))
        self.o_move.toggled.connect(lambda v: self.settings.setValue("record_movement", v))
        self.hotkey_label = QLabel()
        self.hotkey_label.setObjectName("muted")
        change = QPushButton("Mudar atalhos…")
        change.clicked.connect(self.edit_hotkeys)
        box.addWidget(self.o_move)
        box.addWidget(self.hotkey_label)
        box.addWidget(change)
        return frame

    # -------------------------------------------------------- estado e desfazer
    @property
    def actions(self):
        return self.model.actions

    @property
    def busy(self):
        return self.player is not None or self.recorder is not None

    def _playback(self):
        return Playback(self.p_mode.currentData(), self.p_count.value(),
                        round(self.p_minutes.value(), 1), self.p_interval.value(),
                        round(self.p_speed.value(), 2))

    def _dirty(self):
        actions, playback = self.saved_state
        return self.actions != actions or self._playback() != playback

    def _commit(self, actions, select=()):
        self.undo_stack.append((self.actions, self.table.rows()))
        del self.undo_stack[:-200]
        self.redo_stack.clear()
        self._show(actions, select)

    def _show(self, actions, select):
        scroll = self.table.verticalScrollBar().value()
        self.model.set_actions(actions)
        self.table.verticalScrollBar().setValue(scroll)
        self.table.select(list(select))
        self._refresh()

    def _swap(self, source, target):
        if source and not self.busy:
            target.append((self.actions, self.table.rows()))
            self._show(*source.pop())

    def undo(self):
        self._swap(self.undo_stack, self.redo_stack)

    def redo(self):
        self._swap(self.redo_stack, self.undo_stack)

    def _sync_mode(self):
        mode = self.p_mode.currentData()
        self.p_form.setRowVisible(self.p_count, mode == "count")
        self.p_form.setRowVisible(self.p_minutes, mode == "time")
        self._refresh()

    def _refresh(self):
        if self.saved_state is None:
            return
        idle, rows = not self.busy, bool(self.table.rows())
        name = os.path.splitext(os.path.basename(self.path))[0] if self.path else "Sem título"
        self.setWindowTitle(f"{name}{' •' if self._dirty() else ''} — {APP_NAME}")
        self.b_record.setEnabled(idle)
        for b in (self.b_play, self.b_once):
            b.setEnabled(idle and bool(self.actions))
        self.side.setEnabled(idle)
        self.table.setEnabled(idle)
        for a in self.row_actions:
            a.setEnabled(idle and rows)
        for a in (*self.file_actions, self.b_open, self.b_save, self.a_all):
            a.setEnabled(idle)
        self.a_paste.setEnabled(idle and bool(self.clipboard))
        for w in (self.a_undo, self.b_undo):
            w.setEnabled(idle and bool(self.undo_stack))
        for w in (self.a_redo, self.b_redo):
            w.setEnabled(idle and bool(self.redo_stack))
        n = len(self.actions)
        self.summary.setText(f"{n} {'ação' if n == 1 else 'ações'} · cerca de "
                             f"{ms_text(estimate(self.actions) / self.p_speed.value())} por repetição"
                             if n else "")

    # ---------------------------------------------------------------- arquivo
    def _load_macro(self, macro, path):
        pb = macro.playback
        self.saved_state = None
        self.p_mode.setCurrentIndex(self.p_mode.findData(pb.mode))
        self.p_count.setValue(pb.count)
        self.p_minutes.setValue(pb.minutes)
        self.p_interval.setValue(pb.interval)
        self.p_speed.setValue(pb.speed)
        self.path = path
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.model.set_actions(macro.actions)
        self.saved_state = (self.actions, self._playback())
        self._sync_mode()

    def _confirm_discard(self):
        if not self._dirty():
            return True
        box = QMessageBox(QMessageBox.Question, APP_NAME, "Salvar as alterações desta macro?",
                          parent=self)
        save = box.addButton("Salvar", QMessageBox.AcceptRole)
        discard = box.addButton("Não salvar", QMessageBox.DestructiveRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(save)
        box.exec()
        if box.clickedButton() is save:
            return self.save()
        return box.clickedButton() is discard

    def new(self):
        if not self.busy and self._confirm_discard():
            self._load_macro(Macro(), None)

    def open(self):
        if self.busy or not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Abrir macro", self._folder(), FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            macro = Macro.load(path)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            QMessageBox.critical(self, APP_NAME, f"Não foi possível abrir a macro.\n\n{e}")
            return
        self._load_macro(macro, path)
        self.settings.setValue("folder", os.path.dirname(path))

    def _folder(self):
        return self.settings.value("folder", os.path.expanduser("~"))

    def save(self):
        return self._write(self.path) if self.path else self.save_as()

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Salvar macro", self.path or os.path.join(self._folder(), "minha macro.macro"),
            FILTER)
        if not path:
            return False
        return self._write(path if path.endswith(".macro") else path + ".macro")

    def _write(self, path):
        try:
            Macro(self.actions, self._playback()).save(path)
        except OSError as e:
            QMessageBox.critical(self, APP_NAME, f"Não foi possível salvar.\n\n{e}")
            return False
        self.path = path
        self.saved_state = (self.actions, self._playback())
        self.settings.setValue("folder", os.path.dirname(path))
        self.statusBar().showMessage("Macro salva", 3000)
        self._refresh()
        return True

    # ----------------------------------------------------------------- edição
    def _insert_at(self):
        rows = self.table.rows()
        return rows[-1] + 1 if rows else len(self.actions)

    def _insert(self, new):
        at = self._insert_at()
        self._commit(self.actions[:at] + new + self.actions[at:], range(at, at + len(new)))
        self.table.scrollTo(self.model.index(at + len(new) - 1, NUM))

    def add(self, type_id):
        params = {}
        if type_id in ("click", "move", "mouse_down", "mouse_up", "scroll"):
            params["x"], params["y"] = map(int, self.backend.position())
        dialog = ActionDialog(self, make(type_id, **params), self.hub, self.backend)
        if dialog.exec():
            new = [dialog.result_action]
            if type_id == "repeat":
                new.append(make("repeat_end"))
            self._insert(new)

    def edit_selected(self):
        rows = self.table.rows()
        if not rows:
            return
        row = rows[0]
        dialog = ActionDialog(self, self.actions[row], self.hub, self.backend)
        if dialog.exec():
            self._on_edited(row, dialog.result_action)

    def _on_edited(self, row, action):
        if action != self.actions[row]:
            new = list(self.actions)
            new[row] = action
            self._commit(new, [row])

    def _on_double_click(self, index):
        if index.column() in (DELAY, COMMENT):
            self.table.edit(index)
        elif index.column() != NUM:
            self.table.select([index.row()])
            self.edit_selected()

    def _move_to(self, target):
        rows = self.table.rows()
        picked = set(rows)
        moving = [self.actions[r] for r in rows]
        before = [a for r, a in enumerate(self.actions[:target]) if r not in picked]
        after = [a for r, a in enumerate(self.actions[target:], target) if r not in picked]
        new = before + moving + after
        if new != self.actions:
            self._commit(new, range(len(before), len(before) + len(moving)))

    def _shift(self, step):
        rows = self.table.rows()
        if rows and step < 0 and rows[0] > 0:
            self._move_to(rows[0] - 1)
        elif rows and step > 0 and rows[-1] < len(self.actions) - 1:
            self._move_to(rows[-1] + 2)

    def copy(self):
        self.clipboard = [self.actions[r] for r in self.table.rows()]
        self._refresh()

    def cut(self):
        self.copy()
        self.delete()

    def paste(self):
        if self.clipboard:
            self._insert(list(self.clipboard))

    def duplicate(self):
        self._insert([self.actions[r] for r in self.table.rows()])

    def delete(self):
        rows = self.table.rows()
        if rows:
            picked = set(rows)
            left = [a for r, a in enumerate(self.actions) if r not in picked]
            self._commit(left, [min(rows[0], len(left) - 1)])

    def _map_selected(self, change):
        rows = self.table.rows()
        new = list(self.actions)
        for r in rows:
            new[r] = change(new[r])
        self._commit(new, rows)

    def toggle_enabled(self):
        on = not all(self.actions[r].enabled for r in self.table.rows())
        self._map_selected(lambda a: a.with_(enabled=on))

    def set_delays(self):
        rows = self.table.rows()
        value, ok = QInputDialog.getInt(self, "Espera antes", "Esperar antes de cada ação (ms):",
                                        self.actions[rows[0]].delay, 0, MAX_MS, 50)
        if ok:
            self._map_selected(lambda a: a.with_(delay=value))

    def wrap_repeat(self):
        rows = self.table.rows()
        first, last = rows[0], rows[-1]
        count, ok = QInputDialog.getInt(self, "Repetir seleção", "Quantas vezes (0 = sem fim):",
                                        2, 0, 1000000)
        if ok:
            new = (self.actions[:first] + [make("repeat", count=count)]
                   + self.actions[first:last + 1] + [make("repeat_end")] + self.actions[last + 1:])
            self._commit(new, range(first, last + 3))

    def _context_menu(self, pos):
        menu = QMenu(self)
        for a in self.edit_menu.actions():
            menu.addAction(a)
        if self.table.rows():
            menu.addSeparator()
            menu.addAction("Reproduzir a partir daqui",
                           lambda: self.play(once=True, start=self.table.rows()[0]))
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # ---------------------------------------------------------------- atalhos
    def _show_hotkeys(self):
        r, p, s = (keys.combo_label(self.hotkeys[k]) for k in ("record", "play", "stop"))
        self.b_record.setText(f"Gravar  ({r})")
        self.b_play.setText(f"Reproduzir  ({p})")
        self.hotkey_label.setText(f"Gravar: {r}\nReproduzir / pausar: {p}\nParar tudo: {s}")
        self.table.empty.setText(f"Nenhuma ação ainda.\n\nPressione {r} para gravar\n"
                                 "ou adicione ações pelo painel ao lado.")

    def edit_hotkeys(self):
        dialog = HotkeyDialog(self, self.hub, self.hotkeys)
        if dialog.exec():
            self.hotkeys = dialog.combos()
            for name, combo in self.hotkeys.items():
                self.settings.setValue(f"hotkeys/{name}", combo)
            self.hub.set_hotkeys(self.hotkeys)
            self._show_hotkeys()

    def _on_hotkey(self, name):
        if name == "stop":
            self.stop()
        elif self.isEnabled() and not self._modal_open():
            {"record": self.toggle_record, "play": self.toggle_play}[name]()

    @staticmethod
    def _modal_open():
        from PySide6.QtWidgets import QApplication
        return QApplication.activeModalWidget() is not None or \
            QApplication.activePopupWidget() is not None

    # --------------------------------------------------------------- gravação
    def toggle_record(self):
        if self.recorder:
            self.stop()
        elif not self.player:
            self._leave()
            self.recorder = Recorder(self.o_move.isChecked())
            self.hub.start_recording(self.recorder)
            self.overlay.open(recording=True)
            self._started()

    def _finish_recording(self, from_button):
        self.hub.stop_recording()
        recorder, self.recorder = self.recorder, None
        ignore = {t for c in self.hotkeys.values() for g in c.split() if keys.is_modifier(g)
                  for t in (g, f"{g}_l", f"{g}_r")}
        new = recorder.finish(trim_click=from_button, ignore_keys=ignore)
        self._return()
        if new:
            self._insert(new)
        n = len(new)
        self.statusBar().showMessage(f"{n} {'ação gravada' if n == 1 else 'ações gravadas'}", 6000)

    # ------------------------------------------------------------- reprodução
    def toggle_play(self):
        if self.player:
            self.toggle_pause()
        elif not self.recorder:
            self.play()

    def play(self, once=False, start=0):
        if self.busy or not self.actions:
            return
        actions = [a.with_(enabled=False) if i < start else a for i, a in enumerate(self.actions)]
        try:
            match_blocks(actions)
        except BlockError as e:
            self.table.select([e.row])
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        self.progress = (-1, 1)

        def progress(row, loop):
            self.progress = (row, loop)

        player = Player(self.backend, actions, self._playback(), progress,
                        stop_on_mouse=self.o_mouse.isChecked(), only_once=once)
        player.on_done = lambda reason, error: self.play_done.emit(player, reason, error or "")
        self.player = player
        visible = self._leave()
        self.overlay.set_paused(False)
        self.overlay.open(recording=False)
        self._started()
        # Dá tempo para a janela sair da frente antes do primeiro clique.
        QTimer.singleShot(400 if visible else 0, lambda: self._launch(player))

    def _launch(self, player):
        if self.player is player:
            player.start()

    def toggle_pause(self):
        if self.player:
            self.overlay.set_paused(self.player.toggle_pause())

    def _on_play_done(self, player, reason, error):
        if self.player is not player:
            return
        self.player = None
        self._return()
        text = {"finished": "Reprodução concluída", "stopped": "Reprodução interrompida",
                "mouse": "Interrompida: você mexeu no mouse", "error": "Erro na reprodução"}[reason]
        self.statusBar().showMessage(text, 6000)
        row = self.progress[0]
        if reason != "finished" and row >= 0:
            self.table.select([row])
            self.table.scrollTo(self.model.index(row, NUM))
        if error:
            QMessageBox.critical(self, APP_NAME, error)

    def stop(self, from_button=False):
        if self.recorder:
            self._finish_recording(from_button)
        elif self.player:
            if self.player._thread.ident is None:      # ainda não começou
                player, self.player = self.player, None
                player.stop()
                self._return()
            else:
                self.player.stop()

    # ------------------------------------------- sair e voltar para a frente
    def _started(self):
        self.began = time.perf_counter()
        self.ticker.start()
        self._tick()
        self._refresh()

    def _leave(self):
        visible = not self.isMinimized()
        self.was_visible = visible
        if visible:
            self.showMinimized()
        return visible

    def _return(self):
        self.ticker.stop()
        self.overlay.hide()
        self.model.set_current(-1)
        if self.was_visible:
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
            self.show()
            self.raise_()
            self.activateWindow()
        self._refresh()

    def _tick(self):
        clock = time.strftime("%M:%S", time.gmtime(time.perf_counter() - self.began))
        if self.recorder:
            self.overlay.text.setText(f"Gravando  {clock}")
        elif self.player:
            row, loop = self.progress
            pb = self.player.playback
            total = f"/{pb.count}" if pb.mode == "count" and not self.player.only_once else ""
            state = "Pausado" if self.player.paused else f"Repetição {loop}{total}"
            self.overlay.text.setText(f"{state} · ação {max(row, 0) + 1}/{len(self.actions)}")
            self.model.set_current(row)

    def closeEvent(self, event):
        self.stop()
        if self.player:
            self.player.join(1)
        if not self._confirm_discard():
            event.ignore()
            return
        self.hub.close()
        self.overlay.close()
        event.accept()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()


def estimate(actions):
    """Duração aproximada de uma repetição, em ms (blocos sem fim contam uma vez)."""
    stack, total = [], 0
    for a in actions:
        if not a.enabled:
            continue
        p = a.params
        total += a.delay
        if a.type == "repeat":
            stack.append((total, max(1, p["count"])))
        elif a.type == "repeat_end":
            if stack:
                start, count = stack.pop()
                total = start + (total - start) * count
        elif a.type == "path":
            total += sum(t for t, _, _ in p["points"])
        elif a.type in ("click", "key"):
            total += p["hold"] * p["count"] + p["interval"] * (p["count"] - 1)
        elif a.type == "text":
            total += p["interval"] * max(0, len(p["text"]) - 1)
        elif a.type == "wait":
            total += p["ms"] + p["random"] / 2
        else:
            total += p.get("duration", 0)
    return total
