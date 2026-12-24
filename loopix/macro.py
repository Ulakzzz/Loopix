"""Documento da macro: ações + opções de reprodução, salvo em JSON."""
import json
import os
from dataclasses import asdict, dataclass, field

from .actions import Action

VERSION = 1
FORMATS = ("loopix", "macroloop")   # "macroloop": nome antigo do programa


@dataclass
class Playback:
    mode: str = "count"       # count | infinite | time
    count: int = 1
    minutes: float = 10.0
    interval: int = 0         # ms entre uma repetição e outra
    speed: float = 1.0

    @classmethod
    def from_dict(cls, d):
        p = cls()
        p.mode = d.get("mode") if d.get("mode") in ("count", "infinite", "time") else "count"
        p.count = min(1000000, max(1, int(d.get("count", 1))))
        p.minutes = min(100000.0, max(0.1, float(d.get("minutes", 10))))
        p.interval = max(0, int(d.get("interval", 0)))
        p.speed = min(20.0, max(0.1, float(d.get("speed", 1))))
        return p


@dataclass
class Macro:
    actions: list = field(default_factory=list)
    playback: Playback = field(default_factory=Playback)

    def save(self, path):
        data = {"format": "loopix", "version": VERSION,
                "playback": asdict(self.playback),
                "actions": [a.to_dict() for a in self.actions]}
        # Grava ao lado e troca: uma queda no meio não estraga o arquivo antigo.
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("format") not in FORMATS:
            raise ValueError("Este arquivo não é uma macro do Loopix.")
        if data.get("version", 0) > VERSION:
            raise ValueError("Macro criada em uma versão mais nova do Loopix.")
        return cls([Action.from_dict(a) for a in data.get("actions", [])],
                   Playback.from_dict(data.get("playback", {})))
