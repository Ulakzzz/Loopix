import time

import pytest

from loopix import keys
from loopix.actions import Action, BlockError, make, match_blocks
from loopix.macro import Macro, Playback
from loopix.player import Player
from loopix.recorder import Recorder, build_actions, trim_last_click


class Fake:
    def __init__(self):
        self.log, self.pos = [], (0, 0)

    def position(self):
        return self.pos

    def move(self, x, y):
        self.pos = (x, y)
        self._add("move", x, y)

    def button(self, b, p):
        self._add("button", b, p)

    def scroll(self, dx, dy):
        self._add("scroll", dx, dy)

    def key(self, k, p):
        self._add("key", k, p)

    def type_char(self, c):
        self._add("char", c)

    def _add(self, *e):
        self.log.append((time.perf_counter(), *e))

    def events(self):
        return [e[1:] for e in self.log]


def run(actions, wait=5, **pb):
    f, done = Fake(), []
    p = Player(f, actions, Playback(**pb), on_done=lambda r, e: done.append((r, e)))
    p.start()
    p.join(wait)
    assert done, "não terminou"
    return f, done[0]


# ------------------------------------------------------------------- gravação
def test_click_key_and_path():
    ev = [(0.5, "move", 0, 0), (0.6, "move", 50, 50), (0.7, "down", "left", 50, 50),
          (0.72, "move", 51, 50), (0.8, "up", "left", 51, 50),
          (1.0, "kdown", "a"), (1.1, "kup", "a")]
    a = build_actions(ev, 0)
    assert [x.type for x in a] == ["path", "click", "key"]
    assert [x.delay for x in a] == [500, 100, 200]
    assert a[1].params["hold"] == 100 and a[2].params["hold"] == 100


def test_drag_keeps_down_path_up():
    ev = [(0, "down", "left", 0, 0), (.1, "move", 50, 0), (.2, "move", 90, 0),
          (.3, "up", "left", 90, 0)]
    a = build_actions(ev, 0)
    assert [x.type for x in a] == ["mouse_down", "path", "mouse_up"]


def test_shortcut_keeps_order():
    ev = [(0, "kdown", "ctrl_l"), (.1, "kdown", "c"), (.2, "kup", "c"), (.3, "kup", "ctrl_l")]
    assert [x.type for x in build_actions(ev, 0)] == ["key_down", "key", "key_up"]


def test_pause_splits_path_and_scroll_merges():
    ev = [(0, "move", 0, 0), (.1, "move", 5, 5), (2, "move", 9, 9),
          (2.5, "scroll", 0, -1, 9, 9), (2.6, "scroll", 0, -1, 9, 9), (2.7, "scroll", 0, 1, 9, 9)]
    a = build_actions(ev, 0)
    assert [x.type for x in a] == ["path", "path", "scroll", "scroll"]
    assert a[1].delay == 1900 and a[2].params["dy"] == -2 and a[3].params["dy"] == 1


def test_orphans():
    ev = [(0, "kup", "f9"), (.1, "up", "left", 1, 1), (.2, "kdown", "w"), (.5, "kdown", "ctrl_l")]
    a = build_actions(ev, 0, {"ctrl_l"})
    assert [(x.type, x.params["key"], x.params.get("hold")) for x in a] == [("key", "w", 300)]


def test_held_key_repeats():
    ev = [(0, "kdown", "a"), (.5, "krep", "a"), (.53, "krep", "a"), (.6, "kup", "a")]
    a = build_actions(ev, 0)
    assert len(a) == 1 and a[0].params["repeat"] and a[0].params["hold"] == 600


def test_trim_stop_button():
    ev = [(0, "kdown", "a"), (.1, "kup", "a"), (.2, "move", 1, 1), (.3, "move", 2, 2),
          (.4, "down", "left", 2, 2), (.5, "up", "left", 2, 2)]
    assert len(trim_last_click(ev)) == 2


def test_sampling_keeps_final_position():
    t = [0.0]
    r = Recorder(sample_ms=10, clock=lambda: t[0])
    for i in range(1, 26):
        t[0] = i / 1000
        r.on_move(i, 0)
    r.on_button(25, 0, "left", True)
    r.on_button(25, 0, "left", False)
    a = r.finish()
    pts = a[0].params["points"]
    assert len(pts) < 6 and pts[-1][1:] == [25, 0]


# ----------------------------------------------------------------- reprodução
def test_loop_count_and_nested_blocks():
    acts = [make("repeat", count=2), make("key", key="a", hold=0),
            make("repeat", count=3), make("key", key="b", hold=0), make("repeat_end"),
            make("repeat_end")]
    f, done = run(acts, count=2)
    keys_ = "".join(e[1] for e in f.events() if e[2])
    assert done == ("finished", None) and keys_ == "abbbabbb" * 2


def test_disabled_block_start_runs_once():
    acts = [make("repeat", count=5).with_(enabled=False), make("text", text="x"),
            make("repeat_end")]
    assert len(run(acts)[0].log) == 1


def test_unbalanced_blocks():
    for acts in ([make("repeat")], [make("repeat_end")]):
        with pytest.raises(BlockError):
            match_blocks(acts)


def test_timing_does_not_drift():
    acts = [make("text", 7, text="x")]
    f, _ = run(acts, count=100)
    assert f.log[-1][0] - f.log[0][0] == pytest.approx(0.693, abs=0.03)


def test_speed():
    f, _ = run([make("text", text="a"), make("text", 400, text="b")], speed=2.0)
    assert f.log[1][0] - f.log[0][0] == pytest.approx(0.2, abs=0.03)


def test_time_limit():
    t = time.perf_counter()
    run([make("text", 10, text="a")], mode="time", minutes=0.005)
    assert time.perf_counter() - t == pytest.approx(0.3, abs=0.1)


def test_stop_releases_everything():
    f, done = Fake(), []
    p = Player(f, [make("key_down", key="ctrl_l"), make("mouse_down"), make("wait", ms=60000)],
               Playback(mode="infinite"), on_done=lambda r, e: done.append(r))
    p.start()
    time.sleep(.1)
    t = time.perf_counter()
    p.stop()
    p.join(1)
    assert time.perf_counter() - t < .1 and done == ["stopped"]
    assert ("key", "ctrl_l", False) in f.events() and ("button", "left", False) in f.events()


def test_empty_infinite_block_can_be_stopped():
    p = Player(Fake(), [make("repeat", count=0), make("repeat_end")], Playback())
    p.start()
    time.sleep(.05)
    p.stop()
    p.join(1)
    assert not p._thread.is_alive()


def test_pause_shifts_schedule():
    f = Fake()
    p = Player(f, [make("text", text="a"), make("text", 200, text="b")], Playback())
    p.start()
    time.sleep(.05)
    p.toggle_pause()
    time.sleep(.4)
    assert len(f.log) == 1
    p.toggle_pause()
    p.join(2)
    assert f.log[1][0] - f.log[0][0] == pytest.approx(.6, abs=.06)


def test_user_mouse_stops():
    f, done = Fake(), []
    p = Player(f, [make("move", x=100, y=100, duration=0), make("wait", ms=5000)], Playback(),
               on_done=lambda r, e: done.append(r), stop_on_mouse=True)
    p.start()
    time.sleep(.05)
    f.pos = (400, 100)
    p.join(1)
    assert done == ["mouse"]


def test_auto_repeat_and_error_report():
    f, _ = run([make("key", key="a", hold=700, repeat=True)])
    assert 5 <= sum(e == ("key", "a", True) for e in f.events()) <= 8
    bad = Fake()
    bad.type_char = lambda c: 1 / 0
    done = []
    p = Player(bad, [make("text", text="a")], Playback(), on_done=lambda *a: done.append(a))
    p.start()
    p.join(1)
    assert done[0][0] == "error" and "Linha 1" in done[0][1]


# -------------------------------------------------------------- arquivo e teclas
def test_file_roundtrip(tmp_path):
    m = Macro([make("path", 5, points=[[0, 1, 2], [8.5, 3, 4]]),
               make("key", key="ctrl_l vk:186:ç").with_(enabled=False, comment="olá")],
              Playback("time", 3, 2.5, 100, 1.5))
    path = tmp_path / "a.macro"
    m.save(path)
    assert Macro.load(path) == m


def test_opens_files_from_old_name(tmp_path):
    path = tmp_path / "a.macro"
    path.write_text('{"format":"macroloop","version":1,"actions":[{"type":"wait"}]}')
    assert Macro.load(path).actions == [make("wait")]


def test_bad_files(tmp_path):
    for text in ("{}", "[]", "lixo", '{"format":"loopix","actions":[{"type":"nada"}]}'):
        path = tmp_path / "x.macro"
        path.write_text(text)
        with pytest.raises(ValueError):
            Macro.load(path)


def test_key_names():
    assert keys.combo_label("ctrl_l c") == "Ctrl + C"
    assert keys.token_from_vk(0x43, "\x03") == "c"
    assert keys.label(keys.token_from_vk(186, "ç")) == "ç"
    assert keys.token_from_vk(0x61, "1") == "vk:97:Num1"
    assert keys.generic("alt_gr") == "alt" and keys.generic("scroll_lock") == "scroll_lock"
