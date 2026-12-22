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
from math import atan2, cos, exp, hypot, pi, sin, tau
from pathlib import Path
from random import Random

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ASSETS = Path(__file__).resolve().parents[1] / "assets"
OUT = ASSETS / "readme"
THEMES = {
    "light": dict(bg="#f6f8fa", center="#ffffff", edge="#d1d9e0", ink="#1f2328", text="#424a53",
                  code="#354055", accent="#6e40c9", spark="#8250df", primary="#6e40c9"),
    "dark": dict(bg="#0d1117", center="#05060b", edge="#30363d", ink="#f0f6fc", text="#c9d1d9",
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


class Matrix:
    """Group cells by shade so a whole wave of characters can animate together."""
    def __init__(self, art):
        self.art = art
        self.layers = defaultdict(list)

    def cell(self, x, y, char, light, color="code", phase=None):
        shade = min(12, round(12 * light))
        if shade > 0:
            self.layers[phase, color, shade].append(self.art.glyph(char, x, y))

    def render(self):
        groups = defaultdict(list)
        for (phase, color, shade), cells in self.layers.items():
            groups[phase].append(f'<g fill="{self.art.t[color]}" fill-opacity="{shade / 12:.3f}">'
                                 + "".join(cells) + '</g>\n')
        result = []
        for phase, layers in groups.items():
            motion = '' if phase is None else f' class="wave" style="animation-delay:-{phase * .5}s"'
            result.append(f'<g{motion}>\n' + "".join(layers) + '</g>')
        return "\n".join(result)


def frame(t, height, contents, fill=None):
    shape = f'x=".5" y=".5" width="{WIDTH - 1}" height="{height - 1}" rx="10"'
    return (f'<clipPath id="frame"><rect {shape}/></clipPath>\n'
            f'<rect {shape} fill="{fill or t["bg"]}"/>\n<g clip-path="url(#frame)">\n{contents}\n</g>\n'
            f'<rect {shape} fill="none" stroke="{t["edge"]}"/>')


# Portrait: vertical code rain behind an orbit of light. The characters stay on
# a fixed grid as the light travels, leaving the name and role still and clear.
HERO_HEIGHT = 432
CX, CY = WIDTH // 2, HERO_HEIGHT // 2
RX, RY, TILT = 364, 148, .155


def bell(distance, spread):
    return exp(-((distance / spread) ** 2))


def rain(art, rng):
    streams = []
    for x in range(6, WIDTH, 12):
        if abs(x - CX) < 292 or rng.random() < .18:
            continue
        length = rng.randint(7, 19)
        tail = "".join(f'<g opacity="{(1 - i / length) ** 1.6:.2f}">{art.glyph(rng.choice(CODES), x, -10 * i)}</g>'
                       for i in range(length))
        duration = rng.randint(5, 11)
        color = art.t[rng.choice(("accent", "code", "spark"))]
        opacity, phase = rng.uniform(.55, 1), rng.random()
        streams.append(f'<g class="rain" fill="{color}" opacity="{opacity:.2f}" '
                       f'transform="translate(0 {round(phase * 630)})" '
                       f'style="animation-duration:{duration}s;animation-delay:-{phase * duration:.2f}s">{tail}</g>')
    return "\n".join(streams)


def orbit(art, rng):
    ring = Matrix(art)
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
            fade = min(1, (CY - abs(dy)) / 42, (CX - abs(dx)) / 38)
            clear = max(0, min(1, ((dx / 291) ** 4 + (dy / 77) ** 4 - 1) * 1.6))
            noise = rng.random()
            glow = band * fold * light * (.33 + 1.36 * noise ** 2) + .14 * noise ** 9
            color = "code"
            if abs(vein) < .045 or (abs(second) < .025 and cos(3 * a) > 0):
                color = "accent" if noise > .55 else "spark"
                glow *= 1.5
            phase = int((2 * a - 4 * d + noise * .62) * 12 / tau) % 12
            ring.cell(x, y, rng.choice(CODES), glow * fade * clear, color, phase)
    return ring.render()


def dust(t, rng):
    particles = defaultdict(list)
    for _ in range(1800):
        a = rng.random() * tau
        radius = rng.gauss(1.01 + .065 * sin(3 * a), .102)
        dx = RX * radius * cos(a)
        dy = RY * radius * sin(a) - dx * TILT
        if abs(dy) > 202 or hypot(dx / 292, dy / 94) < 1:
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
    css = ("@keyframes fall{from{transform:translateY(0)}to{transform:translateY(630px)}}"
           ".rain{animation:fall 8s steps(63) infinite}"
           "@keyframes glow{0%,100%{opacity:1}50%{opacity:.55}}.wave{animation:glow 6s ease-in-out infinite}")
    small = ".role{transform-origin:480px 260px;transform:scale(1.32)}"
    marks = "".join(f'M{x-6} {y}h12m-6 -6v12' for x in (26, WIDTH - 26) for y in (26, HERO_HEIGHT - 26))
    body = ('<rect width="100%" height="100%" fill="url(#halo)"/>'
            + rain(art, rng) + orbit(art, rng) + dust(t, rng)
            + f'<path d="{marks}" stroke="{t["accent"]}" stroke-width="1.5"/>'
            + art.text(CX, 225, "DEBI KURNIA", 76, t["ink"], spacing=3.5, center=True)
            + f'<g class="role"><rect x="288" y="254" width="9" height="9" fill="{t["accent"]}"/>'
            + art.text(314, 266, "AI AUTOMATION ENGINEER", 22, t["text"], spacing=3.2, weight="Regular") + '</g>')
    return art.svg(HERO_HEIGHT, "Debi Kurnia, AI automation engineer", frame(t, HERO_HEIGHT, body, "url(#field)"),
                   defs=defs, css=css, small=small)


# Each chapter has its own small scene, built from the same type as the portrait.
BAND_HEIGHT = 132


def routes(art, rng):
    """Mythos: a request takes the chosen route between two endpoints."""
    matrix = Matrix(art)
    paths = []
    for sign, color in ((-1, "code"), (1, "spark")):
        points = []
        for x in range(414, 984, 6):
            progress = (x - 480) / 405
            spread = max(0, min(1, 4.4 * min(progress, 1 - progress)))
            center = 66 + sign * 30 * (.5 - .5 * cos(pi * spread)) + 5 * sin(tau * progress)
            points.append(f'{x},{center:.1f}')
            for y in range(9, BAND_HEIGHT, 10):
                light = bell(y - 3 - center, 18) * rng.uniform(.2, 1.45)
                matrix.cell(x - 3, y, rng.choice(CODES), light, color)
        path = f'<polyline points="{" ".join(points)}" fill="none" stroke="{art.t[color]}"'
        paths.append(path + ' stroke-opacity=".72" stroke-dasharray="2 4" stroke-width="1.5"/>')
        if sign == 1:
            paths.append(path + ' class="signal" stroke-width="3" stroke-dasharray="24 620" stroke-dashoffset="-270"/>')
    for x in (480, 885):
        paths.append(f'<rect x="{x-6}" y="60" width="12" height="12" fill="{art.t["bg"]}" '
                     f'stroke="{art.t["accent"]}" stroke-width="2"/>')
    css = "@keyframes send{to{stroke-dashoffset:-914}}.signal{animation:send 4s linear infinite}"
    return matrix.render() + "".join(paths), css


def contact_sheet(art, rng):
    """Opustock: an image held for review in a sheet of tiny landscapes."""
    matrix = Matrix(art)
    for col in range(-2, 3):
        for row in range(-1, 2):
            seed = rng.random() * tau
            color = "accent" if (col, row) == (0, 0) else "code"
            for i in range(16):
                ridge = 4.3 + 1.2 * sin(i * .42 + seed) + .6 * sin(i * 1.3)
                for j in range(7):
                    sun = hypot((i - 7 + 4 * sin(seed)) * .6, j - 1.8) < 1.2
                    light = 1.5 if sun else .98 if j > ridge else .1 + j * .035
                    x, y = col * 108 + i * 6 - 48, row * 80 + j * 10 - 27
                    matrix.cell(x, y, rng.choice(CODES), light * rng.uniform(.65, 1.3), color)
    corners = "M-55 -26v-12h12M43 -38h12v12M55 26v12h-12M-43 38h-12v-12"
    image = ('<g transform="translate(694 66) rotate(-6)">' + matrix.render()
             + f'<path d="{corners}" stroke="{art.t["accent"]}" stroke-width="2.5" fill="none"/>'
             + f'<path class="scan" d="M-48 1h96" stroke="{art.t["spark"]}" stroke-width="2"/></g>')
    css = ("@keyframes review{0%,100%{opacity:0}10%,90%{opacity:1}from{transform:translateY(-34px)}"
           "to{transform:translateY(34px)}}.scan{animation:review 4.5s ease-in-out infinite}")
    return image, css


def mountain(art, rng):
    """Nyetok: a pixel sun setting over the ridges of Kerinci."""
    matrix = Matrix(art)
    stars = []
    for x in range(405, WIDTH, 6):
        summit = 25 + .61 * abs(x - 660) + 3 * cos(x * .21) + 5 * sin(x * .085)
        hills = 97 + 17 * sin(x * .023) + 6 * sin(x * .08)
        for y in range(8, BAND_HEIGHT + 8, 10):
            disc = hypot(x - 752, y - 60) < 41
            color = "code"
            if y > hills:
                light = 1.25 if y < hills + 10 else .39
                color = "spark"
            elif y > summit:
                light = 1.45 if y < summit + 12 else .98 if x < 663 + 8 * sin(y) else .29
            elif disc:
                light, color = 1.6, "accent"
            else:
                light = .08
                if rng.random() < .024:
                    stars.append(f'M{x} {y}h6m-3 -3v6')
            matrix.cell(x, y, rng.choice(CODES), light * rng.uniform(.35, 1.4), color)
    sky = f'<path class="stars" d="{"".join(stars)}" stroke="{art.t["accent"]}" stroke-width="1.5"/>'
    return matrix.render() + sky, "@keyframes twinkle{50%{opacity:.22}}.stars{animation:twinkle 4s ease-in-out infinite}"


def arrow(x, y, size, color):
    return (f'<path transform="translate({x} {y}) scale({size / 12:g})" d="M0 12 12 0M2 0h10v10" '
            f'fill="none" stroke="{color}" stroke-width="1.8"/>')


def chapter(art, index, category, name, scene):
    t = art.t
    image, css = scene(art, Random(index))
    defs = (f'<linearGradient id="shade"><stop offset="0" stop-color="{t["bg"]}"/>'
            f'<stop offset=".22" stop-color="{t["bg"]}" stop-opacity="0"/>'
            f'<stop offset=".80" stop-color="{t["bg"]}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{t["bg"]}"/></linearGradient>')
    small = (".category{transform-origin:32px 44px;transform:scale(1.4)}"
             ".name{transform-origin:30px 66px;transform:scale(1.16)}")
    body = (image + f'<rect x="396" width="564" height="{BAND_HEIGHT}" fill="url(#shade)"/>'
            + '<g class="category">' + art.text(32, 44, f"0{index} / {category}", 18, t["accent"], spacing=1.6)
            + '</g><g class="name">' + art.text(30, 100, name, 48, t["ink"], spacing=-1.2)
            + arrow(48 + len(name) * 27.6, 75, 20, t["accent"]) + '</g>')
    return art.svg(BAND_HEIGHT, f"{name}: {category.lower()}", frame(t, BAND_HEIGHT, body),
                   defs=defs, css=css, small=small)


def button(art, label, width, primary=False):
    t = art.t
    ink = "#ffffff" if primary else t["ink"]
    bg = t["primary"] if primary else t["bg"]
    border = bg if primary else t["edge"]
    body = (f'<rect x=".5" y=".5" width="{width - 1}" height="35" rx="6" fill="{bg}" stroke="{border}"/>'
            + art.text(10, 22.5, label, 13, ink) + arrow(width - 19, 13.5, 9, ink if primary else t["accent"]))
    return art.svg(36, label, body, width=width)


CARDS = {
    "hero": hero,
    "elysiumx": lambda art: chapter(art, 1, "AI STUDIO", "ElysiumX", routes),
    "opustock": lambda art: chapter(art, 2, "MICROSTOCK TOOLS", "Opustock", contact_sheet),
    "nyetok": lambda art: chapter(art, 3, "APPS & GAMES", "Nyetok", mountain),
    "btn-website": lambda art: button(art, "Website", 92),
    "btn-linkedin": lambda art: button(art, "LinkedIn", 99),
    "btn-email": lambda art: button(art, "Email", 76, primary=True),
}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in CARDS.items():
        for theme, tokens in THEMES.items():
            (OUT / f"{name}-{theme}.svg").write_text(build(Artwork(tokens)), encoding="utf-8")
    print(f"Wrote {len(CARDS) * len(THEMES)} files to assets/readme")
