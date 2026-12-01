"""Cartes générées à la volée : bienvenue, profil, drop, collage."""

from __future__ import annotations

import asyncio
import io
import math
from typing import Iterable, Optional, Sequence

import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import art

# ─────────────────────────────────────────────────────────────────────────
#  Texte
# ─────────────────────────────────────────────────────────────────────────
# Les fontes Poppins n'ont pas les glyphes décoratifs : on les retire du rendu
# image (ils restent utilisés dans les embeds Discord).
_SAFE_EXTRA = {
    "·": "·", "•": "•", "—": "—", "«": "«", "»": "»", "…": "…", "€": "€", "&": "&",
    "’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "×": "x", "→": ">", "★": "*",
    "✦": "*", "❤": "<3", "♥": "<3", "✧": "*", "❀": "*", "☆": "*",
}


def sanitize(text: str) -> str:
    out = []
    for ch in str(text):
        if ord(ch) < 0x2000:
            out.append(ch)
        elif ch in _SAFE_EXTRA:
            out.append(_SAFE_EXTRA[ch])
        # le reste (emojis, symboles exotiques) est ignoré
    cleaned = "".join(out).strip()
    return cleaned or "—"


def _text_width(draw: ImageDraw.ImageDraw, text: str, f) -> float:
    try:
        return draw.textlength(text, font=f)
    except Exception:  # pragma: no cover
        return len(text) * f.size * 0.55


def wrap(draw: ImageDraw.ImageDraw, text: str, f, max_width: float) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if _text_width(draw, trial, f) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def ellipsize(draw: ImageDraw.ImageDraw, text: str, f, max_width: float) -> str:
    if _text_width(draw, text, f) <= max_width:
        return text
    while text and _text_width(draw, text + "…", f) > max_width:
        text = text[:-1]
    return text + "…"


def pill(draw: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, f, fg, bg, pad_x: float = 14, pad_y: float = 6) -> tuple[float, float]:
    w = _text_width(draw, text, f)
    x, y = xy
    h = f.size + pad_y * 2
    draw.rounded_rectangle((x, y, x + w + pad_x * 2, y + h), radius=h / 2, fill=bg)
    draw.text((x + pad_x, y + pad_y - f.size * 0.14), text, font=f, fill=fg)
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
    return art.make_abstract(size, "purple", seed)


# ─────────────────────────────────────────────────────────────────────────
#  Cartes
# ─────────────────────────────────────────────────────────────────────────
def welcome_card(
    username: str,
    avatar: Optional[Image.Image],
    member_count: int,
    guild_name: str = "PFP Haven",
    key: str = "purple",
    channel_count: int = 34,
) -> Image.Image:
    W, H = 1024, 512
    bg = art.ambient_base((W, H), ["#0B0A12", "#2A1352", "#7C3AED", "#F472B6"], seed=3, angle=90).convert("RGB")
    d = ImageDraw.Draw(bg, "RGBA")
    art._scatter_sparkles(bg, ["#F8FAFC", "#C4B5FD", "#FDE68A"], 26, 21, (2, 12))

    # Cadre photo à droite
    av_size = 300
    avatar = avatar or placeholder_avatar(av_size, 5)
    framed = art.make_avatar_frame(avatar, av_size + 60, key).convert("RGBA")
    bg.paste(framed, (W - av_size - 150, (H - framed.height) // 2), framed)

    # Texte
    f_small = art.font(22, "semibold")
    f_title = art.font(58, "black")
    f_name = art.font(46, "bold")
    f_body = art.font(22, "regular")

    d.text((70, 74), "BIENVENUE CHEZ", font=f_small, fill=(196, 181, 253, 235))
    art.sparkle(d, 82, 138, 14, (253, 230, 138, 255))
    d.text((104, 108), "PFP HAVEN", font=f_title, fill=(248, 250, 252, 255))

    art.sparkle(d, 88, 226, 13, (253, 230, 138, 255))
    pill(d, (106, 196), ellipsize(d, sanitize(username), f_name, 470), f_name, (11, 10, 18, 255), (139, 92, 246, 235))
    d.text((74, 278), "Prends tes rôles, choisis ta galerie et", font=f_body, fill=(226, 232, 240, 220))
    d.text((74, 310), "trouve la photo de profil parfaite.", font=f_body, fill=(226, 232, 240, 220))

    x2, _ = pill(d, (72, 366), f"{member_count} MEMBRES", art.font(20, "semibold"), (11, 10, 18, 255), (34, 211, 238, 225))
    pill(d, (x2 + 14, 366), f"{channel_count} SALONS", art.font(20, "semibold"), (11, 10, 18, 255), (244, 114, 182, 225))

    # Filet dégradé
    for i in range(420):
        col = art.mix("#22D3EE", "#F472B6", i / 420)
        d.line((72 + i, 432, 72 + i, 436), fill=art.hex_to_rgb(col) + (255,))
    art.sparkle(d, 80, 462, 8, (253, 230, 138, 210))
    d.text((96, 450), ellipsize(d, sanitize(guild_name), art.font(20, "medium"), 300), font=art.font(20, "medium"), fill=(196, 181, 253, 200))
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
    f_label = art.font(20, "semibold")
    f_name = art.font(52, "black")
    f_sub = art.font(24, "medium")
    f_stat = art.font(26, "bold")

    art.sparkle(d, left + 10, 88, 9, (253, 230, 138, 240))
    d.text((left + 30, 74), "CARTE DE PROFIL", font=f_label, fill=(196, 181, 253, 220))
    d.text((left, 104), ellipsize(d, sanitize(username), f_name, 560), font=f_name, fill=(248, 250, 252, 255))
    if tag:
        pill(d, (left, 176), ellipsize(d, sanitize(tag), art.font(20, "semibold"), 520), art.font(20, "semibold"), (11, 10, 18, 255), art.hex_to_rgb(art.palette_for(key)[1]) + (240,))
    if subtitle:
        d.text((left, 224), ellipsize(d, sanitize(subtitle), f_sub, 560), font=f_sub, fill=(226, 232, 240, 210))

    # Statistiques en colonnes
    y = 288
    for i, (label, value) in enumerate(stats[:6]):
        col = i % 3
        row = i // 3
        bx = left + col * 196
        by = y + row * 96
        d.rounded_rectangle((bx, by, bx + 178, by + 78), radius=16, fill=(11, 10, 18, 150), outline=(255, 255, 255, 26))
        d.text((bx + 16, by + 14), label.upper(), font=art.font(14, "semibold"), fill=(148, 163, 184, 230))
        d.text((bx + 16, by + 36), ellipsize(d, sanitize(str(value)), f_stat, 150), font=f_stat, fill=(248, 250, 252, 255))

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
    d.text((left + 32, 150), "DROP DU JOUR", font=art.font(24, "semibold"), fill=(196, 181, 253, 235))
    d.text((left, 184), "LA PFP", font=art.font(74, "black"), fill=(248, 250, 252, 255))
    d.text((left, 262), "DU MOMENT", font=art.font(74, "black"), fill=(244, 114, 182, 255))

    for i in range(400):
        col = art.mix("#22D3EE", "#F472B6", i / 400)
        d.line((left, 356 + 0, left + i, 356), fill=art.hex_to_rgb(col) + (255,))

    d.text((left, 380), ellipsize(d, sanitize(title), art.font(30, "bold"), 430), font=art.font(30, "bold"), fill=(248, 250, 252, 255))
    if author:
        d.text((left, 428), f"proposée par {ellipsize(d, sanitize(author), art.font(22, 'medium'), 360)}", font=art.font(22, "medium"), fill=(196, 181, 253, 220))
    d.text((left, 500), "!drop  pour la suivante", font=art.font(20, "medium"), fill=(148, 163, 184, 215))
    return bg.convert("RGB")


def collage(images: Sequence[Image.Image], size: int = 1024, columns: int = 3) -> Image.Image:
    if not images:
        return art.make_abstract(size, "purple", 0)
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
    d.text((gap + 4, 20), "VOTE · PFP DE LA SEMAINE", font=art.font(30, "bold"), fill=(248, 250, 252, 255))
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
        d.text((x, y + cell + 10), f"Choix {i + 1}", font=art.font(20, "semibold"), fill=(196, 181, 253, 235))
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
