"""Cartes générées à la volée : bienvenue, profil, drop, collage, votes.

Le rendu du texte passe par `art.draw_text` : il choisit la police (Poppins ou
Noto Arabic) et applique le shaping/bidi nécessaire pour que les noms de
serveur ou de membres en arabe s'affichent correctement.
"""

from __future__ import annotations

import asyncio
import io
import math
from typing import Iterable, Optional, Sequence

import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import art
from .config import CONFIG

# Les polices Poppins n'ont pas les glyphes décoratifs ni l'arabe : on nettoie
# les symboles exotiques (ils restent utilisés dans les embeds Discord).
_SAFE_EXTRA = {
    "·": "·", "•": "•", "—": "—", "«": "«", "»": "»", "…": "…", "€": "€", "&": "&",
    "’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "×": "x", "→": ">", "★": "*",
    "✦": "*", "❤": "<3", "♥": "<3", "✧": "*", "❀": "*", "☆": "*",
}


# ─────────────────────────────────────────────────────────────────────────
#  Texte
# ─────────────────────────────────────────────────────────────────────────
def sanitize(text: str) -> str:
    """Retire les symboles non rendables (en conservant l'arabe et les accents)."""
    out = []
    for ch in str(text):
        o = ord(ch)
        if o < 0x2000 or art.is_rtl(ch):
            out.append(ch)
        elif ch in _SAFE_EXTRA:
            out.append(_SAFE_EXTRA[ch])
        # le reste (emojis, symboles exotiques) est ignoré
    cleaned = "".join(out).strip()
    return cleaned or "—"


def _font_for(text: str, size: int, weight: str):
    return art.font(size, weight, "arabic" if art.is_rtl(text) else "latin")


def _text_width(draw: ImageDraw.ImageDraw, text: str, f) -> float:
    try:
        return draw.textlength(art.shape_text(text), font=f)
    except Exception:  # pragma: no cover
        return len(text) * f.size * 0.55


def fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: float,
    max_size: int,
    weight: str = "black",
    min_size: int = 16,
) -> object:
    """Réduit la taille de police jusqu'à ce que le texte tienne dans `max_width`."""
    size = max_size
    while size > min_size:
        f = _font_for(text, size, weight)
        if _text_width(draw, text, f) <= max_width:
            return f
        size -= 2
    return _font_for(text, min_size, weight)


def ellipsize(draw: ImageDraw.ImageDraw, text: str, f, max_width: float) -> str:
    if _text_width(draw, text, f) <= max_width:
        return text
    while text and _text_width(draw, text + "…", f) > max_width:
        text = text[:-1]
    return text + "…"


def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, f, max_width: float) -> list[str]:
    """Découpe un texte libre en lignes qui tiennent dans `max_width`."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if not current or _text_width(draw, candidate, f) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_art(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    size: int,
    weight: str = "bold",
    fill=(248, 250, 252, 255),
) -> None:
    """Dessine un texte avec la bonne écriture (latine ou arabe)."""
    art.draw_text(draw, xy, text, size, weight, fill)


def pill(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    f,
    fg,
    bg,
    pad_x: float = 14,
    pad_y: float = 6,
    max_width: Optional[float] = None,
) -> tuple[float, float]:
    if max_width:
        text = ellipsize(draw, text, f, max_width)
    w = _text_width(draw, text, f)
    x, y = xy
    h = f.size + pad_y * 2
    draw.rounded_rectangle((x, y, x + w + pad_x * 2, y + h), radius=h / 2, fill=bg)
    rendered, script = art.prepare(text)
    draw.text((x + pad_x, y + pad_y - f.size * 0.16), rendered, font=art.font(f.size, "semibold", script), fill=fg)
    return x + w + pad_x * 2, h


def cover(img: Image.Image, size: int) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), (size, size), method=Image.LANCZOS)


def round_avatar(img: Image.Image, size: int, ring: str = "#8B5CF6", ring_w: int = 6) -> Image.Image:
    size = int(size)
    img = cover(img, size)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(0.8))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    if ring_w:
        d = ImageDraw.Draw(out)
        d.ellipse((ring_w / 2, ring_w / 2, size - ring_w / 2, size - ring_w / 2), outline=art.hex_to_rgb(ring) + (255,), width=ring_w)
    return out


def placeholder_avatar(size: int, seed: int = 0) -> Image.Image:
    """Silhouette neutre (aucune image générée) quand un avatar est indisponible."""
    size = int(size)
    img = Image.new("RGB", (size, size), art.hex_to_rgb("#1E1B2E"))
    d = ImageDraw.Draw(img)
    d.ellipse(
        (size * 0.30, size * 0.16, size * 0.70, size * 0.56),
        fill=art.hex_to_rgb("#4C4464"),
    )
    d.ellipse(
        (size * 0.16, size * 0.62, size * 0.84, size * 1.10),
        fill=art.hex_to_rgb("#4C4464"),
    )
    return img


# ─────────────────────────────────────────────────────────────────────────
#  Cartes
# ─────────────────────────────────────────────────────────────────────────
def welcome_card(
    username: str,
    avatar: Optional[Image.Image],
    member_count: int,
    guild_name: str = "",
    key: str = "purple",
    message: str = "",
) -> Image.Image:
    """Carte de bienvenue : uniquement les données fournies par l'utilisateur.

    Aucun slogan n'est dessiné par défaut : `message` n'apparaît que s'il est
    transmis par l'appelant (commande `!welcome`).
    """
    W, H = 1024, 512
    guild_name = sanitize(guild_name) or sanitize(CONFIG.brand)
    bg = art.ambient_base((W, H), ["#0B0A12", "#2A1352", "#7C3AED", "#F472B6"], seed=3, angle=90).convert("RGB")
    d = ImageDraw.Draw(bg, "RGBA")
    art._scatter_sparkles(bg, ["#F8FAFC", "#C4B5FD", "#FDE68A"], 26, 21, (2, 12))

    # Cadre photo à droite
    av_size = 300
    avatar = avatar or placeholder_avatar(av_size, 5)
    framed = art.make_avatar_frame(avatar, av_size + 60, key).convert("RGBA")
    bg.paste(framed, (W - av_size - 150, (H - framed.height) // 2), framed)

    # Texte : uniquement le nom du serveur, le pseudo et le message fourni.
    art.sparkle(d, 82, 74, 14, (253, 230, 138, 255))
    f_title = fit_font(d, guild_name, 470, 52, "black")
    draw_art(d, (70, 68), guild_name, f_title.size, "black", (248, 250, 252, 255))

    art.sparkle(d, 88, 226, 13, (253, 230, 138, 255))
    safe_name = sanitize(username)
    f_name = fit_font(d, safe_name, 390, 46, "bold")
    pill(d, (106, 206), safe_name, f_name, (11, 10, 18, 255), (139, 92, 246, 235), max_width=400)
    if message:
        f_msg = _font_for(message, 22, "regular")
        y = 278
        for line in _wrap_lines(d, sanitize(message), f_msg, 520)[:3]:
            draw_art(d, (74, y), line, 22, "regular", (226, 232, 240, 220))
            y += 32

    pill(d, (72, 366), f"{member_count} MEMBRES", art.font(20, "semibold"), (11, 10, 18, 255), (34, 211, 238, 225))

    # Filet dégradé
    for i in range(420):
        col = art.mix("#22D3EE", "#F472B6", i / 420)
        d.line((72 + i, 432, 72 + i, 436), fill=art.hex_to_rgb(col) + (255,))
    art.sparkle(d, 80, 462, 8, (253, 230, 138, 210))
    short = sanitize(guild_name)
    f_footer = _font_for(short, 20, "medium")
    draw_art(d, (96, 450), ellipsize(d, short, f_footer, 380), 20, "medium", (196, 181, 253, 200))
    return bg.convert("RGB")


def profile_card(
    username: str,
    avatar: Optional[Image.Image],
    *,
    tag: str = "",
    stats: Sequence[tuple[str, str]] = (),
    key: str = "purple",
    subtitle: str = "",
) -> Image.Image:
    W, H = 1024, 512
    bg = art.ambient_base((W, H), ["#0B0A12", "#1E1B4B", "#5B21B6", "#22D3EE"], seed=9, angle=90).convert("RGB")
    art._scatter_sparkles(bg, ["#F8FAFC", "#C4B5FD", "#FDE68A", "#22D3EE"], 22, 4, (2, 14))
    d = ImageDraw.Draw(bg, "RGBA")

    avatar = avatar or placeholder_avatar(300, 2)
    framed = art.make_avatar_frame(avatar, 300, key).convert("RGBA")
    bg.paste(framed, (50, (H - 300) // 2), framed)

    left = 400

    art.sparkle(d, left + 10, 88, 9, (253, 230, 138, 240))
    draw_art(d, (left + 30, 74), "CARTE DE PROFIL", 20, "semibold", (196, 181, 253, 220))

    safe_name = sanitize(username)
    f_name = fit_font(d, safe_name, 560, 52, "black")
    draw_art(d, (left, 104), safe_name, f_name.size, "black", (248, 250, 252, 255))

    if tag:
        safe_tag = sanitize(tag)
        pill(
            d,
            (left, 186),
            safe_tag,
            _font_for(safe_tag, 20, "semibold"),
            (11, 10, 18, 255),
            art.hex_to_rgb(art.palette_for(key)[1]) + (240,),
            max_width=520,
        )
    if subtitle:
        safe_sub = sanitize(subtitle)
        draw_art(d, (left, 232), ellipsize(d, safe_sub, _font_for(safe_sub, 24, "medium"), 560), 24, "medium", (226, 232, 240, 210))

    # Statistiques en colonnes
    y = 288
    for i, (label, value) in enumerate(stats[:6]):
        col = i % 3
        row = i // 3
        bx = left + col * 196
        by = y + row * 96
        d.rounded_rectangle((bx, by, bx + 178, by + 78), radius=16, fill=(11, 10, 18, 150), outline=(255, 255, 255, 26))
        draw_art(d, (bx + 16, by + 14), label.upper(), 14, "semibold", (148, 163, 184, 230))
        safe_val = sanitize(str(value))
        draw_art(d, (bx + 16, by + 36), ellipsize(d, safe_val, _font_for(safe_val, 26, "bold"), 150), 26, "bold", (248, 250, 252, 255))

    for i in range(520):
        col = art.mix("#22D3EE", "#F472B6", i / 520)
        d.line((left + i, 486, left + i, 489), fill=art.hex_to_rgb(col) + (255,))
    return bg.convert("RGB")


def drop_card(title: str, pfp: Image.Image, author: str = "", key: str = "drop") -> Image.Image:
    W, H = 1024, 640
    bg = art.ambient_base((W, H), ["#0B0A12", "#2A1352", "#4C1D95", "#F472B6"], seed=17, angle=90).convert("RGB")
    art._scatter_sparkles(bg, ["#F8FAFC", "#C4B5FD", "#FDE68A"], 30, 9, (2, 14))
    d = ImageDraw.Draw(bg, "RGBA")

    pfp_size = 360
    framed = art.make_avatar_frame(pfp, pfp_size, key).convert("RGBA")
    bg.paste(framed, (72, (H - framed.height) // 2), framed)

    left = 520
    art.sparkle(d, left + 10, 166, 10, (253, 230, 138, 245))
    draw_art(d, (left + 32, 150), "DROP DU JOUR", 24, "semibold", (196, 181, 253, 235))
    draw_art(d, (left, 184), "LA PFP", 74, "black", (248, 250, 252, 255))
    draw_art(d, (left, 262), "DU MOMENT", 74, "black", (244, 114, 182, 255))

    for i in range(400):
        col = art.mix("#22D3EE", "#F472B6", i / 400)
        d.line((left, 356, left + i, 356), fill=art.hex_to_rgb(col) + (255,))

    safe_title = sanitize(title)
    draw_art(
        d,
        (left, 380),
        ellipsize(d, safe_title, _font_for(safe_title, 30, "bold"), 430),
        30,
        "bold",
        (248, 250, 252, 255),
    )
    if author:
        safe_author = sanitize(author)
        draw_art(
            d,
            (left, 428),
            "proposée par " + ellipsize(d, safe_author, _font_for(safe_author, 22, "medium"), 330),
            22,
            "medium",
            (196, 181, 253, 220),
        )
    draw_art(d, (left, 500), "!drop  pour la suivante", 20, "medium", (148, 163, 184, 215))
    return bg.convert("RGB")


def collage(images: Sequence[Image.Image], size: int = 1024, columns: int = 3) -> Image.Image:
    if not images:
        return Image.new("RGB", (size, size), art.hex_to_rgb("#0B0A12"))
    imgs = list(images[: columns * columns])
    n = len(imgs)
    rows = math.ceil(n / columns)
    gap = 12
    cell = (size - gap * (columns + 1)) // columns
    H = gap + rows * (cell + gap)
    canvas = Image.new("RGB", (size, H), art.hex_to_rgb("#0B0A12"))
    for i, im in enumerate(imgs):
        r, c = divmod(i, columns)
        x = gap + c * (cell + gap)
        y = gap + r * (cell + gap)
        tile = cover(im, cell)
        mask = Image.new("L", (cell, cell), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cell, cell), radius=18, fill=255)
        canvas.paste(tile, (x, y), mask)
    return canvas


def candidates_sheet(images_list: Sequence[Image.Image], size: int = 1024, columns: int = 5) -> Image.Image:
    """Planche numérotée des candidats d'un vote (une image = tous les choix)."""
    n = len(images_list)
    columns = max(1, min(columns, n))
    gap = 16
    cell = (size - gap * (columns + 1)) // columns
    header = 70
    footer = 46
    canvas = Image.new("RGB", (size, cell + gap * 2 + header + footer), art.hex_to_rgb("#0B0A12"))
    d = ImageDraw.Draw(canvas, "RGBA")
    draw_art(d, (gap + 4, 20), "VOTE · PFP DE LA SEMAINE", 30, "bold", (248, 250, 252, 255))
    art.sparkle(d, size - gap - 8, 38, 14, (253, 230, 138, 255))
    for i, im in enumerate(images_list[:columns]):
        x = gap + i * (cell + gap)
        y = header + gap
        tile = cover(im, cell)
        mask = Image.new("L", (cell, cell), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cell, cell), radius=16, fill=255)
        canvas.paste(tile, (x, y), mask)
        # Numéro en pastille
        badge = Image.new("RGBA", (cell, cell), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        r = cell * 0.13
        bd.ellipse((8, 8, 8 + 2 * r, 8 + 2 * r), fill=(11, 10, 18, 235), outline=(255, 255, 255, 90), width=2)
        f = art.font(int(r * 1.15), "black")
        tw = bd.textlength(str(i + 1), font=f)
        bd.text((8 + r - tw / 2, 8 + r - r * 0.62), str(i + 1), font=f, fill=(248, 250, 252, 255))
        canvas.paste(badge, (x, y), badge)
        draw_art(d, (x, y + cell + 10), f"Choix {i + 1}", 20, "semibold", (196, 181, 253, 235))
    return canvas


async def fetch_image(session: aiohttp.ClientSession, url: str, timeout: float = 12.0) -> Optional[Image.Image]:
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status != 200:
                return None
            data = await resp.read()
            if len(data) > 16 * 1024 * 1024:
                return None
        return await asyncio.to_thread(lambda: Image.open(io.BytesIO(data)).convert("RGB"))
    except Exception:
        return None


async def fetch_many(urls: Iterable[str], limit: int = 9) -> list[Image.Image]:
    urls = [u for u in urls][:limit]
    async with aiohttp.ClientSession() as session:
        results = await asyncio.gather(*(fetch_image(session, u) for u in urls))
    return [r for r in results if r is not None]
