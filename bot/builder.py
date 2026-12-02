"""Application du build custom sur un serveur Discord.

Le builder ne fait **rien par défaut** : il applique uniquement la configuration
construite avec les commandes `!build ...` (stockée en base). Il est idempotent :
les objets sont retrouvés par leur clé stable, renommés/mis à jour si besoin.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from typing import Optional

import aiohttp
import discord

from . import assets as asset_lib
from .blueprint import (
    AutomodSpec,
    BuildError,
    BuildSpec,
    ChannelSpec,
    MessageSpec,
    RoleMenuSpec,
    RoleSpec,
    discord_channel_name,
    load_build,
    resolve_file,
)
from .ui import BuildButtonView, embed

log = logging.getLogger("pfp.builder")


def build_button_id(guild_id: int, key: str) -> str:
    """custom_id stable d'un bouton de message du build."""
    return f"pfp_msg_{guild_id}_{key}"[:100]


@dataclass
class BuildReport:
    roles: int = 0
    categories: int = 0
    channels: int = 0
    messages: int = 0
    emojis: int = 0
    automod: int = 0
    pruned: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [
            f"**{self.roles}** rôles",
            f"**{self.categories}** catégories",
            f"**{self.channels}** salons",
            f"**{self.messages}** messages",
            f"**{self.emojis}** emojis",
            f"**{self.automod}** règles AutoMod",
        ]
        if self.pruned:
            parts.append(f"**{self.pruned}** supprimés")
        return " · ".join(parts)


class BlueprintBuilder:
    def __init__(self, bot) -> None:  # noqa: ANN001 — évite l'import circulaire
        self.bot = bot
        self.db = bot.db
        self.report = BuildReport()

    @property
    def brand(self) -> str:
        return self.bot.brand

    # ── point d'entrée ───────────────────────────────────────────────────
    async def run(self, guild: discord.Guild, *, prune: bool = False) -> BuildReport:
        self.report = BuildReport()
        spec = load_build(self.db, guild.id)
        if spec is None:
            raise BuildError(
                "Aucun build configuré. Utilise les commandes `!build ...` "
                "(rôles, salons, messages…) puis `!build apply`."
            )

        role_map = await self._roles(guild, spec)
        channel_map = await self._categories_and_channels(guild, spec, role_map)
        await self._settings(guild, spec, role_map, channel_map)
        await self._server(guild, spec)
        await self._emojis(guild, spec)
        await self._messages(guild, spec, channel_map)
        await self._role_menus(guild, spec, channel_map)
        await self._automod(guild, spec)
        if prune:
            await self._prune(guild, spec)

        row = self.db.get_guild(guild.id)
        version = int((row["build_version"] if row else 0) or 0) + 1
        self.db.set_setting(guild.id, build_version=version)
        return self.report

    # ── résolution des références ────────────────────────────────────────
    def _role_by_ref(self, guild: discord.Guild, ref: str, role_map: dict[str, discord.Role]):
        if not ref:
            return None
        if ref in role_map:
            return role_map[ref]
        role = discord.utils.get(guild.roles, name=ref)
        if role:
            return role
        if ref.isdigit():
            return guild.get_role(int(ref))
        row = self.db.get_build_object(guild.id, "role", ref)
        if row:
            return guild.get_role(int(row["discord_id"]))
        return None

    def _channel_by_ref(self, guild: discord.Guild, ref: str):
        if not ref:
            return None
        row = self.db.get_build_object(guild.id, "channel", ref)
        if row:
            channel = guild.get_channel(int(row["discord_id"]))
            if channel:
                return channel
        channel = discord.utils.get(guild.channels, name=ref)
        if channel is None:
            # Les salons textuels/forums stockent les espaces en U+3164.
            channel = discord.utils.get(
                guild.channels, name=discord_channel_name(ref, "text")
            )
        if channel:
            return channel
        if ref.isdigit():
            return guild.get_channel(int(ref))
        return None

    def _overwrites(self, guild: discord.Guild, permissions: dict, role_map: dict[str, discord.Role]):
        overwrites: dict = {}
        for target, values in permissions.items():
            if target == "@everyone":
                obj = guild.default_role
            else:
                obj = self._role_by_ref(guild, target, role_map)
            if obj is None:
                self.report.warnings.append(f"Permissions : cible `{target}` introuvable.")
                continue
            overwrites[obj] = discord.PermissionOverwrite(**values)
        return overwrites

    # ── rôles ────────────────────────────────────────────────────────────
    async def _roles(self, guild: discord.Guild, spec: BuildSpec) -> dict[str, discord.Role]:
        role_map: dict[str, discord.Role] = {}
        for role_spec in spec.roles:
            role = await self._sync_role(guild, role_spec)
            if role:
                role_map[role_spec.key] = role
        return role_map

    async def _sync_role(self, guild: discord.Guild, spec: RoleSpec) -> Optional[discord.Role]:
        row = self.db.get_build_object(guild.id, "role", spec.key)
        role = guild.get_role(int(row["discord_id"])) if row else None
        if role is None:
            role = discord.utils.get(guild.roles, name=spec.name)
        perms = discord.Permissions(**{name: True for name in spec.permissions})
        colour = _colour(spec.color)
        try:
            if role is None:
                role = await guild.create_role(
                    name=spec.name,
                    colour=colour,
                    permissions=perms,
                    hoist=spec.hoist,
                    mentionable=spec.mentionable,
                    reason="Build custom",
                )
                self.report.roles += 1
            else:
                kwargs = {
                    "name": spec.name,
                    "colour": colour,
                    "hoist": spec.hoist,
                    "mentionable": spec.mentionable,
                }
                if not role.managed and role != guild.default_role:
                    kwargs["permissions"] = perms
                await role.edit(**kwargs, reason="Build custom")
            self.db.set_build_object(guild.id, "role", spec.key, role.id)
            return role
        except discord.Forbidden:
            self.report.errors.append(f"Rôle **{spec.name}** : permissions insuffisantes.")
        except discord.HTTPException as exc:
            self.report.warnings.append(f"Rôle **{spec.name}** non appliqué ({exc.status}).")
        return role

    # ── catégories / salons ──────────────────────────────────────────────
    async def _categories_and_channels(
        self, guild: discord.Guild, spec: BuildSpec, role_map: dict[str, discord.Role]
    ) -> dict[str, discord.abc.GuildChannel]:
        channel_map: dict[str, discord.abc.GuildChannel] = {}
        for cat_spec in spec.categories:
            category = await self._sync_category(guild, cat_spec, role_map)
            for ch_spec in cat_spec.channels:
                channel = await self._sync_channel(guild, category, ch_spec, role_map)
                if channel:
                    channel_map[ch_spec.key] = channel
        return channel_map

    async def _sync_category(self, guild: discord.Guild, spec, role_map):
        row = self.db.get_build_object(guild.id, "category", spec.key)
        category = guild.get_channel(int(row["discord_id"])) if row else None
        if not isinstance(category, discord.CategoryChannel):
            category = discord.utils.get(guild.categories, name=spec.name)
        overwrites = self._overwrites(guild, spec.permissions, role_map)
        try:
            if category is None:
                category = await guild.create_category(
                    spec.name, overwrites=overwrites, reason="Build custom"
                )
                self.report.categories += 1
            else:
                await category.edit(name=spec.name, overwrites=overwrites, reason="Build custom")
            self.db.set_build_object(guild.id, "category", spec.key, category.id)
            return category
        except discord.Forbidden:
            self.report.errors.append(f"Catégorie **{spec.name}** : permissions insuffisantes.")
        except discord.HTTPException as exc:
            self.report.warnings.append(f"Catégorie **{spec.name}** non appliquée ({exc.status}).")
        return category

    async def _sync_channel(
        self,
        guild: discord.Guild,
        category: Optional[discord.CategoryChannel],
        spec: ChannelSpec,
        role_map: dict[str, discord.Role],
    ):
        row = self.db.get_build_object(guild.id, "channel", spec.key)
        channel = guild.get_channel(int(row["discord_id"])) if row else None
        if isinstance(channel, discord.CategoryChannel):
            channel = None
        # Les salons textuels et forums ne peuvent pas contenir d'espace
        # normale : on utilise le remplisseur U+3164, visuellement identique.
        target_name = discord_channel_name(spec.name, spec.kind)
        if channel is None:
            channel = discord.utils.get(guild.channels, name=target_name)
            if channel is None and target_name != spec.name:
                channel = discord.utils.get(guild.channels, name=spec.name)
            if isinstance(channel, discord.CategoryChannel):
                channel = None
        overwrites = self._overwrites(guild, spec.permissions, role_map)
        try:
            if channel is None:
                channel = await self._create_channel(guild, category, spec, overwrites)
                self.report.channels += 1
            else:
                if not _same_kind(channel, spec.kind):
                    self.report.warnings.append(
                        f"Salon **{spec.name}** : type différent ({spec.kind}), non modifié."
                    )
                    return channel
                kwargs = {
                    "name": target_name,
                    "overwrites": overwrites,
                    "reason": "Build custom",
                }
                if category is not None:
                    kwargs["category"] = category
                if isinstance(channel, (discord.TextChannel, discord.ForumChannel)):
                    kwargs["topic"] = spec.topic or None
                    kwargs["nsfw"] = spec.nsfw
                if isinstance(channel, discord.TextChannel):
                    kwargs["slowmode_delay"] = spec.slowmode
                if isinstance(channel, discord.ForumChannel) and spec.tags:
                    kwargs["available_tags"] = [discord.ForumTag(name=t) for t in spec.tags]
                await channel.edit(**kwargs)
            self.db.set_build_object(
                guild.id, "channel", spec.key, channel.id, parent_id=category.id if category else None
            )
            return channel
        except discord.Forbidden:
            self.report.errors.append(f"Salon **{spec.name}** : permissions insuffisantes.")
        except discord.HTTPException as exc:
            self.report.warnings.append(f"Salon **{spec.name}** non appliqué ({exc.status}).")
        return channel

    async def _create_channel(self, guild, category, spec: ChannelSpec, overwrites):
        name = discord_channel_name(spec.name, spec.kind)
        if spec.kind == "voice":
            return await guild.create_voice_channel(
                name, category=category, overwrites=overwrites, reason="Build custom"
            )
        if spec.kind == "forum":
            return await guild.create_forum(
                name,
                category=category,
                topic=spec.topic or None,
                overwrites=overwrites,
                slowmode_delay=spec.slowmode,
                nsfw=spec.nsfw,
                available_tags=[discord.ForumTag(name=t) for t in spec.tags] or None,
                reason="Build custom",
            )
        return await guild.create_text_channel(
            name,
            category=category,
            topic=spec.topic or None,
            overwrites=overwrites,
            slowmode_delay=spec.slowmode,
            nsfw=spec.nsfw,
            reason="Build custom",
        )

    # ── réglages ─────────────────────────────────────────────────────────
    async def _settings(
        self,
        guild: discord.Guild,
        spec: BuildSpec,
        role_map: dict[str, discord.Role],
        channel_map: dict[str, discord.abc.GuildChannel],
    ) -> None:
        settings = spec.settings
        values: dict[str, int | None] = {}
        for field_name in ("member_role", "staff_role", "muted_role"):
            if field_name not in settings.configured:
                continue
            ref = getattr(settings, field_name)
            role = self._role_by_ref(guild, ref, role_map) if ref else None
            values[field_name] = role.id if role else None
            if ref and role is None:
                self.report.warnings.append(f"Réglage `{field_name}` : rôle `{ref}` introuvable.")
        for field_name in (
            "log_channel",
            "drop_channel",
            "gallery_channel",
            "submission_channel",
            "welcome_channel",
            "rules_channel",
            "roles_channel",
        ):
            if field_name not in settings.configured:
                continue
            ref = getattr(settings, field_name)
            channel = (channel_map.get(ref) or self._channel_by_ref(guild, ref)) if ref else None
            values[field_name] = channel.id if channel else None
            if ref and channel is None:
                self.report.warnings.append(f"Réglage `{field_name}` : salon `{ref}` introuvable.")
        if values:
            self.db.set_setting(guild.id, **values)

    # ── identité du serveur (uniquement si fournie) ──────────────────────
    async def _server(self, guild: discord.Guild, spec: BuildSpec) -> None:
        server = spec.server
        kwargs: dict = {}
        if server.name and server.name != guild.name:
            kwargs["name"] = server.name
        if server.description:
            kwargs["description"] = server.description
        icon = await self._image_bytes(guild.id, server.icon)
        if icon:
            kwargs["icon"] = icon
        banner = await self._image_bytes(guild.id, server.banner)
        if banner:
            kwargs["banner"] = banner
        if not kwargs:
            return
        try:
            await guild.edit(**kwargs, reason="Build custom")
        except discord.Forbidden:
            self.report.warnings.append("Identité du serveur non modifiée (permissions).")
        except discord.HTTPException as exc:
            self.report.warnings.append(f"Identité du serveur non modifiée ({exc.status}).")

    async def _image_bytes(self, guild_id: int, reference: str) -> Optional[bytes]:
        """Résout `asset:<id>`, une URL ou un fichier local en octets."""
        if not reference:
            return None
        row = asset_lib.resolve_reference(self.db, guild_id, reference)
        if row is not None:
            return asset_lib.read_asset(row)
        if reference.startswith(("http://", "https://")):
            return await self._fetch(reference)
        path = resolve_file(guild_id, reference)
        if path is not None:
            try:
                return path.read_bytes()
            except OSError:
                return None
        return None

    async def _fetch(self, url: str) -> Optional[bytes]:
        session = getattr(self.bot, "session", None)
        if session is None:
            return None
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return None
                data = await resp.read()
                return data if len(data) <= 16 * 1024 * 1024 else None
        except (aiohttp.ClientError, OSError):
            return None

    # ── emojis custom (uniquement ceux fournis) ──────────────────────────
    async def _emojis(self, guild: discord.Guild, spec: BuildSpec) -> None:
        if not spec.emojis:
            return
        if not guild.me or not guild.me.guild_permissions.manage_expressions:
            self.report.warnings.append("Emojis non ajoutés (permission « Gérer les expressions »).")
            return
        existing = {e.name: e for e in guild.emojis}
        for emoji_spec in spec.emojis:
            row = self.db.get_build_object(guild.id, "emoji", emoji_spec.key)
            if row and guild.get_emoji(int(row["discord_id"])):
                continue
            if emoji_spec.name in existing:
                self.db.set_build_object(guild.id, "emoji", emoji_spec.key, existing[emoji_spec.name].id)
                continue
            data = await self._image_bytes(guild.id, emoji_spec.image)
            if data is None:
                self.report.warnings.append(f"Emoji `{emoji_spec.name}` : image introuvable.")
                continue
            try:
                emoji = await guild.create_custom_emoji(
                    name=emoji_spec.name, image=data, reason="Build custom"
                )
                self.db.set_build_object(guild.id, "emoji", emoji_spec.key, emoji.id)
                self.report.emojis += 1
            except discord.HTTPException as exc:
                self.report.warnings.append(f"Emoji `{emoji_spec.name}` non ajouté ({exc.status}).")

    # ── messages custom ──────────────────────────────────────────────────
    async def _messages(
        self,
        guild: discord.Guild,
        spec: BuildSpec,
        channel_map: dict[str, discord.abc.GuildChannel] | None = None,
    ) -> None:
        for message_spec in spec.messages:
            await self._publish_message(guild, message_spec, channel_map)

    async def _publish_message(
        self,
        guild: discord.Guild,
        spec: MessageSpec,
        channel_map: dict[str, discord.abc.GuildChannel] | None = None,
    ) -> None:
        channel = (channel_map or {}).get(spec.channel) or self._channel_by_ref(guild, spec.channel)
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            self.report.warnings.append(f"Message `{spec.key}` : salon `{spec.channel}` introuvable.")
            return
        await self._delete_mapped_message(guild, "message", spec.key)
        emb = embed(
            title=spec.title or None,
            description=spec.description or None,
            color=spec.color,
            footer=spec.footer or None,
        )
        file = None
        if spec.image:
            if spec.image.startswith(("http://", "https://")):
                emb.set_image(url=spec.image)
            else:
                data = await self._image_bytes(guild.id, spec.image)
                if data:
                    filename = _filename_for(spec.image)
                    file = discord.File(io.BytesIO(data), filename=filename)
                    emb.set_image(url=f"attachment://{filename}")
                else:
                    self.report.warnings.append(f"Message `{spec.key}` : image introuvable.")
        view = None
        if spec.button:
            view = BuildButtonView(
                spec.button,
                build_button_id(guild.id, spec.key),
                spec.button_label,
                spec.button_emoji,
            )
        # Message déjà publié dans le même salon : on le modifie sur place
        # (aucun historique perdu), sinon on le remplace.
        row = self.db.get_build_object(guild.id, "message", spec.key)
        if row and row["parent_id"] and int(row["parent_id"]) == channel.id:
            try:
                msg = await channel.fetch_message(int(row["discord_id"]))
                kwargs = {"embed": emb, "view": view, "attachments": [file] if file else []}
                await msg.edit(**kwargs)
                self.report.messages += 1
                return
            except (discord.NotFound, discord.HTTPException):
                pass
        await self._delete_mapped_message(guild, "message", spec.key)
        try:
            kwargs = {"embed": emb}
            if file:
                kwargs["file"] = file
            if view:
                kwargs["view"] = view
            msg = await channel.send(**kwargs)
            self.db.set_build_object(guild.id, "message", spec.key, msg.id, parent_id=channel.id)
            self.report.messages += 1
        except discord.HTTPException as exc:
            self.report.warnings.append(f"Message `{spec.key}` non publié ({exc.status}).")

    async def _delete_mapped_message(self, guild: discord.Guild, kind: str, key: str) -> None:
        row = self.db.get_build_object(guild.id, kind, key)
        if not row:
            return
        channel = guild.get_channel(int(row["parent_id"])) if row["parent_id"] else None
        if isinstance(channel, (discord.TextChannel, discord.Thread)):
            try:
                msg = await channel.fetch_message(int(row["discord_id"]))
                await msg.delete()
            except (discord.NotFound, discord.HTTPException):
                pass
        self.db.delete_build_object(guild.id, kind, key)

    # ── menus de rôles custom ────────────────────────────────────────────
    async def _role_menus(
        self,
        guild: discord.Guild,
        spec: BuildSpec,
        channel_map: dict[str, discord.abc.GuildChannel] | None = None,
    ) -> None:
        for menu in spec.role_menus:
            await self._publish_role_menu(guild, menu, channel_map)

    async def _publish_role_menu(
        self,
        guild: discord.Guild,
        menu: RoleMenuSpec,
        channel_map: dict[str, discord.abc.GuildChannel] | None = None,
    ) -> None:
        channel = (channel_map or {}).get(menu.channel) or self._channel_by_ref(guild, menu.channel)
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            self.report.warnings.append(f"Menu `{menu.key}` : salon `{menu.channel}` introuvable.")
            return
        roles = []
        for ref in menu.roles:
            role = self._role_by_ref(guild, ref, {})
            if role is None:
                self.report.warnings.append(f"Menu `{menu.key}` : rôle `{ref}` introuvable.")
                continue
            roles.append(role)
        if not roles:
            self.report.warnings.append(f"Menu `{menu.key}` : aucun rôle valide, non publié.")
            return
        from .ui import RolesView

        key = f"rolemenu:{menu.key}"
        view = RolesView({menu.title: [r.name for r in roles]}, {r.name: r for r in roles}, guild.id)
        emb = embed(title=menu.title, description=menu.description or None, color=menu.color)
        row = self.db.get_build_object(guild.id, "message", key)
        if row and row["parent_id"] and int(row["parent_id"]) == channel.id:
            try:
                msg = await channel.fetch_message(int(row["discord_id"]))
                await msg.edit(embed=emb, view=view)
                self.report.messages += 1
                return
            except (discord.NotFound, discord.HTTPException):
                pass
        await self._delete_mapped_message(guild, "message", key)
        try:
            msg = await channel.send(embed=emb, view=view)
            self.db.set_build_object(guild.id, "message", key, msg.id, parent_id=channel.id)
            self.report.messages += 1
        except discord.HTTPException as exc:
            self.report.warnings.append(f"Menu `{menu.key}` non publié ({exc.status}).")

    # ── AutoMod custom ───────────────────────────────────────────────────
    async def _automod(self, guild: discord.Guild, spec: BuildSpec) -> None:
        if not spec.automod:
            return
        if not guild.me or not guild.me.guild_permissions.manage_guild:
            self.report.warnings.append("AutoMod non configuré (permission « Gérer le serveur »).")
            return
        try:
            existing = {r.name: r for r in await guild.fetch_automod_rules()}
        except discord.HTTPException:
            existing = {}
        for rule_spec in spec.automod:
            await self._sync_automod(guild, rule_spec, existing)

    async def _sync_automod(
        self, guild: discord.Guild, spec: AutomodSpec, existing: dict[str, discord.AutoModRule]
    ) -> None:
        trigger = _automod_trigger(spec)
        if trigger is None:
            self.report.warnings.append(f"AutoMod `{spec.name}` : déclencheur invalide.")
            return
        actions = []
        if spec.action in ("block", "both"):
            actions.append(discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message))
        alert_channel = self._channel_by_ref(guild, spec.alert_channel)
        if spec.action in ("alert", "both") and isinstance(alert_channel, discord.TextChannel):
            actions.append(
                discord.AutoModRuleAction(
                    type=discord.AutoModRuleActionType.send_alert_message,
                    channel_id=alert_channel.id,
                )
            )
        if not actions:
            self.report.warnings.append(f"AutoMod `{spec.name}` : aucune action valide.")
            return
        exempt_roles = [r for r in (self._role_by_ref(guild, ref, {}) for ref in spec.exempt_roles) if r]
        exempt_channels = [
            c for c in (self._channel_by_ref(guild, ref) for ref in spec.exempt_channels) if c
        ]
        row = self.db.get_build_object(guild.id, "automod", spec.key)
        rule = None
        if row:
            try:
                rule = await guild.fetch_automod_rule(int(row["discord_id"]))
            except discord.HTTPException:
                rule = None
        rule = rule or existing.get(spec.name)
        try:
            if rule is None:
                rule = await guild.create_automod_rule(
                    name=spec.name,
                    event_type=discord.AutoModRuleEventType.message_send,
                    trigger=trigger,
                    actions=actions,
                    enabled=True,
                    exempt_roles=exempt_roles,
                    exempt_channels=exempt_channels,
                    reason="Build custom",
                )
            else:
                await rule.edit(
                    name=spec.name,
                    trigger=trigger,
                    actions=actions,
                    enabled=True,
                    exempt_roles=exempt_roles,
                    exempt_channels=exempt_channels,
                    reason="Build custom",
                )
            self.db.set_build_object(guild.id, "automod", spec.key, rule.id)
            self.report.automod += 1
        except discord.HTTPException as exc:
            self.report.warnings.append(f"AutoMod `{spec.name}` non appliqué ({exc.status}).")

    # ── suppression des objets retirés du build ──────────────────────────
    async def _prune(self, guild: discord.Guild, spec: BuildSpec) -> None:
        for kind in ("message", "automod", "emoji", "channel", "category", "role"):
            keep = spec.keys(kind)
            for row in self.db.build_objects(guild.id, kind):
                if row["key"] in keep:
                    continue
                await self._delete_object(guild, kind, int(row["discord_id"]), row["parent_id"])
                self.db.delete_build_object(guild.id, kind, row["key"])
                self.report.pruned += 1

    async def _delete_object(
        self, guild: discord.Guild, kind: str, object_id: int, parent_id: Optional[int]
    ) -> None:
        try:
            if kind == "role":
                role = guild.get_role(object_id)
                if role and not role.managed and role != guild.default_role:
                    await role.delete(reason="Build custom : retiré")
            elif kind in ("channel", "category"):
                channel = guild.get_channel(object_id)
                if channel:
                    await channel.delete(reason="Build custom : retiré")
            elif kind == "emoji":
                emoji = guild.get_emoji(object_id)
                if emoji:
                    await emoji.delete(reason="Build custom : retiré")
            elif kind == "automod":
                rule = await guild.fetch_automod_rule(object_id)
                await rule.delete(reason="Build custom : retiré")
            elif kind == "message":
                channel = guild.get_channel(parent_id) if parent_id else None
                if isinstance(channel, (discord.TextChannel, discord.Thread)):
                    msg = await channel.fetch_message(object_id)
                    await msg.delete()
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass

    async def delete_tracked(self, guild: discord.Guild) -> int:
        """Supprime les objets créés par le build (utilisé par `!build reset`)."""
        count = 0
        for kind in ("message", "automod", "emoji", "channel", "category", "role"):
            for row in self.db.build_objects(guild.id, kind):
                await self._delete_object(guild, kind, int(row["discord_id"]), row["parent_id"])
                self.db.delete_build_object(guild.id, kind, row["key"])
                count += 1
        return count

    # ── utilitaires publics ──────────────────────────────────────────────
    def gallery_channel_for(self, guild: discord.Guild, key: str):
        spec = load_build(self.db, guild.id)
        if spec:
            channel_spec = spec.channel_for_theme(key)
            if channel_spec:
                channel = self._channel_by_ref(guild, channel_spec.key)
                if channel:
                    return channel
        row = self.db.get_guild(guild.id)
        if row and row["gallery_channel"]:
            return guild.get_channel(int(row["gallery_channel"]))
        return None

    def channel_for_setting(self, guild: discord.Guild, field_name: str):
        row = self.db.get_guild(guild.id)
        if row and row[field_name]:
            return guild.get_channel(int(row[field_name]))
        return None

    async def drop_now(
        self,
        guild: discord.Guild,
        theme: str | None = None,
        channel_id: int | None = None,
    ):
        """Publie un drop à partir d'une image importée (jamais générée)."""
        from . import images

        channel = guild.get_channel(channel_id) if channel_id else None
        if channel is None:
            channel = self.channel_for_setting(guild, "drop_channel")
        if not isinstance(channel, discord.TextChannel):
            raise BuildError("Aucun salon de drop configuré (`!build set drop_channel #salon`).")
        row = self.db.random_asset(guild.id, theme)
        if row is None:
            raise BuildError(
                "Aucune image importée"
                + (f" pour le thème `{theme}`" if theme else "")
                + ". Utilise `!import` pour ajouter tes visuels."
            )
        data = asset_lib.read_asset(row)
        image = asset_lib.load_image(row)
        if data is None or image is None:
            raise BuildError("Le fichier de cette image est introuvable.")
        card = images.drop_card(row["title"] or row["theme"], image, key=row["theme"])
        file = discord.File(io.BytesIO(asset_lib.to_bytes(card)), filename="drop.png")
        e = embed(
            title="🎁 Drop",
            description=f"**{row['title'] or row['theme']}** ✦",
            color="#8B5CF6",
            image="attachment://drop.png",
        )
        msg = await channel.send(embed=e, file=file)
        self.db.set_setting(guild.id, last_drop=msg.created_at.date().isoformat())
        return msg


# ─────────────────────────────────────────────────────────────────────────
#  Outils
# ─────────────────────────────────────────────────────────────────────────
def _colour(value: str) -> discord.Colour:
    try:
        return discord.Colour.from_str(value)
    except (ValueError, TypeError):
        return discord.Colour.default()


def _same_kind(channel, kind: str) -> bool:
    if kind == "text":
        return isinstance(channel, discord.TextChannel)
    if kind == "voice":
        return isinstance(channel, discord.VoiceChannel)
    if kind == "forum":
        return isinstance(channel, discord.ForumChannel)
    return False


def _filename_for(reference: str) -> str:
    name = reference.rsplit("/", 1)[-1]
    return name if "." in name else f"{name}.png"


def _automod_trigger(spec: AutomodSpec):
    if spec.kind == "keyword":
        if not spec.keywords:
            return None
        return discord.AutoModTrigger(
            type=discord.AutoModRuleTriggerType.keyword,
            keyword_filter=list(spec.keywords),
        )
    if spec.kind == "mention_spam":
        return discord.AutoModTrigger(
            type=discord.AutoModRuleTriggerType.mention_spam,
            mention_limit=spec.mention_limit,
        )
    if spec.kind == "preset":
        if not spec.presets:
            return None
        return discord.AutoModTrigger(
            type=discord.AutoModRuleTriggerType.keyword_preset,
            presets=discord.AutoModPresets(**{name: True for name in spec.presets}),
        )
    return None