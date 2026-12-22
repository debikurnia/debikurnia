#!/usr/bin/env python3
"""Build the profile artwork with `python3 scripts/build-readme-assets.py`.

Requires fonttools and brotli (or run `uv run --with 'fonttools[woff]' scripts/build-readme-assets.py`).
OpenMono Regular and Medium are bundled under the SIL OFL in assets/fonts.
GitHub serves SVGs as isolated images, so we draw the glyphs as reusable paths:
no scripts, external fonts, or installed typefaces needed to view the profile.
"""

from collections import defaultdict
from functools import lru_cache
from html import escape
from math import atan2, ceil, cos, exp, hypot, sin, tau
from pathlib import Path
from random import Random

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ASSETS = Path(__file__).resolve().parents[1] / "assets"
OUT = ASSETS / "readme"
THEMES = {
    "light": dict(bg="#f6f8fa", center="#ffffff", edge="#d1d9e0", ink="#1f2328",
                  code="#354055", accent="#6e40c9", spark="#8250df", primary="#6e40c9"),
    "dark": dict(bg="#0d1117", center="#05060b", edge="#30363d", ink="#f0f6fc",
                 code="#d9e4f5", accent="#bc8cff", spark="#a371f7", primary="#6e40c9"),
}
FONTS = {weight: TTFont(ASSETS / "fonts" / f"OpenMono-{weight}.woff2") for weight in ("Regular", "Medium")}
CODES = "10100011127X*/+#=|:34578X+01x/<>."
WIDTH = 960


@lru_cache(None)
def outline(char, weight):
    """One OpenMono cell: 6 units wide at 10 units per em, baseline at y=0."""
    font = FONTS[weight]
    glyphs = font.getGlyphSet()
    pen = SVGPathPen(glyphs, ntos=lambda n: f"{n:g}")
    glyphs[font.getBestCmap()[ord(char)]].draw(pen)
    return pen.getCommands()


class Artwork:
    def __init__(self, theme):
        self.t = theme
        self.glyphs = {}

    def glyph(self, char, x, y=0, weight="Medium"):
        key = f"{weight[0]}{ord(char)}"
        if key not in self.glyphs:
            self.glyphs[key] = f'<path id="{key}" transform="scale(.01 -.01)" d="{outline(char, weight)}"/>'
        return f'<use href="#{key}" x="{x:g}" y="{y:g}"/>'

    def text(self, x, y, value, size, color, *, spacing=0, center=False, weight="Medium"):
        scale = size / 10
        step = 6 + spacing / scale
        width = len(value) * step * scale - spacing
        if center:
            x -= width / 2
        if x < 0 or x + width > WIDTH:
            raise ValueError(f"Text outside the artwork: {value}")
        letters = "".join(self.glyph(c, i * step, weight=weight) for i, c in enumerate(value) if c != " ")
        return f'<g transform="translate({x:g} {y}) scale({scale:g})" fill="{color}">{letters}</g>'

    def svg(self, height, title, body, *, width=WIDTH, defs="", css="", small=""):
        # The default still image is complete, even in viewers with no CSS animation support.
        style = ""
        if css:
            style += f'@media (prefers-reduced-motion:no-preference){{{css}}}'
        if small:
            style += f'@media (max-width:520px){{{small}}}'
        if style:
            style = f'<style>{style}</style>'
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">\n'
                f'<title id="title">{escape(title)}</title>\n{style}\n<defs>\n'
                + "\n".join(self.glyphs.values()) + f'\n{defs}</defs>\n{body}\n</svg>\n')


# The 3.2:1 banner is the only animated artwork. Shape the orbit to fit the
# shorter canvas without shrinking the OpenMono lettering or the code cells.
HERO_HEIGHT = 300
CX, CY = WIDTH // 2, HERO_HEIGHT // 2
RX, RY, TILT = 364, 114, .116
MAX_TAIL = 19
FALL = HERO_HEIGHT + 10 * MAX_TAIL


def bell(distance, spread):
    return exp(-((distance / spread) ** 2))


def rain(art, rng):
    streams = []
    for x in range(6, WIDTH, 12):
        if abs(x - CX) < 292 or rng.random() < .18:
            continue
        length = rng.randint(7, MAX_TAIL)
        tail = "".join(f'<g opacity="{(1 - i / length) ** 1.6:.2f}">{art.glyph(rng.choice(CODES), x, -10 * i)}</g>'
                       for i in range(length))
        duration = rng.randint(5, 11)
        color = art.t[rng.choice(("accent", "code", "spark"))]
        opacity, phase = rng.uniform(.55, 1), rng.random()
        streams.append(f'<g class="rain" fill="{color}" opacity="{opacity:.2f}" '
                       f'transform="translate(0 {round(phase * FALL)})" '
                       f'style="animation-duration:{duration}s;animation-delay:-{phase * duration:.2f}s">{tail}</g>')
    return "\n".join(streams)


def orbit(art, rng):
    # Animate twelve groups, not thousands of individual characters.
    waves = [defaultdict(list) for _ in range(12)]
    for x in range(0, WIDTH, 6):
        for y in range(8, HERO_HEIGHT + 8, 10):
            dx, dy = x + 3 - CX, y - 3 - CY
            # Fold two offset, rippled ellipses into a single luminous band.
            u, v = dx / RX, (dy + dx * TILT) / RY
            a = atan2(v, u)
            r = hypot(u, v) - 1
            d = r - .076 * sin(3 * a + 2 * r) - .05 * cos(5 * a - 2 * r)
            second = d + .136 * sin(4 * a + .5) + .09 * cos(2 * a)
            vein = d + .118 - .044 * sin(6 * a)
            band = (.74 * bell(d, .155) + .86 * bell(second, .087)
                    + .98 * bell(vein, .036) + .33 * bell(d - .17, .22))
            fold = .8 + .38 * cos(43 * d - 3 * sin(4 * a)) + .26 * sin(26 * second + a)
            light = 1 + .42 * cos(2 * a - 1.2) + .17 * sin(5 * a)
            fade = min(1, (CY - abs(dy)) / 26, (CX - abs(dx)) / 38)
            clear = max(0, min(1, ((dx / 291) ** 4 + (dy / 68) ** 4 - 1) * 1.6))
            noise = rng.random()
            glow = band * fold * light * (.33 + 1.36 * noise ** 2) + .14 * noise ** 9
            color = "code"
            if abs(vein) < .045 or (abs(second) < .025 and cos(3 * a) > 0):
                color = "accent" if noise > .55 else "spark"
                glow *= 1.5
            shade = min(12, round(12 * glow * fade * clear))
            if shade > 0:
                phase = int((2 * a - 4 * d + noise * .62) * len(waves) / tau) % len(waves)
                waves[phase][color, shade].append(art.glyph(rng.choice(CODES), x, y))

    result = []
    for phase, layers in enumerate(waves):
        result.append(f'<g class="wave" style="animation-delay:-{phase * .5}s">')
        for (color, shade), cells in layers.items():
            result.append(f'<g fill="{art.t[color]}" fill-opacity="{shade / 12:.3f}">{"".join(cells)}</g>')
        result.append('</g>')
    return "\n".join(result)


def dust(t, rng):
    particles = defaultdict(list)
    for _ in range(1400):
        a = rng.random() * tau
        radius = rng.gauss(1.01 + .065 * sin(3 * a), .102)
        dx = RX * radius * cos(a)
        dy = RY * radius * sin(a) - dx * TILT
        if abs(dy) > CY - 10 or hypot(dx / 302, dy / 82) < 1:
            continue
        color = "accent" if radius < .97 else "code"
        particles[color, rng.choice((.15, .3, .6))].append(f'M{round(CX + dx)} {round(CY + dy)}h1')
    return "".join(f'<path stroke="{t[color]}" opacity="{opacity}" d="{"".join(points)}"/>'
                   for (color, opacity), points in particles.items())


def hero(art):
    t = art.t
    rng = Random(77)
    defs = (f'<radialGradient id="field"><stop offset=".4" stop-color="{t["center"]}"/>'
            f'<stop offset="1" stop-color="{t["bg"]}"/></radialGradient>'
            f'<radialGradient id="halo" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1.4" '
            f'gradientTransform="matrix({RX} {-RX*TILT} 0 {RY} {CX} {CY})">'
            f'<stop offset=".42" stop-color="{t["spark"]}" stop-opacity="0"/>'
            f'<stop offset=".7" stop-color="{t["spark"]}" stop-opacity=".11"/>'
            f'<stop offset="1" stop-color="{t["spark"]}" stop-opacity="0"/></radialGradient>')
    css = (f"@keyframes fall{{from{{transform:translateY(0)}}to{{transform:translateY({FALL}px)}}}}"
           f".rain{{animation:fall 8s steps({FALL // 10}) infinite}}"
           "@keyframes glow{0%,100%{opacity:1}50%{opacity:.55}}.wave{animation:glow 6s ease-in-out infinite}")
    small = ".narrow{display:inline}.wide{display:none}"

    def role_line(label, y, size, spacing):
        # Center the entire line before drawing its first word in purple.
        first, rest = label.split(" ", 1)
        step = size * .6 + spacing
        x = CX - (len(label) * step - spacing) / 2
        return (art.text(x, y, first, size, t["accent"], spacing=spacing)
                + art.text(x + (len(first) + 1) * step, y, rest, size, t["ink"], spacing=spacing))

    title = "AI Automation Engineer"
    top, bottom = title.upper().rsplit(" ", 1)
    body = ('<rect width="100%" height="100%" rx="7" fill="url(#field)"/>'
            '<rect width="100%" height="100%" fill="url(#halo)"/>'
            + rain(art, rng) + orbit(art, rng) + dust(t, rng)
            + '<g class="wide">' + role_line(title.upper(), CY + 13, 37, 1.15) + '</g>'
            + '<g class="narrow" display="none">' + role_line(top, CY - 7, 53, 1.9)
            + art.text(CX, CY + 44, bottom, 53, t["ink"], spacing=1.9, center=True) + '</g>')
    return art.svg(HERO_HEIGHT, title, body, defs=defs, css=css, small=small)


def arrow(x, y, size, color):
    return (f'<path transform="translate({x} {y}) scale({size / 12:g})" d="M0 12 12 0M2 0h10v10" '
            f'fill="none" stroke="{color}" stroke-width="1.8"/>')


def heading(art, index, label):
    """Use intrinsic size so section titles stay legible in a narrow README."""
    prefix = f"{index:02} /"
    start, size = 45, 19
    body = (art.text(0, 16, prefix, 14, art.t["accent"])
            + art.text(start, 18, label, size, art.t["ink"]))
    return art.svg(24, f"{prefix} {label}", body, width=ceil(start + len(label) * size * .6))


def button(art, label, width, primary=False):
    t = art.t
    ink = "#ffffff" if primary else t["ink"]
    bg = t["primary"] if primary else t["bg"]
    border = bg if primary else t["edge"]
    body = (f'<rect x=".5" y=".5" width="{width - 1}" height="35" rx="6" fill="{bg}" stroke="{border}"/>'
            + art.text(10, 22.5, label, 13, ink) + arrow(width - 19, 13.5, 9, ink if primary else t["accent"]))
    return art.svg(36, label, body, width=width)


ARTWORK = {
    "hero": hero,
    "automation": lambda art: heading(art, 1, "AI & automation"),
    "apps": lambda art: heading(art, 2, "Apps & games"),
    "btn-website": lambda art: button(art, "Website", 92),
    "btn-linkedin": lambda art: button(art, "LinkedIn", 99),
    "btn-email": lambda art: button(art, "Email", 76, primary=True),
}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in ARTWORK.items():
        for theme, tokens in THEMES.items():
            (OUT / f"{name}-{theme}.svg").write_text(build(Artwork(tokens)), encoding="utf-8")
    print(f"Wrote {len(ARTWORK) * len(THEMES)} files to assets/readme")
