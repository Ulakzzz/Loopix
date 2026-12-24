"""Reprodução da macro em uma thread própria."""
import random
import threading
import time

from . import keys
from .actions import match_blocks

REPEAT_DELAY, REPEAT_RATE = 0.5, 0.033
MAX_LAG = 0.25        # atraso acima disso é perdoado em vez de compensado
NUDGE = 25            # pixels de desvio que contam como "o usuário mexeu no mouse"


class Stopped(Exception):
    pass


class Player:
    """Executa as ações usando um `backend` (ver backend.py).

    Os tempos seguem um relógio absoluto (`_due`), então pequenos atrasos do
    sistema não se acumulam ao longo de um loop comprido.
    """

    def __init__(self, backend, actions, playback, on_progress=None, on_done=None,
                 stop_on_mouse=False, only_once=False):
        self.backend = backend
        self.actions = list(actions)
        self.playback = playback
        self.on_progress = on_progress or (lambda row, loop: None)
        self.on_done = on_done or (lambda reason, error: None)
        self.stop_on_mouse = stop_on_mouse
        self.only_once = only_once
        self.random = random.Random()
        self.loop = 0
        self._pairs = match_blocks(self.actions)   # acusa blocos quebrados já no início
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._reason = "finished"
        self._due = 0.0
        self._cursor = None
        self._keys, self._buttons = [], []
        self._auto = None        # (tecla, próximo disparo) da repetição automática
        self._thread = threading.Thread(target=self._main, name="player", daemon=True)

    # -------------------------------------------------- controle (outras threads)
    def start(self):
        self._thread.start()

    def stop(self, reason="stopped"):
        if not self._stop.is_set():
            self._reason = reason
            self._stop.set()

    def toggle_pause(self):
        if self._paused.is_set():
            self._paused.clear()
        else:
            self._paused.set()
        return self._paused.is_set()

    @property
    def paused(self):
        return self._paused.is_set()

    def join(self, timeout=None):
        self._thread.join(timeout)

    # -------------------------------------------------------------- laço principal
    def _main(self):
        error = None
        try:
            self._run()
        except Stopped:
            pass
        except Exception as e:  # a macro para, mas o programa continua
            self._reason, error = "error", str(e) or type(e).__name__
        finally:
            self._release_all()
            self.on_done(self._reason, error)

    def _run(self):
        pb = self.playback
        self._due = time.perf_counter()
        deadline = self._due + pb.minutes * 60 if pb.mode == "time" else None
        if not any(a.enabled for a in self.actions):
            return
        while True:
            self.loop += 1
            began = time.perf_counter()
            self._pass(deadline)
            if self.only_once or (pb.mode == "count" and self.loop >= pb.count):
                return
            if deadline and time.perf_counter() >= deadline:
                return
            self.wait(pb.interval)
            self._breathe(began)

    def _pass(self, deadline):
        counters = {}
        row = 0
        while row < len(self.actions):
            if deadline and time.perf_counter() >= deadline:
                return
            action = self.actions[row]
            if not action.enabled:
                row += 1
                continue
            self.on_progress(row, self.loop)
            self.wait(action.delay)
            if action.type == "repeat":
                counters[row] = [action.params["count"], time.perf_counter()]
            elif action.type == "repeat_end":
                start = self._pairs[row]
                state = counters.get(start)    # None: o início está desativado
                if state:
                    state[0] -= 1
                    if state[0] != 0:          # começar em 0 nunca chega a 0: sem fim
                        self._breathe(state[1])
                        state[1] = time.perf_counter()
                        row = start
            else:
                try:
                    action.spec.run(self, action.params)
                except Stopped:
                    raise
                except Exception as e:
                    raise RuntimeError(f"Linha {row + 1} ({action.spec.label}): {e}") from e
            row += 1

    @staticmethod
    def _breathe(began):
        """Um loop sem nenhuma espera não pode travar o computador."""
        if time.perf_counter() - began < 0.001:
            time.sleep(0.001)

    # ------------------------------------------------------ usado pelas ações
    def wait(self, ms):
        self._due += ms / 1000 / self.playback.speed
        while True:
            self._check()
            now = time.perf_counter()
            left = self._due - now
            if left <= 0:
                if left < -MAX_LAG:
                    self._due = now
                return
            if self._auto:
                key, at = self._auto
                if now >= at:
                    self.backend.key(key, True)
                    self._auto = (key, now + REPEAT_RATE)
                left = min(left, max(0, self._auto[1] - now))
            time.sleep(min(left, 0.01))

    def _check(self):
        if self._stop.is_set():
            raise Stopped
        if self.stop_on_mouse and self._cursor:
            x, y = self.backend.position()
            if abs(x - self._cursor[0]) > NUDGE or abs(y - self._cursor[1]) > NUDGE:
                self.stop("mouse")
                raise Stopped
        if self._paused.is_set():
            began = time.perf_counter()
            while self._paused.is_set():
                if self._stop.wait(0.02):
                    raise Stopped
            self._due += time.perf_counter() - began
            self._cursor = None      # mexer no mouse durante a pausa é permitido

    def move_to(self, x, y):
        self._check()
        self.backend.move(x, y)
        if self.stop_on_mouse:
            self._cursor = self.backend.position()   # a borda da tela pode limitar

    def glide(self, x, y, ms):
        x0, y0 = self.backend.position()
        steps = max(1, int(ms / self.playback.speed / 10))
        for i in range(1, steps + 1):
            self.wait(ms / steps)
            f = i / steps
            f = f * f * (3 - 2 * f)      # acelera e freia suavemente
            self.move_to(round(x0 + (x - x0) * f), round(y0 + (y - y0) * f))

    def button_down(self, button):
        self._check()
        self.backend.button(button, True)
        self._buttons.append(button)

    def button_up(self, button):
        self.backend.button(button, False)
        if button in self._buttons:
            self._buttons.remove(button)

    def scroll(self, dx, dy):
        self._check()
        self.backend.scroll(dx, dy)

    def key_down(self, token, repeat=False):
        self._check()
        self.backend.key(token, True)
        if token not in self._keys:
            self._keys.append(token)
        repeat = repeat and not keys.is_modifier(token)
        self._auto = (token, time.perf_counter() + REPEAT_DELAY) if repeat else None

    def key_up(self, token):
        self.backend.key(token, False)
        if token in self._keys:
            self._keys.remove(token)
        if self._auto and self._auto[0] == token:
            self._auto = None

    def type_char(self, ch):
        self._check()
        self.backend.type_char(ch)

    def _release_all(self):
        """Nada pode ficar preso quando a macro termina ou é interrompida."""
        for token in reversed(self._keys):
            try:
                self.backend.key(token, False)
            except Exception:
                pass
        for button in self._buttons:
            try:
                self.backend.button(button, False)
            except Exception:
                pass
