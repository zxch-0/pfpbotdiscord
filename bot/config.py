from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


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
    token: str = field(default_factory=lambda: os.getenv("DISCORD_TOKEN", "").strip())
    guild_id: int = field(default_factory=lambda: _int("GUILD_ID", 0))
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", "data").strip() or "data").resolve()
    )
    log_channel_id: int = field(default_factory=lambda: _int("LOG_CHANNEL_ID", 0))
    port: int = field(default_factory=lambda: _int("PORT", 8080))
    self_ping_url: str = field(default_factory=lambda: os.getenv("SELF_PING_URL", "").strip())
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip().upper())
    gallery_seed_count: int = field(default_factory=lambda: max(0, min(4, _int("GALLERY_SEED_COUNT", 2))))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "pfp_haven.sqlite3"

    @property
    def has_token(self) -> bool:
        return bool(self.token and self.token != "CHANGEME")


CONFIG = Config()
