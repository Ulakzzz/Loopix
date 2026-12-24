"""Captura e envio de verdade, só no Windows: grava, reproduz e compara."""
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")


@pytest.fixture
def window(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from loopix.ui import theme
    from loopix.ui.window import MainWindow
    app = QApplication.instance() or QApplication([])
    theme.apply(app)
    w = MainWindow(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    w.show()
    yield w
    w.stop()
    w.saved_state = (w.actions, w._playback())
    w.close()


def test_record_and_replay(window):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPlainTextEdit
    from pynput.keyboard import Controller, Key
    from pynput.mouse import Button, Controller as Mouse
    kb, mouse = Controller(), Mouse()      # fazem o papel do usuário
    target = QPlainTextEdit()
    target.setGeometry(100, 100, 400, 300)
    target.show()

    def tap(key):
        kb.press(key)
        QTest.qWait(40)
        kb.release(key)
        QTest.qWait(60)

    QTest.qWait(1000)
    tap(Key.f9)
    QTest.qWait(500)
    assert window.recorder, "F9 não iniciou a gravação"
    target.raise_()
    target.activateWindow()
    center = target.mapToGlobal(target.rect().center()) * target.devicePixelRatio()
    for i in range(10):
        mouse.position = (center.x() - 20 + 2 * i, center.y())
        QTest.qWait(15)
    mouse.position = (center.x(), center.y())
    QTest.qWait(50)
    mouse.press(Button.left)
    QTest.qWait(40)
    mouse.release(Button.left)
    QTest.qWait(100)
    tap("o")
    tap("i")
    tap(Key.f9)
    QTest.qWait(500)
    print([(a.type, a.describe()) for a in window.actions])
    assert window.recorder is None
    assert target.toPlainText() == "oi"
    click = next(a for a in window.actions if a.type == "click")
    assert (click.params["x"], click.params["y"]) == (center.x(), center.y())
    assert [a.params["key"] for a in window.actions if a.type == "key"] == ["o", "i"]

    from loopix.actions import make
    target.clear()
    window._commit(window.actions + [make("text", 50, text="çã é!")])
    window.p_count.setValue(3)
    tap(Key.f10)
    end = time.time() + 20
    while window.player and time.time() < end:
        QTest.qWait(50)
    assert target.toPlainText() == "oiçã é!" * 3

    window.p_mode.setCurrentIndex(window.p_mode.findData("infinite"))
    tap(Key.f10)
    QTest.qWait(700)
    assert window.player
    tap(Key.f8)
    QTest.qWait(400)
    assert window.player is None, "F8 não parou o loop"
    target.close()
