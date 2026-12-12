#!/usr/bin/env python3
"""Generate FanForge's icons from one geometry definition (SVG source + PNG/ICO via PIL).

    python3 branding/make_icons.py

Writes branding/mark.svg, branding/logo.svg, branding/logo.png and, for the web interface,
web/public/{favicon.svg,favicon.ico,apple-touch-icon.png,icon-192.png,icon-512.png}.

The mark: four fan blades inside an open 270-degree arc (the same dial as the temperature
gauge), colored from green through amber to red like the gauge zones.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BG = (12, 18, 16)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)
RED = (248, 113, 113)
TEXT = (244, 244, 245)
SUB = (161, 161, 170)

# --- geometry in a 64x64 box, blade pointing up from the center (32, 32) -------------
C = (32.0, 32.0)
RING_R = 25.0
RING_W = 3.2
HUB_R = 3.4
# cubic Bezier segments of one blade, relative to the center
BLADE = [
    ((0, -3.6), (0, -10), (-2, -17), (-9, -18)),
    ((-9, -18), (-14.5, -18.5), (-14, -11), (-8, -7)),
    ((-8, -7), (-5, -5), (-2.5, -4), (0, -3.6)),
]
BLADE_D = "M0,-3.6 C0,-10 -2,-17 -9,-18 C-14.5,-18.5 -14,-11 -8,-7 C-5,-5 -2.5,-4 0,-3.6Z"


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ring_color(x):
    t = (x - (C[0] - RING_R)) / (2 * RING_R)
    return lerp(GREEN, AMBER, t / 0.5) if t < 0.5 else lerp(AMBER, RED, (t - 0.5) / 0.5)


def bezier(p0, p1, p2, p3, n=24):
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        yield (
            u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
        )


def blade_polygon(rot_deg):
    pts = []
    for seg in BLADE:
        pts.extend(bezier(*seg))
    a = math.radians(rot_deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(C[0] + x * ca - y * sa, C[1] + x * sa + y * ca) for x, y in pts]


# --- SVG ------------------------------------------------------------------------------
def arc_points():
    a0, a1 = math.radians(135), math.radians(405)
    s = (C[0] + RING_R * math.cos(a0), C[1] + RING_R * math.sin(a0))
    e = (C[0] + RING_R * math.cos(a1), C[1] + RING_R * math.sin(a1))
    return s, e


def mark_svg_body(tile=True):
    s, e = arc_points()
    g = "#34d399"
    tile_el = f'<rect width="64" height="64" rx="14" fill="rgb{BG}"/>' if tile else ""
    blades = "".join(
        f'<path d="{BLADE_D}" transform="translate({C[0]} {C[1]}) rotate({r})" fill="{g}"/>'
        for r in (0, 90, 180, 270)
    )
    return (
        f'<defs><linearGradient id="ring" gradientUnits="userSpaceOnUse" x1="{C[0]-RING_R}" y1="0" x2="{C[0]+RING_R}" y2="0">'
        f'<stop offset="0" stop-color="#34d399"/><stop offset="0.5" stop-color="#fbbf24"/><stop offset="1" stop-color="#f87171"/>'
        f"</linearGradient></defs>{tile_el}"
        f'<path d="M{s[0]:.2f},{s[1]:.2f} A{RING_R},{RING_R} 0 1 1 {e[0]:.2f},{e[1]:.2f}" fill="none" stroke="url(#ring)" stroke-width="{RING_W}" stroke-linecap="round"/>'
        f"{blades}"
        f'<circle cx="{C[0]}" cy="{C[1]}" r="{HUB_R}" fill="rgb{BG}" stroke="{g}" stroke-width="1.6"/>'
    )


def write_svgs():
    body = mark_svg_body(True)
    mark = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="FanForge">{body}</svg>\n'
    (ROOT / "branding" / "mark.svg").write_text(mark)
    (ROOT / "web" / "public").mkdir(parents=True, exist_ok=True)
    (ROOT / "web" / "public" / "favicon.svg").write_text(mark)
    logo = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 96" role="img" aria-label="FanForge">'
        f'<rect width="320" height="96" rx="20" fill="rgb{BG}"/>'
        f'<g transform="translate(16 16) scale(1.0)">{mark_svg_body(False)}</g>'
        f'<text x="96" y="52" font-family="Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="30" font-weight="650" fill="rgb{TEXT}" letter-spacing="-0.5">FanForge</text>'
        f'<text x="97" y="72" font-family="Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="11" fill="rgb{SUB}">Fan control for Acer Nitro</text>'
        "</svg>\n"
    )
    (ROOT / "branding" / "logo.svg").write_text(logo)


# --- PNG ------------------------------------------------------------------------------
def render_mark(px, tile=True, ss=8):
    """Render the mark at `px` pixels (supersampled), transparent outside the tile."""
    n = px * ss
    k = n / 64.0
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if tile:
        d.rounded_rectangle((0, 0, n - 1, n - 1), radius=14 * k, fill=BG + (255,))
    # arc as many round dots, colored along x
    w = RING_W * k / 2
    for i in range(0, 541):
        a = math.radians(135 + i / 2)
        x, y = C[0] + RING_R * math.cos(a), C[1] + RING_R * math.sin(a)
        d.ellipse(((x * k) - w, (y * k) - w, (x * k) + w, (y * k) + w), fill=ring_color(x) + (255,))
    for r in (0, 90, 180, 270):
        d.polygon([(x * k, y * k) for x, y in blade_polygon(r)], fill=GREEN + (255,))
    hr = HUB_R * k
    d.ellipse((C[0] * k - hr - 0.8 * k, C[1] * k - hr - 0.8 * k, C[0] * k + hr + 0.8 * k, C[1] * k + hr + 0.8 * k), fill=GREEN + (255,))
    d.ellipse((C[0] * k - hr + 0.8 * k, C[1] * k - hr + 0.8 * k, C[0] * k + hr - 0.8 * k, C[1] * k + hr - 0.8 * k), fill=BG + (255,))
    return img.resize((px, px), Image.LANCZOS)


def font(name, size):
    for p in (
        f"/usr/share/fonts/truetype/inter-zorin-os/{name}.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def write_pngs():
    pub = ROOT / "web" / "public"
    for px, name in ((180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
        render_mark(px).save(pub / name)
    big = render_mark(256)
    big.save(pub / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    # README logo (dark panel so it reads on light and dark GitHub themes), 4x of the SVG size
    s = 4
    W, H = 320 * s, 96 * s
    logo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rounded_rectangle((0, 0, W - 1, H - 1), radius=20 * s, fill=BG + (255,))
    logo.alpha_composite(render_mark(64 * s, tile=False), (16 * s, 16 * s))
    d = ImageDraw.Draw(logo)
    d.text((96 * s, 52 * s), "FanForge", font=font("Inter-SemiBold", 30 * s), fill=TEXT, anchor="ls")
    d.text((97 * s, 72 * s), "Fan control for Acer Nitro", font=font("Inter-Regular", 11 * s), fill=SUB, anchor="ls")
    (ROOT / "branding").mkdir(exist_ok=True)
    logo.save(ROOT / "branding" / "logo.png")


if __name__ == "__main__":
    write_svgs()
    write_pngs()
    print("icons written")
