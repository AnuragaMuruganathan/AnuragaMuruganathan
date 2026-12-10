"""Small SVG toolkit: design tokens, embedded Inter font, text measuring, icons."""
from __future__ import annotations

import base64
import io
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"
ICON_DIR = HERE / "icons"

# Design tokens (match GitHub's dark canvas so panels blend into the profile page).
C = {
    "bg": "#0d1117",
    "surface": "#0f141c",
    "surface_hi": "#151b26",
    "border": "#30363d",
    "text": "#e6edf3",
    "soft": "#c9d1d9",
    "muted": "#9198a1",
    "purple": "#a78bfa",
    "violet": "#8b5cf6",
    "lilac": "#c4b5fd",
    "active_bg": "#251a49",
}

FAMILY = "'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
EMOJI_FAMILY = "'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji',sans-serif"
WEIGHTS = (400, 500, 600, 700)


def esc(s: str) -> str:
    return escape(str(s), {'"': "&quot;"})


def n(v: float) -> str:
    """Compact number formatting for SVG attributes."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class _Type:
    def __init__(self) -> None:
        self.fonts = {w: TTFont(FONT_DIR / f"Inter-{w}.woff2") for w in WEIGHTS}
        self.cmap = {w: f.getBestCmap() for w, f in self.fonts.items()}
        self.hmtx = {w: f["hmtx"] for w, f in self.fonts.items()}
        self.upm = self.fonts[400]["head"].unitsPerEm

    def width(self, s: str, size: float, weight: int = 400) -> float:
        cmap, hmtx = self.cmap[weight], self.hmtx[weight]
        total = 0
        for ch in s:
            g = cmap.get(ord(ch))
            total += hmtx[g][0] if g else self.upm * 0.6
        return total * size / self.upm

    def wrap(self, s: str, size: float, weight: int, max_w: float) -> list[str]:
        lines, cur = [], ""
        for word in s.split():
            trial = f"{cur} {word}".strip()
            if cur and self.width(trial, size, weight) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            lines.append(cur)
        return lines

    def fit(self, s: str, size: float, weight: int, max_w: float, min_size: float) -> tuple[str, float]:
        """Shrink text down to min_size to fit; past that, truncate with an ellipsis."""
        while size > min_size and self.width(s, size, weight) > max_w:
            size -= 0.25
        if self.width(s, size, weight) <= max_w:
            return s, size
        while s and self.width(s + "…", size, weight) > max_w:
            s = s[:-1]
        return s.rstrip("-_ ") + "…", size

    @lru_cache(maxsize=None)
    def _subset(self, weight: int, chars: str) -> str:
        font = TTFont(FONT_DIR / f"Inter-{weight}.woff2")
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["kern", "liga", "calt"]
        opts.name_IDs = []
        opts.notdef_outline = False
        sub = subset.Subsetter(opts)
        sub.populate(text=chars)
        sub.subset(font)
        buf = io.BytesIO()
        font.flavor = "woff2"
        font.save(buf)
        return base64.b64encode(buf.getvalue()).decode()

    def font_face(self, used: dict[int, set[str]]) -> str:
        out = []
        for w in WEIGHTS:
            chars = "".join(sorted(used.get(w, ())))
            if chars.strip():
                data = self._subset(w, chars)
                out.append(
                    f"@font-face{{font-family:'Inter';font-weight:{w};"
                    f"src:url(data:font/woff2;base64,{data}) format('woff2')}}"
                )
        return "".join(out)


TYPE = _Type()

# Lucide-style stroke icons (24x24 grid).
LUCIDE = {
    "terminal": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="m7 11 2-2-2-2"/><path d="M11 13h4"/>',
    "layers": '<path d="M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
    "chart": '<path d="M5 21v-6"/><path d="M10 21V9"/><path d="M15 21v-8"/><path d="M20 21V4"/>',
    "history": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    "code": '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
    "pin": '<path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
    "box": '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><path d="M3.27 6.96 12 12.01l8.73-5.05"/><path d="M12 22.08V12"/>',
    "send": '<path d="M14.54 21.69a.5.5 0 0 0 .94-.02L21.98 2.67a.5.5 0 0 0-.65-.65L2.33 8.52a.5.5 0 0 0-.02.94l7.93 3.18a2 2 0 0 1 1.11 1.11z"/><path d="m21.85 2.15-10.94 10.94"/>',
    "rocket": '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>',
    "book": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    "github": '<path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.4 5.4 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/><path d="M9 18c-4.51 2-5-2-7-2"/>',
    "zap": '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
    "trophy": '<path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/>',
    "star": '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z"/>',
    "repo": '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/><path d="M8 7h6"/>',
    "external": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    "linkedin": '<path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z"/><rect x="2" y="9" width="4" height="12"/><circle cx="4" cy="4" r="2"/>',
    "instagram": '<rect x="2" y="2" width="20" height="20" rx="5"/><path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"/><path d="M17.5 6.5h.01"/>',
    "mail": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
}


def icon(name: str, x: float, y: float, size: float, color: str, sw: float = 2) -> str:
    return (
        f'<svg x="{n(x)}" y="{n(y)}" width="{n(size)}" height="{n(size)}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{n(sw)}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{LUCIDE[name]}</svg>"
    )


# Per-logo fixes so dark brand marks stay visible on the dark canvas.
_LOGO_FIXES = {
    "aws": [("#252f3e", "#ffffff"), ("#252F3E", "#ffffff")],
    "mysql": [("#00618A", "#4fa3d1")],
    "nextjs": [
        ('<circle cx="64" cy="64" r="64"/>',
         '<circle cx="64" cy="64" r="60" fill="#000" stroke="#ffffff" stroke-width="6"/>'),
    ],
}


@lru_cache(maxsize=None)
def _logo_parts(name: str) -> tuple[str, str]:
    raw = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    for a, b in _LOGO_FIXES.get(name, []):
        raw = raw.replace(a, b)
    m = re.search(r"<svg\b([^>]*)>(.*)</svg>", raw, re.S)
    if not m:
        raise ValueError(f"cannot parse logo {name}")
    vb = re.search(r'viewBox="([^"]+)"', m.group(1)).group(1)
    inner = m.group(2)
    p = f"lg-{name}-"
    inner = re.sub(r'id="([^"]+)"', lambda k: f'id="{p}{k.group(1)}"', inner)
    inner = re.sub(r"url\(#([^)]+)\)", lambda k: f"url(#{p}{k.group(1)})", inner)
    inner = re.sub(r'href="#([^"]+)"', lambda k: f'href="#{p}{k.group(1)}"', inner)
    inner = re.sub(r"\s+", " ", inner).strip()
    return vb, inner


def logo(name: str, x: float, y: float, size: float) -> str:
    vb, inner = _logo_parts(name)
    return (f'<svg x="{n(x)}" y="{n(y)}" width="{n(size)}" height="{n(size)}" viewBox="{vb}" '
            f'aria-hidden="true">{inner}</svg>')


BASE_CSS = (
    f"text{{font-family:{FAMILY}}}"
    ".emoji{font-family:" + EMOJI_FAMILY + "}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


class Canvas:
    def __init__(self, w: float, h: float, title: str, *, radius: float = 0, bg: str | None = C["bg"]):
        self.w, self.h, self.title = w, h, title
        self.radius, self.bg = radius, bg
        self.parts: list[str] = []
        self.defs: list[str] = []
        self.css: list[str] = []
        self.used: dict[int, set[str]] = defaultdict(set)

    def add(self, *s: str) -> None:
        self.parts.extend(s)

    def text(self, x: float, y: float, s: str, size: float = 14, weight: int = 400, fill: str = C["text"],
             anchor: str = "start", attrs: str = "") -> float:
        """Draw text with its baseline at y. Returns the drawn width."""
        self.used[weight].update(s)
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        w = f' font-weight="{weight}"' if weight != 400 else ""
        self.parts.append(
            f'<text x="{n(x)}" y="{n(y)}" font-size="{n(size)}"{w} fill="{fill}"{a}{attrs}>{esc(s)}</text>'
        )
        return TYPE.width(s, size, weight)

    def svg(self) -> str:
        css = TYPE.font_face(self.used) + BASE_CSS + "".join(self.css)
        bg = ""
        if self.bg:
            bg = f'<rect width="{n(self.w)}" height="{n(self.h)}" rx="{n(self.radius)}" fill="{self.bg}"/>'
        defs = f"<defs>{''.join(self.defs)}</defs>" if self.defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{n(self.w)}" height="{n(self.h)}" viewBox="0 0 {n(self.w)} {n(self.h)}" '
            f'role="img" aria-labelledby="title"><title id="title">{esc(self.title)}</title>'
            f"<style>{css}</style>{defs}{bg}{''.join(self.parts)}</svg>\n"
        )
