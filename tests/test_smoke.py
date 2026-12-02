"""Tests de fumée : build custom, base, images et chargement des cogs.

Aucun token Discord n'est nécessaire.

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

from bot import art, assets, images  # noqa: E402
from bot import build_editor as editor  # noqa: E402
from bot.blueprint import BuildError, load_build, parse_build, save_build  # noqa: E402
from bot.database import Database  # noqa: E402


# ── build custom ─────────────────────────────────────────────────────────
def _sample_build() -> dict:
    data: dict = {"version": 1}
    owner = editor.add_role(
        data, "Owner", color="#FBBF24", permissions=["administrator"], hoist=True
    )
    member = editor.add_role(data, "Membre", color="#C4B5FD", hoist=False)
    category = editor.add_category(data, "Accueil")
    rules = editor.add_channel(data, "Accueil", "regles", "text", topic="Lis les règles")
    editor.add_channel(data, "Accueil", "general", "text", theme="anime")
    editor.add_channel(data, "Accueil", "Vocal", "voice")
    editor.add_channel(data, "Accueil", "Idees", "forum", tags=["Ouvert", "Ferme"])
    editor.set_permission(data, "regles", "@everyone", {"view_channel": True, "send_messages": False})
    editor.set_permission(data, "regles", member["key"], {"view_channel": True})
    editor.set_setting(data, "member_role", member["key"])
    editor.set_setting(data, "rules_channel", rules["key"])
    editor.add_message(
        data, rules["key"], "Règles", "Bienvenue", button="rules", button_label="Accepter"
    )
    editor.add_menu(data, rules["key"], "Rôles", "Choisis", [owner["key"], member["key"]])
    editor.add_emoji(data, "logo", "logo.png")
    editor.add_automod(data, "Anti-invite", kind="keyword", keywords=["discord.gg/*"], action="block")
    editor.set_server(data, name="Serveur custom", icon="icon.png")
    assert category["key"] == "accueil"
    return data


def test_build_parse_and_roundtrip(tmp_path: Path):
    data = _sample_build()
    spec = parse_build(data)
    assert spec.summary().startswith("**2** rôles")
    assert spec.channel_for_theme("anime") is not None
    assert spec.channel_for_theme("inconnu") is None

    db = Database(tmp_path / "build.db")
    save_build(db, 42, data)
    loaded = load_build(db, 42)
    assert loaded is not None
    assert loaded.summary() == spec.summary()
    assert db.get_build(42)


def test_build_validation():
    data = {"version": 1}
    editor.add_role(data, "Bad", permissions=["permission_inexistante"])
    with pytest.raises(BuildError):
        parse_build(data)

    data = {"version": 1}
    editor.add_category(data, "Cat")
    editor.add_channel(data, "Cat", "salon", "type_invalide")
    with pytest.raises(BuildError):
        parse_build(data)

    data = {"version": 1}
    editor.add_category(data, "Cat")
    editor.add_channel(data, "Cat", "salon")
    editor.set_permission(data, "salon", "@everyone", {"permission_inexistante": True})
    with pytest.raises(BuildError):
        parse_build(data)


def test_wipe_plan_orders_and_keeps():
    """Tous les salons partent, catégories en dernier, `garder` est respecté."""
    from types import SimpleNamespace

    from bot import cleanup

    text = SimpleNamespace(id=1, name="general", type=discord.ChannelType.text)
    voice = SimpleNamespace(id=2, name="vocal", type=discord.ChannelType.voice)
    forum = SimpleNamespace(id=3, name="idees", type=discord.ChannelType.forum)
    category = SimpleNamespace(id=4, name="Accueil", type=discord.ChannelType.category)
    keep = SimpleNamespace(id=5, name="logs", type=discord.ChannelType.text)

    plan = cleanup.plan_deletions([text, category, voice, forum, keep], [keep.id])
    assert keep not in plan
    assert plan[-1] is category
    assert {c.id for c in plan} == {1, 2, 3, 4}

    assert cleanup.summary(plan) == (
        "**1** salon texte · **1** salon vocal · **1** forum · **1** catégorie"
    )
    assert cleanup.summary([text, text]) == "**2** salons texte"
    assert cleanup.summary([]) == ""


def test_build_button_requires_user_text():
    """Un bouton du build n'a aucune étiquette par défaut : elle vient de toi."""
    data: dict = {"version": 1}
    editor.add_category(data, "Cat")
    editor.add_channel(data, "Cat", "salon")
    editor.add_message(data, "salon", "Titre", "Texte", button="rules")
    with pytest.raises(BuildError):
        parse_build(data)

    editor.find_message(data, "titre")["button_label"] = "Accepter"
    spec = parse_build(data)
    assert spec.messages[0].button == "rules"
    assert spec.messages[0].button_label == "Accepter"


def test_build_settings_only_explicit():
    """Un réglage absent du build n'est jamais inventé ni écrasé."""
    data: dict = {"version": 1}
    editor.add_role(data, "Membre")
    editor.add_category(data, "Cat")
    editor.add_channel(data, "Cat", "regles")
    editor.set_setting(data, "member_role", "membre")
    spec = parse_build(data)
    assert spec.settings.configured == frozenset({"member_role"})
    assert "rules_channel" not in spec.settings.configured


def test_build_editor_unique_keys():
    data: dict = {"version": 1}
    a = editor.add_role(data, "Membre")
    b = editor.add_role(data, "Membre 2")
    assert a["key"] != b["key"]
    cat = editor.add_category(data, "Cat")
    ch = editor.add_channel(data, cat["key"], "general")
    assert editor.find_channel(data, ch["key"])[1]["name"] == "general"
    editor.remove_channel(data, ch["key"])
    assert editor.find_channel(data, ch["key"]) is None


# ── base de données ──────────────────────────────────────────────────────
def test_database_roundtrip(tmp_path: Path):
    db = Database(tmp_path / "test.db")
    db.ensure_guild(42)
    db.set_setting(42, drop_channel=123, log_channel=456, muted_role=789)
    row = db.get_guild(42)
    assert row["drop_channel"] == 123
    assert row["muted_role"] == 789

    item_id = db.add_item(42, 999, 1, "Test")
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

    db.set_build_object(42, "role", "owner", 100)
    assert db.get_build_object(42, "role", "owner")["discord_id"] == 100
    assert len(db.build_objects(42, "role")) == 1
    db.delete_build_object(42, "role", "owner")
    assert db.get_build_object(42, "role", "owner") is None

    db.reset_guild(42)
    assert db.get_guild(42) is None


# ── bibliothèque d'images importées ─────────────────────────────────────
def _png_bytes(color=(255, 0, 0), size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_assets_import_and_random(tmp_path: Path, monkeypatch):
    from bot.config import CONFIG

    monkeypatch.setattr(CONFIG.__class__, "data_dir", property(lambda self: tmp_path), raising=False)
    db = Database(tmp_path / "assets.db")
    first = assets.store_bytes(db, 1, "Anime", _png_bytes(), "rouge.png", title="Rouge", author_id=7)
    second = assets.store_bytes(db, 1, "anime", _png_bytes((0, 0, 255)), "bleu.png", title="Bleu")
    assert first > 0 and second > first
    assert db.count_assets(1) == 2
    assert db.count_assets(1, "anime") == 2
    assert {name for name, _ in db.asset_themes(1)} == {"anime"}
    assert db.random_asset(1, "anime") is not None
    row = db.get_asset(first, 1)
    assert assets.asset_path(row).is_file()
    assert assets.load_image(row).size == (64, 64)
    assert assets.delete_asset(db, 1, first) is True
    assert db.count_assets(1) == 1
    assert not assets.asset_path(row).exists()


def test_asset_rejects_non_image(tmp_path: Path, monkeypatch):
    from bot.config import CONFIG

    monkeypatch.setattr(CONFIG.__class__, "data_dir", property(lambda self: tmp_path), raising=False)
    db = Database(tmp_path / "assets.db")
    with pytest.raises(ValueError):
        assets.store_bytes(db, 1, "test", b"pas une image", "fake.png")


# ── images (uniquement à partir de fichiers fournis) ────────────────────
def _assert_png(raw: bytes) -> Image.Image:
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(raw) < 8 * 1024 * 1024
    return Image.open(io.BytesIO(raw))


def test_art_outputs():
    base = Image.new("RGB", (256, 256), (120, 80, 200))
    frame = _assert_png(art.to_bytes(art.make_avatar_frame(base, 640, "purple")))
    assert frame.size == (640, 640)
    placeholder = images.placeholder_avatar(128)
    assert placeholder.size == (128, 128)


def test_cards():
    avatar = Image.new("RGB", (256, 256), (200, 120, 80))
    welcome = _assert_png(art.to_bytes(images.welcome_card("Zxch", avatar, 100)))
    assert welcome.size == (1024, 512)
    profile = _assert_png(
        art.to_bytes(
            images.profile_card("Zxch", avatar, tag="Artiste", stats=[("PFP", "12"), ("Drops", "3")])
        )
    )
    assert profile.size == (1024, 512)
    drop = _assert_png(art.to_bytes(images.drop_card("Test", avatar)))
    assert drop.size == (1024, 640)
    grid = _assert_png(art.to_bytes(images.collage([avatar] * 4, size=512, columns=2)))
    assert grid.size[0] == 512


def test_cards_handle_exotic_names():
    raw = art.to_bytes(images.welcome_card("✦λ★🖤『Zxch』", None, 3))
    assert _assert_png(raw)


def test_no_generated_pfp_engine():
    """Les générateurs de visuels d'exemple ont été retirés."""
    assert not hasattr(art, "make_abstract")
    assert not hasattr(art, "make_icon")
    assert not hasattr(art, "make_banner")
    assert not hasattr(art, "emoji_png")


def test_arabic_rendering():
    rendered, script = art.prepare("زاك (pfps)")
    assert script == "arabic"
    assert art.is_rtl("زاك")
    f = art.font(48, "black", "arabic")
    assert f.getname()[0].startswith("Noto Sans Arabic")
    from fontTools.ttLib import TTFont  # noqa: PLC0415 — dépendance de test optionnelle

    cmap = TTFont(art.FONT_DIR / art._ARABIC_FONTS["black"]).getBestCmap()
    for ch in rendered.replace(" ", ""):
        assert ord(ch) in cmap, f"glyphe manquant : {ch!r}"


def test_gradient_no_banding_artifacts():
    img = art.gradient((256, 256), ["#000000", "#FFFFFF"], angle=45)
    assert img.size == (256, 256)
    img = art.gradient((256, 256), ["#8B5CF6", "#F472B6"], angle=90)
    assert img.getpixel((5, 250)) != img.getpixel((5, 5))
    column = {img.getpixel((128, y)) for y in range(256)}
    assert len(column) > 40


# ── chargement du bot ────────────────────────────────────────────────────
COGS = ("build", "gallery", "social", "admin", "help")


def test_all_cogs_load(monkeypatch, tmp_path: Path):
    import main as entry

    monkeypatch.setattr(entry.CONFIG.__class__, "data_dir", property(lambda self: tmp_path), raising=False)
    bot = entry.PfpBot()
    bot.db = Database(tmp_path / "bot.db")

    async def run() -> list[str]:
        for cog in COGS:
            await bot.load_extension(f"bot.cogs.{cog}")
        names = sorted(c.name for c in bot.commands)
        await bot.http.close()
        return names

    names = asyncio.run(run())
    expected = {
        "pfp", "gallery", "themes", "save", "collection", "build", "help",
        "profile", "vote", "submit", "import", "assets", "delasset",
    }
    assert expected <= set(names), f"commandes manquantes : {expected - set(names)}"
    assert len(names) >= 40


def test_slash_commands_have_descriptions():
    import main as entry

    bot = entry.PfpBot()

    async def run() -> list[discord.app_commands.AppCommand]:
        for cog in COGS:
            await bot.load_extension(f"bot.cogs.{cog}")
        cmds = list(bot.tree.get_commands())
        await bot.http.close()
        return cmds

    cmds = asyncio.run(run())
    assert len(cmds) >= 20
    for cmd in cmds:
        assert cmd.description, f"la commande /{cmd.name} n'a pas de description"


def test_build_subcommands_registered():
    import main as entry

    bot = entry.PfpBot()

    async def run():
        await bot.load_extension("bot.cogs.build")
        build = next(c for c in bot.tree.get_commands() if c.name == "build")
        names = {c.name for c in build.commands}
        await bot.http.close()
        return names

    names = asyncio.run(run())
    assert {"apply", "prune", "show", "reset", "role", "category", "channel", "perm", "set", "message", "menu", "server", "emoji", "automod"} <= names


def test_render_blueprint_is_valid():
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

# ── build automatique ────────────────────────────────────────────────────
def test_autobuild_preset_design():
    from bot import preset
    from bot.blueprint import SPACE_FILLER, discord_channel_name

    assert preset.fraktur("Règles") == "𝕽è𝖌𝖑𝖊𝖘"
    assert preset.styled("📕", "Règles") == ".ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘"

    # Les salons textuels n'acceptent pas les espaces : le remplissage U+3164
    # garde exactement le même visuel tout en étant accepté par Discord.
    text_name = discord_channel_name(preset.styled("📕", "Règles"), "text")
    assert " " not in text_name
    assert text_name == ".ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘".replace(" ", SPACE_FILLER)
    assert discord_channel_name(preset.styled("🔊", "Salon vocal"), "voice") == ".ᐟ.ᐟ | 🔊𝕾𝖆𝖑𝖔𝖓 𝖛𝖔𝖈𝖆𝖑"


def test_autobuild_preset_valid_without_pfp_channels():
    from bot import preset

    spec = parse_build(preset.build_preset())
    assert spec.categories
    assert spec.roles
    names = [c.name for cat in spec.categories for c in cat.channels]
    assert any("𝕽è𝖌𝖑𝖊𝖘" in name for name in names)
    # Les salons PFP sont volontairement laissés à l'utilisateur.
    assert not any("pfp" in name.lower() for name in names)
    assert not any("galerie" in name.lower() for name in names)
    assert all(name.startswith(preset.PREFIX) for name in names)
    assert spec.settings.member_role == "membre"
    assert spec.settings.rules_channel == "regles"
    assert spec.messages[0].button == "rules"


def test_autobuild_install_once(tmp_path: Path):
    from bot import autobuild, preset

    db = Database(tmp_path / "auto.db")
    assert autobuild.should_install(db, 7) is True
    save_build(db, 7, preset.build_preset())
    assert autobuild.should_install(db, 7) is False

    other = Database(tmp_path / "auto2.db")
    autobuild.set_enabled(other, 8, False)
    assert autobuild.is_enabled(other, 8) is False
    assert autobuild.should_install(other, 8) is False
    autobuild.mark_done(other, 9)
    assert autobuild.should_install(other, 9) is False


def test_autobuild_command_registered():
    import main as entry

    bot = entry.PfpBot()

    async def run():
        await bot.load_extension("bot.cogs.build")
        auto = next(c for c in bot.tree.get_commands() if c.name == "autobuild")
        names = {c.name for c in auto.commands}
        await bot.http.close()
        return names

    names = asyncio.run(run())
    assert {"install", "on", "off", "show"} <= names


def test_autobuild_installs_on_ready(monkeypatch, tmp_path: Path):
    """Le bot installe le build tout seul, sans commande, une seule fois."""
    from types import SimpleNamespace

    from bot import autobuild
    from bot.blueprint import load_build
    from bot.builder import BuildReport

    db = Database(tmp_path / "auto.db")
    calls: list[int] = []

    class FakeBuilder:
        def __init__(self, bot):
            self.report = BuildReport(roles=1, categories=1, channels=1)

        async def run(self, guild, *, prune=False):
            calls.append(guild.id)
            return self.report

    monkeypatch.setattr(autobuild, "BlueprintBuilder", FakeBuilder)
    bot = SimpleNamespace(db=db, builder=None)
    perms = SimpleNamespace(manage_channels=True, manage_roles=True)
    guild = SimpleNamespace(
        id=123,
        name="Test",
        me=SimpleNamespace(guild_permissions=perms),
    )

    first = asyncio.run(autobuild.install(bot, guild))
    second = asyncio.run(autobuild.install(bot, guild))

    assert first is True
    assert second is False
    assert calls == [123]
    assert load_build(db, 123) is not None
