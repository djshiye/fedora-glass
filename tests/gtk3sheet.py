"""Reads our GTK 3 style sheet the way GTK 3 does: which rule wins on a widget, and what a colour
comes to that is calculated from others."""
from __future__ import annotations

import re

from fedoraglass.color import BLACK, WHITE, Color


def _parts(selector: str) -> list[tuple[str, str]]:
    """'a > b c' as [('', 'a'), ('>', 'b'), (' ', 'c')]."""
    out, joint = [], ""
    for word in re.sub(r"\s*>\s*", " > ", selector).split():
        if word == ">":
            joint = ">"
        else:
            out.append((joint, word))
            joint = " "
    return out


def _fits(simple: str, node: str) -> bool:
    """Whether one node, written like 'dialog.background.csd:backdrop', is meant by a simple selector."""
    name, *marks = re.findall(r"^[\w-]*|[.:#][\w-]+(?:\([^)]*\))?", simple) or [""]
    own_name, *own = re.findall(r"^[\w-]*|[.:#][\w-]+", node)
    if name not in ("", own_name):
        return False
    return all(not _fits(m[5:-1], node) if m.startswith(":not(") else m in own for m in marks)


def _meant(selector: str, path: list[str]) -> bool:
    parts = _parts(selector)

    def back(i: int, at: int) -> bool:       # parts[i] stands for path[at]
        if at < 0 or not _fits(parts[i][1], path[at]):
            return False
        if i == 0:
            return True
        return back(i - 1, at - 1) if parts[i][0] == ">" else any(back(i - 1, j) for j in range(at))
    return back(len(parts) - 1, len(path) - 1)


def _weight(selector: str) -> tuple[int, int]:
    return (len(re.findall(r"[.:](?!not\()[\w-]+", selector)), len(re.findall(r"(?:^|[\s>(])[a-z][\w-]*", selector)))


def style(css: str, *path: str) -> dict[str, str]:
    """What GTK 3 gives the last node of a path from the window down to it."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    won: dict[str, tuple] = {}
    for n, m in enumerate(re.finditer(r"([^{};]+)\{([^{}]*)\}", css)):
        for sel in m.group(1).split(","):
            sel = " ".join(sel.split())
            if "(" in sel and ")" not in sel or not _meant(sel, list(path)):
                continue
            for decl in m.group(2).split(";"):
                key, _, value = (x.strip() for x in decl.partition(":"))
                if value and (*_weight(sel), n) >= won.get(key, ((-1, 0, 0), ""))[0]:
                    won[key] = ((*_weight(sel), n), " ".join(value.split()))
    return {k: v for k, (_, v) in won.items()}


# ---- colours --------------------------------------------------------------------------------
# What a theme writes its text with: this tells our light sheet which half of it an app runs with.
LIGHT_HALF, DARK_HALF = BLACK, WHITE


def _names(css: str) -> dict[str, str]:
    return dict(re.findall(r"@define-color (\w+) (.*?);", css))


def _args(inside: str) -> list[str]:
    """'mix(a, b, 1), c' as ['mix(a, b, 1)', 'c']."""
    out, deep = [""], 0
    for ch in inside:
        deep += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and not deep:
            out.append("")
        else:
            out[-1] += ch
    return [a.strip() for a in out]


def colour(css: str, value: str, half: Color = LIGHT_HALF) -> Color:
    """What GTK 3 makes of a colour in the sheet: a name, rgb(), rgba(), alpha() or mix(), which may
    count further than its two ends and is cut off at 0 and 1 (gtkcsscolorvalue.c)."""
    names = {"theme_text_color": half.css, **_names(css)}

    def cut(x: float) -> float:
        return min(1.0, max(0.0, x))

    def read(expr: str) -> Color:
        if expr.startswith("@"):
            return read(names[expr[1:]])
        kind, inside = expr[:-1].split("(", 1)
        args = _args(inside)
        if kind in ("rgb", "rgba"):
            channels = [float(a[:-1]) / 100 if a.endswith("%") else float(a) / 255 for a in args[:3]]
            return Color(*channels, float(args[3]) if len(args) > 3 else 1.0)
        c = read(args[0])
        if kind == "alpha":
            return Color(c.r, c.g, c.b, cut(c.a * float(args[1])))
        assert kind == "mix", expr
        d, k = read(args[1]), float(args[2])
        return Color(*(cut(x + (y - x) * k) for x, y in ((c.r, d.r), (c.g, d.g), (c.b, d.b), (c.a, d.a))))
    return read(value)


def written_out(css: str, half: Color) -> str:
    """The sheet as one half of the theme gets it: every colour that depends on the half as a plain one."""
    plain = re.sub(r"@lg_either_\d+", lambda m: colour(css, m.group(), half).css, css)
    return re.sub(r"/\* The colours that differ between light and dark.*?\n\n", "", plain, flags=re.S)
