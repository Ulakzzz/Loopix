"""Tipos de ação.

Para criar um tipo novo (ex.: "Clicar na imagem"), basta registrar um ActionType
aqui: o menu, o formulário de edição, o arquivo e o reprodutor passam a aceitá-lo.
`run(player, params)` executa a ação; use sempre `player.wait()` para esperar,
pois é ele que respeita parar, pausar e a velocidade.
"""
from dataclasses import dataclass, field, replace
from typing import Any, Callable

from . import keys

BUTTONS = {"left": "esquerdo", "right": "direito", "middle": "do meio",
           "x1": "lateral 1", "x2": "lateral 2"}
MAX_MS = 24 * 3600 * 1000


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str                 # int | ms | bool | choice | key | text | point
    default: Any = 0
    min: int = 0
    max: int = MAX_MS
    choices: dict = field(default_factory=dict)
    hint: str = ""


@dataclass(frozen=True)
class ActionType:
    id: str
    label: str
    icon: str
    fields: tuple
    describe: Callable
    run: Callable
    addable: bool = True

    def defaults(self):
        out = {}
        for f in self.fields:
            if f.kind == "point":
                out.update(x=0, y=0)
            else:
                out[f.name] = f.default
        return out


@dataclass(frozen=True)
class Action:
    """Uma linha da macro. É imutável: editar cria uma cópia (o desfazer depende disso)."""
    type: str
    params: dict = field(default_factory=dict)
    delay: int = 0            # espera, em ms, antes de executar
    enabled: bool = True
    comment: str = ""

    @property
    def spec(self):
        return TYPES[self.type]

    def with_(self, **kw):
        return replace(self, **kw)

    def describe(self):
        return self.spec.describe(self.params)

    def to_dict(self):
        d = {"type": self.type, "delay": self.delay, "params": self.params}
        if not self.enabled:
            d["enabled"] = False
        if self.comment:
            d["comment"] = self.comment
        return d

    @classmethod
    def from_dict(cls, d):
        spec = TYPES.get(d.get("type"))
        if spec is None:
            raise ValueError(f"Tipo de ação desconhecido: {d.get('type')}")
        params = {**spec.defaults(), **d.get("params", {})}
        _validate(spec, params)
        return cls(spec.id, params, max(0, int(d.get("delay", 0))),
                   bool(d.get("enabled", True)), str(d.get("comment", "")))


def _validate(spec, params):
    for f in spec.fields:
        if f.kind == "point":
            params["x"], params["y"] = int(params["x"]), int(params["y"])
        elif f.kind in ("int", "ms"):
            params[f.name] = min(f.max, max(f.min, int(params[f.name])))
        elif f.kind == "choice" and params[f.name] not in f.choices:
            raise ValueError(f"Valor inválido em {spec.label}: {params[f.name]}")
        elif f.kind == "key":
            if not keys.split(str(params[f.name])):
                raise ValueError(f"{spec.label}: nenhuma tecla definida")
    if spec.id == "path":
        params["points"] = [[max(0, float(t)), int(x), int(y)] for t, x, y in params["points"]]


def make(type_id, delay=0, **params):
    return Action(type_id, {**TYPES[type_id].defaults(), **params}, delay)


# ---------------------------------------------------------------- execução

def _go(p, a):
    if not a.get("here"):
        p.move_to(a["x"], a["y"])


def _move(p, a):
    p.glide(a["x"], a["y"], a["duration"])


def _path(p, a):
    for dt, x, y in a["points"]:
        p.wait(dt)
        p.move_to(x, y)


def _click(p, a):
    _go(p, a)
    for i in range(a["count"]):
        if i:
            p.wait(a["interval"])
        p.button_down(a["button"])
        p.wait(a["hold"])
        p.button_up(a["button"])


def _mouse_down(p, a):
    _go(p, a)
    p.button_down(a["button"])


def _mouse_up(p, a):
    _go(p, a)
    p.button_up(a["button"])


def _scroll(p, a):
    _go(p, a)
    dy, dx = a["dy"], a["dx"]
    steps = max(abs(dy), abs(dx))
    for i in range(steps):
        if i:
            p.wait(a["duration"] / (steps - 1))
        p.scroll(_unit(dx, i), _unit(dy, i))


def _unit(total, i):
    return (total > 0) - (total < 0) if i < abs(total) else 0


def _key(p, a):
    combo = keys.split(a["key"])
    for i in range(a["count"]):
        if i:
            p.wait(a["interval"])
        for k in combo:
            p.key_down(k, a["repeat"] and k == combo[-1])
        p.wait(a["hold"])
        for k in reversed(combo):
            p.key_up(k)


def _key_down(p, a):
    for k in keys.split(a["key"]):
        p.key_down(k, a["repeat"])


def _key_up(p, a):
    for k in reversed(keys.split(a["key"])):
        p.key_up(k)


def _text(p, a):
    for i, ch in enumerate(a["text"]):
        if i:
            p.wait(a["interval"])
        p.type_char(ch)


def _wait(p, a):
    p.wait(a["ms"] + (p.random.uniform(0, a["random"]) if a["random"] else 0))


def _nothing(p, a):
    pass


# --------------------------------------------------------------- descrição

def ms_text(ms):
    if ms < 1000:
        return f"{round(ms)} ms"
    if ms < 60000:
        return f"{ms / 1000:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " s"
    return f"{int(ms // 60000)} min {int(ms % 60000 / 1000):02d} s"


def _pos(a):
    return "na posição atual" if a.get("here") else f"em ({a['x']}, {a['y']})"


def _d_click(a):
    times = {1: "Clique", 2: "Clique duplo"}.get(a["count"], f"{a['count']} cliques")
    hold = f", segurando {ms_text(a['hold'])}" if a["hold"] >= 300 else ""
    return f"{times} {BUTTONS[a['button']]} {_pos(a)}{hold}"


def _d_path(a):
    pts = a["points"]
    if not pts:
        return "vazio"
    total = sum(p[0] for p in pts)
    return (f"({pts[0][1]}, {pts[0][2]}) → ({pts[-1][1]}, {pts[-1][2]}) · "
            f"{len(pts)} pontos em {ms_text(total)}")


def _d_scroll(a):
    parts = []
    if a["dy"]:
        parts.append(f"{abs(a['dy'])} para {'cima' if a['dy'] > 0 else 'baixo'}")
    if a["dx"]:
        parts.append(f"{abs(a['dx'])} para {'a direita' if a['dx'] > 0 else 'a esquerda'}")
    return f"{' e '.join(parts) or 'nada'} {_pos(a)}"


def _d_key(a):
    n = f" × {a['count']}" if a["count"] > 1 else ""
    hold = f", segurando {ms_text(a['hold'])}" if a["hold"] >= 300 else ""
    return keys.combo_label(a["key"]) + n + hold


def _d_text(a):
    t = a["text"].replace("\n", "⏎")
    return f"“{t[:80]}{'…' if len(t) > 80 else ''}”"


def _d_wait(a):
    if a["random"]:
        return f"entre {ms_text(a['ms'])} e {ms_text(a['ms'] + a['random'])}"
    return ms_text(a["ms"])


# ---------------------------------------------------------------- registro

_HERE = Field("here", "Usar a posição atual do cursor", "bool", False)
_POINT = Field("point", "Posição", "point")
_BUTTON = Field("button", "Botão", "choice", "left",
                choices={k: v.capitalize() for k, v in BUTTONS.items()})
_KEY = Field("key", "Tecla ou combinação", "key", "")
_AUTO = Field("repeat", "Repetir enquanto segurada (como no teclado real)", "bool", False)

TYPES = {t.id: t for t in (
    ActionType("click", "Clique", "click", (
        _BUTTON, _POINT, _HERE,
        Field("count", "Quantidade de cliques", "int", 1, 1, 10000),
        Field("interval", "Intervalo entre cliques", "ms", 80),
        Field("hold", "Tempo pressionado", "ms", 40)), _d_click, _click),
    ActionType("move", "Mover mouse", "move", (
        _POINT, Field("duration", "Duração do movimento", "ms", 200)),
        lambda a: f"até ({a['x']}, {a['y']}) em {ms_text(a['duration'])}", _move),
    ActionType("path", "Trajeto do mouse", "path", (
        Field("points", "Pontos", "path", ()),), _d_path, _path, addable=False),
    ActionType("mouse_down", "Segurar botão", "down", (_BUTTON, _POINT, _HERE),
               lambda a: f"{BUTTONS[a['button']]} {_pos(a)}", _mouse_down),
    ActionType("mouse_up", "Soltar botão", "up", (_BUTTON, _POINT, _HERE),
               lambda a: f"{BUTTONS[a['button']]} {_pos(a)}", _mouse_up),
    ActionType("scroll", "Rolagem", "scroll", (
        Field("dy", "Vertical (+ cima, − baixo)", "int", -3, -1000, 1000),
        Field("dx", "Horizontal (+ direita, − esquerda)", "int", 0, -1000, 1000),
        Field("duration", "Duração", "ms", 200), _POINT, _HERE), _d_scroll, _scroll),
    ActionType("key", "Tecla", "key", (
        _KEY, Field("count", "Quantidade de vezes", "int", 1, 1, 10000),
        Field("interval", "Intervalo entre repetições", "ms", 80),
        Field("hold", "Tempo pressionada", "ms", 40), _AUTO), _d_key, _key),
    ActionType("key_down", "Segurar tecla", "down", (_KEY, _AUTO),
               lambda a: keys.combo_label(a["key"]), _key_down),
    ActionType("key_up", "Soltar tecla", "up", (_KEY,),
               lambda a: keys.combo_label(a["key"]), _key_up),
    ActionType("text", "Digitar texto", "text", (
        Field("text", "Texto", "text", ""),
        Field("interval", "Intervalo entre letras", "ms", 20)), _d_text, _text),
    ActionType("wait", "Esperar", "wait", (
        Field("ms", "Tempo", "ms", 1000),
        Field("random", "Somar tempo aleatório de até", "ms", 0)), _d_wait, _wait),
    ActionType("repeat", "Início de repetição", "loop", (
        Field("count", "Vezes", "int", 2, 0, 1000000, hint="0 = sem fim"),),
        lambda a: f"{a['count']} vezes" if a["count"] else "sem fim", _nothing),
    ActionType("repeat_end", "Fim de repetição", "loop", (), lambda a: "", _nothing),
)}


class BlockError(ValueError):
    def __init__(self, row, message):
        super().__init__(f"Linha {row + 1}: {message}")
        self.row = row


def match_blocks(actions):
    """Mapa início -> fim (e fim -> início) dos blocos de repetição."""
    pairs, stack = {}, []
    for i, a in enumerate(actions):
        if a.type == "repeat":
            stack.append(i)
        elif a.type == "repeat_end":
            if not stack:
                raise BlockError(i, "fim de repetição sem um início correspondente")
            start = stack.pop()
            pairs[start], pairs[i] = i, start
    if stack:
        raise BlockError(stack[-1], "início de repetição sem um fim correspondente")
    return pairs
