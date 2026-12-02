"""Bibliothèque d'images importées par l'utilisateur.

Aucun visuel n'est généré : toutes les PFP, cartes de drop, collages et votes
utilisent exclusivement les fichiers importés ici (`!import`).
"""

from __future__ import annotations

import io
import re
import secrets
from pathlib import Path
from typing import Optional

import discord
from PIL import Image

from .config import CONFIG

MAX_BYTES = 16 * 1024 * 1024
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def safe_theme(name: str) -> str:
    cleaned = re.sub(r"[^\w-]+", "-", str(name or "general").strip().lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    return (cleaned or "general")[:32]


def _safe_filename(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "image"
    return name[:80]


def theme_dir(guild_id: int, theme: str) -> Path:
    return CONFIG.assets_dir / str(guild_id) / safe_theme(theme)


def asset_path(row) -> Path:  # noqa: ANN001 — sqlite3.Row
    return CONFIG.assets_dir / str(row["guild_id"]) / row["filename"]


def _validate_image(data: bytes) -> None:
    if len(data) > MAX_BYTES:
        raise ValueError("Image trop lourde (16 Mo maximum).")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
    except Exception as exc:
        raise ValueError("Le fichier n'est pas une image valide.") from exc


def store_bytes(
    db,  # noqa: ANN001 — Database, évite l'import circulaire
    guild_id: int,
    theme: str,
    data: bytes,
    filename: str,
    title: str = "",
    author_id: Optional[int] = None,
) -> int:
    """Valide et enregistre une image importée. Retourne son ID."""
    _validate_image(data)
    theme = safe_theme(theme)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        ext = ".png"
    directory = theme_dir(guild_id, theme)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{secrets.token_hex(6)}_{_safe_filename(Path(filename).stem)}{ext}"
    relative = f"{theme}/{stored_name}"
    (directory / stored_name).write_bytes(data)
    return db.add_asset(guild_id, theme, relative, title=title or Path(filename).stem, author_id=author_id)


async def store_attachment(
    db,  # noqa: ANN001
    guild_id: int,
    theme: str,
    attachment: discord.Attachment,
    author_id: Optional[int] = None,
    title: str = "",
) -> int:
    if attachment.size and attachment.size > MAX_BYTES:
        raise ValueError(f"`{attachment.filename}` dépasse 16 Mo.")
    data = await attachment.read()
    return store_bytes(db, guild_id, theme, data, attachment.filename, title=title, author_id=author_id)


def delete_asset(db, guild_id: int, asset_id: int) -> bool:  # noqa: ANN001
    row = db.delete_asset(asset_id, guild_id)
    if row is None:
        return False
    try:
        asset_path(row).unlink(missing_ok=True)
    except OSError:
        pass
    return True


def read_asset(row) -> Optional[bytes]:  # noqa: ANN001
    try:
        return asset_path(row).read_bytes()
    except OSError:
        return None


def load_image(row) -> Optional[Image.Image]:  # noqa: ANN001
    data = read_asset(row)
    if data is None:
        return None
    try:
        return Image.open(io.BytesIO(data)).convert("RGB")
    except Exception:
        return None


def resolve_reference(db, guild_id: int, reference: str):  # noqa: ANN001
    """Résout une référence `asset:<id>` en ligne de base (ou None)."""
    if not reference.startswith("asset:"):
        return None
    raw = reference[len("asset:") :].strip()
    if not raw.isdigit():
        return None
    return db.get_asset(int(raw), guild_id)