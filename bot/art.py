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

SEED_LABELS: dict[str, str] = {
    "manga": "MANGA",
    "anime_soft": "SOFT",
    "anime_dark": "DARK",
    "chibi": "CHIBI",
    "character": "ORIGINAL",
    "sky": "NEBULA",
    "landscape": "NATURE",
    "cozy": "COSY",
    "gradient": "GRADIENT",
    "vintage": "VINTAGE",
    "techwear": "TECH",
    "red": "ROUGE",
    "orange": "ORANGE",
    "yellow": "OR",
    "green": "MENTHE",
    "blue": "OCÉAN",
    "purple": "VIOLET",
    "monochrome": "INK",
    "halloween": "OCTOBRE",
    "winter": "HIVER",
    "spring": "FLEURS",
    "summer": "ÉTÉ",
    "esport": "ESPORT",
    "animals": "ANIMAUX",
    "drop": "DROP",
    "default": "HAVEN",
}


def palette_for(key: str) -> tuple[str, ...]:
    return PALETTES.get(key, PALETTES["default"])


# ─────────────────────────────────────────────────────────────────────────
#  Avatars abstraits (visuels de galerie)
# ─────────────────────────────────────────────────────────────────────────
def make_abstract(size: int = 512, key: str = "default", variant: int = 0) -> Image.Image:
    """Compose une PFP abstraite unique à partir d'une palette."""
    palette = palette_for(key)
    seed = hash((key, variant)) & 0xFFFFFFFF
    rng = random.Random(seed)
    base = list(palette)
    rng.shuffle(base)

    stops = [
        darken(base[0], 0.62),
        darken(base[0], 0.18),
        base[1 % len(base)],
        darken(base[-1], 0.35),
    ]
    img = ambient_base((size, size), stops, seed=seed, angle=rng.choice([90, 90, 90, 45, 135]))

    # Halos lumineux
    for _ in range(rng.randint(2, 3)):
        img = Image.alpha_composite(
            img,
            soft_glow(
                (size, size),
                rng.choice(palette),
                (rng.uniform(0.15, 0.85) * size, rng.uniform(0.15, 0.85) * size),
                rng.uniform(size * 0.25, size * 0.55),
                alpha=rng.randint(70, 130),
            ),
        )

    # Rubans d'aurore (bandes douces et floutées)
    if rng.random() < 0.7:
        ribbons = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ribbons)
        for _ in range(rng.randint(1, 3)):
            col = hex_to_rgb(rng.choice(palette))
            y0 = rng.uniform(0.15, 0.85) * size
            thickness = rng.uniform(0.02, 0.09) * size
            pts = [
                (0, y0 + rng.uniform(-0.12, 0.12) * size),
                (size * 0.33, y0 + rng.uniform(-0.18, 0.18) * size),
                (size * 0.66, y0 + rng.uniform(-0.18, 0.18) * size),
                (size, y0 + rng.uniform(-0.12, 0.12) * size),
            ]
            rd.line(pts, fill=col + (rng.randint(45, 90),), width=int(thickness), joint="curve")
        ribbons = ribbons.filter(ImageFilter.GaussianBlur(size * 0.02))
        img = Image.alpha_composite(img, ribbons)

    d = ImageDraw.Draw(img, "RGBA")
    _bokeh(d, palette, rng.randint(6, 12), seed, (size, size))

    # Grands anneaux fins
    if rng.random() < 0.75:
        cx, cy = rng.uniform(0.15, 0.85) * size, rng.uniform(0.15, 0.85) * size
        r = rng.uniform(size * 0.18, size * 0.32)
        for i, col in enumerate(rng.sample(palette, k=min(3, len(palette)))):
            rr = r + i * size * 0.045
            d.ellipse(
                (cx - rr, cy - rr, cx + rr, cy + rr),
                outline=hex_to_rgb(col) + (190,),
                width=max(2, int(size * 0.006)),
            )

    # Grand disque central : point focal net (effet "photo dans la photo")
    if rng.random() < 0.8:
        cx = size * rng.uniform(0.38, 0.62)
        cy = size * rng.uniform(0.36, 0.6)
        rad = size * rng.uniform(0.26, 0.34)
        disc = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        dd = ImageDraw.Draw(disc)
        dd.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=hex_to_rgb(rng.choice(palette)) + (58,))
        dd.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=(255, 255, 255, 70), width=max(2, int(size * 0.005)))
        img = Image.alpha_composite(img, disc)
        d = ImageDraw.Draw(img, "RGBA")

    # Forme organique douce (blob)
    if rng.random() < 0.7:
        pts = []
        steps = 96
        harm = [rng.uniform(0.5, 1.0), rng.uniform(0.2, 0.5), rng.uniform(0.1, 0.3)]
        phases = [rng.uniform(0, math.tau) for _ in range(3)]
        cx, cy = size * rng.uniform(0.35, 0.65), size * rng.uniform(0.35, 0.65)
        for i in range(steps):
            a = i / steps * math.tau
            rad = size * 0.22 * (1 + 0.18 * harm[0] * math.sin(3 * a + phases[0]) + 0.09 * harm[1] * math.sin(5 * a + phases[1]))
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        d.polygon(pts, fill=hex_to_rgb(rng.choice(palette)) + (120,))

    # Étoiles filantes / scintillements
    _scatter_sparkles(img, [c for c in palette if c], rng.randint(7, 14), seed + 7, (3, size * 0.05))

    img = _add_grain(img, seed)
    img = soft_vignette(img.convert("RGB"), strength=0.34)
    return img.convert("RGB")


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


# ─────────────────────────────────────────────────────────────────────────
#  Icône & bannière du serveur
# ─────────────────────────────────────────────────────────────────────────
def make_icon(size: int = 512) -> Image.Image:
    img = ambient_base(
        (size, size),
        ["#0B0A12", "#211046", "#4C1D95", "#7C3AED"],
        seed=11,
        angle=90,
    )
    img = Image.alpha_composite(img, soft_glow((size, size), "#22D3EE", (size * 0.12, size * 0.1), size * 0.4, 95))
    img = Image.alpha_composite(img, soft_glow((size, size), "#F472B6", (size * 0.92, size * 0.95), size * 0.45, 90))
    d = ImageDraw.Draw(img, "RGBA")
    _scatter_sparkles(img, ["#F8FAFC", "#C4B5FD", "#FDE68A"], 18, 42, (size * 0.012, size * 0.026))

    # Cadre photo stylisé (coin supérieur gauche)
    m = size * 0.20
    box = (m, m, size - m, size - m)
    frame_w = max(5, int(size * 0.035))
    d.rounded_rectangle(box, radius=int(size * 0.14), outline=(248, 250, 252, 235), width=frame_w)

    # Petit soleil + montagne = « photo de profil » évoquée en pictogramme
    sun_c = (size * 0.40, size * 0.385)
    d.ellipse(
        (sun_c[0] - size * 0.045, sun_c[1] - size * 0.045, sun_c[0] + size * 0.045, sun_c[1] + size * 0.045),
        fill=(253, 230, 138, 245),
    )
    d.polygon(
        [
            (size * 0.265, size * 0.66),
            (size * 0.45, size * 0.455),
            (size * 0.58, size * 0.60),
            (size * 0.66, size * 0.52),
            (size * 0.735, size * 0.66),
        ],
        fill=(248, 250, 252, 235),
    )
    # Scintillement signature dans le coin
    sparkle(d, size * 0.735, size * 0.275, size * 0.085, (253, 230, 138, 255))

    # Petit badge en bas : trois points de chargement d'image
    for i, col in enumerate(("#22D3EE", "#C4B5FD", "#F472B6")):
        cx = size * (0.36 + i * 0.14)
        cy = size * 0.795
        d.ellipse((cx - size * 0.02, cy - size * 0.02, cx + size * 0.02, cy + size * 0.02), fill=hex_to_rgb(col) + (255,))
    return img.convert("RGB")


def make_banner(
    width: int = 960,
    height: int = 540,
    title: str = "",
    subtitle: str = "GALERIE · COMMUNAUTÉ · INSPIRATION",
) -> Image.Image:
    img = ambient_base(
        (width, height),
        ["#0B0A12", "#22104A", "#4C1D95", "#6D28D9"],
        seed=5,
        angle=90,
    )
    img = Image.alpha_composite(img, soft_glow((width, height), "#22D3EE", (width * 0.10, height * 0.85), height * 0.5, 70))
    img = Image.alpha_composite(img, soft_glow((width, height), "#F472B6", (width * 0.88, height * 0.15), height * 0.45, 85))
    d = ImageDraw.Draw(img, "RGBA")
    _scatter_sparkles(img, ["#F8FAFC", "#C4B5FD", "#FDE68A", "#22D3EE"], 40, 7, (3, 16))
    # ~40 % des scintillements sont posés APRÈS le titre : profondeur visuelle.
    _scatter_sparkles(img, ["#F8FAFC", "#FDE68A", "#C4B5FD"], 12, 55, (2, 9))

    f_mid = font(int(height * 0.052), "medium")
    f_small = font(int(height * 0.036), "semibold")

    shown_title = title.strip() or "PFP Haven"
    script = "arabic" if is_rtl(shown_title) else "latin"
    rendered = shape_text(shown_title)

    # Taille du titre adaptée au nom (latin ou arabe, plus ou moins long)
    max_title_width = width * 0.58
    size = int(height * 0.15)
    while size > int(height * 0.07):
        candidate = font(size, "black", script)
        if d.textlength(rendered, font=candidate) <= max_title_width:
            break
        size -= 2
    # On mesure l'encre réelle : l'arabe descend sous l'ascender, contrairement
    # au latin — sans ça le sous-titre chevaucherait le titre.
    bbox = d.textbbox((0, 0), rendered, font=font(size, "black", script))
    ink_h = bbox[3] - bbox[1]
    title_top = height * 0.235
    title_y = title_top - bbox[1]

    # Étoile logo + titre
    sparkle(d, width * 0.075, title_top + ink_h * 0.5, height * 0.048, (253, 230, 138, 255))
    draw_text(d, (width * 0.11, title_y), shown_title, size, "black", (248, 250, 252, 255))
    draw_text(
        d,
        (width * 0.112, title_top + ink_h + height * 0.028),
        subtitle,
        f_small.size,
        "semibold",
        (196, 181, 253, 240),
    )

    # Ligne dégradée sous le titre
    line_y = int(height * 0.565)
    lw = int(width * 0.42)
    for x in range(lw):
        t = x / lw
        col = mix("#22D3EE", "#F472B6", t)
        d.line((width * 0.11 + x, line_y, width * 0.11 + x, line_y + 3), fill=hex_to_rgb(col) + (255,))

    d.text(
        (width * 0.112, height * 0.625),
        "Ta photo de profil, notre terrain de jeu.",
        font=f_mid,
        fill=(226, 232, 240, 235),
    )
    d.text(
        (width * 0.112, height * 0.715),
        "DES CENTAINES D'ICONES  ·  VALIDEES PAR LE STAFF  ·  UN DROP CHAQUE JOUR",
        font=f_small,
        fill=(196, 181, 253, 215),
    )

    # Cadre photo décoratif à droite
    fx, fy = width * 0.74, height * 0.12
    fw, fh = width * 0.20, height * 0.36
    d.rounded_rectangle((fx, fy, fx + fw, fy + fh), radius=int(fw * 0.15), outline=(248, 250, 252, 190), width=4)
    d.ellipse((fx + fw * 0.14, fy + fh * 0.16, fx + fw * 0.32, fy + fh * 0.40), fill=(253, 230, 138, 230))
    d.polygon(
        [
            (fx + fw * 0.10, fy + fh * 0.86),
            (fx + fw * 0.42, fy + fh * 0.42),
            (fx + fw * 0.64, fy + fh * 0.72),
            (fx + fw * 0.76, fy + fh * 0.58),
            (fx + fw * 0.92, fy + fh * 0.86),
        ],
        fill=(248, 250, 252, 215),
    )
    return img.convert("RGB")


def emoji_png(name: str, size: int = 128) -> bytes:
    """Petits emojis custom pour décorer les salons (le bot les uploade)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if name == "sparkle":
        sparkle(d, size * 0.5, size * 0.5, size * 0.44, (253, 230, 138, 255))
    elif name == "pfp_heart":
        d.polygon(
            [
                (size * 0.5, size * 0.86),
                (size * 0.12, size * 0.47),
                (size * 0.2, size * 0.22),
                (size * 0.5, size * 0.36),
                (size * 0.8, size * 0.22),
                (size * 0.88, size * 0.47),
            ],
            fill=(244, 114, 182, 255),
        )
    elif name == "pfp_star":
        sparkle(d, size * 0.5, size * 0.5, size * 0.46, (34, 211, 238, 255), points=5)
    elif name == "pfp_moon":
        d.ellipse((size * 0.14, size * 0.14, size * 0.86, size * 0.86), fill=(196, 181, 253, 255))
        d.ellipse((size * 0.34, size * 0.06, size * 0.98, size * 0.74), fill=(0, 0, 0, 0))
    else:
        sparkle(d, size * 0.5, size * 0.5, size * 0.42, (248, 250, 252, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def to_bytes(img: Image.Image, fmt: str = "PNG", quality: int = 92) -> bytes:
    buf = io.BytesIO()
    if fmt.upper() == "JPEG":
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    else:
        img.save(buf, format=fmt, optimize=True)
    return buf.getvalue()


def gallery_meta(key: str) -> tuple[str, str]:
    """Titre + palette pour l'embed d'un salon galerie."""
    return SEED_LABELS.get(key, SEED_LABELS["default"]), palette_for(key)[0]
