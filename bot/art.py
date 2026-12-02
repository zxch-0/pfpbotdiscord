"""Moteur graphique : icône du serveur, bannière, visuels des galeries,
emojis custom et avatars stylisés.

Tout est dessiné avec Pillow (formes vectorielles) pour éviter les problèmes de
glyphes et pour obtenir un rendu net, diffusable sur tous les clients Discord.
"""

from __future__ import annotations

import io
import math
import random
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .constants import HEX

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FONT_DIR = ASSETS / "fonts"

_FONTS = {
    "regular": "Poppins-Regular.ttf",
    "medium": "Poppins-Medium.ttf",
    "semibold": "Poppins-SemiBold.ttf",
    "bold": "Poppins-Bold.ttf",
    "black": "Poppins-ExtraBold.ttf",
}

# Poppins ne couvre pas l'alphabet arabe : on lui adjoint Noto Sans Arabic
# (SIL OFL), qui contient toutes les formes de présentation (U+FE70–U+FEFF).
_ARABIC_FONTS = {
    "regular": "NotoArabic-Regular.ttf",
    "medium": "NotoArabic-Medium.ttf",
    "semibold": "NotoArabic-Medium.ttf",
    "bold": "NotoArabic-Bold.ttf",
    "black": "NotoArabic-Bold.ttf",
}

try:  # shaping optionnel : rendu natif si Pillow embarque Raqm
    import arabic_reshaper
    from bidi.algorithm import get_display as _bidi_display

    _HAS_RTL = True
except Exception:  # pragma: no cover - dépendances absentes
    _HAS_RTL = False

_FONT_CACHE: dict[tuple[str, int, str], ImageFont.FreeTypeFont] = {}


# ─────────────────────────────────────────────────────────────────────────
#  Utilitaires couleur
# ─────────────────────────────────────────────────────────────────────────
def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb: Sequence[int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(c))) for c in rgb))


def mix(a: str, b: str, t: float) -> str:
    ca, cb = hex_to_rgb(a), hex_to_rgb(b)
    return rgb_to_hex(tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3)))


def lighten(color: str, t: float) -> str:
    return mix(color, "#FFFFFF", t)


def darken(color: str, t: float) -> str:
    return mix(color, "#000000", t)


def font(size: int, weight: str = "bold", script: str = "latin") -> ImageFont.FreeTypeFont:
    """Police Poppins (latin) ou Tajawal (arabe), avec cache."""
    size = max(6, int(size))
    weight = weight if weight in _FONTS else "bold"
    table = _ARABIC_FONTS if script == "arabic" else _FONTS
    key = (script, size, weight)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        loaded = ImageFont.truetype(str(FONT_DIR / table[weight]), size)
    except OSError:  # pragma: no cover - fichier manquant
        loaded = ImageFont.truetype(str(FONT_DIR / _FONTS[weight]), size)
    _FONT_CACHE[key] = loaded
    return loaded


_RTL_RANGES = (
    (0x0590, 0x05FF),  # hébreu
    (0x0600, 0x06FF),  # arabe
    (0x0750, 0x077F),  # arabe étendu
    (0x08A0, 0x08FF),  # arabe étendu-A
    (0xFB50, 0xFDFF),  # formes de présentation A
    (0xFE70, 0xFEFF),  # formes de présentation B
)


def is_rtl(text: str) -> bool:
    """Vrai si le texte contient au moins une lettre arabe/hébraïque."""
    for ch in str(text):
        o = ord(ch)
        for lo, hi in _RTL_RANGES:
            if lo <= o <= hi:
                return True
    return False


def shape_text(text: str) -> str:
    """Prépare un texte pour Pillow SANS support Raqm.

    - reshaping : chaque lettre arabe devient sa forme contextuelle (initiale,
      médiane, finale, isolée) — indispensable car les polices stockent les
      glyphes de présentation, pas la logique de ligature ;
    - bidi : réordonne visuellement la ligne (l'arabe doit se lire de droite à
      gauche, les mots latins restent de gauche à droite).
    """
    text = str(text)
    if not is_rtl(text) or not _HAS_RTL:
        return text
    try:
        return _bidi_display(arabic_reshaper.reshape(text))
    except Exception:  # pragma: no cover
        return text


def prepare(text: str) -> tuple[str, str]:
    """Renvoie (texte prêt à dessiner, script de la police)."""
    if is_rtl(text):
        return shape_text(text), "arabic"
    return str(text), "latin"


def draw_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    size: int,
    weight: str = "bold",
    fill=(248, 250, 252, 255),
) -> None:
    """Dessine un texte en choisissant automatiquement la bonne police/écriture."""
    rendered, script = prepare(text)
    draw.text(xy, rendered, font=font(size, weight, script), fill=fill)


# ─────────────────────────────────────────────────────────────────────────
#  Formes élémentaires
# ─────────────────────────────────────────────────────────────────────────
_BAND_CACHE: dict[tuple[str, ...], Image.Image] = {}


def _gradient_band(colors: Sequence[str], resolution: int = 512) -> Image.Image:
    """Bande dégradée 1D (mise en cache) avec dithering pour éviter le banding."""
    key = tuple(colors)
    cached = _BAND_CACHE.get(key)
    if cached is not None:
        return cached
    stops = [hex_to_rgb(c) for c in colors]
    seg = max(1, len(stops) - 1)
    band = Image.new("RGB", (resolution, 1))
    px = band.load()
    rng = random.Random(hash(key) & 0xFFFF)
    for x in range(resolution):
        pos = x / (resolution - 1) * seg
        i = min(int(pos), seg - 1)
        t = pos - i
        c0, c1 = stops[i], stops[i + 1]
        n = rng.randint(-3, 3)
        px[x, 0] = tuple(max(0, min(255, int(c0[k] + (c1[k] - c0[k]) * t + n))) for k in range(3))
    _BAND_CACHE[key] = band
    if len(_BAND_CACHE) > 256:  # petite borne mémoire
        _BAND_CACHE.pop(next(iter(_BAND_CACHE)))
    return band


def gradient(size: tuple[int, int], colors: Sequence[str], angle: float = 90.0) -> Image.Image:
    """Dégradé multi-couleurs lissé, angle en degrés (90 = de haut en bas)."""
    w, h = size
    band = _gradient_band(colors)
    if angle == 90:
        # Bande verticale : (h,1) puis rotation — on garde toute la résolution.
        return band.resize((h, 1), Image.BICUBIC).rotate(-90, expand=True).resize((w, h), Image.BICUBIC)
    if angle == 0:
        return band.resize((w, 1), Image.BICUBIC).resize((w, h), Image.BICUBIC)
    diag = int(math.hypot(w, h))
    big = band.resize((diag, 1), Image.BICUBIC).rotate(-angle, expand=True)
    return ImageOps.fit(big, (w, h), method=Image.BICUBIC)


def radial_glow_layer(size: tuple[int, int], color: str, strength: int = 70) -> Image.Image:
    """Halo radial lissé (calcul basse résolution + flou, sans paliers visibles)."""
    n = 96
    w, h = size
    r, g, b = hex_to_rgb(color)
    layer = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    px = layer.load()
    cx = cy = (n - 1) / 2
    maxd = n / 2
    rng = random.Random(7)
    for y in range(n):
        for x in range(n):
            d = math.hypot(x - cx, y - cy) / maxd
            if d > 1:
                continue
            alpha = int(strength * (1 - d) ** 2.2 + rng.uniform(-1.5, 1.5))
            px[x, y] = (r, g, b, max(0, min(255, alpha)))
    layer = layer.filter(ImageFilter.GaussianBlur(n * 0.03))
    return layer.resize((w, h), Image.BICUBIC)


def sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color, points: int = 4) -> None:
    """Étoile à `points` branches (4 = scintillement ✦), concave."""
    verts = []
    for i in range(points * 2):
        angle = -math.pi / 2 + i * math.pi / points
        radius = r if i % 2 == 0 else r * 0.28
        verts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(verts, fill=color)


def ring(draw: ImageDraw.ImageDraw, box: tuple[float, float, float, float], color, width: int) -> None:
    draw.ellipse(box, outline=color, width=width)


def soft_glow(size: tuple[int, int], color: str, center: tuple[float, float], radius: float, alpha: int = 120) -> Image.Image:
    """Halo doux. Rendu à basse résolution puis agrandi : évite tout banding."""
    scale = 0.25 if max(size) > 400 else 0.5
    small = (max(2, int(size[0] * scale)), max(2, int(size[1] * scale)))
    layer = Image.new("RGBA", small, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r, g, b = hex_to_rgb(color)
    cx, cy, rad = center[0] * scale, center[1] * scale, radius * scale
    d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(r, g, b, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(max(1.0, rad / 2.4)))
    return layer.resize(size, Image.BICUBIC)


def _scatter_sparkles(img: Image.Image, palette: Sequence[str], count: int, seed: int, size_range=(4, 22)) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(seed)
    w, h = img.size
    for _ in range(count):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(*size_range)
        rgb = hex_to_rgb(rng.choice(palette))
        sparkle(d, x, y, r, rgb + (rng.randint(90, 210),), points=rng.choice([4, 4, 4, 6]))


def _bokeh(draw: ImageDraw.ImageDraw, palette: Sequence[str], count: int, seed: int, size: tuple[int, int]) -> None:
    """Cercles flous façon bokeh (rendus sur un calque basse résolution)."""
    w, h = size
    scale = 0.25
    small = (max(2, int(w * scale)), max(2, int(h * scale)))
    layer = Image.new("RGBA", small, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rng = random.Random(seed)
    for _ in range(count):
        x, y = rng.uniform(0, small[0]), rng.uniform(0, small[1])
        r = rng.uniform(2, small[0] * 0.16)
        c = hex_to_rgb(rng.choice(palette))
        d.ellipse((x - r, y - r, x + r, y + r), fill=c + (rng.randint(14, 34),))
    layer = layer.filter(ImageFilter.GaussianBlur(max(0.6, small[0] * 0.004)))
    draw._image.alpha_composite(layer.resize((w, h), Image.BICUBIC))  # type: ignore[attr-defined]


def _add_grain(img: Image.Image, seed: int = 0, strength: int = 9) -> Image.Image:
    """Grain fin : donne un rendu « photo » plutôt que « dégradé vectoriel »."""
    w, h = img.size
    rng = random.Random(seed ^ 0x5EED)
    small = Image.new("L", (max(2, w // 3), max(2, h // 3)))
    px = small.load()
    for y in range(small.height):
        for x in range(small.width):
            px[x, y] = 128 + rng.randint(-strength * 4, strength * 4)
    grain = small.resize((w, h), Image.BICUBIC).convert("RGB")
    base = img.convert("RGB")
    return Image.blend(base, Image.blend(base, grain, 0.5), 0.16)


def soft_vignette(img: Image.Image, strength: float = 0.3, color: str = "#05040C") -> Image.Image:
    """Assombrit doucement les bords (masque radial basse résolution → aucun artefact)."""
    w, h = img.size
    n = 96
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse((-n * 0.28, -n * 0.28, n * 1.28, n * 1.28), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(n * 0.09)).resize((w, h), Image.BICUBIC)
    alpha = mask.point(lambda p: int((255 - p) * strength))
    overlay = Image.new("RGBA", (w, h), hex_to_rgb(color) + (0,))
    overlay.putalpha(alpha)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def ambient_base(size: tuple[int, int], colors: Sequence[str], seed: int = 0, angle: int = 90) -> Image.Image:
    """Fond signature : dégradé couvrant + halos colorés + léger grain lumineux."""
    w, h = size
    canvas = gradient((w, h), colors, angle=angle).convert("RGBA")
    rng = random.Random(seed)
    inner = list(colors)[1:-1] or list(colors)
    for _ in range(rng.randint(1, 2)):
        color = rng.choice(inner)
        halo = radial_glow_layer((w, h), color, strength=rng.randint(55, 85)).convert("RGBA")
        # Décalage aléatoire du centre : on colle le halo puis on le fait glisser.
        offset = (int(rng.uniform(-0.3, 0.3) * w), int(rng.uniform(-0.3, 0.3) * h))
        canvas.alpha_composite(halo, dest=(offset[0] if offset[0] > 0 else 0, offset[1] if offset[1] > 0 else 0))
    return soft_vignette(canvas.convert("RGB"), strength=0.18).convert("RGBA")


# ─────────────────────────────────────────────────────────────────────────
#  Palettes par salon
# ─────────────────────────────────────────────────────────────────────────
PALETTES: dict[str, tuple[str, ...]] = {
    "manga": ("#1F2937", "#94A3B8", "#F8FAFC", "#F472B6"),
    "anime_soft": ("#FBCFE8", "#E9D5FF", "#FDE68A", "#F9A8D4"),
    "anime_dark": ("#111827", "#7C3AED", "#F472B6", "#1E1B4B"),
    "chibi": ("#FDE68A", "#FCA5A5", "#A7F3D0", "#C4B5FD"),
    "character": ("#8B5CF6", "#F97316", "#0EA5E9", "#1F2937"),
    "sky": ("#0F172A", "#4C1D95", "#7C3AED", "#22D3EE"),
    "landscape": ("#064E3B", "#34D399", "#FDE68A", "#0EA5E9"),
    "cozy": ("#7C2D12", "#F59E0B", "#FDE68A", "#78350F"),
    "gradient": ("#22D3EE", "#8B5CF6", "#F472B6", "#FBBF24"),
    "vintage": ("#78350F", "#D6A46A", "#F5E6C8", "#4B2E1E"),
    "techwear": ("#0B1220", "#22D3EE", "#8B5CF6", "#334155"),
    "red": ("#450A0A", "#DC2626", "#FB7185", "#FECDD3"),
    "orange": ("#7C2D12", "#F97316", "#FBBF24", "#FDBA74"),
    "yellow": ("#78350F", "#FBBF24", "#FDE68A", "#FEF3C7"),
    "green": ("#052E16", "#34D399", "#A7F3D0", "#84CC16"),
    "blue": ("#0C4A6E", "#0EA5E9", "#22D3EE", "#E0F2FE"),
    "purple": ("#2E1065", "#8B5CF6", "#C4B5FD", "#F472B6"),
    "monochrome": ("#0A0A0A", "#4B5563", "#CBD5E1", "#F8FAFC"),
    "halloween": ("#1C1917", "#EA580C", "#7C3AED", "#FBBF24"),
    "winter": ("#0C4A6E", "#BAE6FD", "#F8FAFC", "#8B5CF6"),
    "spring": ("#FBCFE8", "#F472B6", "#A7F3D0", "#FEF3C7"),
    "summer": ("#F97316", "#FDE68A", "#22D3EE", "#EC4899"),
    "esport": ("#111827", "#EF4444", "#22D3EE", "#FACC15"),
    "animals": ("#78350F", "#F59E0B", "#FDE68A", "#34D399"),
    "drop": ("#14121F", "#8B5CF6", "#F472B6", "#22D3EE"),
    "default": (HEX["violet"], HEX["rose"], HEX["cyan"], HEX["amber"]),
}

def palette_for(key: str) -> tuple[str, ...]:
    return PALETTES.get(key, PALETTES["default"])


def make_avatar_frame(avatar: Image.Image, size: int = 640, ring_key: str = "purple", transparent: bool = True) -> Image.Image:
    """Encadre un avatar rond avec un anneau dégradé et des scintillements.

    `transparent=True` : fond vide (idéal pour poser la carte sur un décor).
    """
    palette = palette_for(ring_key)
    avatar = avatar.convert("RGB")
    avatar = ImageOps.fit(avatar, (size, size), method=Image.LANCZOS)

    if transparent:
        # Aucun halo : on garde un fond parfaitement transparent (pas de voile carré).
        bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    else:
        bg = ambient_base((size, size), [darken(palette[0], 0.55), darken(palette[0], 0.2), palette[-1]], seed=hash(ring_key) & 0xFFFF, angle=90)
        d0 = ImageDraw.Draw(bg, "RGBA")
        _bokeh(d0, palette, 10, hash(ring_key) & 0xFFFF, (size, size))
        _scatter_sparkles(bg, palette, 16, hash(("a", ring_key)) & 0xFFFF, (4, size * 0.035))

    # Masque circulaire doux
    inner = int(size * 0.72)
    circle = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(circle).ellipse((0, 0, inner, inner), fill=255)
    circle = circle.filter(ImageFilter.GaussianBlur(1.2))
    av = ImageOps.fit(avatar, (inner, inner), method=Image.LANCZOS)
    # Liseré sombre pour détacher l'avatar du fond
    off = int((size - inner) / 2)
    border = Image.new("RGBA", (inner, inner), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.ellipse((0, 0, inner, inner), outline=(8, 6, 18, 190), width=max(2, size // 200))
    border_mask = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(border_mask).ellipse((0, 0, inner, inner), fill=255)
    bg.paste(av, (off, off), circle)
    bg.alpha_composite(border, dest=(off, off))

    # Anneau dégradé (multi-arcs sur un fond d'anneau continu)
    ring_d = ImageDraw.Draw(bg, "RGBA")
    steps = 240
    bbox = (size * 0.08, size * 0.08, size * 0.92, size * 0.92)
    width = max(4, int(size * 0.018))
    n = len(palette)
    for i in range(steps):
        t = i / steps
        pos = t * n
        idx = int(pos) % n
        col = mix(palette[idx], palette[(idx + 1) % n], pos - int(pos))
        a0 = t * 360
        a1 = (i + 1.6) / steps * 360
        ring_d.arc(bbox, a0, a1, fill=hex_to_rgb(col) + (240,), width=width)
    ring(ring_d, bbox, (255, 255, 255, 45), max(1, width // 3))

    # Petites étoiles en orbite
    import math as _m

    for k in range(5):
        ang = _m.radians(-90 + k * 72 + 12)
        rx = (size * 0.84) / 2 * math.cos(ang) + size / 2
        ry = (size * 0.84) / 2 * math.sin(ang) + size / 2
        sparkle(ring_d, rx, ry, size * 0.022, (255, 255, 255, 220))
    return bg if transparent else bg.convert("RGB")


def to_bytes(img: Image.Image, fmt: str = "PNG", quality: int = 92) -> bytes:
    buf = io.BytesIO()
    if fmt.upper() == "JPEG":
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    else:
        img.save(buf, format=fmt, optimize=True)
    return buf.getvalue()

