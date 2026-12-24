"""Ponte com o sistema: captura e envio de mouse e teclado (pynput)."""
import sys
import threading
import time

from pynput import keyboard, mouse

from . import keys


class Backend:
    """Envia eventos. `sent_recently` permite aos atalhos ignorar as teclas da própria macro."""

    def __init__(self):
        self._mouse = mouse.Controller()
        self._keyboard = keyboard.Controller()
        self._sent = {}
        if sys.platform == "win32":      # temporizador de 1 ms, para esperas precisas
            import ctypes
            ctypes.windll.winmm.timeBeginPeriod(1)

    def position(self):
        return self._mouse.position

    def move(self, x, y):
        self._mouse.position = (x, y)

    def button(self, name, pressed):
        b = mouse.Button[name]
        (self._mouse.press if pressed else self._mouse.release)(b)

    def scroll(self, dx, dy):
        self._mouse.scroll(dx, dy)

    def key(self, token, pressed):
        key = keys.token_to_pynput(token)
        self._sent[keys.generic(token)] = time.perf_counter()
        (self._keyboard.press if pressed else self._keyboard.release)(key)

    def type_char(self, ch):
        self._keyboard.type(ch)

    def sent_recently(self, token):
        return time.perf_counter() - self._sent.get(keys.generic(token), -9) < 0.15


class InputHub:
    """Escuta global: atalhos sempre; gravação e captura de tecla quando pedidas.

    O gancho do mouse só existe durante a gravação, para não pesar no cursor
    no resto do tempo.
    """

    def __init__(self, backend, on_hotkey):
        self.backend = backend
        self.on_hotkey = on_hotkey
        self.hotkeys = {}             # nome -> conjunto de tokens genéricos
        self.capture = None           # função(token, apertou) do campo "pressione a tecla"
        self._recorder = None
        self._mouse = None
        self._down = {}               # token -> hora do último "apertar"
        self._muted = set()           # teclas de atalho cujo "soltar" não deve ser gravado
        self._lock = threading.Lock()
        self._keyboard = keyboard.Listener(on_press=lambda k: self._key(k, True),
                                           on_release=lambda k: self._key(k, False))
        self._keyboard.daemon = True
        self._keyboard.start()

    def set_hotkeys(self, combos):
        self.hotkeys = {name: {keys.generic(t) for t in keys.split(c)}
                        for name, c in combos.items() if c}

    def start_recording(self, recorder):
        self._mouse = mouse.Listener(
            on_move=lambda x, y: recorder.on_move(x, y),
            on_click=lambda x, y, b, p: recorder.on_button(x, y, b.name, p),
            on_scroll=lambda x, y, dx, dy: recorder.on_scroll(x, y, dx, dy))
        self._mouse.daemon = True
        self._mouse.start()
        with self._lock:
            self._recorder = recorder

    def stop_recording(self):
        with self._lock:
            self._recorder = None
        if self._mouse:
            self._mouse.stop()
            self._mouse = None

    def close(self):
        self.stop_recording()
        self._keyboard.stop()

    def _key(self, key, pressed):
        if key is None:
            return
        token = keys.token_from_pynput(key)
        if token is None:
            return
        if self.capture:
            self.capture(token, pressed)
            return
        name = None
        if pressed:
            now = time.perf_counter()
            # Se um "soltar" se perder (Ctrl+Alt+Del, Win+L), o tempo desfaz o engano.
            repeating = now - self._down.get(token, -9) < 1.1
            self._down[token] = now
            name = self._match(token)
            if name and self.backend.sent_recently(token):
                name = None
            if name:
                self._muted.add(token)
                if not repeating or name == "stop":
                    self.on_hotkey(name)
                return
        else:
            self._down.pop(token, None)
            if token in self._muted:
                self._muted.discard(token)
                return
        with self._lock:
            if self._recorder:
                self._recorder.on_key(token, pressed)

    def _match(self, token):
        """Modificadores a mais são aceitos: a macro pode estar segurando um deles."""
        held = {keys.generic(t) for t in self._down}
        key = keys.generic(token)
        found = [(len(c), n) for n, c in self.hotkeys.items() if key in c and c <= held]
        return max(found)[1] if found else None
