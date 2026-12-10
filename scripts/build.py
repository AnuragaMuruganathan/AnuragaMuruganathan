#!/usr/bin/env python3
"""Build the profile README and its SVG panels from profile.json plus live GitHub data.

    GITHUB_TOKEN=<token> python scripts/build.py

Every panel has a desktop (1000 wide) and, where the layout needs it, a mobile (500 wide)
variant; README.md switches between them with <picture> media queries.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

from scene import SCENE_CSS, H as SCENE_H, W as SCENE_W, landscape
from svgkit import C, TYPE, Canvas, esc, icon, logo, n

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
WIDE, NARROW = 1000, 500

FADE_IN = "@keyframes in{from{opacity:0;transform:translateY(4px)}}.in{animation:in .6s ease-out both}"

# --------------------------------------------------------------------------- data

QUERY_META = """query($login:String!){ user(login:$login){
  repositories(ownerAffiliations:OWNER, privacy:PUBLIC){ totalCount }
  starredRepositories{ totalCount }
  pinnedItems(first:6, types:REPOSITORY){ nodes{ ... on Repository{
    name description url isPrivate stargazerCount primaryLanguage{ name color } } } }
  contributionsCollection{ contributionCalendar{ totalContributions
    weeks{ contributionDays{ date weekday contributionCount contributionLevel } } } }
}}"""

QUERY_LANGS = """query($login:String!, $after:String){ user(login:$login){
  repositories(ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false, first:100, after:$after){
    pageInfo{ hasNextPage endCursor }
    nodes{ languages(first:20, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name } } } } } }}"""


def gql(query: str, variables: dict, token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme-builder"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]


def language_split(sizes: dict[str, int], lc: dict) -> list[dict]:
    merged: dict[str, int] = {}
    for name, size in sizes.items():
        name = lc["merge"].get(name, name)
        if name not in lc["exclude"]:
            merged[name] = merged.get(name, 0) + size
    total = sum(merged.values())
    if not total:
        return []
    ranked = sorted(merged.items(), key=lambda kv: -kv[1])
    entries = ranked[: lc["top"]]
    rest = sum(v for _, v in ranked[lc["top"]:])
    if rest:
        entries.append(("Other", rest))
    raw = [v / total * 100 for _, v in entries]
    ints = [int(r) for r in raw]  # largest-remainder rounding so the legend sums to 100
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - ints[i], reverse=True)[: 100 - sum(ints)]:
        ints[i] += 1
    fallback = iter(lc["fallback_colors"])
    out = []
    for (name, _), pct, r in zip(entries, ints, raw):
        color = lc["other_color"] if name == "Other" else lc["colors"].get(name) or next(fallback, lc["other_color"])
        out.append({"name": name, "pct": pct, "frac": r / 100, "color": color})
    return out


def collect(cfg: dict, token: str) -> dict:
    login = cfg["login"]
    user = gql(QUERY_META, {"login": login}, token)["user"]
    sizes: dict[str, int] = {}
    after = None
    while True:
        page = gql(QUERY_LANGS, {"login": login, "after": after}, token)["user"]["repositories"]
        for repo in page["nodes"]:
            for e in repo["languages"]["edges"]:
                sizes[e["node"]["name"]] = sizes.get(e["node"]["name"], 0) + e["size"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]

    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    i = len(days) - 1
    if i >= 0 and days[i]["contributionCount"] == 0:
        i -= 1  # today isn't over yet: a streak through yesterday still counts
    streak = 0
    while i >= 0 and days[i]["contributionCount"] > 0:
        streak += 1
        i -= 1

    return {
        "total": cal["totalContributions"],
        "weeks": cal["weeks"],
        "streak": streak,
        "repos": user["repositories"]["totalCount"],
        "starred": user["starredRepositories"]["totalCount"],
        "languages": language_split(sizes, cfg["languages"]),
        "pinned": [p for p in user["pinnedItems"]["nodes"] if p and not p["isPrivate"]][:4],
        "today": dt.datetime.now(dt.timezone.utc).date(),
    }


# --------------------------------------------------------------------------- helpers


def heading(c: Canvas, x: float, y: float, icon_name: str, label: str, size: float = 19) -> None:
    c.add(icon(icon_name, x, y - size * 0.92, size * 1.15, C["purple"], 1.8))
    c.text(x + size * 1.15 + 11, y, label, size, 700, C["text"])


def baseline(center_y: float, size: float) -> float:
    """Baseline that vertically centres Inter cap-height text on center_y."""
    return center_y + size * 0.36


def roles_line(c: Canvas, x: float, y: float, roles: list[str], size: float, max_w: float) -> float:
    gap = size * 0.7
    bar_w = TYPE.width("|", size)
    cx = x
    for i, role in enumerate(roles):
        rw = TYPE.width(role, size)
        if i:
            sep = gap * 2 + bar_w
            if cx + sep + rw > x + max_w:
                cx, y = x, y + size * 1.5
            else:
                c.text(cx + gap, y, "|", size, 400, C["soft"])
                cx += sep
        c.text(cx, y, role, size, 400, C["text"])
        cx += rw
    return y


# --------------------------------------------------------------------------- panels


def hero(cfg: dict, mobile: bool) -> str:
    title = (f"Hi, I’m {cfg['first_name']}. " + " | ".join(cfg["roles"]) + ". " + cfg["tagline"])
    c = Canvas(NARROW if mobile else WIDE, SCENE_H, title, radius=14)
    c.defs.append(
        '<linearGradient id="name" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0" stop-color="#a78bfa"/><stop offset="1" stop-color="#c084fc"/></linearGradient>'
    )
    c.css.append(
        SCENE_CSS
        + "@keyframes wave{0%,60%,100%{transform:rotate(0)}10%,30%{transform:rotate(14deg)}"
        "20%{transform:rotate(-8deg)}40%{transform:rotate(-4deg)}50%{transform:rotate(10deg)}}"
        ".hand{animation:wave 2.8s ease-in-out 1s infinite;transform-box:fill-box;transform-origin:70% 80%}"
        + FADE_IN
    )

    x0 = 22 if mobile else 20
    hi_size = 36 if mobile else 44
    y = 56 if mobile else 66
    wa = TYPE.width("Hi, I’m ", hi_size, 600)
    c.text(x0, y, "Hi, I’m ", hi_size, 600, C["text"])
    wb = c.text(x0 + wa, y, cfg["first_name"], hi_size, 700, "url(#name)")
    c.add(f'<text class="emoji hand" x="{n(x0 + wa + wb + 12)}" y="{n(y - 3)}" '
          f'font-size="{n(hi_size * 0.78)}">&#x1F44B;</text>')

    role_size = 17 if mobile else 18.5
    y = roles_line(c, x0 + 1, y + (36 if mobile else 38), cfg["roles"], role_size, 456 if mobile else 520)

    tag_size = 15
    lines = TYPE.wrap(cfg["tagline"], tag_size, 400, 430 if mobile else 452)
    ty = y + 32
    c.add(f'<rect x="{n(x0 + 3)}" y="{n(ty - 15)}" width="3" height="{n(len(lines) * 21 + 6)}" rx="1.5" '
          f'fill="{C["violet"]}"/>')
    for i, line in enumerate(lines):
        c.text(x0 + 20, ty + i * 21, line, tag_size, 400, C["soft"])
    text_bottom = ty + (len(lines) - 1) * 21

    uid = "h"
    if mobile:
        scale = NARROW / SCENE_W
        sy = text_bottom + 6
        defs, scene = landscape(uid, fade_left=0.0)
        c.h = sy + SCENE_H * scale
        transform = f"translate(0 {n(sy)}) scale({n(scale)})"
    else:
        defs, scene = landscape(uid, fade_left=0.3)
        transform = f"translate({WIDE - SCENE_W} 0)"
    c.defs.append(defs)
    c.defs.append(f'<clipPath id="clip"><rect width="{n(c.w)}" height="{n(c.h)}" rx="14"/></clipPath>')
    # Scene goes under the text.
    c.parts.insert(0, f'<g clip-path="url(#clip)"><g transform="{transform}">{scene}</g></g>')
    return c.svg()


def button(label: str, icon_name: str, active: bool = False) -> str:
    size, weight, h, mx, my = 15, 500, 40, 12, 5
    tw = TYPE.width(label, size, weight)
    w = 16 + 18 + 11 + tw + 20
    c = Canvas(w + mx * 2, h + my * 2, label, bg=None)
    if active:
        c.defs.append('<filter id="glow" x="-20%" y="-40%" width="140%" height="180%">'
                      '<feDropShadow dx="0" dy="0" stdDeviation="3" flood-color="#8b5cf6" flood-opacity=".55"/>'
                      "</filter>")
        c.add(f'<rect x="{mx}" y="{my}" width="{n(w)}" height="{h}" rx="8" fill="{C["active_bg"]}" '
              f'stroke="{C["purple"]}" stroke-width="1.4" filter="url(#glow)"/>')
    else:
        c.add(f'<rect x="{mx + .5}" y="{my + .5}" width="{n(w - 1)}" height="{h - 1}" rx="8" '
              f'fill="{C["surface"]}" stroke="{C["border"]}"/>')
    c.add(icon(icon_name, mx + 16, my + (h - 18) / 2, 18, C["lilac"] if active else C["soft"], 1.8))
    c.text(mx + 45, baseline(my + h / 2, size), label, size, weight, C["text"])
    return c.svg()


def about_tech(cfg: dict, mobile: bool) -> str:
    width = NARROW if mobile else WIDE
    techs = ", ".join(t["label"] for t in cfg["tech"])
    focus = " ".join(f"{f['label']} {f['text']}." for f in cfg["focus"])
    c = Canvas(width, 0, f"About me: {cfg['about']} {focus} Tech stack: {techs}.")
    c.css.append(FADE_IN)

    lx, ly = 8, 32
    lw = width - 16 if mobile else 450
    heading(c, lx, ly, "terminal", "About Me")
    y = ly + 34
    for line in TYPE.wrap(cfg["about"], 15, 400, lw - 22):
        c.text(lx + 22, y, line, 15, 400, C["soft"])
        y += 22
    y += 12
    for f in cfg["focus"]:
        c.add(icon(f["icon"], lx + 22, y - 13.5, 17, C["purple"], 1.8))
        wl = c.text(lx + 50, y, f["label"], 15, 600, C["text"])
        rest = TYPE.wrap(f["text"], 15, 400, lw - 50 - wl - 8)
        for i, line in enumerate(rest):
            c.text(lx + 50 + wl + 7, y + i * 21, line, 15, 400, C["soft"])
        y += 21 * (len(rest) - 1) + 26
    left_bottom = y - 26

    if mobile:
        rx, ry, right_edge = 8, left_bottom + 56, width - 8
    else:
        rx, ry, right_edge = 498, ly, width - 4
    heading(c, rx, ry, "layers", "Tech Stack")
    size, bh, gap = 13.5, 36, 9
    bx, by = rx, ry + 20
    for i, t in enumerate(cfg["tech"]):
        bw = 11 + 20 + 8 + TYPE.width(t["label"], size, 500) + 13
        if bx + bw > right_edge and bx > rx:
            bx, by = rx, by + bh + gap
        c.add(f'<g class="in" style="animation-delay:{i * 35}ms">'
              f'<rect x="{n(bx + .5)}" y="{n(by + .5)}" width="{n(bw - 1)}" height="{bh - 1}" rx="7" '
              f'fill="{C["surface"]}" stroke="{C["border"]}"/>'
              f"{logo(t['logo'], bx + 11, by + (bh - 20) / 2, 20)}")
        c.text(bx + 39, baseline(by + bh / 2, size), t["label"], size, 500, C["text"])
        c.add("</g>")
        bx += bw + gap
    right_bottom = by + bh

    c.h = max(left_bottom, right_bottom) + 18
    if not mobile:
        c.add(f'<line x1="474" y1="14" x2="474" y2="{n(c.h - 14)}" stroke="{C["border"]}"/>')
    return c.svg()


LEVELS = {
    "NONE": "#161b22",
    "FIRST_QUARTILE": "#0e4429",
    "SECOND_QUARTILE": "#006d32",
    "THIRD_QUARTILE": "#26a641",
    "FOURTH_QUARTILE": "#39d353",
}


def heatmap(c: Canvas, weeks: list, x: float, y: float, pitch: float, cell: float) -> float:
    """Draw month labels, weekday labels and the grid with its top-left cell at (x, y). Returns legend baseline."""
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        c.text(x - 40, y + row * pitch + cell * 0.82, label, 11, 400, C["soft"])
    months = []
    for wi, w in enumerate(weeks):
        for d in w["contributionDays"]:
            if d["date"].endswith("-01"):
                months.append((wi, d["date"]))
                break
    first = weeks[0]["contributionDays"][0]["date"]
    if not months or months[0][0] >= 3:
        months.insert(0, (0, first))
    for wi, date in months:
        if wi > len(weeks) - 2:
            continue
        label = dt.date.fromisoformat(date).strftime("%b")
        c.text(x + wi * pitch, y - 9, label, 11, 400, C["soft"])
    for wi, w in enumerate(weeks):
        cells = []
        for d in w["contributionDays"]:
            cy = y + d["weekday"] * pitch
            tip = f'{d["contributionCount"]} contributions on {d["date"]}'
            cells.append(f'<rect x="{n(x + wi * pitch)}" y="{n(cy)}" width="{n(cell)}" height="{n(cell)}" rx="2" '
                         f'fill="{LEVELS.get(d["contributionLevel"], LEVELS["NONE"])}" '
                         f'stroke="#ffffff" stroke-opacity=".04"><title>{tip}</title></rect>')
        c.add(f'<g class="wk" style="animation-delay:{wi * 14}ms">{"".join(cells)}</g>')
    ly = y + 7 * pitch + 12
    gx_end = x + len(weeks) * pitch - (pitch - cell)
    lx = gx_end - 5 * pitch - 28
    c.text(lx - 6, ly + cell * 0.82, "Less", 11, 400, C["soft"], anchor="end")
    for i, col in enumerate(LEVELS.values()):
        c.add(f'<rect x="{n(lx + i * pitch)}" y="{n(ly)}" width="{n(cell)}" height="{n(cell)}" rx="2" fill="{col}" '
              f'stroke="#ffffff" stroke-opacity=".04"/>')
    c.text(lx + 5 * pitch + 3, ly + cell * 0.82, "More", 11, 400, C["soft"])
    return ly + cell


def donut(c: Canvas, langs: list[dict], cx: float, cy: float, r: float, sw: float) -> None:
    circ = 2 * math.pi * r
    segs, cum = [], 0.0
    gap = 2.2 if len(langs) > 1 else 0
    for lang in langs:
        length = max(lang["frac"] * circ - gap, 0.5)
        segs.append(f'<circle cx="{n(cx)}" cy="{n(cy)}" r="{n(r)}" fill="none" stroke="{lang["color"]}" '
                    f'stroke-width="{n(sw)}" stroke-dasharray="{n(length)} {n(circ)}" '
                    f'stroke-dashoffset="{n(-cum * circ)}" transform="rotate(-90 {n(cx)} {n(cy)})"/>')
        cum += lang["frac"]
    c.css.append(f"@keyframes spin{{from{{opacity:0;transform:rotate(-120deg)}}}}"
                 f".donut{{animation:spin 1.2s cubic-bezier(.2,.8,.2,1) both;transform-origin:{n(cx)}px {n(cy)}px}}")
    c.add(f'<circle cx="{n(cx)}" cy="{n(cy)}" r="{n(r)}" fill="none" stroke="#161b22" stroke-width="{n(sw)}"/>')
    c.add(f'<g class="donut">{"".join(segs)}</g>')
    c.add(icon("code", cx - 13, cy - 13, 26, C["soft"], 2))


def lang_legend(c: Canvas, langs: list[dict], x: float, cy: float, right: float) -> None:
    row = 23
    y0 = cy - (len(langs) - 1) * row / 2
    for i, lang in enumerate(langs):
        y = y0 + i * row
        c.add(f'<circle cx="{n(x + 5)}" cy="{n(y)}" r="5" fill="{lang["color"]}"/>')
        c.text(x + 20, baseline(y, 14), lang["name"], 14, 400, C["text"])
        c.text(right, baseline(y, 14), f'{lang["pct"]}%', 14, 400, C["soft"], anchor="end")


def stats(cfg: dict, data: dict, mobile: bool) -> str:
    width = NARROW if mobile else WIDE
    langs_txt = ", ".join(f"{l['name']} {l['pct']}%" for l in data["languages"]) or "no data yet"
    title = (f"GitHub stats: {data['total']:,} contributions in the last year, current streak {data['streak']} "
             f"days, {data['repos']} public repositories, {data['starred']} starred. Most used languages: {langs_txt}.")
    c = Canvas(width, 0, title)
    c.css.append("@keyframes cell{from{opacity:0}}.wk{animation:cell .5s ease-out both}" + FADE_IN)
    c.add(f'<line x1="0" y1="0.5" x2="{width}" y2="0.5" stroke="{C["border"]}"/>')
    heading(c, 8, 40, "chart", "GitHub Stats")

    cards = [
        ("github", f"{data['total']:,}", "Total Contributions"),
        ("zap", f"{data['streak']}", "Current Streak"),
        ("trophy", f"{data['repos']}", "Repositories"),
        ("star", f"{data['starred']}", "Starred"),
    ]
    gap = 12 if mobile else 14
    cols = 2 if mobile else 4
    cw = (width - 16 - gap * (cols - 1)) / cols
    ch = 64
    for i, (ic, value, label) in enumerate(cards):
        x = 8 + (i % cols) * (cw + gap)
        y = 60 + (i // cols) * (ch + gap)
        c.add(f'<g class="in" style="animation-delay:{i * 70}ms">'
              f'<rect x="{n(x + .5)}" y="{n(y + .5)}" width="{n(cw - 1)}" height="{ch - 1}" rx="8" '
              f'fill="{C["surface"]}" stroke="{C["border"]}"/>'
              f"{icon(ic, x + 22, y + (ch - 30) / 2, 30, C['purple'], 1.7)}")
        c.text(x + 72, y + 29, value, 21, 700, C["text"])
        c.text(x + 72, y + 49, label, 13.5, 400, C["soft"])
        c.add("</g>")
    cards_bottom = 60 + (len(cards) // cols) * (ch + gap) - gap

    year = data["weeks"][-1]["contributionDays"][-1]["date"][:4]
    updated = data["today"]
    stamp = f"Updated {updated:%b} {updated.day}, {updated.year} · live from the GitHub API"

    if mobile:
        weeks = data["weeks"][-26:]
        ay = cards_bottom + 40
        c.text(14, ay, "Contribution Activity (last 6 months)", 16, 600, C["text"])
        legend_bottom = heatmap(c, weeks, 52, ay + 36, 16.5, 13)
        ly = legend_bottom + 44
        c.add(icon("code", 8, ly - 17, 21, C["purple"], 1.8))
        c.text(38, ly, "Most Used Languages", 16, 600, C["text"])
        dcy = ly + 76
        if data["languages"]:
            donut(c, data["languages"], 72, dcy, 46, 16)
            lang_legend(c, data["languages"], 160, dcy, width - 12)
        else:
            c.text(14, dcy, "No language data yet", 14, 400, C["soft"])
        c.h = dcy + 84
        c.text(width - 10, c.h - 10, stamp, 10.5, 400, C["muted"], anchor="end")
    else:
        ay = cards_bottom + 46
        c.text(14, ay, f"Contribution Activity ({year})", 16, 600, C["text"])
        legend_bottom = heatmap(c, data["weeks"], 56, ay + 34, 11.1, 9)
        divider_x = 666
        lx = divider_x + 26
        c.add(icon("code", lx, ay - 16, 21, C["purple"], 1.8))
        c.text(lx + 31, ay, "Most Used Languages", 16, 600, C["text"])
        dcy = ay + 82
        if data["languages"]:
            donut(c, data["languages"], lx + 58, dcy, 46, 16)
            lang_legend(c, data["languages"], lx + 140, dcy, width - 14)
        else:
            c.text(lx, dcy, "No language data yet", 14, 400, C["soft"])
        c.h = max(legend_bottom, dcy + 60) + 24
        c.add(f'<line x1="{divider_x}" y1="{n(ay - 22)}" x2="{divider_x}" y2="{n(c.h - 30)}" stroke="{C["border"]}"/>')
        c.text(width - 12, c.h - 8, stamp, 10.5, 400, C["muted"], anchor="end")
    return c.svg()


def section_title(label: str, icon_name: str, mobile: bool) -> str:
    width = NARROW if mobile else WIDE
    c = Canvas(width, 58, label)
    c.add(f'<line x1="0" y1="0.5" x2="{width}" y2="0.5" stroke="{C["border"]}"/>')
    heading(c, 8, 42, icon_name, label)
    return c.svg()


def pinned_card(repo: dict, desc: str, mobile: bool) -> str:
    # Desktop: four across (mockup proportions). Mobile: two across, larger type, up to three lines.
    w, h, ts, ds, lh, max_lines = (210, 150, 15, 13, 18, 3) if mobile else (260, 112, 13.5, 11.5, 16, 2)
    c = Canvas(w, h, f"{repo['name']}: {desc}", bg=None)
    c.add(f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="9" fill="{C["surface"]}" stroke="{C["border"]}"/>')
    c.add(icon("repo", 14, 14, ts + 1.5, C["soft"], 1.8))
    title, size = TYPE.fit(repo["name"], ts, 600, w - 38 - 34, 10.5)
    c.text(38, 14 + ts * 0.84, title, size, 600, C["purple"])
    c.add(icon("external", w - 30, 13, 15, C["soft"], 1.8))
    lines = TYPE.wrap(desc, ds, 400, w - 40)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1], _ = TYPE.fit(lines[-1] + " …", ds, 400, w - 40, ds)
    top = 52 if not mobile else 58
    for i, line in enumerate(lines):
        c.text(22 if mobile else 24, top + i * lh, line, ds, 400, C["soft"])
    fy = h - 16
    x = 22 if mobile else 24
    lang = repo.get("primaryLanguage")
    if lang:
        c.add(f'<circle cx="{x + 5}" cy="{n(fy - ds * 0.36)}" r="5" fill="{lang.get("color") or C["violet"]}"/>')
        x += 16 + c.text(x + 16, fy, lang["name"], ds, 400, C["soft"]) + 20
    c.add(icon("star", x, fy - ds * 0.36 - 7, 14, C["soft"], 1.8))
    c.text(x + 20, fy, str(repo["stargazerCount"]), ds, 400, C["soft"])
    return c.svg()


# --------------------------------------------------------------------------- README

NAV = [
    ("about-me", "About Me", "user"),
    ("tech-stack", "Tech Stack", "layers"),
    ("projects", "Projects", "box"),
    ("github-stats", "GitHub Stats", "chart"),
    ("connect", "Connect", "send"),
]


def picture(name: str, alt: str) -> str:
    return (
        "<picture>\n"
        f'  <source media="(max-width: 767px)" srcset="assets/{name}-mobile.svg">\n'
        f'  <img src="assets/{name}.svg" width="100%" alt="{esc(alt)}">\n'
        "</picture>"
    )


def readme(cfg: dict, data: dict) -> str:
    login = cfg["login"]
    nav = "\n".join(f'  <a href="#{a}"><img src="assets/nav-{a}.svg" height="46" alt="{esc(label)}"></a>'
                    for a, label, _ in NAV)
    # Two rows of the same links: each hides itself (via a 1px-tall blank SVG) at the other breakpoint.
    def pin_row(suffix: str, width: str, hide_when: str) -> str:
        return "\n".join(
            f'  <a href="https://github.com/{login}/{p["name"]}"><picture>'
            f'<source media="{hide_when}" srcset="assets/blank.svg">'
            f'<img src="assets/pinned-{i + 1}{suffix}.svg" width="{width}" alt="{esc(p["name"])}"></picture></a>'
            for i, p in enumerate(data["pinned"])
        )
    pins = pin_row("", "24%", "(max-width: 767px)") + "\n" + pin_row("-mobile", "49%", "(min-width: 768px)")
    socials = "\n".join(f'  <a href="{esc(s["url"])}"><img src="assets/connect-{i + 1}.svg" height="46" '
                        f'alt="{esc(s["label"])}"></a>' for i, s in enumerate(cfg["connect"]))
    roles = " | ".join(cfg["roles"])
    return f"""<!-- Generated by scripts/build.py. Edit profile.json, not this file. -->
{picture("hero", f"Hi, I’m {cfg['first_name']}. {roles}. {cfg['tagline']}")}

<p align="center">
{nav}
</p>

<div>
<a name="about-me"></a><a name="tech-stack"></a>
{picture("about", "About me and tech stack")}
</div>

<div>
<a name="github-stats"></a>
{picture("stats", "GitHub stats, contribution activity and most used languages")}
</div>

<div>
<a name="projects"></a>
{picture("title-pinned", "Pinned")}
</div>

<p align="center">
{pins}
</p>

<div>
<a name="connect"></a>
{picture("title-connect", "Connect")}
</div>

<p align="center">
{socials}
</p>
"""


# --------------------------------------------------------------------------- main


def main() -> None:
    cfg = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN (or GH_TOKEN) to a token that can read public GitHub data.")
    data = collect(cfg, token)

    files: dict[str, str] = {}
    for mobile, suffix in ((False, ""), (True, "-mobile")):
        files[f"hero{suffix}.svg"] = hero(cfg, mobile)
        files[f"about{suffix}.svg"] = about_tech(cfg, mobile)
        files[f"stats{suffix}.svg"] = stats(cfg, data, mobile)
        files[f"title-pinned{suffix}.svg"] = section_title("Pinned", "pin", mobile)
        files[f"title-connect{suffix}.svg"] = section_title("Connect", "send", mobile)
    for i, (anchor, label, ic) in enumerate(NAV):
        files[f"nav-{anchor}.svg"] = button(label, ic, active=i == 0)
    for i, s in enumerate(cfg["connect"]):
        files[f"connect-{i + 1}.svg"] = button(s["label"], s["icon"])
    for i, repo in enumerate(data["pinned"]):
        desc = repo.get("description") or cfg["pinned_descriptions"].get(repo["name"]) or "No description yet."
        files[f"pinned-{i + 1}.svg"] = pinned_card(repo, desc, mobile=False)
        files[f"pinned-{i + 1}-mobile.svg"] = pinned_card(repo, desc, mobile=True)
    files["blank.svg"] = '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1" viewBox="0 0 1000 1"/>\n'

    ASSETS.mkdir(exist_ok=True)
    for stale in ASSETS.glob("*.svg"):
        if stale.name not in files:
            stale.unlink()
    for name, svg in files.items():
        (ASSETS / name).write_text(svg, encoding="utf-8", newline="\n")
    (ROOT / "README.md").write_text(readme(cfg, data), encoding="utf-8", newline="\n")
    print(f"Wrote {len(files)} SVGs + README.md · {data['total']} contributions, streak {data['streak']}, "
          f"{data['repos']} repos, languages: {[(l['name'], l['pct']) for l in data['languages']]}")


if __name__ == "__main__":
    main()
