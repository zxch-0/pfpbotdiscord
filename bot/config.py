from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .constants import BRAND_NAME

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Nom de référence du projet. Surchargé par SERVER_NAME (ou par le nom réel du
# serveur Discord dès que le bot y est connecté).
DEFAULT_BRAND = BRAND_NAME


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logging.warning("Valeur invalide pour %s=%r — valeur par défaut utilisée.", name, raw)
        return default


@dataclass(frozen=True)
class Config:
    # Nom du serveur de référence : utilisé dans les embeds et les cartes.
    brand_name: str = field(default_factory=lambda: os.getenv("SERVER_NAME", "").strip() or DEFAULT_BRAND)
    token: str = field(default_factory=lambda: os.getenv("DISCORD_TOKEN", "").strip())
    guild_id: int = field(default_factory=lambda: _int("GUILD_ID", 0))
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", "data").strip() or "data").resolve()
    )
    log_channel_id: int = field(default_factory=lambda: _int("LOG_CHANNEL_ID", 0))
    port: int = field(default_factory=lambda: _int("PORT", 8080))
    self_ping_url: str = field(default_factory=lambda: os.getenv("SELF_PING_URL", "").strip())
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip().upper())
    # Texte de présence du bot. Vide = aucune présence personnalisée.
    presence: str = field(default_factory=lambda: os.getenv("BOT_PRESENCE", "").strip())

    def display_name(self, guild) -> str:  # noqa: ANN001 — discord.Guild, sans importer discord
        """Nom à afficher : le serveur réel si disponible, sinon la marque configurée."""
        name = getattr(guild, "name", None) if guild is not None else None
        return (name or self.brand_name).strip() or DEFAULT_BRAND

    @property
    def brand(self) -> str:
        return self.brand_name

    @property
    def db_path(self) -> Path:
        return self.data_dir / "pfp_haven.sqlite3"

    @property
    def builds_dir(self) -> Path:
        return self.data_dir / "builds"

    @property
    def assets_dir(self) -> Path:
        return self.data_dir / "assets"

    @property
    def branding_dir(self) -> Path:
        return self.data_dir / "branding"

    @property
    def has_token(self) -> bool:
        return bool(self.token and self.token != "CHANGEME")


CONFIG = Config()


def brand(guild=None) -> str:  # noqa: ANN001 — discord.Guild ou None
    """Nom affiché du serveur : nom réel du serveur si connu, sinon `SERVER_NAME`."""
    return CONFIG.display_name(guild)