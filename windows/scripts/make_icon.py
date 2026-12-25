"""Generate assets/vpn.ico using Pillow before PyInstaller builds."""
from pathlib import Path
from PIL import Image, ImageDraw

out = Path(__file__).resolve().parent.parent / "assets" / "vpn.ico"
out.parent.mkdir(parents=True, exist_ok=True)

size = 256
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Outer dark badge + teal/emerald ring
draw.ellipse([10, 10, size - 10, size - 10], fill=(13, 18, 28, 255), outline=(14, 165, 233, 255), width=10)
# Simple globe arcs + padlock shield feel
draw.ellipse([58, 58, 198, 198], outline=(56, 189, 248, 255), width=10)
draw.ellipse([96, 58, 160, 198], outline=(56, 189, 248, 220), width=8)
draw.line([(58, 128), (198, 128)], fill=(56, 189, 248, 220), width=8)
draw.ellipse([160, 152, 214, 206], fill=(16, 185, 129, 255), outline=(255, 255, 255, 230), width=5)

img.save(out, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])
print(f"Generated {out}")
