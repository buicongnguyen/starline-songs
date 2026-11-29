# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Draws the player's icons and lock-screen artwork (Pillow; run once, the PNG/JPEG files are committed).

  player/icons/icon-192.png, icon-512.png        rounded square, transparent corners (manifest "any")
  player/icons/maskable-512.png                  full bleed, the star inside the 80 % safe circle (manifest "maskable")
  player/icons/apple-touch-icon.png              180 px, full bleed (iOS rounds it itself)
  player/icons/favicon-32.png                    the tab icon
  player/art/<key>-512.jpg                       Media Session artwork, one colour per tab: all, en, vi, ko, inst

    python tools/player_icons.py"""
import math, os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SS = 4  # supersampling: draw at 4x, scale down (smooth edges)

# Warm night gradients (top-left -> middle -> bottom-right).
PALETTES = {
    "all": ("#22125a", "#a12f86", "#ffb347"),
    "en": ("#1b1f6b", "#c2338a", "#ff8a5c"),
    "vi": ("#4a0f2e", "#d2343f", "#ffc44d"),
    "ko": ("#0f2f5c", "#7a3fc4", "#ff7ab8"),
    "inst": ("#0b2240", "#15808f", "#ffd166"),
}
CREAM = (255, 246, 220)


def rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def gradient(n, stops):
    """Diagonal three-stop gradient, n x n."""
    c = [rgb(s) for s in stops]; small = 64
    g = Image.new("RGB", (small, small))
    px = g.load()
    for y in range(small):
        for x in range(small):
            t = (x + y) / (2 * (small - 1))
            px[x, y] = lerp(c[0], c[1], t * 2) if t < 0.5 else lerp(c[1], c[2], (t - 0.5) * 2)
    return g.resize((n, n), Image.BICUBIC)


def star_points(cx, cy, r_out, r_in, rot=-90):
    pts = []
    for i in range(10):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + i * 36)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def motif(n, scale=1.0):
    """The star with a shooting trail and two sparkles, RGBA on transparent, n x n (already supersampled)."""
    layer = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    s = n * scale; ox = (n - s) / 2
    cx, cy = ox + s * 0.58, ox + s * 0.42
    # trail: dots along a curve from the lower left into the star, growing and brightening
    for i in range(46):
        t = i / 45
        x = ox + s * (0.14 + 0.44 * t); y = ox + s * (0.84 - 0.42 * t - 0.10 * math.sin(math.pi * t))
        r = s * (0.006 + 0.03 * t); a = int(40 + 170 * t)
        d.ellipse((x - r, y - r, x + r, y + r), fill=CREAM + (a,))
    glow = Image.new("RGBA", (n, n), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    gd.ellipse((cx - s * 0.30, cy - s * 0.30, cx + s * 0.30, cy + s * 0.30), fill=(255, 226, 160, 62))
    layer = Image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s * 0.06)), layer); d = ImageDraw.Draw(layer)
    d.polygon(star_points(cx, cy, s * 0.24, s * 0.105, rot=-90), fill=CREAM + (255,))
    for (sx, sy, sr) in ((0.83, 0.17, 0.05), (0.28, 0.24, 0.032)):
        x, y, r = ox + s * sx, ox + s * sy, s * sr
        d.polygon([(x, y - r), (x + r * 0.25, y - r * 0.25), (x + r, y), (x + r * 0.25, y + r * 0.25),
                   (x, y + r), (x - r * 0.25, y + r * 0.25), (x - r, y), (x - r * 0.25, y - r * 0.25)], fill=CREAM + (230,))
    return layer


def tile(size, stops, scale=1.0, rounded=False):
    n = size * SS
    img = gradient(n, stops).convert("RGBA")
    img = Image.alpha_composite(img, motif(n, scale))
    if rounded:
        mask = Image.new("L", (n, n), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, n - 1, n - 1), radius=int(n * 0.22), fill=255)
        img.putalpha(mask)
    return img.resize((size, size), Image.LANCZOS)


def main():
    icons = os.path.join(ROOT, "player", "icons"); art = os.path.join(ROOT, "player", "art")
    os.makedirs(icons, exist_ok=True); os.makedirs(art, exist_ok=True)
    base = PALETTES["all"]
    for size in (192, 512):
        tile(size, base, rounded=True).save(os.path.join(icons, f"icon-{size}.png"), optimize=True)
    tile(512, base, scale=0.72).save(os.path.join(icons, "maskable-512.png"), optimize=True)
    tile(180, base).convert("RGB").save(os.path.join(icons, "apple-touch-icon.png"), optimize=True)
    tile(32, base, scale=1.1, rounded=True).save(os.path.join(icons, "favicon-32.png"), optimize=True)
    for key, stops in PALETTES.items():
        tile(512, stops).convert("RGB").save(os.path.join(art, f"{key}-512.jpg"), quality=88, optimize=True, progressive=True)
    for d in (icons, art):
        for f in sorted(os.listdir(d)): print(f"{os.path.relpath(os.path.join(d, f), ROOT)}  {os.path.getsize(os.path.join(d, f)) / 1024:.1f} KB")


if __name__ == "__main__":
    main()
