"""Draw the Rhine Lab profile artwork as self-contained SVG files.

Text is converted to outlines, so it looks the same on every visitor's device.
"""

import base64
import json
import math
import random
import re
import sys
from datetime import timedelta
from html import escape
from io import BytesIO
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ASSETS = Path(__file__).resolve().parents[1] / "assets"

THEMES = {
    "light": {
        "hero": "#dbe7de", "panel": "#f2f6f3", "line": "#c9d8ce", "cell": "#e4ede7",
        "ink": "#24392f", "body": "#42594d", "muted": "#567264", "dormant": "#b4c8ba",
        "sweep": {
            "#0d1117": "#f2f6f3", "#161b22": "#bfd3c6", "#2b3642": "#e4ede7", "#202124": "#24392f",
            "#d94841": "#c9705f", "#f28b82": "#e9a596", "#495057": "#42594d", "#ffffff": "#567264",
            "#1f4acc": "#3f7a52", "#1b7f37": "#8a6414", "#b01e1e": "#b04a38",
            "#5b2ca3": "#6b56a3", "#7d1a1a": "#8a2f22", "#00838f": "#1f7a80",
        },
    },
    "dark": {
        "hero": "#1a2922", "panel": "#15201b", "line": "#2f443a", "cell": "#1e2d26",
        "ink": "#e3eee7", "body": "#b4c7bb", "muted": "#8fa89a", "dormant": "#3f574b",
        "sweep": {
            "#0d1117": "#15201b", "#161b22": "#34503f", "#2b3642": "#1b2822", "#202124": "#0b120f",
            "#d94841": "#e59a88", "#f28b82": "#b4523f", "#495057": "#b4c7bb",
            "#1f4acc": "#8fd6a8", "#1b7f37": "#e6cb84", "#b01e1e": "#f0ac9b",
            "#5b2ca3": "#c3b2ea", "#7d1a1a": "#f58d74", "#00838f": "#86d9dc",
        },
    },
}
LEAF = ("#557f4c", "#7ba565", "#a8c48a")
ROSE = ("#f2b8a8", "#eaa293", "#d9806f")
SWAY = (
    "@keyframes sway{from{transform:rotate(-2deg)}to{transform:rotate(2.5deg)}}"
    ".sway{animation:sway 3.6s ease-in-out infinite alternate}"
    "@keyframes idle{to{transform:translateX(-1152px)}}"
    ".idle{animation:idle 1.5s steps(6) infinite}"
    "@media(prefers-reduced-motion:reduce){.sway,.idle{animation:none}}"
)


class Type:
    """Jost, falling back to Noto Serif SC for characters Jost does not have."""

    def __init__(self, weight, fallback=None):
        self.faces = []
        for path in (ASSETS / "fonts" / "Jost.ttf", fallback):
            if path:
                font = TTFont(path)
                self.faces.append((
                    font.getGlyphSet(location={"wght": weight}),
                    font.getBestCmap(), font["head"].unitsPerEm,
                ))

    def layout(self, text, size):
        x, placed = 0, []
        for char in text:
            face = next((f for f in self.faces if ord(char) in f[1]), None)
            if face is None:
                print(f"No glyph for {char!r}; leaving it out.", file=sys.stderr)
                continue
            glyphs, cmap, units = face
            glyph = glyphs[cmap[ord(char)]]
            placed.append((glyphs, glyph, x, size / units))
            x += glyph.width * size / units
        return placed, x

    def width(self, text, size):
        return self.layout(text, size)[1]

    def draw(self, x, y, text, size, fill):
        commands = []
        for glyphs, glyph, offset, scale in self.layout(text, size)[0]:
            pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
            glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x + offset, y)))
            commands.append(pen.getCommands())
        return f'<path fill="{fill}" d="{"".join(commands)}"/>'

    def wrap(self, text, size, width, limit):
        """Break between words, or between characters in Chinese and Japanese."""
        cjk = r"[　-ヿ㐀-鿿豈-﫿＀-￯]"
        # Closing punctuation stays with the character before it.
        pieces = re.findall(rf"{cjk}[、。，．：；！？）」』】)]*|(?:(?!{cjk})\S)+|\s+", text)
        lines, line = [], ""
        for piece in pieces:
            if line and piece != "·" and self.width((line + piece).rstrip(), size) > width:
                lines.append(line.rstrip())
                line = piece.lstrip()
            else:
                line += piece
        lines.append(line.rstrip())
        if len(lines) > limit:
            last = lines[limit - 1]
            while last and self.width(last + "…", size) > width:
                last = last[:-1]
            lines = lines[:limit - 1] + [last.rstrip(" ,.;:") + "…"]
        return lines

    def fit(self, text, size, width):
        return min(size, size * width / max(self.width(text, size), 1))


def document(width, height, label, body, style=""):
    label = escape(label, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{label}">'
        f"<title>{label}</title><style>{style}</style>{body}</svg>\n"
    )


def data_uri(data, kind="webp"):
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


def leaf(x, y, length, angle, fill, spread=.34):
    dx, dy = math.cos(angle) * length, math.sin(angle) * length
    px, py = -dy * spread, dx * spread
    mx, my = x + dx * .45, y + dy * .45
    return (
        f'<path d="M{x:.1f} {y:.1f}Q{mx + px:.1f} {my + py:.1f} {x + dx:.1f} {y + dy:.1f}'
        f'Q{mx - px:.1f} {my - py:.1f} {x:.1f} {y:.1f}" fill="{fill}"/>'
    )


def circle(x, y, radius, fill):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{fill}"/>'


def rose(x, y, radius):
    petals = "".join(
        circle(x + radius * .5 * math.cos(i * math.tau / 5 - 1.57),
               y + radius * .5 * math.sin(i * math.tau / 5 - 1.57), radius * .58, ROSE[i % 2])
        for i in range(5)
    )
    curl = radius * .2
    return petals + circle(x, y, radius * .42, ROSE[2]) + (
        f'<path d="M{x - curl:.1f} {y:.1f}a{curl:.1f} {curl:.1f} 0 1 1 {radius * .25:.1f} {radius * .18:.1f}" '
        f'fill="none" stroke="{ROSE[0]}" stroke-width="{radius * .09:.1f}"/>'
    )


def sprig(height, seed, kind):
    """Draw a pressed plant rooted at 0,0 and growing upward."""
    rng, parts = random.Random(seed), []
    bend = rng.choice((-1, 1)) * rng.uniform(.08, .2) * height

    def stem(t):
        return bend * math.sin(t * 2.2) * t, -height * t

    line = "L".join("{:.1f} {:.1f}".format(*stem(i / 20)) for i in range(21))
    parts.append(f'<path d="M{line}" fill="none" stroke="{LEAF[0]}" stroke-width="2"/>')
    for i in range(1, 9):
        t = i / 9 * .86 + .04
        length = height * (.3 - .16 * t) * rng.uniform(.85, 1.15)
        side = 1 if i % 2 else -1
        parts.append(leaf(*stem(t), length, -math.pi / 2 + side * rng.uniform(.75, 1.1),
                          LEAF[rng.randrange(3)], .5 if kind == "leaf" else .3))
    x, y = stem(1)
    if kind == "rose":
        parts.append(rose(x, y, height * .13))
    elif kind == "bell":
        for i in range(5):
            px, py = stem(.62 + i * .09)
            parts.append(circle(px + (1 if i % 2 else -1) * height * .07, py + 3,
                                height * .042, ("#9a86c4", "#7f93cf")[i % 2]))
    elif kind == "daisy":
        parts += [leaf(x, y, height * .14, i * math.tau / 10, "#f0c95c", .4) for i in range(10)]
        parts.append(circle(x, y, height * .045, "#b0762a"))
    elif kind == "berry":
        parts += [circle(x + rng.uniform(-.12, .12) * height, y + rng.uniform(-.05, .16) * height,
                         height * .036, "#cf5a48") for _ in range(6)]
    else:
        parts.append(leaf(x, y, height * .16, -math.pi / 2, LEAF[1], .5))
    return "".join(parts)


def seedling(x, y, level, dormant):
    """Draw one day: dormant, sprout, leaf, bud, or bloom."""
    if level == 0:
        return circle(x, y, 1.7, dormant)
    stem = f'<path d="M{x} {y + 9}V{y - 1}" stroke="{LEAF[0]}" stroke-width="1.4"/>'
    if level == 1:
        return stem + leaf(x, y + 2, 7, -.7, LEAF[1], .6) + leaf(x, y + 2, 7, math.pi + .7, LEAF[1], .6)
    stem += leaf(x, y + 6, 8, -.5, LEAF[0], .55) + leaf(x, y + 6, 8, math.pi + .5, LEAF[0], .55)
    if level == 2:
        return stem + leaf(x, y + 2, 10, -1.57, LEAF[1], .6)
    if level == 3:
        return stem + f'<ellipse cx="{x}" cy="{y - 3}" rx="3.6" ry="5" fill="{ROSE[2]}"/>'
    return stem + rose(x, y - 3, 7.5)


def panel(width, height, theme, fill="panel"):
    """Draw a sheet with one cut corner, as on a Rhine Lab file."""
    return (
        f'<path d="M.5 .5H{width - 18}L{width - .5} 18V{height - .5}H.5Z" '
        f'fill="{theme[fill]}" stroke="{theme["line"]}"/>'
    )


def hexagon(x, y, radius, theme):
    angles = [math.radians(60 * i - 90) for i in range(6)]
    points = " ".join(f"{x + radius * math.cos(a):.1f},{y + radius * math.sin(a):.1f}" for a in angles)
    return f'<polygon points="{points}" fill="{theme["cell"]}" stroke="{theme["line"]}" stroke-width="1.5"/>'


def painting(width, height):
    from PIL import Image

    with Image.open(ASSETS / "arknights-muelsyse.webp") as art:
        buffer = BytesIO()
        art.convert("RGB").resize((width, height), Image.Resampling.LANCZOS).save(
            buffer, "WEBP", quality=86, method=6)
    return data_uri(buffer.getvalue())


def hero(theme, narrow):
    """Set the whole, uncropped painting beside the name, or above it on phones."""
    thin, text = Type(350), Type(450)
    label = "Tony. Santa Clara, California. Fan art of Muelsyse by 默椏_Myoasis"
    if narrow:
        width, height = 440, 416
        body = f'<path d="M0 0H440V416H0Z" fill="{theme["hero"]}"/>'
        body += f'<image width="440" height="314.3" href="{painting(1100, 786)}"/>'
        body += thin.draw(16, 388, "Tony", 76, theme["ink"])
        place = "Santa Clara, California"
        body += text.draw(424 - text.width(place, 20), 388, place, 20, theme["body"])
    else:
        width, height = 900, 516
        body = panel(width, height, theme, "hero")
        body += f'<image x="200" y="12" width="688" height="491.5" href="{painting(1376, 983)}"/>'
        for y, line in ((34, "Santa Clara,"), (60, "California")):
            body += text.draw(24, y, line, 22, theme["body"])
        name = thin.draw(0, 0, "Tony", thin.fit("Tony", 172, 400), theme["ink"])
        body += f'<g transform="translate(144 502) rotate(-90)">{name}</g>'
    return document(width, height, label, body)


def skills(theme, narrow):
    """Draw the icons listed in assets/skills.json, in rows of twelve, or of four on phones."""
    entries = json.loads((ASSETS / "skills.json").read_text(encoding="utf-8"))["skills"]
    text = Type(450)
    width, columns, icon, size = (440, 4, 34, 17) if narrow else (900, 12, 30, 14)
    step, row_height = (width - 24) / columns, 84
    height = 14 + row_height * math.ceil(len(entries) / columns)
    body = panel(width, height, theme)
    for i, entry in enumerate(entries):
        row, column = divmod(i, columns)
        x, y = 12 + step * (column + .5), 24 + row * row_height
        body += (
            f'<path transform="translate({x - icon / 2:.1f} {y}) scale({icon / 24:.3f})" '
            f'fill="{theme["ink"]}" d="{entry["path"]}"/>'
        )
        body += text.draw(x - text.width(entry["name"], size) / 2, y + icon + 22, entry["name"], size, theme["body"])
    return document(width, height, "Skills: " + ", ".join(entry["name"] for entry in entries), body)


def project_card(project, plant, theme, fallback, narrow, side):
    """Draw one repository with its name, description and language unchanged.

    The plant is a (seed, kind) pair, or None to show the animated companion instead.
    A card on the "left" or "right" takes half a row and carries half of the gap, so two
    cards are exactly as wide as the other panels. Any other card fills the row.
    """
    name = project["name"]
    description = project["description"] or ""
    language = project["language"] or ""
    title, text = Type(500, fallback), Type(450, fallback)
    half = side in ("left", "right")
    full, gap = (440, 6) if narrow else (900, 8)
    width = full / 2 - gap if half else full
    if narrow and half:  # The specimen moves above the text.
        height, hex_x, hex_y = 350, width / 2, 68
        left, title_y, column, limit, language_y = 16, 150, width - 32, 7, height - 20
    else:
        height = 206 if half or narrow else 170
        hex_x, hex_y = width - 74, height / 2
        left, title_y, column, limit, language_y = 24, 46, min(width - 172, 600), 5, height - 20
    body = panel(width, height, theme) + hexagon(hex_x, hex_y, 50, theme)
    if plant is None:
        strip = data_uri((ASSETS / "priestess-idle.webp").read_bytes())
        body += (
            f'<svg x="{hex_x - 39}" y="{hex_y - 42}" width="78" height="84" viewBox="0 0 192 208">'
            f'<image class="idle" width="1152" height="208" href="{strip}"/></svg>'
        )
    else:
        body += (
            f'<g transform="translate({hex_x} {hex_y + 35})"><g class="sway">'
            f'{sprig(66, *plant)}</g></g>'
        )
    body += title.draw(left, title_y, name, title.fit(name, 27, column), theme["ink"])
    for i, line in enumerate(text.wrap(description, 16, column, limit)):
        body += text.draw(left, title_y + 28 + i * 20.5, line, 16, theme["body"])
    body += text.draw(left, language_y, language, 16, theme["muted"])
    if half:
        body = f'<g transform="translate({gap if side == "right" else 0} 0)">{body}</g>'
    label = ". ".join(part.rstrip(".") for part in (name, description, language) if part)
    return document(full // 2 if half else full, height, label, body, SWAY)


def garden(days, theme, narrow):
    """Draw the past year of contributions; days maps each date to a level from 0 to 4."""
    title, text = Type(500), Type(450)
    first = min(days)
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    count = f"{sum(level > 0 for level in days.values())} active days"
    # On phones the year folds into two halves so the plants stay legible.
    if narrow:
        width, height, left, step, row_step, half, top, size = 440, 436, 25, 15, 20, 27, 96, 17
    else:
        width, height, left, step, row_step, half, top, size = 900, 258, 34, 16, 22, 99, 98, 15
    body = panel(width, height, theme) + title.draw(24, 42, "Past year", 24, theme["ink"])
    body += text.draw(24 + title.width("Past year", 24) + 14, 42, count, size, theme["muted"])
    last_label = -3
    for day, level in sorted(days.items()):
        column, row = divmod((day - sunday).days, 7)
        fold, place = divmod(column, half)
        x, y = left + place * step, top + fold * 166
        body += seedling(x, y + row * row_step, level, theme["dormant"])
        if day.day == 1 and column - last_label >= 3 and x < width - 50:
            body += text.draw(x - 5, y - 20, day.strftime("%b"), size, theme["muted"])
            last_label = column
    x, y = (24, 410) if narrow else (666, 36)
    body += text.draw(x, y + 5, "Fewer", size, theme["muted"])
    x += round(text.width("Fewer", size)) + 18
    for level in range(5):
        body += seedling(x + level * 24, y, level, theme["dormant"])
    body += text.draw(x + 4 * 24 + 18, y + 5, "More", size, theme["muted"])
    return document(width, height, f"GitHub contributions over the past year: {count}. Busier days bloom.", body)


def sweep(game, theme, narrow):
    """Set the Minesweeper animation into a matching panel."""
    match = re.match(r'<svg width="(\d+)" height="(\d+)"[^>]*>(.*)</svg>\s*$', game, re.S)
    if not match:
        raise ValueError("The arcade renderer returned an unexpected image.")
    board_width, board_height = int(match[1]), int(match[2]) - 22
    board = re.sub(r"#[0-9a-f]{6}\b", lambda m: theme["sweep"].get(m[0], m[0]), match[3])
    board = f'<g id="board">{board}</g>'
    # The renderer leaves its first 22 units empty for month labels.
    width = 440 if narrow else 900
    windows = [(0, 594), (594, 594)] if narrow else [(0, board_width)]
    y, body = 62, Type(500).draw(24, 42, "Minesweeper", 24, theme["ink"])
    for i, (start, span) in enumerate(windows):
        drawn = board_height * (width - 48) / span
        body += (
            f'<svg x="24" y="{y:.1f}" width="{width - 48}" height="{drawn:.1f}" '
            f'viewBox="{start} 22 {span} {board_height}">{board if i == 0 else """<use href="#board"/>"""}</svg>'
        )
        y += drawn + 8
    height = round(y + 14)
    label = "A solver playing Minesweeper on my GitHub contribution calendar"
    return document(width, height, label, panel(width, height, theme) + body)
