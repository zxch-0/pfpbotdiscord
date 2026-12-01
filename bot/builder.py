"""Construction et réparation du serveur (blueprint « PFP Haven »).

Le builder est **idempotent** : relancer `!build` ne duplique rien, il complète
ce qui manque et met à jour les permissions. Chaque étape est indépendante pour
qu'une erreur ponctuelle (permission manquante, limite Discord…) n'empêche pas
le reste de se construire.
"""

from __future__ import annotations

import asyncio
import io
import logging
from dataclasses import dataclass, field
from typing import Optional

import discord

from . import art, images
from .blueprint import BLUEPRINT, STYLE_ROLES, ChannelSpec
from .constants import (
    ADMIN_ROLE_NAME,
    ARTIST_ROLE_NAME,
    CURATOR_ROLE_NAME,
    CUSTOM_EMOJIS,
    DEFAULT_COLOR,
    DROP_CHANNEL,
    OPTIN_CATEGORIES,
    ROLE_CHANNEL,
    HEX,
    LINE,
    MEMBER_ROLE_NAME,
    MOD_ROLE_NAME,
    STAFF_ROLE_NAME,
)
from .ui import ChannelPickerView, RolesView, RulesView, channel_picker_embed, embed, optin_role_name

log = logging.getLogger("pfp.builder")


@dataclass
class BuildReport:
    roles: int = 0
    categories: int = 0
    channels: int = 0
    seeded: int = 0
    emojis: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [
            f"**{self.roles}** rôles",
            f"**{self.categories}** catégories",
            f"**{self.channels}** salons",
            f"**{self.seeded}** visuels de galerie",
            f"**{self.emojis}** emojis",
        ]
        return " · ".join(parts)


# ─────────────────────────────────────────────────────────────────────────
#  Permissions
# ─────────────────────────────────────────────────────────────────────────
def _overwrites(
    guild: discord.Guild,
    bot: discord.Member,
    spec: ChannelSpec,
    staff_role: Optional[discord.Role],
    member_role: Optional[discord.Role],
    muted_role: Optional[discord.Role] = None,
) -> dict:
    """Permissions d'un salon selon le blueprint."""
    ow: dict = {}
    everyone = guild.default_role

    # 1. Visibilité de base
    ow[everyone] = discord.PermissionOverwrite(
        view_channel=(spec.mode == "public"),
        read_message_history=(spec.mode == "public"),
        send_messages=False,
        create_public_threads=False,
        create_private_threads=False,
        add_reactions=True,
        attach_files=False,
        embed_links=False,
        use_application_commands=True,
    )

    # 2. Écriture
    if spec.write == "everyone":
        ow[everyone] = discord.PermissionOverwrite(
            view_channel=(spec.mode == "public"),
            send_messages=True,
            create_public_threads=True,
            create_private_threads=False,
            add_reactions=True,
            attach_files=True,
            embed_links=True,
            read_message_history=True,
            use_application_commands=True,
        )
        if muted_role:
            ow[muted_role] = discord.PermissionOverwrite(send_messages=False, add_reactions=False)
    elif spec.write == "nobody":
        ow[everyone] = discord.PermissionOverwrite(
            view_channel=True, send_messages=False, add_reactions=False, read_message_history=True
        )

    if member_role:
        ow[member_role] = discord.PermissionOverwrite(
            view_channel=(spec.mode == "public"),
            send_messages=(spec.write == "everyone"),
            read_message_history=True,
        )

    if staff_role:
        ow[staff_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_messages=True,
            create_public_threads=True,
            create_private_threads=True,
            attach_files=True,
            embed_links=True,
            add_reactions=True,
            read_message_history=True,
            manage_threads=True,
        )

    if spec.mode in ("staff", "admin"):
        admin_role = discord.utils.get(guild.roles, name=ADMIN_ROLE_NAME)
        if admin_role:
            ow[admin_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True, manage_messages=True
            )

    ow[bot] = discord.PermissionOverwrite(
        view_channel=True,
        send_messages=True,
        manage_messages=True,
        manage_channels=True,
        create_public_threads=True,
        create_private_threads=True,
        manage_threads=True,
        embed_links=True,
        attach_files=True,
        add_reactions=True,
        read_message_history=True,
    )
    return ow


# ─────────────────────────────────────────────────────────────────────────
#  Builder
# ─────────────────────────────────────────────────────────────────────────
class BlueprintBuilder:
    def __init__(self, bot) -> None:  # noqa: ANN001 — évite l'import circulaire
        self.bot = bot
        self.db = bot.db
        self.report = BuildReport()

    @property
    def brand(self) -> str:
        """Nom affiché du serveur (nom réel si dispo, sinon SERVER_NAME)."""
        return self.bot.brand

    async def run(self, guild: discord.Guild) -> BuildReport:
        self.report = BuildReport()
        me = guild.me or guild.get_member(self.bot.user.id)  # type: ignore[union-attr]
        if me is None:
            raise RuntimeError("Le bot n'est pas membre du serveur.")

        await self._branding(guild)
        owner, admin, mod, member, muted = await self._roles(guild)
        staff_role = mod or admin
        self.db.set_setting(
            guild.id,
            member_role=member.id if member else None,
            staff_role=staff_role.id if staff_role else None,
        )

        existing = {c.name: c for c in guild.channels}
        cats: dict[str, discord.CategoryChannel] = {
            name: ch for name, ch in existing.items() if isinstance(ch, discord.CategoryChannel)
        }

        channel_map: dict[str, discord.abc.GuildChannel] = {}
        for cat_spec in BLUEPRINT:
            category = cats.get(cat_spec.name)
            try:
                if category is None:
                    category = await guild.create_category(
                        cat_spec.name,
                        overwrites=self._category_overwrites(
                            guild, me, cat_spec.mode, staff_role,
                            any(c.write == "everyone" for c in cat_spec.channels),
                        ),
                        reason="Construction du blueprint",
                    )
                    self.report.categories += 1
                    cats[cat_spec.name] = category
                for ch_spec in cat_spec.channels:
                    ch = existing.get(ch_spec.name)
                    if ch is None or isinstance(ch, discord.CategoryChannel):
                        ch = await self._create_channel(guild, me, category, ch_spec, staff_role, member, muted)
                        self.report.channels += 1
                    else:
                        await self._update_channel(ch, ch_spec, guild, me, staff_role, member, muted)
                    channel_map[ch_spec.name] = ch
            except discord.Forbidden:
                self.report.errors.append(f"Permissions insuffisantes pour **{cat_spec.name}**.")
            except discord.HTTPException as exc:
                self.report.errors.append(f"Erreur Discord sur **{cat_spec.name}** : {exc.text}")
            await asyncio.sleep(0.25)

        # Les salons hors blueprint ne sont jamais touchés : on n'écrase pas
        # l'existant d'un serveur déjà en place.
        self._store_channels(guild, channel_map)
        await self._guild_settings(guild, channel_map, member)
        await self._refresh_channels(guild, channel_map)
        await self._emojis(guild)
        await self._seed_galleries(guild, channel_map)
        await self._anchors(guild, channel_map, member)
        await self._automod(guild, staff_role)
        row = self.db.get_guild(guild.id)
        version = int((row["build_version"] if row else 0) or 0) + 1
        self.db.set_setting(guild.id, build_version=version)
        return self.report

    async def _guild_settings(self, guild: discord.Guild, channel_map: dict, member_role) -> None:
        rules = next((ch for name, ch in channel_map.items() if "règles" in name), None)
        announce = next((ch for name, ch in channel_map.items() if "annonces" in name), None)
        mod_role = discord.utils.get(guild.roles, name=MOD_ROLE_NAME)
        kwargs: dict = {}
        if isinstance(rules, discord.TextChannel):
            kwargs["rules_channel"] = rules
        if isinstance(announce, discord.TextChannel):
            kwargs["public_updates_channel"] = announce
        if mod_role:
            kwargs["safety_alerts_channel"] = announce if isinstance(announce, discord.TextChannel) else None
        try:
            await guild.edit(
                name=guild.name,
                description=f"✦ {self.brand} · galerie communautaire de photos de profil ✦",
                default_notifications=discord.NotificationLevel.only_mentions,
                **{k: v for k, v in kwargs.items() if v is not None},
            )
        except discord.HTTPException:
            self.report.warnings.append("Description du serveur non modifiée.")

        # Onboarding : 3 questions rapides à l'arrivée (nécessite un serveur communautaire).
        style_roles = [
            discord.utils.get(guild.roles, name=name)
            for name in ("🌸 Anime", "🖤 Dark", "☁️ Pastel", "🎮 Gaming", "🌈 Colors")
        ]
        style_roles = [r for r in style_roles if r]
        rules = next((ch for name, ch in channel_map.items() if "règles" in name), None)
        guild_default = next((ch for name, ch in channel_map.items() if "général" in name), None)
        try:
            prompts = []
            if style_roles:
                prompts.append(
                    discord.OnboardingPrompt(
                        type=discord.OnboardingPromptType.multiple_choice,
                        title="Quel style de PFP te ressemble ?",
                        options=[
                            discord.OnboardingPromptOption(title=r.name, roles=[r], emoji=None) for r in style_roles
                        ],
                        single_select=False,
                        required=False,
                        in_onboarding=True,
                    )
                )
            if prompts:
                await guild.edit_onboarding(
                    prompts=prompts,
                    default_channels=[c for c in (rules, guild_default) if isinstance(c, discord.TextChannel)],
                    enabled=True,
                    mode=discord.OnboardingMode.onboarding_default,
                )
        except (discord.HTTPException, AttributeError, TypeError):
            # Onboarding réservé aux serveurs communautaires : on ignore silencieusement.
            pass

    # ── identité du serveur ──────────────────────────────────────────────
    async def _branding(self, guild: discord.Guild) -> None:
        try:
            icon = art.make_icon(512)
            banner = art.make_banner(960, 540, title=self.brand)
            await guild.edit(
                icon=art.to_bytes(icon),
                banner=art.to_bytes(banner),
                reason=f"Identité visuelle — {self.brand}",
            )
        except (discord.HTTPException, discord.InvalidArgument):
            self.report.warnings.append("Impossible de définir l'icône/bannière (boost niveau 2 requis pour la bannière).")

    # ── rôles ────────────────────────────────────────────────────────────
    async def _roles(self, guild: discord.Guild):
        def get(name: str) -> Optional[discord.Role]:
            return discord.utils.get(guild.roles, name=name)

        async def ensure(
            name: str,
            *,
            colour: str,
            perms: discord.Permissions,
            hoist: bool = True,
            mentionable: bool = True,
        ) -> Optional[discord.Role]:
            role = get(name)
            try:
                if role is None:
                    role = await guild.create_role(
                        name=name,
                        colour=discord.Colour.from_str(colour),
                        permissions=perms,
                        hoist=hoist,
                        mentionable=mentionable,
                        reason="Construction du blueprint",
                    )
                    self.report.roles += 1
                    return role
                kwargs = {"colour": discord.Colour.from_str(colour), "hoist": hoist, "mentionable": mentionable}
                if not role.managed and role != guild.default_role:
                    kwargs["permissions"] = perms
                await role.edit(**kwargs)
                return role
            except discord.HTTPException as exc:
                self.report.warnings.append(f"Rôle {name} non modifié ({exc.status}).")
                return role

        owner = get(STAFF_ROLE_NAME)
        if owner is None:
            owner = await ensure(
                STAFF_ROLE_NAME, colour=HEX["amber"], perms=discord.Permissions(administrator=True)
            )
        admin = await ensure(ADMIN_ROLE_NAME, colour=HEX["rose"], perms=discord.Permissions(administrator=True))
        mod = await ensure(
            MOD_ROLE_NAME,
            colour=HEX["cyan"],
            perms=discord.Permissions(
                send_messages=True,
                manage_messages=True,
                kick_members=True,
                moderate_members=True,
                manage_threads=True,
                view_audit_log=True,
                deafen_members=True,
                move_members=True,
                read_message_history=True,
            ),
        )
        member = await ensure(
            MEMBER_ROLE_NAME,
            colour=HEX["lilac"],
            perms=discord.Permissions(
                send_messages=True,
                read_message_history=True,
                add_reactions=True,
                connect=True,
                speak=True,
                use_application_commands=True,
                change_nickname=True,
                attach_files=True,
                embed_links=True,
            ),
            hoist=False,
            mentionable=False,
        )

        muted = get("🔇 Muted")
        if muted is None:
            try:
                muted = await guild.create_role(
                    name="🔇 Muted",
                    colour=discord.Colour.from_str(HEX["grey"]),
                    permissions=discord.Permissions.none(),
                    reason="Construction du blueprint",
                )
                self.report.roles += 1
            except discord.HTTPException:
                muted = None

        await ensure(ARTIST_ROLE_NAME, colour=HEX["violet"], perms=discord.Permissions.none(), hoist=True)
        await ensure(CURATOR_ROLE_NAME, colour=HEX["mint"], perms=discord.Permissions.none(), hoist=True)

        for group, names in STYLE_ROLES.items():
            for name in names:
                try:
                    if get(name) is None:
                        await guild.create_role(
                            name=name,
                            colour=discord.Colour.from_str(HEX["silver"]),
                            permissions=discord.Permissions.none(),
                            mentionable=group.startswith("📣"),
                            reason="Rôle de menu (self-assignable)",
                        )
                        self.report.roles += 1
                        await asyncio.sleep(0.15)
                    else:
                        role = get(name)
                        if role and role.mentionable != group.startswith("📣"):
                            await role.edit(mentionable=group.startswith("📣"))
                except discord.HTTPException:
                    pass

        await self.ensure_optin_roles(guild)
        # Le bot doit être haut dans la hiérarchie pour créer/gérer les salons.
        try:
            me = guild.me
            if owner and me.top_role.position < owner.position:
                saved = [r for r in me.roles if not r.is_default()]
                await me.edit(roles=saved + [owner])
        except discord.HTTPException:
            self.report.warnings.append(
                "Place le rôle du bot au-dessus de 👑 Owner dans la hiérarchie des rôles."
            )

        return owner, admin, mod, member, muted

    # ── « choisis tes salons » ───────────────────────────────────────────
    async def ensure_optin_roles(self, guild: discord.Guild) -> int:
        """Crée les rôles de masquage manquants. Retourne le nombre créé."""
        created = 0
        for key in OPTIN_CATEGORIES:
            name = optin_role_name(key)
            if discord.utils.get(guild.roles, name=name) is not None:
                continue
            try:
                await guild.create_role(
                    name=name,
                    colour=discord.Colour.from_str(HEX["silver"]),
                    permissions=discord.Permissions.none(),
                    mentionable=False,
                    reason="Choisis tes salons (optionnel)",
                )
                created += 1
                self.report.roles += 1
                await asyncio.sleep(0.15)
            except discord.HTTPException:
                self.report.warnings.append(f"Rôle « {name} » non créé (permissions ?).")
        return created

    def role_channel(self, guild: discord.Guild):
        """Retrouve le salon « choisis tes salons » s'il existe déjà."""
        row = self.db.get_guild(guild.id)
        try:
            saved = row["roles_channel"] if row else None
        except (IndexError, KeyError):
            saved = None
        if saved:
            channel = guild.get_channel(int(saved))
            if isinstance(channel, discord.TextChannel):
                return channel
        return discord.utils.find(
            lambda c: isinstance(c, discord.TextChannel) and "choisis-tes-salons" in c.name,
            guild.text_channels,
        )

    async def ensure_role_channel(self, guild: discord.Guild, cache: dict | None = None):
        """Retourne le salon « choisis tes salons », en le créant au besoin."""
        channel = self.role_channel(guild)
        if channel is not None:
            return channel
        category = discord.utils.get(guild.categories, name="🚪 Accueil")
        if category is None and cache:
            # En sortie de build, les catégories viennent d'être créées : le cache
            # de `guild.categories` peut être en retard d'un rafraîchissement.
            category = next((c for c in cache.values() if isinstance(c, discord.CategoryChannel) and "Accueil" in c.name), None)
        try:
            channel = await guild.create_text_channel(
                ROLE_CHANNEL,
                category=category,
                topic="Choisis les salons que tu veux voir dans ta barre latérale.",
                reason="Choisis tes salons",
            )
            self.report.channels += 1
            return channel
        except discord.HTTPException:
            self.report.warnings.append("Salon « choisis tes salons » non créé.")
            return None

    async def publish_channel_picker(self, guild: discord.Guild, channel=None, cache: dict | None = None) -> bool:  # noqa: ANN001
        """(Ré)publie le panneau persistant « choisis tes salons »."""
        channel = channel or await self.ensure_role_channel(guild, cache)
        if not isinstance(channel, discord.TextChannel):
            self.report.warnings.append("Panneau « choisis tes salons » non publié (salon introuvable).")
            return False
        try:
            await _upsert_anchor(channel, self.bot, "channels", channel_picker_embed(guild), ChannelPickerView())
            return True
        except discord.HTTPException:
            self.report.warnings.append("Panneau « choisis tes salons » non publié.")
            return False

    async def build_roles(self, guild: discord.Guild) -> dict:
        """Installe (ou réinstalle) tout le système « choisis tes salons »."""
        created = await self.ensure_optin_roles(guild)
        channel = await self.ensure_role_channel(guild)
        roles_ok = await self._publish_role_panel(guild, channel)
        picker_ok = await self.publish_channel_picker(guild, channel)
        return {
            "roles_created": created,
            "roles_total": len(OPTIN_CATEGORIES),
            "channel": channel,
            "roles_panel": roles_ok,
            "picker": picker_ok,
            "warnings": list(self.report.warnings),
        }

    # ── salons ───────────────────────────────────────────────────────────
    def _category_overwrites(self, guild, bot, mode, staff_role, allow_write: bool = False):
        ow = {}
        if mode == "public":
            ow[guild.default_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=allow_write,
                add_reactions=True,
                read_message_history=True,
                create_public_threads=allow_write,
            )
        else:
            ow[guild.default_role] = discord.PermissionOverwrite(view_channel=False)
        if staff_role:
            ow[staff_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_messages=True, manage_channels=True
            )
        ow[bot] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True, manage_channels=True, manage_messages=True
        )
        return ow

    async def _create_channel(self, guild, me, category, spec: ChannelSpec, staff_role, member_role, muted_role):
        ow = _overwrites(guild, me, spec, staff_role, member_role, muted_role)
        if spec.kind == "forum":
            tags = [discord.ForumTag(name=t) for t in spec.tags[:5]]
            return await guild.create_forum(
                spec.name,
                category=category,
                topic=spec.topic or None,
                overwrites=ow,
                slowmode_delay=spec.slowmode,
                available_tags=tags or None,
                default_layout=discord.ForumLayoutType.gallery_view if "suggestions" in spec.name else discord.ForumLayoutType.list_view,
                reason="Construction du blueprint",
            )
        if spec.kind == "voice":
            return await guild.create_voice_channel(
                spec.name, category=category, overwrites=ow, reason="Construction du blueprint"
            )
        return await guild.create_text_channel(
            spec.name,
            category=category,
            topic=spec.topic or None,
            overwrites=ow,
            slowmode_delay=spec.slowmode,
            reason="Construction du blueprint",
        )

    async def _update_channel(self, ch, spec: ChannelSpec, guild, me, staff_role, member_role, muted_role):
        ow = _overwrites(guild, me, spec, staff_role, member_role, muted_role)
        try:
            if isinstance(ch, discord.TextChannel):
                await ch.edit(
                    topic=spec.topic or None,
                    slowmode_delay=spec.slowmode,
                    overwrites=ow,
                    reason="Mise à jour du blueprint",
                )
            elif isinstance(ch, discord.ForumChannel):
                await ch.edit(topic=spec.topic or None, overwrites=ow, reason="Mise à jour du blueprint")
        except discord.HTTPException:
            self.report.warnings.append(f"Salon {ch.name} non mis à jour.")

    async def _refresh_channels(self, guild: discord.Guild, channel_map: dict) -> None:
        """Réapplique les permissions des catégories existantes (repair)."""
        for cat_spec in BLUEPRINT:
            cat = discord.utils.get(guild.categories, name=cat_spec.name)
            if cat is None:
                continue
            try:
                staff_role = discord.utils.get(guild.roles, name=MOD_ROLE_NAME) or discord.utils.get(
                    guild.roles, name=ADMIN_ROLE_NAME
                )
                await cat.edit(
                    overwrites=self._category_overwrites(
                        guild,
                        guild.me,
                        cat_spec.mode,
                        staff_role,
                        any(c.write == "everyone" for c in cat_spec.channels),
                    ),
                    reason="Construction du blueprint",
                )
            except discord.HTTPException:
                pass

    def _store_channels(self, guild: discord.Guild, channels: dict) -> None:
        def find(substr: str):
            for name, ch in channels.items():
                if substr in name:
                    return ch.id
            return None

        self.db.set_setting(
            guild.id,
            rules_channel=find("règles"),
            log_channel=find("logs-bot"),
            gallery_channel=find("vitrine"),
            drop_channel=find("drop-du-jour"),
            submission_channel=find("suggestions"),
            drop_hour=10,
        )

    # ── emojis ───────────────────────────────────────────────────────────
    async def _emojis(self, guild: discord.Guild) -> None:
        if not guild.me.guild_permissions.manage_expressions:
            self.report.warnings.append("Emojis non ajoutés (permission « Gérer les expressions » manquante).")
            return
        existing = {e.name for e in guild.emojis}
        for name in CUSTOM_EMOJIS:
            if name in existing:
                continue
            try:
                await guild.create_custom_emoji(name=name, image=art.emoji_png(name), reason=f"Décoration — {self.brand}")
                self.report.emojis += 1
                await asyncio.sleep(0.4)
            except discord.HTTPException:
                self.report.warnings.append(f"Emoji `{name}` non ajouté.")

    # ── galeries ─────────────────────────────────────────────────────────
    async def _seed_galleries(self, guild: discord.Guild, channels: dict) -> None:
        count = max(0, self.bot.config.gallery_seed_count)
        if count == 0:
            return
        for cat_spec in BLUEPRINT:
            for spec in cat_spec.channels:
                if not spec.seed_key or spec.kind != "text":
                    continue
                ch = channels.get(spec.name)
                if ch is None or not isinstance(ch, discord.TextChannel):
                    continue
                have = self.db.count_items(guild.id, ch.id)
                if have > 0:
                    continue
                key = spec.seed_key
                title_base, _ = art.gallery_meta(key)
                for variant in range(count):
                    try:
                        img = art.make_abstract(1024, key, variant)
                        view = self.bot.persistent_view_for("gallery", guild.id, ch.id)
                        file = discord.File(io_bytes(img), filename=f"pfp_{key}_{variant}.png")
                        emb = embed(
                            title=f"✦ {title_base} #{variant + 1}",
                            description=f"Un modèle **{title_base.lower()}** pour ton inspiration.\n"
                            f"{LINE}\n`!save` sous une PFP pour la garder dans ta collection.",
                            color=art.palette_for(key)[1],
                            image="attachment://" + file.filename,
                        )
                        emb.set_footer(text=f"{self.brand} · visuel d'exemple généré")
                        msg = await ch.send(embed=emb, file=file, view=view)
                        self.db.add_item(guild.id, ch.id, msg.id, f"{title_base} #{variant + 1}", key, variant)
                        self.report.seeded += 1
                    except discord.HTTPException:
                        self.report.warnings.append(f"Seed impossible dans #{spec.name}.")
                        break
                    await asyncio.sleep(0.6)

    # ── ancres (messages persistants) ────────────────────────────────────
    async def _publish_role_panel(self, guild: discord.Guild, channel) -> bool:  # noqa: ANN001
        """Publie le menu de rôles de style/personnalisation."""
        if not isinstance(channel, discord.TextChannel):
            return False
        self.db.set_setting(guild.id, roles_channel=channel.id)
        try:
            roles = {r.name: r for r in guild.roles}
            view = RolesView(STYLE_ROLES, roles, guild.id)
            e = embed(
                title="🎨 Choisis tes rôles",
                description=(
                    f"Personnalise ton expérience : sélectionne les rôles qui te ressemblent.\n{LINE}\n"
                    + "\n".join(f"**{group}**\n" + " · ".join(vals) for group, vals in STYLE_ROLES.items())
                    + f"\n{LINE}\nLes rôles sont libres : repasse quand tu veux, rien n'est définitif."
                ),
                color=HEX["rose"],
            )
            await _upsert_anchor(channel, self.bot, "roles", e, view)
            return True
        except discord.HTTPException:
            self.report.warnings.append("Menu de rôles non publié.")
            return False

    async def _anchors(self, guild: discord.Guild, channels: dict, member_role=None) -> None:
        by_key: dict[str, discord.abc.GuildChannel] = {}
        for name, ch in channels.items():
            for needle in ("règles", "annonces", "introductions", "choisis-tes-salons", "pfp-bot"):
                if needle in name:
                    by_key[needle] = ch

        intro = by_key.get("introductions")
        self.db.set_setting(guild.id, welcome_channel=intro.id if intro else None)
        rules = by_key.get("règles")
        if isinstance(rules, discord.TextChannel):
            try:
                view = RulesView(member_role.id if member_role else None)
                e = embed(
                    title=f"📜 Règles de {self.brand}",
                    description=(
                        f"Bienvenue sur **{self.brand}**, la maison des photos de profil ✦\n{LINE}\n"
                        "**1.** Sois respectueux : aucune insulte, harcèlement ou discrimination.\n"
                        "**2.** Une PFP par message dans les galeries, avec un titre clair.\n"
                        "**3.** Pas de NSFW, de contenu haineux ou de visuels protégés par un copyright strict.\n"
                        "**4.** Les galeries sont en lecture seule : propose via **📥・suggestions-pfp**.\n"
                        "**5.** Pas de publicité, de spam ni de liens suspects (AutoMod est actif).\n"
                        "**6.** Respecte les thèmes des salons et le travail du staff.\n"
                        "**7.** En cas de souci, ouvre un topic dans **❓・aide** ou mentionne un modérateur.\n"
                        f"{LINE}\nEn cliquant ci-dessous, tu acceptes ces règles et débloques le serveur."
                    ),
                    color=HEX["violet"],
                )
                await _upsert_anchor(rules, self.bot, "rules", e, view)
            except discord.HTTPException:
                self.report.warnings.append("Ancre des règles non publiée.")

        bot_ch = by_key.get("pfp-bot")
        if isinstance(bot_ch, discord.TextChannel):
            try:
                e = embed(
                    title=f"🤖 {self.brand} — commandes",
                    description=(
                        f"Le bot tient toute la galerie. Voici les commandes de base :\n{LINE}\n"
                        "`!help` · le menu complet des commandes\n"
                        "`!pfp` · une photo de profil au hasard\n"
                        "`!pfp anime` · une PFP d'un thème précis\n"
                        "`!gallery` · un collage de 9 PFP\n"
                        "`!daily` · la PFP du jour\n"
                        "`!save` · garde une PFP dans ta collection\n"
                        "`!profile` · ta carte de profil\n"
                        "`!themes` · tous les thèmes disponibles\n"
                        f"{LINE}\nPréfixe : `!` — les commandes slash existent aussi : tape `/pfp`."
                    ),
                    color=HEX["cyan"],
                )
                await _upsert_anchor(bot_ch, self.bot, "bothelp", e, None)
            except discord.HTTPException:
                self.report.warnings.append("Message d'aide non publié.")

        # Salon « choisis tes salons » : menus de rôles + sélection des catégories
        role_ch = None
        for name, ch in channels.items():
            if "choisis-tes-salons" in name:
                role_ch = ch
        if isinstance(role_ch, discord.TextChannel):
            await self._publish_role_panel(guild, role_ch)
            await self.publish_channel_picker(guild, role_ch)
        else:
            # Serveur déjà construit sans ce salon : `/buildroles` l'installe.
            created = await self.ensure_role_channel(guild, channels)
            if isinstance(created, discord.TextChannel):
                await self.ensure_optin_roles(guild)
                await self._publish_role_panel(guild, created)
                await self.publish_channel_picker(guild, created)

        # Message d'accueil des galeries (une seule fois par salon)
        for cat_spec in BLUEPRINT:
            for spec in cat_spec.channels:
                ch = channels.get(spec.name)
                if spec.seed_key and isinstance(ch, discord.TextChannel):
                    await _send_intro_once(ch, self.bot, cat_spec.description)
                    break

    # ── AutoMod ──────────────────────────────────────────────────────────
    async def _automod(self, guild: discord.Guild, staff_role) -> None:
        if not guild.me.guild_permissions.manage_guild:
            self.report.warnings.append("AutoMod non configuré (permission « Gérer le serveur » manquante).")
            return
        try:
            existing = {r.name for r in await guild.fetch_automod_rules()}
        except discord.HTTPException:
            existing = set()

        block = [discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message)]
        alert_channel = self.bot.log_channel_id(guild)
        alert = (
            [discord.AutoModRuleAction(type=discord.AutoModRuleActionType.send_alert_message, channel_id=alert_channel)]
            if alert_channel
            else []
        )
        specs = [
            (
                "PFP · Anti-invite",
                discord.AutoModTrigger(
                    type=discord.AutoModRuleTriggerType.keyword,
                    keyword_filter=["discord.gg/*", "discord.com/invite/*", "discordapp.com/invite/*"],
                ),
                block,
            ),
            (
                "PFP · Anti-spam",
                discord.AutoModTrigger(type=discord.AutoModRuleTriggerType.mention_spam, mention_limit=6),
                block,
            ),
            (
                "PFP · Langage",
                discord.AutoModTrigger(type=discord.AutoModRuleTriggerType.keyword_preset, presets=discord.AutoModPresets.all()),
                alert + block,
            ),
        ]
        for name, trigger, actions in specs:
            if name in existing:
                continue
            try:
                await guild.create_automod_rule(
                    name=name,
                    event_type=discord.AutoModRuleEventType.message_send,
                    trigger=trigger,
                    actions=actions,
                    enabled=True,
                    exempt_roles=[staff_role] if staff_role else [],
                    exempt_channels=[alert_channel] if alert_channel else [],
                    reason=f"Protection — {self.brand}",
                )
            except discord.HTTPException:
                self.report.warnings.append(f"Règle AutoMod « {name} » non créée.")

    def gallery_channel_for(self, guild: discord.Guild, key: str):
        """Retrouve le salon galerie d'un thème (seed_key → nom du blueprint)."""
        spec = next((c for cat in BLUEPRINT for c in cat.channels if c.seed_key == key), None)
        if spec:
            ch = discord.utils.get(guild.text_channels, name=spec.name)
            if ch:
                return ch
        row = self.db.get_guild(guild.id)
        if row and row["gallery_channel"]:
            ch = guild.get_channel(row["gallery_channel"])
            if ch:
                return ch
        return None

    # ── drops ────────────────────────────────────────────────────────────
    async def drop_now(self, guild: discord.Guild, key: str | None = None, channel_id: int | None = None):
        row = self.db.get_guild(guild.id)
        channel = None
        if channel_id:
            channel = guild.get_channel(channel_id)
        if channel is None and row and row["drop_channel"]:
            channel = guild.get_channel(row["drop_channel"])
        if channel is None:
            channel = discord.utils.get(guild.text_channels, name=DROP_CHANNEL)
        if not isinstance(channel, discord.TextChannel):
            return None
        keys = [c.seed_key for cat in BLUEPRINT for c in cat.channels if c.seed_key]
        key = key or keys[(self.db.get_counter(guild.id, "drop") + 1) % len(keys)]
        variant = self.db.bump_counter(guild.id, "drop") + 1
        title, _ = art.gallery_meta(key)
        img = images.drop_card(f"{title} · modèle #{variant}", art.make_abstract(512, key, variant), key=key)
        file = discord.File(io_bytes(img), filename="drop.png")
        e = embed(
            title="🎁 Drop du jour",
            description=f"La PFP mise à l'honneur aujourd'hui ✦\n{LINE}\n"
            f"`!save` sous cette carte pour la garder.\n`!drop` pour en relancer une.",
            color=art.palette_for(key)[1],
            image="attachment://drop.png",
        )
        e.set_footer(text=f"{self.brand} · un drop chaque jour à 10h")
        msg = await channel.send(embed=e, file=file)
        self.db.set_setting(guild.id, last_drop=msg.created_at.date().isoformat())
        return msg


# ─────────────────────────────────────────────────────────────────────────
#  Outils
# ─────────────────────────────────────────────────────────────────────────
def io_bytes(img) -> "io.BytesIO":  # noqa: ANN001
    import io

    return io.BytesIO(art.to_bytes(img))


def staff_role_of(guild: discord.Guild, *names: str) -> Optional[discord.Role]:
    for name in names:
        role = discord.utils.get(guild.roles, name=name)
        if role:
            return role
    return None


async def _upsert_anchor(channel: discord.TextChannel, bot, key: str, embed_obj: discord.Embed, view) -> None:
    """Publie un message persistant et le remplace à chaque rebuild."""
    msg_id = int(bot.db.get_meta(f"anchor:{channel.guild.id}:{key}", "0") or 0)
    if msg_id:
        try:
            old = await channel.fetch_message(msg_id)
            await old.delete()
        except (discord.NotFound, discord.HTTPException):
            pass
    kwargs = {"embed": embed_obj}
    if view is not None:
        kwargs["view"] = view
    msg = await channel.send(**kwargs)
    bot.db.set_meta(f"anchor:{channel.guild.id}:{key}", str(msg.id))


async def _send_intro_once(channel: discord.TextChannel, bot, text: str) -> None:
    """Panneau d'accueil d'une galerie (une seule fois par salon)."""
    key = f"intro:{channel.guild.id}:{channel.id}"
    if bot.db.get_meta(key):
        return
    from .ui import GalleryIntroView

    try:
        e = embed(
            title=f"🖼️ Galerie {getattr(bot, 'brand', '') or ''}".strip(),
            description=f"{text}\n{LINE}\n**Les membres peuvent lire, pas écrire** : "
            "les publications sont faites par le staff.\n"
            "Une PFP te plaît ? Clique sur ⭐ pour la recommander au staff, "
            "ou propose la tienne via **📥・suggestions-pfp**.",
            color=DEFAULT_COLOR,
        )
        await channel.send(embed=e, view=GalleryIntroView())
        bot.db.set_meta(key, "1")
    except discord.HTTPException:
        pass
