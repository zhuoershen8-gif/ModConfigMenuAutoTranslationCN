from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "app.ico"

size = 1024
image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
gradient = Image.new("RGBA", (size, size))
pixels = gradient.load()
for y in range(size):
    for x in range(size):
        t = (x + y) / (2 * (size - 1))
        pixels[x, y] = (
            round(0x16 + (0x08 - 0x16) * t),
            round(0xAD + (0x66 - 0xAD) * t),
            round(0x91 + (0x57 - 0x91) * t),
            255,
        )
mask = Image.new("L", (size, size), 0)
ImageDraw.Draw(mask).rounded_rectangle((10, 10, size - 11, size - 11), radius=246, fill=255)
image.paste(gradient, (0, 0), mask)
draw = ImageDraw.Draw(image)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 575)
box = draw.textbbox((0, 0), "汉", font=font)
draw.text(
    ((size - (box[2] - box[0])) / 2 - box[0], (size - (box[3] - box[1])) / 2 - box[1] - 18),
    "汉",
    font=font,
    fill="white",
)
image.save(OUT, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
