"""Build 100 % personnalisé, piloté uniquement par les commandes Discord.

Aucun salon, rôle ou message n'est imposé : le bot ne crée rien tant que
l'utilisateur n'a pas configuré son build avec `!build ...` puis `!build apply`.

La configuration est stockée en base (table `builds`) sous forme de document
JSON interne — l'utilisateur ne manipule jamais de fichier. Les `key` sont des
identifiants stables : renommer un salon/rôle via les commandes met à jour
l'existant au lieu de le recréer.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import CONFIG

VALID_CHANNEL_TYPES = {"text", "voice", "forum"}
VALID_BUTTONS = {"", "save", "rules"}
VALID_AUTOMOD_TYPES = {"keyword", "mention_spam", "preset"}
VALID_AUTOMOD_ACTIONS = {"block", "alert", "both"}
VALID_PRESETS = {"profanity", "sexual_content", "slurs"}


class BuildError(ValueError):
    """La configuration du build est invalide."""


def slugify(value: str, fallback: str = "item") -> str:
    value = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    return value[:48] or fallback


# Discord remplace les espaces U+0020 par des tirets dans les salons textuels
# et les forums. Le caractère U+3164 (remplisseur hangûl) a exactement le même
# rendu visuel mais n'est pas un espace Unicode : il est conservé tel quel.
SPACE_FILLER = "ㅤ"


def discord_channel_name(name: str, kind: str = "text") -> str:
    """Nom réellement utilisable sur Discord pour un salon du build.

    Catégories et salons vocaux gardent les espaces ; salons textuels et
    forums utilisent ``ㅤ`` (U+3164) pour conserver le design avec espaces.
    """
    if kind in ("text", "forum"):
        return str(name).replace(" ", SPACE_FILLER)
    return str(name)


def _as_dict(value: Any, where: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise BuildError(f"{where} doit être un objet JSON.")
    return value


def _as_list(value: Any, where: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise BuildError(f"{where} doit être une liste.")
    return value


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    return bool(value)


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _permissions_map(value: Any, where: str) -> dict[str, dict[str, bool]]:
    raw = _as_dict(value, where)
    out: dict[str, dict[str, bool]] = {}
    for target, perms in raw.items():
        perms = _as_dict(perms, f"{where}.{target}")
        out[str(target)] = {str(name): bool(allowed) for name, allowed in perms.items()}
    return out


@dataclass(frozen=True)
class ServerSpec:
    name: str = ""
    description: str = ""
    icon: str = ""
    banner: str = ""


@dataclass(frozen=True)
class RoleSpec:
    key: str
    name: str
    color: str = "#99AAB5"
    permissions: tuple[str, ...] = ()
    hoist: bool = False
    mentionable: bool = False


@dataclass(frozen=True)
class ChannelSpec:
    key: str
    name: str
    kind: str = "text"
    topic: str = ""
    slowmode: int = 0
    nsfw: bool = False
    theme: str = ""
    tags: tuple[str, ...] = ()
    permissions: dict[str, dict[str, bool]] = field(default_factory=dict)


@dataclass(frozen=True)
class CategorySpec:
    key: str
    name: str
    permissions: dict[str, dict[str, bool]] = field(default_factory=dict)
    channels: tuple[ChannelSpec, ...] = ()


@dataclass(frozen=True)
class SettingsSpec:
    member_role: str = ""
    staff_role: str = ""
    muted_role: str = ""
    log_channel: str = ""
    drop_channel: str = ""
    gallery_channel: str = ""
    submission_channel: str = ""
    welcome_channel: str = ""
    rules_channel: str = ""
    roles_channel: str = ""
    # Champs explicitement définis via `!build set` (les autres ne sont pas touchés).
    configured: frozenset[str] = frozenset()


@dataclass(frozen=True)
class MessageSpec:
    key: str
    channel: str
    title: str = ""
    description: str = ""
    color: str = "#8B5CF6"
    footer: str = ""
    image: str = ""
    button: str = ""
    button_label: str = ""
    button_emoji: str = ""


@dataclass(frozen=True)
class RoleMenuSpec:
    key: str
    channel: str
    title: str
    description: str = ""
    color: str = "#8B5CF6"
    roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class EmojiSpec:
    key: str
    name: str
    image: str


@dataclass(frozen=True)
class AutomodSpec:
    key: str
    name: str
    kind: str = "keyword"
    keywords: tuple[str, ...] = ()
    mention_limit: int = 6
    presets: tuple[str, ...] = ()
    action: str = "block"
    alert_channel: str = ""
    exempt_roles: tuple[str, ...] = ()
    exempt_channels: tuple[str, ...] = ()


@dataclass(frozen=True)
class BuildSpec:
    version: int = 1
    server: ServerSpec = field(default_factory=ServerSpec)
    roles: tuple[RoleSpec, ...] = ()
    categories: tuple[CategorySpec, ...] = ()
    settings: SettingsSpec = field(default_factory=SettingsSpec)
    messages: tuple[MessageSpec, ...] = ()
    role_menus: tuple[RoleMenuSpec, ...] = ()
    emojis: tuple[EmojiSpec, ...] = ()
    automod: tuple[AutomodSpec, ...] = ()

    def keys(self, kind: str) -> set[str]:
        if kind == "role":
            return {r.key for r in self.roles}
        if kind == "category":
            return {c.key for c in self.categories}
        if kind == "channel":
            return {ch.key for c in self.categories for ch in c.channels}
        if kind == "message":
            return {m.key for m in self.messages} | {f"rolemenu:{m.key}" for m in self.role_menus}
        if kind == "emoji":
            return {e.key for e in self.emojis}
        if kind == "automod":
            return {a.key for a in self.automod}
        return set()

    def channel_for_theme(self, theme: str) -> ChannelSpec | None:
        theme = theme.strip().lower()
        if not theme:
            return None
        for cat in self.categories:
            for ch in cat.channels:
                if ch.theme.strip().lower() == theme:
                    return ch
        return None

    def summary(self) -> str:
        channels = sum(len(c.channels) for c in self.categories)
        return (
            f"**{len(self.roles)}** rôles · **{len(self.categories)}** catégories · "
            f"**{channels}** salons · **{len(self.messages)}** messages · "
            f"**{len(self.role_menus)}** menus · **{len(self.emojis)}** emojis"
        )


# ─────────────────────────────────────────────────────────────────────────
#  Parsing / validation
# ─────────────────────────────────────────────────────────────────────────
def _unique(items: list[tuple[str, str]], where: str) -> None:
    seen: set[str] = set()
    for key, label in items:
        if key in seen:
            raise BuildError(f"Clé dupliquée dans {where} : `{key}` ({label}).")
        seen.add(key)


def parse_build(data: Any) -> BuildSpec:
    root = _as_dict(data, "build")
    version = _as_int(root.get("version", 1), 1)

    server_raw = _as_dict(root.get("server"), "server")
    server = ServerSpec(
        name=_as_str(server_raw.get("name")),
        description=_as_str(server_raw.get("description")),
        icon=_as_str(server_raw.get("icon")),
        banner=_as_str(server_raw.get("banner")),
    )

    roles: list[RoleSpec] = []
    for i, raw in enumerate(_as_list(root.get("roles"), "roles")):
        raw = _as_dict(raw, f"roles[{i}]")
        name = _as_str(raw.get("name")).strip()
        if not name:
            raise BuildError(f"roles[{i}] : `name` est obligatoire.")
        if len(name) > 100:
            raise BuildError(f"roles[{i}] : nom trop long ({len(name)} > 100).")
        key = slugify(raw.get("key") or name, "role")
        perms = tuple(str(p) for p in _as_list(raw.get("permissions"), f"roles[{i}].permissions"))
        unknown = [p for p in perms if p not in _valid_permissions()]
        if unknown:
            raise BuildError(f"Rôle `{name}` : permissions inconnues : {', '.join(unknown)}.")
        roles.append(
            RoleSpec(
                key=key,
                name=name,
                color=_as_str(raw.get("color"), "#99AAB5") or "#99AAB5",
                permissions=perms,
                hoist=_as_bool(raw.get("hoist")),
                mentionable=_as_bool(raw.get("mentionable")),
            )
        )
    _unique([(r.key, r.name) for r in roles], "roles")
    if len(roles) > 250:
        raise BuildError("Trop de rôles (max 250).")

    categories: list[CategorySpec] = []
    all_channels: list[ChannelSpec] = []
    for ci, raw in enumerate(_as_list(root.get("categories"), "categories")):
        raw = _as_dict(raw, f"categories[{ci}]")
        name = _as_str(raw.get("name")).strip()
        if not name:
            raise BuildError(f"categories[{ci}] : `name` est obligatoire.")
        cat = CategorySpec(
            key=slugify(raw.get("key") or name, "categorie"),
            name=name[:100],
            permissions=_permissions_map(raw.get("permissions"), f"categories[{ci}].permissions"),
        )
        channels: list[ChannelSpec] = []
        for hi, ch_raw in enumerate(_as_list(raw.get("channels"), f"categories[{ci}].channels")):
            ch_raw = _as_dict(ch_raw, f"categories[{ci}].channels[{hi}]")
            ch_name = _as_str(ch_raw.get("name")).strip()
            if not ch_name:
                raise BuildError(f"categories[{ci}].channels[{hi}] : `name` obligatoire.")
            kind = _as_str(ch_raw.get("type"), "text").lower() or "text"
            if kind not in VALID_CHANNEL_TYPES:
                raise BuildError(f"Salon `{ch_name}` : type `{kind}` invalide (text, voice, forum).")
            perms = _permissions_map(ch_raw.get("permissions"), f"{ch_name}.permissions")
            for target, values in perms.items():
                unknown = [p for p in values if p not in _valid_permissions()]
                if unknown:
                    raise BuildError(
                        f"Salon `{ch_name}` ({target}) : permissions inconnues : {', '.join(unknown)}."
                    )
            channels.append(
                ChannelSpec(
                    key=slugify(ch_raw.get("key") or ch_name, "salon"),
                    name=ch_name[:100],
                    kind=kind,
                    topic=_as_str(ch_raw.get("topic"))[:1024],
                    slowmode=max(0, min(21600, _as_int(ch_raw.get("slowmode"), 0))),
                    nsfw=_as_bool(ch_raw.get("nsfw")),
                    theme=_as_str(ch_raw.get("theme")).strip().lower(),
                    tags=tuple(
                        str(t)[:20] for t in _as_list(ch_raw.get("tags"), f"{ch_name}.tags")
                    )[:5],
                    permissions=perms,
                )
            )
        if len(channels) > 50:
            raise BuildError(f"Catégorie `{name}` : plus de 50 salons.")
        _unique([(c.key, c.name) for c in channels], f"catégorie {name}")
        categories.append(
            CategorySpec(key=cat.key, name=cat.name, permissions=cat.permissions, channels=tuple(channels))
        )
        all_channels.extend(channels)
    _unique([(c.key, c.name) for c in categories], "categories")
    _unique([(c.key, c.name) for c in all_channels], "salons")
    if len(categories) > 50:
        raise BuildError("Trop de catégories (max 50).")
    if len(all_channels) > 480:
        raise BuildError("Trop de salons (max 480, limite Discord 500).")

    settings_raw = _as_dict(root.get("settings"), "settings")
    setting_names = [name for name in SettingsSpec.__dataclass_fields__ if name != "configured"]
    settings = SettingsSpec(
        **{name: _as_str(settings_raw.get(name)) for name in setting_names},
        configured=frozenset(name for name in setting_names if name in settings_raw),
    )

    messages: list[MessageSpec] = []
    for i, raw in enumerate(_as_list(root.get("messages"), "messages")):
        raw = _as_dict(raw, f"messages[{i}]")
        channel = _as_str(raw.get("channel")).strip()
        if not channel:
            raise BuildError(f"messages[{i}] : `channel` est obligatoire.")
        button = _as_str(raw.get("button")).strip().lower()
        if button not in VALID_BUTTONS:
            raise BuildError(f"messages[{i}] : bouton `{button}` invalide (save, rules ou vide).")
        button_label = _as_str(raw.get("button_label")).strip()[:80]
        button_emoji = _as_str(raw.get("button_emoji")).strip()[:64]
        if button and not button_label and not button_emoji:
            raise BuildError(
                f"messages[{i}] : un bouton `{button}` exige une étiquette "
                "(`button_label`) ou un emoji (`button_emoji`), choisis par toi."
            )
        messages.append(
            MessageSpec(
                key=slugify(raw.get("key") or raw.get("title") or f"message-{i+1}", "message"),
                channel=channel,
                title=_as_str(raw.get("title"))[:256],
                description=_as_str(raw.get("description"))[:4000],
                color=_as_str(raw.get("color"), "#8B5CF6") or "#8B5CF6",
                footer=_as_str(raw.get("footer"))[:2048],
                image=_as_str(raw.get("image")),
                button=button,
                button_label=button_label,
                button_emoji=button_emoji,
            )
        )
    _unique([(m.key, m.title) for m in messages], "messages")

    role_menus: list[RoleMenuSpec] = []
    for i, raw in enumerate(_as_list(root.get("role_menus"), "role_menus")):
        raw = _as_dict(raw, f"role_menus[{i}]")
        channel = _as_str(raw.get("channel")).strip()
        if not channel:
            raise BuildError(f"role_menus[{i}] : `channel` est obligatoire.")
        roles_list = tuple(str(r) for r in _as_list(raw.get("roles"), f"role_menus[{i}].roles"))
        if len(roles_list) > 25:
            raise BuildError(f"role_menus[{i}] : 25 rôles maximum par menu.")
        role_menus.append(
            RoleMenuSpec(
                key=slugify(raw.get("key") or raw.get("title") or f"menu-{i+1}", "menu"),
                channel=channel,
                title=_as_str(raw.get("title"), "Rôles")[:256] or "Rôles",
                description=_as_str(raw.get("description"))[:4000],
                color=_as_str(raw.get("color"), "#8B5CF6") or "#8B5CF6",
                roles=roles_list,
            )
        )
    _unique([(m.key, m.title) for m in role_menus], "role_menus")

    emojis: list[EmojiSpec] = []
    for i, raw in enumerate(_as_list(root.get("emojis"), "emojis")):
        raw = _as_dict(raw, f"emojis[{i}]")
        name = _as_str(raw.get("name")).strip()
        image = _as_str(raw.get("image")).strip()
        if not name or not image:
            raise BuildError(f"emojis[{i}] : `name` et `image` sont obligatoires.")
        emojis.append(
            EmojiSpec(
                key=slugify(raw.get("key") or name, "emoji"),
                name=name[:32],
                image=image,
            )
        )
    _unique([(e.key, e.name) for e in emojis], "emojis")

    automod: list[AutomodSpec] = []
    for i, raw in enumerate(_as_list(root.get("automod"), "automod")):
        raw = _as_dict(raw, f"automod[{i}]")
        name = _as_str(raw.get("name")).strip()
        if not name:
            raise BuildError(f"automod[{i}] : `name` est obligatoire.")
        kind = _as_str(raw.get("type"), "keyword").strip().lower()
        if kind not in VALID_AUTOMOD_TYPES:
            raise BuildError(f"automod[{i}] : type `{kind}` invalide (keyword, mention_spam, preset).")
        action = _as_str(raw.get("action"), "block").strip().lower()
        if action not in VALID_AUTOMOD_ACTIONS:
            raise BuildError(f"automod[{i}] : action `{action}` invalide (block, alert, both).")
        presets = tuple(str(p) for p in _as_list(raw.get("presets"), f"automod[{i}].presets"))
        unknown = [p for p in presets if p not in VALID_PRESETS]
        if unknown:
            raise BuildError(f"automod[{i}] : presets inconnus : {', '.join(unknown)}.")
        automod.append(
            AutomodSpec(
                key=slugify(raw.get("key") or name, "automod"),
                name=name[:100],
                kind=kind,
                keywords=tuple(
                    str(k)[:60] for k in _as_list(raw.get("keywords"), f"automod[{i}].keywords")
                )[:1000],
                mention_limit=max(1, min(50, _as_int(raw.get("mention_limit"), 6))),
                presets=presets,
                action=action,
                alert_channel=_as_str(raw.get("alert_channel")),
                exempt_roles=tuple(str(r) for r in _as_list(raw.get("exempt_roles"), f"automod[{i}].exempt_roles")),
                exempt_channels=tuple(
                    str(c) for c in _as_list(raw.get("exempt_channels"), f"automod[{i}].exempt_channels")
                ),
            )
        )
    _unique([(a.key, a.name) for a in automod], "automod")

    return BuildSpec(
        version=version,
        server=server,
        roles=tuple(roles),
        categories=tuple(categories),
        settings=settings,
        messages=tuple(messages),
        role_menus=tuple(role_menus),
        emojis=tuple(emojis),
        automod=tuple(automod),
    )


def _valid_permissions() -> set[str]:
    try:
        import discord

        return set(discord.Permissions.VALID_FLAGS)
    except Exception:  # pragma: no cover - discord toujours présent en prod
        return set()


# ─────────────────────────────────────────────────────────────────────────
#  Stockage du build (base de données, aucun fichier à manipuler)
# ─────────────────────────────────────────────────────────────────────────
def build_assets_dir(guild_id: int) -> Path:
    """Dossier des images utilisées par le build (icône, bannière, messages)."""
    return CONFIG.builds_dir / str(guild_id)


def empty_build() -> dict:
    return {"version": 1}


def load_raw(db, guild_id: int) -> dict:  # noqa: ANN001 — Database
    raw = db.get_build(guild_id)
    if not raw:
        return empty_build()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BuildError(f"Configuration de build corrompue : {exc}") from exc
    return data if isinstance(data, dict) else empty_build()


def load_build(db, guild_id: int) -> BuildSpec | None:  # noqa: ANN001 — Database
    if not db.get_build(guild_id):
        return None
    return parse_build(load_raw(db, guild_id))


def save_build(db, guild_id: int, data: Any) -> BuildSpec:  # noqa: ANN001 — Database
    """Valide puis enregistre la configuration du build en base."""
    spec = parse_build(data)
    db.set_build(guild_id, json.dumps(data, ensure_ascii=False))
    return spec


def resolve_file(guild_id: int, reference: str) -> Path | None:
    """Résout une image locale du build (dossier data/builds/<guild_id>)."""
    if not reference or reference.startswith(("http://", "https://", "asset:")):
        return None
    base = build_assets_dir(guild_id)
    candidate = (base / reference).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None
