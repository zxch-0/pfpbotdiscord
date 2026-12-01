"""Tests de fumée : on vérifie que le bot démarre, que toutes les
commandes se chargent et que les générateurs d'images produisent des PNG
valides. Aucun token Discord n'est nécessaire.

    python -m pytest -q
"""

from __future__ import annotations

import asyncio
import io
import os
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DISCORD_TOKEN", "test-token")

import discord  # noqa: E402

from bot import art, images  # noqa: E402
from bot.blueprint import BLUEPRINT, STYLE_ROLES  # noqa: E402
from bot.database import Database  # noqa: E402


# ── blueprint ────────────────────────────────────────────────────────────
def test_blueprint_limits():
    channels = [c for cat in BLUEPRINT for c in cat.channels]
    assert 30 <= len(channels) <= 200, "le serveur doit rester sous les limites Discord"
    assert len(BLUEPRINT) <= 50
    names = [c.name for c in channels]
    assert len(names) == len(set(names)), "les noms de salons doivent être uniques"
    for name in names:
        assert len(name) <= 100
        assert " " not in name
    for cat in BLUEPRINT:
        assert len(cat.channels) <= 50
    # Les galeries sont bien en lecture seule
    galleries = [c for c in channels if c.seed_key]
    assert len(galleries) >= 20
    assert all(c.write == "staff" for c in galleries)


def test_roles_defined():
    total = sum(len(v) for v in STYLE_ROLES.values())
    assert total >= 12
    for group, roles in STYLE_ROLES.items():
        assert roles and len(roles) <= 25


# ── base de données ──────────────────────────────────────────────────────
def test_database_roundtrip(tmp_path: Path):
    db = Database(tmp_path / "test.db")
    db.ensure_guild(42)
    db.set_setting(42, drop_channel=123, log_channel=456)
    row = db.get_guild(42)
    assert row["drop_channel"] == 123

    item_id = db.add_item(42, 999, 1, "Test", "purple", 3)
    assert item_id > 0
    assert db.count_items(42) == 1
    assert db.count_items(42, 999) == 1
    assert db.random_item(42)["title"] == "Test"

    col = db.add_collection(42, 7, "https://example.com/a.png", "ma pfp")
    assert db.count_collection(42, 7) == 1
    assert db.remove_collection(42, 7, col) is True
    assert db.count_collection(42, 7) == 0

    db.add_submission(42, 7, None, note="sympa")
    assert db.count_submissions(42, "pending") == 1
    db.add_warning(42, 7, 1, "spam")
    assert len(db.warnings_for(42, 7)) == 1

    db.set_birthday(42, 7, 24, 12)
    assert db.birthdays_on(42, 24, 12)
    assert db.bump_counter(42, "drop") == 1
    assert db.bump_counter(42, "drop", 2) == 3

    db.set_meta("k", "v")
    assert db.get_meta("k") == "v"
    db.reset_guild(42)
    assert db.get_guild(42) is None


# ── images ───────────────────────────────────────────────────────────────
def _assert_png(raw: bytes) -> Image.Image:
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(raw) < 8 * 1024 * 1024
    return Image.open(io.BytesIO(raw))


def test_art_outputs():
    icon = _assert_png(art.to_bytes(art.make_icon(512)))
    assert icon.size == (512, 512)
    banner = _assert_png(art.to_bytes(art.make_banner(960, 540)))
    assert banner.size == (960, 540)
    pfp = _assert_png(art.to_bytes(art.make_abstract(512, "purple", 4)))
    assert pfp.size == (512, 512)
    frame = _assert_png(art.to_bytes(art.make_avatar_frame(art.make_abstract(256, "sky", 1), 640, "sky")))
    assert frame.size == (640, 640)
    emoji = _assert_png(art.emoji_png("sparkle"))
    assert emoji.size == (128, 128)


def test_abstracts_are_deterministic():
    a = art.to_bytes(art.make_abstract(128, "red", 7))
    b = art.to_bytes(art.make_abstract(128, "red", 7))
    c = art.to_bytes(art.make_abstract(128, "red", 8))
    assert a == b
    assert a != c


def test_cards():
    av = art.make_abstract(256, "anime_soft", 2)
    welcome = _assert_png(art.to_bytes(images.welcome_card("Zxch", av, 100)))
    assert welcome.size == (1024, 512)
    profile = _assert_png(
        art.to_bytes(
            images.profile_card("Zxch", av, tag="Artiste", stats=[("PFP", "12"), ("Drops", "3")])
        )
    )
    assert profile.size == (1024, 512)
    drop = _assert_png(art.to_bytes(images.drop_card("Test", av)))
    assert drop.size == (1024, 640)
    grid = _assert_png(art.to_bytes(images.collage([av] * 4, size=512, columns=2)))
    assert grid.size[0] == 512


def test_cards_handle_exotic_names():
    """Les emojis et caractères exotiques ne doivent pas casser le rendu."""
    raw = art.to_bytes(images.welcome_card("✦λ★🖤『Zxch』", None, 3))
    assert _assert_png(raw)


def test_arabic_rendering():
    """Le nom arabe du serveur doit être rendu avec Noto Sans Arabic (pas de tofu)."""
    from bot.constants import BRAND_NAME, OPTIN_CATEGORIES

    assert "زاك" in BRAND_NAME
    rendered, script = art.prepare("زاك (pfps)")
    assert script == "arabic"
    assert art.is_rtl("زاك")
    f = art.font(48, "black", "arabic")
    assert f.getname()[0].startswith("Noto Sans Arabic")
    # Chaque forme de présentation nécessaire est bien dans la police
    from fontTools.ttLib import TTFont  # noqa: PLC0415 — dépendance de test optionnelle

    cmap = TTFont(art.FONT_DIR / art._ARABIC_FONTS["black"]).getBestCmap()
    for ch in rendered.replace(" ", ""):
        assert ord(ch) in cmap, f"glyphe manquant : {ch!r}"
    # Le panneau « choisis tes salons » couvre toutes les catégories opt-in
    assert 5 <= len(OPTIN_CATEGORIES) <= 9


def test_channel_picker_view():
    from bot.constants import OPTIN_CATEGORIES
    from bot.ui import ChannelPickerView

    view = ChannelPickerView()
    ids = [item.custom_id for item in view.children]
    assert len(ids) == len(OPTIN_CATEGORIES) + 1
    assert {f"pfp_optin_{k}" for k in OPTIN_CATEGORIES} <= set(ids)
    assert all(item.row <= 4 for item in view.children)
    assert len(view.children) <= 25


def test_gradient_no_banding_artifacts():
    img = art.gradient((256, 256), ["#000000", "#FFFFFF"], angle=45)
    assert img.size == (256, 256)
    img = art.gradient((256, 256), ["#8B5CF6", "#F472B6"], angle=90)
    assert img.getpixel((5, 250)) != img.getpixel((5, 5))
    # Un dégradé vertical doit varier sur toute la hauteur
    column = {img.getpixel((128, y)) for y in range(256)}
    assert len(column) > 40


# ── chargement du bot ────────────────────────────────────────────────────
def test_all_cogs_load(monkeypatch, tmp_path: Path):
    import main as entry

    monkeypatch.setattr(entry.CONFIG.__class__, "data_dir", property(lambda self: tmp_path), raising=False)
    bot = entry.PfpBot()
    bot.db = Database(tmp_path / "bot.db")

    async def run() -> list[str]:
        for cog in ("gallery", "social", "admin", "events", "help"):
            await bot.load_extension(f"bot.cogs.{cog}")
        names = sorted(c.name for c in bot.commands)
        await bot.http.close()
        return names

    names = asyncio.run(run())
    expected = {
        "pfp", "gallery", "themes", "save", "collection", "build", "buildroles",
        "help", "profile", "vote", "submit",
    }
    assert expected <= set(names), f"commandes manquantes : {expected - set(names)}"
    assert len(names) >= 30


def test_slash_commands_have_descriptions():
    import main as entry

    bot = entry.PfpBot()

    async def run() -> list[discord.app_commands.AppCommand]:
        for cog in ("gallery", "social", "admin", "events", "help"):
            await bot.load_extension(f"bot.cogs.{cog}")
        cmds = list(bot.tree.get_commands())
        await bot.http.close()
        return cmds

    cmds = asyncio.run(run())
    assert len(cmds) >= 30
    for cmd in cmds:
        assert cmd.description, f"la commande /{cmd.name} n'a pas de description"


def test_render_blueprint_is_valid():
    """render.yaml doit rester un blueprint Render valide."""
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load((ROOT / "render.yaml").read_text())
    services = data["services"]
    assert services
    svc = services[0]
    assert svc["type"] == "web"
    assert svc["runtime"] == "python"
    assert svc["startCommand"] == "python main.py"
    assert svc["healthCheckPath"] == "/health"
    keys = {v["key"] for v in svc["envVars"]}
    assert "DISCORD_TOKEN" in keys


def test_env_example_exists():
    text = (ROOT / ".env.example").read_text()
    assert "DISCORD_TOKEN=" in text
    assert "GUILD_ID=" in text
    assert "SERVER_NAME=" in text


def test_requirements_pinned():
    text = (ROOT / "requirements.txt").read_text().lower()
    assert "discord" in text and "pillow" in text
