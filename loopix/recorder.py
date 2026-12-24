"""Transforma os eventos brutos do mouse e do teclado em ações editáveis.

Eventos brutos, com o tempo em segundos:
  (t, "move", x, y)            (t, "down"|"up", botão, x, y)
  (t, "scroll", dx, dy, x, y)  (t, "kdown"|"krep"|"kup", token)
"""
import time

from .actions import make

PAUSE = 0.30          # parado por mais que isso divide o trajeto em dois
CLICK_SLOP = 4        # pixels de tremor aceitos dentro de um clique
SCROLL_GAP = 0.25     # giros mais próximos que isso viram uma rolagem só


class Recorder:
    """Acumula eventos. Os métodos on_* são chamados pelas threads de captura."""

    def __init__(self, movement=True, sample_ms=8, clock=time.perf_counter):
        self.movement = movement
        self.sample = sample_ms / 1000
        self.clock = clock
        self.events = []
        self.started = clock()
        self._last_move = 0.0
        self._pending = None     # último ponto descartado pela amostragem
        self._held = set()

    def _add(self, *event):
        if self._pending:
            self.events.append(self._pending)
            self._pending = None
        self.events.append((self.clock(), *event))

    def on_move(self, x, y):
        if not self.movement:
            return
        t = self.clock()
        if t - self._last_move < self.sample:
            self._pending = (t, "move", x, y)
            return
        self._pending = None
        self._last_move = t
        self.events.append((t, "move", x, y))

    def on_button(self, x, y, button, pressed):
        self._add("down" if pressed else "up", button, x, y)

    def on_scroll(self, x, y, dx, dy):
        if dx or dy:
            self._add("scroll", dx, dy, x, y)

    def on_key(self, token, pressed):
        if not pressed:
            self._held.discard(token)
            self._add("kup", token)
        elif token in self._held:
            self._add("krep", token)
        else:
            self._held.add(token)
            self._add("kdown", token)

    def finish(self, trim_click=False, ignore_keys=()):
        """`trim_click`: descarta o clique (e o caminho até ele) no botão Parar."""
        self._add("end")
        events = self.events[:-1]
        if trim_click:
            events = trim_last_click(events)
        return build_actions(events, self.started, ignore_keys)


def trim_last_click(events):
    for i in range(len(events) - 1, -1, -1):
        if events[i][1] == "down":
            while i and events[i - 1][1] == "move":
                i -= 1
            return events[:i]
    return events


def build_actions(events, started, ignore_keys=()):
    events = _drop_orphans(events, set(ignore_keys))
    out = []
    last = started

    def emit(start, end, type_id, **params):
        nonlocal last
        out.append(make(type_id, max(0, round((start - last) * 1000)), **params))
        last = end

    i, n = 0, len(events)
    while i < n:
        t, kind, *data = events[i]
        j = i + 1
        if kind == "move":
            while j < n and events[j][1] == "move" and events[j][0] - events[j - 1][0] < PAUSE:
                j += 1
            points, prev = [], t
            for et, _, x, y in events[i:j]:
                points.append([round((et - prev) * 1000, 1), x, y])
                prev = et
            emit(t, prev, "path", points=points)
        elif kind == "down":
            button, x, y = data
            end = _click_end(events, i)
            if end:
                up = events[end][0]
                emit(t, up, "click", button=button, x=x, y=y, hold=round((up - t) * 1000))
                j = end + 1
            else:
                emit(t, t, "mouse_down", button=button, x=x, y=y)
        elif kind == "up":
            button, x, y = data
            emit(t, t, "mouse_up", button=button, x=x, y=y)
        elif kind == "scroll":
            dx, dy, x, y = data
            end = t
            while (j < n and events[j][1] == "scroll" and events[j][0] - end < SCROLL_GAP
                   and dx * events[j][2] >= 0 and dy * events[j][3] >= 0
                   and bool(dx) == bool(events[j][2]) and bool(dy) == bool(events[j][3])):
                dx, dy, end = dx + events[j][2], dy + events[j][3], events[j][0]
                j += 1
            emit(t, end, "scroll", dx=dx, dy=dy, x=x, y=y, duration=round((end - t) * 1000))
        elif kind == "kdown":
            token = data[0]
            while j < n and events[j][1:] == ("krep", token):
                j += 1
            if j < n and events[j][1:] == ("kup", token):
                up = events[j][0]
                emit(t, up, "key", key=token, hold=round((up - t) * 1000), repeat=j > i + 1)
                j += 1
            else:
                emit(t, t, "key_down", key=token, repeat=_repeats(events, i, token))
        elif kind == "kup":
            emit(t, t, "key_up", key=data[0])
        i = j
    return out


def _click_end(events, i):
    """Índice do "soltar" se o botão desceu e subiu praticamente no mesmo lugar."""
    _, _, button, x, y = events[i]
    for j in range(i + 1, len(events)):
        e = events[j]
        if e[1] == "move" and abs(e[2] - x) <= CLICK_SLOP and abs(e[3] - y) <= CLICK_SLOP:
            continue
        if e[1] == "up" and e[2] == button and abs(e[3] - x) <= CLICK_SLOP and abs(e[4] - y) <= CLICK_SLOP:
            return j
        return None
    return None


def _repeats(events, i, token):
    for e in events[i + 1:]:
        if e[1:] == ("krep", token):
            return True
        if e[1:] == ("kup", token):
            return False
    return False


def _drop_orphans(events, ignore):
    """Remove "soltar" sem "apertar" e fecha o que ficou apertado no fim.

    Os modificadores do atalho de parar (`ignore`) que ficaram abertos são só do
    atalho, então são removidos em vez de fechados.
    """
    kept, held = [], {}
    for e in events:
        kind = e[1]
        if kind in ("down", "kdown"):
            held[(kind, e[2])] = len(kept)
        elif kind in ("up", "kup"):
            if held.pop(({"up": "down", "kup": "kdown"}[kind], e[2]), None) is None:
                continue
        kept.append(e)
    end = kept[-1][0] if kept else 0
    dropped = set()
    for (kind, what), index in reversed(held.items()):
        if kind == "kdown" and what in ignore:
            dropped.update(k for k in range(index, len(kept)) if kept[k][1:] in
                           (("kdown", what), ("krep", what)))
        elif kind == "kdown":
            kept.append((end, "kup", what))
        else:
            kept.append((end, "up", what, *kept[index][3:]))
    return [e for k, e in enumerate(kept) if k not in dropped]
