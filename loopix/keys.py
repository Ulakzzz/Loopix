"""Nomes de teclas.

Uma tecla é guardada como texto ("token"), para o arquivo de macro ficar legível:
  "a", "7"          letras e números
  "ctrl_l", "f5"    teclas especiais (nomes do pynput)
  "vk:186:ç"        demais teclas no Windows: código virtual + rótulo
Uma combinação junta tokens com espaço: "ctrl_l c".
"""
import sys

WINDOWS = sys.platform == "win32"

LABELS = {
    "ctrl": "Ctrl", "ctrl_l": "Ctrl", "ctrl_r": "Ctrl dir.",
    "shift": "Shift", "shift_l": "Shift", "shift_r": "Shift dir.",
    "alt": "Alt", "alt_l": "Alt", "alt_r": "Alt dir.", "alt_gr": "AltGr",
    "cmd": "Win", "cmd_l": "Win", "cmd_r": "Win dir.",
    "enter": "Enter", "esc": "Esc", "space": "Espaço", "tab": "Tab",
    "backspace": "Backspace", "delete": "Delete", "insert": "Insert",
    "home": "Home", "end": "End", "page_up": "Page Up", "page_down": "Page Down",
    "up": "↑", "down": "↓", "left": "←", "right": "→",
    "caps_lock": "Caps Lock", "num_lock": "Num Lock", "scroll_lock": "Scroll Lock",
    "print_screen": "Print Screen", "pause": "Pause", "menu": "Menu",
}
MODIFIERS = {"ctrl", "shift", "alt", "cmd"}


def generic(token):
    """Ignora o lado (esquerdo/direito) dos modificadores."""
    base = token.rsplit("_", 1)[0] if token.endswith(("_l", "_r", "_gr")) else token
    return base if base in MODIFIERS else token


def is_modifier(token):
    return generic(token) in MODIFIERS


def split(combo):
    return combo.split()


def label(token):
    if token in LABELS:
        return LABELS[token]
    if token.startswith("vk:"):
        parts = token.split(":", 2)
        return parts[2] if len(parts) > 2 and parts[2] else f"Tecla {parts[1]}"
    return token.upper() if len(token) == 1 else token.replace("_", " ").title()


def combo_label(combo):
    return " + ".join(label(t) for t in split(combo))


def token_from_vk(vk, char=None):
    """Token de uma tecla comum no Windows, a partir do código virtual."""
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk).lower()
    numpad = {**{0x60 + i: f"Num{i}" for i in range(10)},
              0x6A: "Num*", 0x6B: "Num+", 0x6D: "Num-", 0x6E: "Num,", 0x6F: "Num/"}
    text = numpad.get(vk) or (char if char and char.isprintable() and not char.isspace() else "")
    return f"vk:{vk}:{text}"


def token_from_pynput(key):
    name = getattr(key, "name", None)
    if name:
        return name
    if WINDOWS and key.vk:
        return token_from_vk(key.vk, key.char)
    if key.char and not key.char.isspace():
        return key.char.lower()
    return f"vk:{key.vk}:" if key.vk else None


def token_to_pynput(token):
    from pynput.keyboard import Key, KeyCode
    if token.startswith("vk:"):
        return KeyCode.from_vk(int(token.split(":")[1]))
    if len(token) == 1:
        if WINDOWS and token.isascii() and token.isalnum():
            return KeyCode.from_vk(ord(token.upper()))
        return KeyCode.from_char(token)
    try:
        return Key[token]
    except KeyError:
        raise ValueError(f"Tecla desconhecida: {token}") from None
