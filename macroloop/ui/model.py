"""Tabela de ações."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLabel, QSpinBox,
                               QStyledItemDelegate, QTableView)

from ..actions import MAX_MS, ms_text
from . import theme

NUM, ACTION, DETAIL, DELAY, COMMENT = range(5)
HEADERS = ("Nº", "Ação", "Detalhes", "Espera antes", "Comentário")


class ActionModel(QAbstractTableModel):
    edited = Signal(int, object)       # linha, nova ação

    def __init__(self):
        super().__init__()
        self.actions = []
        self.levels = []
        self.current = -1

    def set_actions(self, actions):
        self.beginResetModel()
        self.actions = actions
        self.levels, level = [], 0
        for a in actions:
            if a.type == "repeat_end":
                level = max(0, level - 1)
            self.levels.append(level)
            if a.type == "repeat":
                level += 1
        self.endResetModel()

    def set_current(self, row):
        old, self.current = self.current, row
        for r in (old, row):
            if 0 <= r < len(self.actions):
                self.dataChanged.emit(self.index(r, 0), self.index(r, COMMENT))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.actions)

    def columnCount(self, parent=QModelIndex()):
        return len(HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return HEADERS[section]

    def flags(self, index):
        f = Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsDragEnabled
        if index.column() == NUM:
            f |= Qt.ItemIsUserCheckable
        if index.column() in (DELAY, COMMENT):
            f |= Qt.ItemIsEditable
        return f

    def supportedDropActions(self):
        return Qt.MoveAction | Qt.CopyAction

    supportedDragActions = supportedDropActions

    def data(self, index, role=Qt.DisplayRole):
        a, col = self.actions[index.row()], index.column()
        if role == Qt.DisplayRole:
            return (str(index.row() + 1),
                    "      " * self.levels[index.row()] + a.spec.label,
                    a.describe(), ms_text(a.delay) if a.delay else "—", a.comment)[col]
        if role == Qt.EditRole:
            return a.delay if col == DELAY else a.comment
        if role == Qt.DecorationRole and col == ACTION:
            return theme.icon(a.spec.icon, theme.ACCENT if a.enabled else "#646b77")
        if role == Qt.CheckStateRole and col == NUM:
            return Qt.Checked if a.enabled else Qt.Unchecked
        if role == Qt.ForegroundRole:
            if not a.enabled:
                return QColor("#646b77")
            if col in (NUM, DELAY, COMMENT):
                return QColor(theme.MUTED)
        if role == Qt.BackgroundRole and index.row() == self.current:
            return QColor("#1f4a35")
        if role == Qt.ToolTipRole and col == NUM:
            return "Desmarque para pular esta ação"
        if role == Qt.ToolTipRole and col == DETAIL:
            return a.describe()

    def setData(self, index, value, role=Qt.EditRole):
        a, col = self.actions[index.row()], index.column()
        if role == Qt.CheckStateRole and col == NUM:
            new = a.with_(enabled=Qt.CheckState(value) == Qt.Checked)
        elif role == Qt.EditRole and col == DELAY:
            new = a.with_(delay=int(value))
        elif role == Qt.EditRole and col == COMMENT:
            new = a.with_(comment=str(value))
        else:
            return False
        if new != a:
            self.edited.emit(index.row(), new)
        return True


class DelayDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        box = QSpinBox(parent)
        box.setRange(0, MAX_MS)
        box.setSingleStep(50)
        box.setSuffix(" ms")
        return box

    def setEditorData(self, editor, index):
        editor.setValue(index.data(Qt.EditRole))

    def setModelData(self, editor, model, index):
        editor.interpretText()
        model.setData(index, editor.value())


class ActionTable(QTableView):
    moved = Signal(int)                # soltar a seleção antes desta linha

    def __init__(self, model):
        super().__init__()
        self.setModel(model)
        self.setItemDelegateForColumn(DELAY, DelayDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDragDropOverwriteMode(False)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(32)
        head = self.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        head.setHighlightSections(False)
        head.setSectionResizeMode(DETAIL, QHeaderView.Stretch)
        for col, width in ((NUM, 70), (ACTION, 180), (DELAY, 110), (COMMENT, 130)):
            self.setColumnWidth(col, width)
        self.empty = QLabel(self.viewport())
        self.empty.setObjectName("empty")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        model.modelReset.connect(self._sync_empty)

    def _sync_empty(self):
        self.empty.setVisible(self.model().rowCount() == 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(self.viewport().rect())

    def rows(self):
        return sorted(i.row() for i in self.selectionModel().selectedRows())

    def select(self, rows):
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        sel, m = QItemSelection(), self.model()
        rows = [r for r in rows if 0 <= r < m.rowCount()]
        if not rows:
            return
        start = prev = rows[0]
        for r in rows[1:] + [None]:
            if r != prev + 1:
                sel.select(m.index(start, 0), m.index(prev, COMMENT))
                start = r
            prev = r if r is not None else prev
        self.selectionModel().setCurrentIndex(m.index(rows[-1], ACTION),
                                              QItemSelectionModel.NoUpdate)
        self.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect)

    def dragEnterEvent(self, event):
        super().dragEnterEvent(event)
        if event.source() is self:
            event.accept()

    def dragMoveEvent(self, event):
        super().dragMoveEvent(event)
        if event.source() is self:
            event.accept()

    def dropEvent(self, event):
        if event.source() is not self:
            return
        pos = event.position().toPoint()
        index = self.indexAt(pos)
        if index.isValid():
            row = index.row() + (pos.y() > self.visualRect(index).center().y())
        else:
            row = self.model().rowCount()
        # "Copiar" impede o Qt de apagar as linhas de origem: quem move é a janela.
        event.setDropAction(Qt.CopyAction)
        event.accept()
        self.moved.emit(row)
