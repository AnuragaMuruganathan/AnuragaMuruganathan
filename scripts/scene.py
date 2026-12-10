"""Procedural dusk landscape for the hero banner: sky, sun, mountains, acacia tree, particle wave.

Drawn in a local 480 x 190 box. Seeds are fixed so every build is byte-identical.
"""
from __future__ import annotations

import math
import random

from svgkit import n

W, H = 480, 190
TREE = "#08060f"


def _ridge(rnd: random.Random, base: float, amp: float, rough: float, depth: int = 7) -> list[tuple[float, float]]:
    """Midpoint-displacement ridge line across the full width."""
    pts = [(0.0, base + rnd.uniform(-amp, amp) * 0.4), (float(W), base + rnd.uniform(-amp, amp) * 0.4)]
    disp = amp
    for _ in range(depth):
        nxt = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            nxt.append((x0, y0))
            nxt.append(((x0 + x1) / 2, (y0 + y1) / 2 + rnd.uniform(-disp, disp)))
        nxt.append(pts[-1])
        pts = nxt
        disp *= rough
    return pts


def _mountain(pts, fill: str, extra: str = "") -> str:
    d = "M0 " + n(H) + " " + " ".join(f"L{n(x)} {n(y)}" for x, y in pts) + f" L{W} {H}Z"
    return f'<path d="{d}" fill="{fill}"{extra}/>'


def _tree(rnd: random.Random) -> str:
    out = []
    # Tapered trunk with a slight lean.
    out.append(f'<path d="M197 182 C199 165 201 146 201 124 L207 124 C207 146 209 165 213 182Z" fill="{TREE}"/>')
    # Branches fanning out to a flat acacia crown.
    branches = [
        ((204, 126), (186, 98), (160, 72), 4.2),
        ((204, 126), (196, 96), (186, 64), 3.6),
        ((204, 126), (206, 94), (208, 58), 3.8),
        ((204, 126), (216, 96), (232, 62), 3.6),
        ((204, 126), (226, 100), (254, 72), 4.2),
        ((190, 104), (176, 92), (170, 82), 2.2),
        ((217, 104), (234, 92), (242, 82), 2.2),
        ((172, 86), (160, 80), (146, 74), 1.6),
        ((246, 84), (258, 78), (272, 72), 1.6),
    ]
    for (x0, y0), (cx, cy), (x1, y1), w in branches:
        out.append(
            f'<path d="M{x0} {y0} Q{cx} {cy} {x1} {y1}" stroke="{TREE}" stroke-width="{w}" '
            f'stroke-linecap="round" fill="none"/>'
        )
    # Crown: overlapping flat ellipses in three lobes, plus a leafy fringe.
    lobes = [(162, 68, 38, 9), (207, 56, 44, 11), (254, 67, 36, 9), (184, 61, 26, 8), (232, 60, 26, 8)]
    for cx, cy, rx, ry in lobes:
        for _ in range(40):
            a = rnd.uniform(0, math.tau)
            r = math.sqrt(rnd.random())
            x = cx + math.cos(a) * r * rx
            y = cy + math.sin(a) * r * ry
            out.append(
                f'<ellipse cx="{n(x)}" cy="{n(y)}" rx="{n(rnd.uniform(6, 13))}" ry="{n(rnd.uniform(2.8, 5.2))}" '
                f'fill="{TREE}"/>'
            )
        for _ in range(10):
            a = rnd.uniform(0, math.tau)
            x = cx + math.cos(a) * rx * rnd.uniform(1.0, 1.1)
            y = cy + math.sin(a) * ry * rnd.uniform(1.0, 1.2)
            out.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(rnd.uniform(0.8, 1.9))}" fill="{TREE}"/>')
    return "".join(out)


def _particles(rnd: random.Random) -> str:
    out = []
    cols, rows = 40, 13
    for i in range(cols):
        for j in range(rows):
            t = i / (cols - 1)
            x = 290 + i * 4.9 + j * 1.6
            y = 96 + j * 6.2 + 11 * math.sin(i * 0.21 + j * 0.42) - i * 0.35 + t * t * 18
            op = (0.12 + 0.75 * t) * rnd.uniform(0.45, 1.0) * (1 - abs(j - rows / 2) / (rows * 0.75))
            if op < 0.05:
                continue
            cls = ' class="sh"' if rnd.random() < 0.18 else ""
            delay = f' style="animation-delay:{n(rnd.uniform(0, 4))}s"' if cls else ""
            out.append(
                f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(rnd.uniform(0.6, 1.25))}" fill="#ddd1ff" '
                f'opacity="{n(op)}"{cls}{delay}/>'
            )
    return f'<g class="wave">{"".join(out)}</g>'


def _stars(rnd: random.Random) -> str:
    out = []
    for _ in range(46):
        x, y = rnd.uniform(70, 470), rnd.uniform(6, 104)
        cls = ' class="tw"' if rnd.random() < 0.45 else ""
        delay = f' style="animation-delay:{n(rnd.uniform(0, 5))}s"' if cls else ""
        out.append(
            f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(rnd.uniform(0.35, 1.05))}" fill="#ffffff" '
            f'opacity="{n(rnd.uniform(0.25, 0.85))}"{cls}{delay}/>'
        )
    return "".join(out)


SCENE_CSS = (
    "@keyframes tw{0%,100%{opacity:.15}50%{opacity:.95}}"
    ".tw{animation:tw 4.5s ease-in-out infinite}"
    "@keyframes sh{0%,100%{opacity:.15}50%{opacity:1}}"
    ".sh{animation:sh 3.6s ease-in-out infinite}"
    "@keyframes drift{0%,100%{transform:translate(0,0)}50%{transform:translate(-6px,3px)}}"
    ".wave{animation:drift 9s ease-in-out infinite}"
    "@keyframes glow{0%,100%{opacity:.85}50%{opacity:1}}"
    ".glow{animation:glow 6s ease-in-out infinite}"
)


def landscape(uid: str, fade_left: float) -> tuple[str, str]:
    """Return (defs, body) for the scene in local coordinates.

    fade_left: fraction of the width over which the scene fades in from the left (0 = no fade).
    """
    rnd = random.Random(20261210)
    defs = (
        f'<linearGradient id="{uid}sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#0d1117"/><stop offset=".3" stop-color="#1e143f"/>'
        '<stop offset=".62" stop-color="#4f2d92"/><stop offset=".85" stop-color="#8a5ae0"/>'
        '<stop offset="1" stop-color="#b48cf5"/></linearGradient>'
        f'<radialGradient id="{uid}sun" cx=".5" cy=".5" r=".5">'
        '<stop offset="0" stop-color="#fffafd"/><stop offset=".6" stop-color="#f7dcff"/>'
        '<stop offset="1" stop-color="#e4b5ff"/></radialGradient>'
        f'<radialGradient id="{uid}glow" cx=".5" cy=".5" r=".5">'
        '<stop offset="0" stop-color="#f0d6ff" stop-opacity=".9"/>'
        '<stop offset=".3" stop-color="#c39af8" stop-opacity=".45"/>'
        '<stop offset="1" stop-color="#8b5cf6" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="{uid}fx" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="#000"/><stop offset="{n(max(fade_left, 0.001))}" stop-color="#fff"/></linearGradient>'
        f'<linearGradient id="{uid}fy" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset=".88" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>'
        f'<mask id="{uid}mx"><rect width="{W}" height="{H}" fill="url(#{uid}fx)"/></mask>'
        f'<mask id="{uid}my"><rect width="{W}" height="{H}" fill="url(#{uid}fy)"/></mask>'
    )
    far = _ridge(rnd, 128, 26, 0.56)
    mid = _ridge(rnd, 150, 18, 0.54)
    near = _ridge(rnd, 170, 10, 0.5)
    body = (
        f'<g mask="url(#{uid}my)"><g mask="url(#{uid}mx)">'
        f'<rect width="{W}" height="{H}" fill="url(#{uid}sky)"/>'
        f"{_stars(rnd)}"
        f'<circle class="glow" cx="268" cy="124" r="170" fill="url(#{uid}glow)"/>'
        f'<circle cx="268" cy="122" r="27" fill="url(#{uid}sun)"/>'
        + _mountain(far, "#4a2f88")
        + _mountain(mid, "#2b1c5c")
        + _mountain(near, "#150d30")
        + f'<path d="M112 {H} Q205 166 312 {H}Z" fill="{TREE}"/>'
        f"{_tree(rnd)}"
        f"{_particles(rnd)}"
        "</g></g>"
    )
    return defs, body
