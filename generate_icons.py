"""Draws the app icon: a winter night, the gold ridge from the Today header, a gold diamond (the task checkbox).

Writes the web icons to frontend/icons/ and the Android sources to assets/ (see Architecture/Deployment/Android.md).
Run it with Pillow installed (`pip install pillow`) and commit the PNGs it writes.
"""
import os
from PIL import Image, ImageDraw, ImageFilter

S = 1024
GOLD = (232, 180, 74)
NIGHT = [(0.0, (16, 38, 58)), (0.62, (27, 67, 80)), (1.0, (10, 17, 24))]   # the header gradient
DARK = (10, 17, 24)
RIDGE = [(0, 70), (52, 38), (88, 60), (150, 12), (204, 56), (246, 34), (300, 68), (340, 46), (390, 74)]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def sky():
    img = Image.new("RGB", (S, S))
    px = img.load()
    for y in range(S):
        t = y / (S - 1)
        for (t0, c0), (t1, c1) in zip(NIGHT, NIGHT[1:]):
            if t0 <= t <= t1:
                u = (t - t0) / (t1 - t0)
                col = lerp(c0, c1, u * u * (3 - 2 * u))
                break
        for x in range(S):
            px[x, y] = col
    return img.convert("RGBA")


def scene(scale=1.0):
    """The diamond, its glow and the ridge on a transparent canvas. `scale` shrinks the drawing about the
    centre; the ridge runs on past the edges so a shrunken drawing still reaches them."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    def at(x, y):
        return (S / 2 + (x - S / 2) * scale, S / 2 + (y - S / 2) * scale)

    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cx, cy = S // 2, int(S * 0.34)
    gx, gy = at(cx, cy)
    gr = 230 * scale
    ImageDraw.Draw(glow).ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=GOLD + (90,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(70 * scale)))

    d = ImageDraw.Draw(img)
    r, k = 150, 54
    d.polygon([at(cx, cy - r), at(cx + r, cy), at(cx, cy + r), at(cx - r, cy)], fill=GOLD)
    d.polygon([at(cx, cy - k), at(cx + k, cy), at(cx, cy + k), at(cx - k, cy)], fill=(16, 38, 58))

    sx, sy, oy = S / 390, S / 80 * 0.40, S * 0.50
    ridge = [at(x * sx, oy + y * sy) for x, y in RIDGE]
    far = S * 2   # past the edge, so the ridge and its dark body reach it when scaled down
    line = [at(-far, oy + 70 * sy)] + ridge + [at(S + far, oy + 74 * sy)]
    d.polygon(line + [at(S + far, S + far), at(-far, S + far)], fill=DARK)
    d.line(line, fill=GOLD, width=max(2, int(22 * scale)), joint="curve")
    for p in (ridge[0], ridge[-1]):
        w = 11 * scale
        d.ellipse([p[0] - w, p[1] - w, p[0] + w, p[1] + w], fill=GOLD)
    return img


def main():
    os.makedirs("frontend/icons", exist_ok=True)
    os.makedirs("assets", exist_ok=True)
    full = sky()
    full.alpha_composite(scene())
    for size in (192, 512):
        full.resize((size, size), Image.LANCZOS).save(f"frontend/icons/icon-{size}.png")
    # Android: a launcher shows the middle two thirds of an adaptive icon, so its layers draw the scene at 2/3.
    full.save("assets/icon-only.png")
    sky().save("assets/icon-background.png")
    scene(2 / 3).save("assets/icon-foreground.png")
    print("Wrote frontend/icons/ and assets/")


if __name__ == "__main__":
    main()
