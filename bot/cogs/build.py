"""Commandes de build 100 % custom : tout se configure dans Discord.

Aucun fichier à éditer. Chaque commande modifie la configuration en base ;
`!build apply` applique le résultat sur le serveur (création/mise à jour),
et `!build prune` supprime ce qui a été retiré de la configuration.
"""

from __future__ import annotations

import io
import re
from typing import Optional

import discord
from discord.ext import commands
from PIL import Image

from .. import autobuild
from .. import build_editor as editor
from .. import preset
from ..blueprint import (
    BuildError,
    build_assets_dir,
    load_raw,
    parse_build,
    save_build,
)
from ..constants import HEX, LINE
from ..ui import embed, error, info, success, warning

SETTINGS = {
    "member_role": "Rôle donné par le bouton des règles",
    "staff_role": "Rôle staff (permissions)",
    "muted_role": "Rôle muet (`!mute`)",
    "log_channel": "Salon des logs",
    "drop_channel": "Salon des drops",
    "gallery_channel": "Salon galerie par défaut",
    "submission_channel": "Salon des propositions",
    "welcome_channel": "Salon de bienvenue (manuel)",
    "rules_channel": "Salon des règles",
    "roles_channel": "Salon des menus de rôles",
}


def _bool(value: str) -> bool:
    return str(value).strip().lower() in ("1", "true", "oui", "yes", "on", "vrai", "activer")


def _mention_id(value: str) -> int | None:
    match = re.match(r"^<[@#]&?!?(\d+)>$", value.strip())
    return int(match.group(1)) if match else None


def _split(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;]", value) if part.strip()]


class Build(commands.Cog):
    """Configuration complète du serveur par commandes."""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def db(self):
        return self.bot.db

    async def cog_check(self, ctx: commands.Context) -> bool:
        if ctx.guild is None:
            raise commands.CheckFailure("Commande réservée aux serveurs.")
        if not ctx.author.guild_permissions.administrator:
            raise commands.CheckFailure("Réservé aux administrateurs.")
        return True

    # ── helpers ──────────────────────────────────────────────────────────
    def _data(self, guild_id: int) -> dict:
        return load_raw(self.db, guild_id)

    async def _commit(self, ctx: commands.Context, data: dict, message: str) -> bool:
        try:
            save_build(self.db, ctx.guild.id, data)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return False
        await ctx.reply(embed=success(f"{message}\n{LINE}\n`!build apply` pour appliquer."), mention_author=False)
        return True

    def _role_ref(self, ctx: commands.Context, value: str) -> str:
        mention = _mention_id(value)
        if mention:
            role = ctx.guild.get_role(mention)
            return str(role.id) if role else str(mention)
        role = discord.utils.get(ctx.guild.roles, name=value)
        if role is None and value.startswith("@"):
            role = discord.utils.get(ctx.guild.roles, name=value[1:])
        return str(role.id) if role else value

    def _channel_ref(self, ctx: commands.Context, value: str) -> str:
        mention = _mention_id(value)
        if mention:
            return str(mention)
        channel = discord.utils.get(ctx.guild.channels, name=value.lstrip("#"))
        return str(channel.id) if channel else value

    async def _apply(self, ctx: commands.Context, *, prune: bool, confirmer: bool) -> None:
        if ctx.guild is None:
            return
        if not confirmer:
            action = "appliquer le build (et supprimer ce qui en a été retiré)" if prune else "appliquer le build"
            await ctx.reply(
                embed=warning(
                    f"Cette commande va **{action}** sur **{ctx.guild.name}**.\n"
                    f"{LINE}\nRelance avec `confirmer:oui`.\n"
                    "Rien n'est supprimé sans `!build prune`.",
                    title="Confirmation requise",
                ),
                mention_author=False,
            )
            return
        await ctx.defer()
        builder = self.bot.builder.__class__(self.bot)
        try:
            report = await builder.run(ctx.guild, prune=prune)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        self.bot.builder = builder
        e = embed(title="🏗️ Build appliqué", description=f"{report.summary()}\n{LINE}", color=HEX["mint"])
        if report.warnings:
            e.add_field(
                name="⚠️ Avertissements",
                value="\n".join(f"• {w}" for w in report.warnings[:8]),
                inline=False,
            )
        if report.errors:
            e.add_field(
                name="❌ Erreurs",
                value="\n".join(f"• {x}" for x in report.errors[:8]),
                inline=False,
            )
        await ctx.reply(embed=e, mention_author=False)

    # ── groupe principal ─────────────────────────────────────────────────
    @commands.hybrid_group(
        name="build",
        aliases=["setup"],
        description="Configure et applique le build custom du serveur.",
        invoke_without_command=True,
    )
    async def build(self, ctx: commands.Context, confirmer: bool = False) -> None:
        if ctx.invoked_subcommand is not None:
            return
        await self._apply(ctx, prune=False, confirmer=confirmer)

    @build.command(name="apply", description="Applique le build configuré sur le serveur.")
    async def build_apply(self, ctx: commands.Context, confirmer: bool = False) -> None:
        await self._apply(ctx, prune=False, confirmer=confirmer)

    @build.command(name="prune", description="Applique le build et supprime ce qui en a été retiré.")
    async def build_prune(self, ctx: commands.Context, confirmer: bool = False) -> None:
        await self._apply(ctx, prune=True, confirmer=confirmer)

    @build.command(name="show", aliases=["config"], description="Affiche la configuration du build.")
    async def build_show(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        if not self.db.get_build(ctx.guild.id):
            await ctx.reply(
                embed=info(
                    "Aucun build configuré.\n"
                    "Commence par `!build role add`, `!build category add`, "
                    "`!build channel add`, puis `!build apply`."
                ),
                mention_author=False,
            )
            return
        try:
            spec = parse_build(data)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        e = embed(
            title=f"⚙️ Build de {ctx.guild.name}",
            description=f"{spec.summary()}\n{LINE}",
            color=HEX["violet"],
        )
        if spec.roles:
            e.add_field(
                name="Rôles",
                value=", ".join(f"`{r.key}` {r.name}" for r in spec.roles[:15]),
                inline=False,
            )
        if spec.categories:
            lines = []
            for cat in spec.categories[:10]:
                names = ", ".join(f"`{c.key}` {c.name}" for c in cat.channels[:8])
                lines.append(f"**{cat.name}** — {names or 'aucun salon'}")
            e.add_field(name="Salons", value="\n".join(lines)[:1024], inline=False)
        configured = [
            f"`{name}` → {getattr(spec.settings, name)}"
            for name in SETTINGS
            if getattr(spec.settings, name)
        ]
        if configured:
            e.add_field(name="Réglages", value="\n".join(configured)[:1024], inline=False)
        await ctx.reply(embed=e, mention_author=False)

    @build.command(name="reset", description="Efface la configuration du build.")
    @discord.app_commands.describe(
        confirmer="Oui pour effacer la configuration",
        supprimer="Oui pour supprimer aussi les objets créés par le bot",
    )
    async def build_reset(
        self, ctx: commands.Context, confirmer: bool = False, supprimer: bool = False
    ) -> None:
        if not confirmer:
            await ctx.reply(
                embed=warning(
                    "Cela efface **la configuration du build** (rôles, salons, messages définis).\n"
                    "Mets `supprimer:oui` pour supprimer aussi les objets créés par le bot, "
                    "sinon ils restent sur le serveur.\nRelance avec `confirmer:oui`."
                ),
                mention_author=False,
            )
            return
        self.db.delete_build(ctx.guild.id)
        # Un reset est un choix explicite : l'installation automatique ne doit
        # pas recréer le build au prochain redémarrage.
        autobuild.mark_done(self.db, ctx.guild.id)
        deleted = 0
        if supprimer:
            builder = self.bot.builder.__class__(self.bot)
            deleted = await builder.delete_tracked(ctx.guild)
        for row in self.db.build_objects(ctx.guild.id):
            self.db.delete_build_object(ctx.guild.id, row["kind"], row["key"])
        text = "Configuration du build effacée."
        if deleted:
            text = f"{text} **{deleted}** objet(s) supprimé(s) sur Discord."
        await ctx.reply(embed=success(text), mention_author=False)

    # ── rôles ────────────────────────────────────────────────────────────
    @build.group(name="role", description="Gère les rôles du build.", invoke_without_command=True)
    async def role_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.role_list(ctx)

    @role_group.command(name="add", description="Ajoute un rôle au build.")
    @discord.app_commands.describe(
        nom="Nom du rôle",
        couleur="Couleur hex (#8B5CF6)",
        permissions="Permissions séparées par des virgules (administrator, manage_messages…)",
        hoist="Affiché séparément",
        mentionable="Mentionnable",
    )
    async def role_add(
        self,
        ctx: commands.Context,
        nom: str,
        couleur: str = "#99AAB5",
        permissions: str = "",
        hoist: bool = False,
        mentionable: bool = False,
    ) -> None:
        data = self._data(ctx.guild.id)
        try:
            role = editor.add_role(
                data,
                nom,
                color=couleur,
                permissions=_split(permissions),
                hoist=hoist,
                mentionable=mentionable,
            )
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Rôle **{role['name']}** ajouté (`{role['key']}`).")

    @role_group.command(name="edit", description="Modifie un rôle du build.")
    async def role_edit(
        self,
        ctx: commands.Context,
        ref: str,
        nom: Optional[str] = None,
        couleur: Optional[str] = None,
        permissions: Optional[str] = None,
        hoist: Optional[bool] = None,
        mentionable: Optional[bool] = None,
    ) -> None:
        data = self._data(ctx.guild.id)
        role = editor.find_role(data, ref)
        if role is None:
            await ctx.reply(embed=error(f"Rôle `{ref}` introuvable."), mention_author=False)
            return
        if nom:
            role["name"] = nom
        if couleur:
            role["color"] = couleur
        if permissions is not None:
            role["permissions"] = [] if permissions.strip().lower() in ("none", "aucune", "-") else _split(permissions)
        if hoist is not None:
            role["hoist"] = hoist
        if mentionable is not None:
            role["mentionable"] = mentionable
        await self._commit(ctx, data, f"Rôle **{role['name']}** modifié.")

    @role_group.command(name="remove", aliases=["delete"], description="Retire un rôle du build.")
    async def role_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            role = editor.remove_role(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Rôle **{role['name']}** retiré du build. `!build prune` pour le supprimer de Discord.",
        )

    @role_group.command(name="list", description="Liste les rôles du build.")
    async def role_list(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        roles = data.get("roles", [])
        if not roles:
            await ctx.reply(embed=info("Aucun rôle. `!build role add <nom>`."), mention_author=False)
            return
        lines = [
            f"`{r.get('key')}` · **{r.get('name')}** · {r.get('color', '#99AAB5')}"
            f" · perms: {', '.join(r.get('permissions', [])) or '—'}"
            for r in roles
        ]
        await ctx.reply(
            embed=embed("🎭 Rôles du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    # ── catégories ───────────────────────────────────────────────────────
    @build.group(name="category", aliases=["cat"], description="Gère les catégories.", invoke_without_command=True)
    async def category_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.category_list(ctx)

    @category_group.command(name="add", description="Ajoute une catégorie.")
    async def category_add(self, ctx: commands.Context, *, nom: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            category = editor.add_category(data, nom)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Catégorie **{category['name']}** ajoutée (`{category['key']}`).")

    @category_group.command(name="edit", description="Renomme une catégorie.")
    async def category_edit(self, ctx: commands.Context, ref: str, *, nom: str) -> None:
        data = self._data(ctx.guild.id)
        category = editor.find_category(data, ref)
        if category is None:
            await ctx.reply(embed=error(f"Catégorie `{ref}` introuvable."), mention_author=False)
            return
        category["name"] = nom
        await self._commit(ctx, data, f"Catégorie renommée en **{nom}**.")

    @category_group.command(name="remove", aliases=["delete"], description="Retire une catégorie du build.")
    async def category_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            category = editor.remove_category(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Catégorie **{category['name']}** retirée du build (ses salons aussi). "
            "`!build prune` pour supprimer sur Discord.",
        )

    @category_group.command(name="list", description="Liste les catégories et salons.")
    async def category_list(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        categories = data.get("categories", [])
        if not categories:
            await ctx.reply(embed=info("Aucune catégorie. `!build category add <nom>`."), mention_author=False)
            return
        lines = []
        for cat in categories:
            channels = cat.get("channels", [])
            names = ", ".join(f"`{c.get('key')}` {c.get('name')}" for c in channels) or "aucun salon"
            lines.append(f"**{cat.get('name')}** (`{cat.get('key')}`)\n{names}")
        await ctx.reply(
            embed=embed("🗂️ Catégories du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    @category_group.command(name="perm", description="Définit une permission de catégorie.")
    @discord.app_commands.describe(
        categorie="Catégorie (nom ou clé)",
        cible="Rôle (mention/nom) ou @everyone",
        permissions="Permissions séparées par des virgules",
        valeur="on/off",
    )
    async def category_perm(
        self,
        ctx: commands.Context,
        categorie: str,
        cible: str,
        permissions: str,
        valeur: str = "on",
    ) -> None:
        data = self._data(ctx.guild.id)
        target = "@everyone" if cible.strip() == "@everyone" else self._role_ref(ctx, cible)
        perms = {name: _bool(valeur) for name in _split(permissions)}
        if not perms:
            await ctx.reply(embed=error("Indique au moins une permission."), mention_author=False)
            return
        try:
            category = editor.set_category_permission(data, categorie, target, perms)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Permissions de la catégorie **{category['name']}** mises à jour pour `{target}`.",
        )

    @category_group.command(name="permclear", description="Efface les permissions custom d'une catégorie.")
    async def category_permclear(
        self, ctx: commands.Context, categorie: str, cible: Optional[str] = None
    ) -> None:
        data = self._data(ctx.guild.id)
        target = None if cible is None else ("@everyone" if cible.strip() == "@everyone" else self._role_ref(ctx, cible))
        try:
            category = editor.clear_category_permissions(data, categorie, target)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Permissions de la catégorie **{category['name']}** effacées.")

    # ── salons ───────────────────────────────────────────────────────────
    @build.group(name="channel", aliases=["salon"], description="Gère les salons.", invoke_without_command=True)
    async def channel_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.channel_list(ctx)

    @channel_group.command(name="add", description="Ajoute un salon à une catégorie.")
    @discord.app_commands.describe(
        categorie="Catégorie (nom ou clé)",
        nom="Nom du salon",
        type="text, voice ou forum",
        theme="Thème de galerie associé (pour !pfp / !post)",
    )
    async def channel_add(
        self,
        ctx: commands.Context,
        categorie: str,
        nom: str,
        type: str = "text",
        theme: str = "",
    ) -> None:
        data = self._data(ctx.guild.id)
        try:
            channel = editor.add_channel(data, categorie, nom, kind=type.lower(), theme=theme.lower())
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Salon **{channel['name']}** ajouté (`{channel['key']}`).")

    @channel_group.command(name="edit", description="Modifie un salon du build.")
    @discord.app_commands.describe(
        ref="Clé ou nom du salon",
        nom="Nouveau nom",
        topic="Nouveau sujet",
        slowmode="Slowmode en secondes (0-21600)",
        theme="Thème de galerie",
        nsfw="Salon NSFW",
    )
    async def channel_edit(
        self,
        ctx: commands.Context,
        ref: str,
        nom: Optional[str] = None,
        topic: Optional[str] = None,
        slowmode: Optional[int] = None,
        theme: Optional[str] = None,
        nsfw: Optional[bool] = None,
    ) -> None:
        data = self._data(ctx.guild.id)
        found = editor.find_channel(data, ref)
        if found is None:
            await ctx.reply(embed=error(f"Salon `{ref}` introuvable."), mention_author=False)
            return
        _, channel = found
        if nom:
            channel["name"] = nom
        if topic is not None:
            channel["topic"] = topic
        if slowmode is not None:
            channel["slowmode"] = max(0, min(21600, slowmode))
        if theme is not None:
            channel["theme"] = theme.lower()
        if nsfw is not None:
            channel["nsfw"] = nsfw
        await self._commit(ctx, data, f"Salon **{channel['name']}** modifié.")

    @channel_group.command(name="remove", aliases=["delete"], description="Retire un salon du build.")
    async def channel_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            channel = editor.remove_channel(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Salon **{channel['name']}** retiré du build. `!build prune` pour le supprimer de Discord.",
        )

    @channel_group.command(name="list", description="Liste les salons du build.")
    async def channel_list(self, ctx: commands.Context, categorie: Optional[str] = None) -> None:
        data = self._data(ctx.guild.id)
        categories = data.get("categories", [])
        if categorie:
            cat = editor.find_category(data, categorie)
            categories = [cat] if cat else []
        lines = []
        for cat in categories:
            for ch in cat.get("channels", []):
                lines.append(
                    f"`{ch.get('key')}` · **{ch.get('name')}** · {ch.get('type', 'text')}"
                    f" · cat: {cat.get('name')}"
                    + (f" · thème: {ch.get('theme')}" if ch.get("theme") else "")
                )
        if not lines:
            await ctx.reply(embed=info("Aucun salon. `!build channel add <catégorie> <nom>`."), mention_author=False)
            return
        await ctx.reply(
            embed=embed("💬 Salons du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    # ── permissions ──────────────────────────────────────────────────────
    @build.command(name="perm", description="Définit une permission d'un salon pour un rôle.")
    @discord.app_commands.describe(
        salon="Salon (nom ou clé)",
        cible="Rôle (mention/nom) ou @everyone",
        permissions="Permissions séparées par des virgules (view_channel, send_messages…)",
        valeur="on/off",
    )
    async def build_perm(
        self,
        ctx: commands.Context,
        salon: str,
        cible: str,
        permissions: str,
        valeur: str = "on",
    ) -> None:
        data = self._data(ctx.guild.id)
        target = "@everyone" if cible.strip() == "@everyone" else self._role_ref(ctx, cible)
        perms = {name: _bool(valeur) for name in _split(permissions)}
        if not perms:
            await ctx.reply(embed=error("Indique au moins une permission."), mention_author=False)
            return
        try:
            channel = editor.set_permission(data, salon, target, perms)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Permissions de **{channel['name']}** mises à jour pour `{target}` : "
            + ", ".join(f"{k}={v}" for k, v in perms.items()),
        )

    @build.command(name="permclear", description="Efface les permissions custom d'un salon.")
    async def build_permclear(self, ctx: commands.Context, salon: str, cible: Optional[str] = None) -> None:
        data = self._data(ctx.guild.id)
        target = None if cible is None else ("@everyone" if cible.strip() == "@everyone" else self._role_ref(ctx, cible))
        try:
            channel = editor.clear_permissions(data, salon, target)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Permissions de **{channel['name']}** effacées.")

    @build.command(name="perms", description="Affiche les permissions custom d'un salon.")
    async def build_perms(self, ctx: commands.Context, salon: str) -> None:
        data = self._data(ctx.guild.id)
        found = editor.find_channel(data, salon)
        if found is None:
            await ctx.reply(embed=error(f"Salon `{salon}` introuvable."), mention_author=False)
            return
        _, channel = found
        perms = channel.get("permissions", {})
        if not perms:
            await ctx.reply(embed=info(f"Aucune permission custom pour **{channel['name']}**."), mention_author=False)
            return
        lines = [
            f"**{target}** : " + ", ".join(f"{k}={v}" for k, v in values.items())
            for target, values in perms.items()
        ]
        await ctx.reply(
            embed=embed(f"🔐 Permissions de {channel['name']}", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    # ── réglages ─────────────────────────────────────────────────────────
    @build.command(name="set", description="Définit un réglage (rôle/salon) du build.")
    @discord.app_commands.describe(
        nom="Nom du réglage",
        valeur="Rôle/salon (mention ou nom). Vide pour effacer.",
    )
    @discord.app_commands.choices(
        nom=[discord.app_commands.Choice(name=key, value=key) for key in SETTINGS]
    )
    async def build_set(self, ctx: commands.Context, nom: str, valeur: Optional[str] = None) -> None:
        if nom not in SETTINGS:
            await ctx.reply(
                embed=error(
                    f"Réglage inconnu. Choix : {', '.join(f'`{k}`' for k in SETTINGS)}"
                ),
                mention_author=False,
            )
            return
        data = self._data(ctx.guild.id)
        if not valeur:
            editor.set_setting(data, nom, "")
            await self._commit(ctx, data, f"Réglage `{nom}` effacé.")
            return
        if nom.endswith("_role"):
            ref = self._role_ref(ctx, valeur)
        else:
            ref = self._channel_ref(ctx, valeur)
        editor.set_setting(data, nom, ref)
        await self._commit(ctx, data, f"Réglage `{nom}` → `{valeur}` ({SETTINGS[nom]}).")

    # ── messages ─────────────────────────────────────────────────────────
    @build.group(name="message", aliases=["msg"], description="Gère les messages custom.", invoke_without_command=True)
    async def message_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.message_list(ctx)

    async def _store_attachment(self, ctx: commands.Context, attachment: discord.Attachment) -> str:
        data = await attachment.read()
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except Exception as exc:
            raise BuildError("La pièce jointe n'est pas une image valide.") from exc
        directory = build_assets_dir(ctx.guild.id)
        directory.mkdir(parents=True, exist_ok=True)
        ext = ("." + attachment.filename.rsplit(".", 1)[-1].lower()) if "." in attachment.filename else ".png"
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            ext = ".png"
        filename = f"msg_{ctx.message.id}{ext}"
        (directory / filename).write_bytes(data)
        return filename

    @message_group.command(name="add", description="Ajoute un message custom dans un salon.")
    @discord.app_commands.describe(
        salon="Salon cible",
        titre="Titre de l'embed",
        description="Texte de l'embed",
        bouton="Bouton : vide, save ou rules",
        etiquette="Texte du bouton (obligatoire si bouton, sauf emoji)",
        emoji="Emoji du bouton (facultatif)",
        image="Image de l'embed (optionnelle)",
    )
    async def message_add(
        self,
        ctx: commands.Context,
        salon: discord.TextChannel,
        titre: str,
        description: str = "",
        bouton: str = "",
        etiquette: str = "",
        emoji: str = "",
        image: Optional[discord.Attachment] = None,
    ) -> None:
        data = self._data(ctx.guild.id)
        attachment = image or (ctx.message.attachments[0] if ctx.message.attachments else None)
        filename = ""
        if attachment is not None:
            try:
                filename = await self._store_attachment(ctx, attachment)
            except BuildError as exc:
                await ctx.reply(embed=error(str(exc)), mention_author=False)
                return
        message = editor.add_message(
            data,
            str(salon.id),
            titre,
            description,
            color=HEX["violet"],
            image=filename,
            button=bouton.lower(),
            button_label=etiquette,
            button_emoji=emoji,
        )
        await self._commit(ctx, data, f"Message **{message['key']}** ajouté pour {salon.mention}.")

    @message_group.command(name="edit", description="Modifie un message custom.")
    async def message_edit(
        self,
        ctx: commands.Context,
        ref: str,
        titre: Optional[str] = None,
        description: Optional[str] = None,
        bouton: Optional[str] = None,
        etiquette: Optional[str] = None,
        emoji: Optional[str] = None,
        image: Optional[discord.Attachment] = None,
        effacer_image: bool = False,
    ) -> None:
        data = self._data(ctx.guild.id)
        message = editor.find_message(data, ref)
        if message is None:
            await ctx.reply(embed=error(f"Message `{ref}` introuvable."), mention_author=False)
            return
        if titre is not None:
            message["title"] = titre
        if description is not None:
            message["description"] = description
        if bouton is not None:
            message["button"] = bouton.lower()
        if etiquette is not None:
            message["button_label"] = etiquette
        if emoji is not None:
            message["button_emoji"] = emoji
        if effacer_image:
            message["image"] = ""
        attachment = image or (ctx.message.attachments[0] if ctx.message.attachments else None)
        if attachment is not None:
            try:
                message["image"] = await self._store_attachment(ctx, attachment)
            except BuildError as exc:
                await ctx.reply(embed=error(str(exc)), mention_author=False)
                return
        await self._commit(ctx, data, f"Message **{message['key']}** modifié.")

    @message_group.command(name="remove", aliases=["delete"], description="Retire un message custom.")
    async def message_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            message = editor.remove_message(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Message **{message['key']}** retiré du build. `!build prune` pour le supprimer de Discord.",
        )

    @message_group.command(name="list", description="Liste les messages custom.")
    async def message_list(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        messages = data.get("messages", [])
        if not messages:
            await ctx.reply(embed=info("Aucun message. `!build message add #salon titre`."), mention_author=False)
            return
        lines = [
            f"`{m.get('key')}` · **{m.get('title') or 'Sans titre'}** · salon `{m.get('channel')}`"
            f" · bouton: {m.get('button') or '—'}"
            for m in messages
        ]
        await ctx.reply(
            embed=embed("📨 Messages du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    # ── menus de rôles ───────────────────────────────────────────────────
    @build.group(name="menu", description="Gère les menus de rôles.", invoke_without_command=True)
    async def menu_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.menu_list(ctx)

    def _parse_roles(self, ctx: commands.Context, value: str) -> list[str]:
        roles = []
        for part in _split(value):
            mention = _mention_id(part)
            if mention:
                role = ctx.guild.get_role(mention)
                roles.append(str(role.id) if role else str(mention))
            else:
                role = discord.utils.get(ctx.guild.roles, name=part)
                if role is None and part.startswith("@"):
                    role = discord.utils.get(ctx.guild.roles, name=part[1:])
                roles.append(str(role.id) if role else part)
        return roles

    @menu_group.command(name="add", description="Ajoute un menu de rôles dans un salon.")
    @discord.app_commands.describe(
        salon="Salon cible",
        titre="Titre du menu",
        roles="Rôles séparés par des virgules (mentions ou noms)",
        description="Texte du menu",
    )
    async def menu_add(
        self,
        ctx: commands.Context,
        salon: discord.TextChannel,
        titre: str,
        roles: str,
        description: str = "",
    ) -> None:
        data = self._data(ctx.guild.id)
        role_refs = self._parse_roles(ctx, roles)
        if not role_refs:
            await ctx.reply(embed=error("Indique au moins un rôle."), mention_author=False)
            return
        menu = editor.add_menu(data, str(salon.id), titre, description, role_refs)
        await self._commit(ctx, data, f"Menu **{menu['key']}** ajouté pour {salon.mention}.")

    @menu_group.command(name="edit", description="Modifie un menu de rôles.")
    async def menu_edit(
        self,
        ctx: commands.Context,
        ref: str,
        titre: Optional[str] = None,
        roles: Optional[str] = None,
        description: Optional[str] = None,
    ) -> None:
        data = self._data(ctx.guild.id)
        menu = editor.find_menu(data, ref)
        if menu is None:
            await ctx.reply(embed=error(f"Menu `{ref}` introuvable."), mention_author=False)
            return
        if titre:
            menu["title"] = titre
        if roles:
            menu["roles"] = self._parse_roles(ctx, roles)
        if description is not None:
            menu["description"] = description
        await self._commit(ctx, data, f"Menu **{menu['key']}** modifié.")

    @menu_group.command(name="remove", aliases=["delete"], description="Retire un menu de rôles.")
    async def menu_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            menu = editor.remove_menu(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Menu **{menu['key']}** retiré du build. `!build prune` pour le supprimer de Discord.",
        )

    @menu_group.command(name="list", description="Liste les menus de rôles.")
    async def menu_list(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        menus = data.get("role_menus", [])
        if not menus:
            await ctx.reply(embed=info("Aucun menu. `!build menu add #salon titre @role1,@role2`."), mention_author=False)
            return
        lines = [
            f"`{m.get('key')}` · **{m.get('title')}** · salon `{m.get('channel')}`"
            f" · rôles: {', '.join(m.get('roles', []))}"
            for m in menus
        ]
        await ctx.reply(
            embed=embed("🎛️ Menus du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    # ── identité du serveur ──────────────────────────────────────────────
    @build.group(name="server", description="Nom, description, icône et bannière.", invoke_without_command=True)
    async def server_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            data = self._data(ctx.guild.id).get("server", {})
            await ctx.reply(
                embed=info(
                    f"**Nom** · {data.get('name') or '—'}\n"
                    f"**Description** · {data.get('description') or '—'}\n"
                    f"**Icône** · {data.get('icon') or '—'}\n"
                    f"**Bannière** · {data.get('banner') or '—'}",
                    title="Identité du build",
                ),
                mention_author=False,
            )

    @server_group.command(name="name", description="Définit le nom du serveur.")
    async def server_name(self, ctx: commands.Context, *, nom: str) -> None:
        data = self._data(ctx.guild.id)
        editor.set_server(data, name=nom)
        await self._commit(ctx, data, f"Nom du serveur → **{nom}**.")

    @server_group.command(name="description", description="Définit la description du serveur.")
    async def server_description(self, ctx: commands.Context, *, description: str) -> None:
        data = self._data(ctx.guild.id)
        editor.set_server(data, description=description)
        await self._commit(ctx, data, "Description du serveur mise à jour.")

    async def _server_image(self, ctx: commands.Context, field: str, attachment: Optional[discord.Attachment]) -> None:
        attachment = attachment or (ctx.message.attachments[0] if ctx.message.attachments else None)
        if attachment is None:
            await ctx.reply(embed=error("Joint une image à la commande."), mention_author=False)
            return
        data_bytes = await attachment.read()
        try:
            with Image.open(io.BytesIO(data_bytes)) as img:
                img.verify()
        except Exception:
            await ctx.reply(embed=error("La pièce jointe n'est pas une image valide."), mention_author=False)
            return
        directory = build_assets_dir(ctx.guild.id)
        directory.mkdir(parents=True, exist_ok=True)
        ext = ".png"
        if "." in attachment.filename:
            candidate = "." + attachment.filename.rsplit(".", 1)[-1].lower()
            if candidate in (".png", ".jpg", ".jpeg", ".webp"):
                ext = candidate
        filename = f"{field}{ext}"
        (directory / filename).write_bytes(data_bytes)
        data = self._data(ctx.guild.id)
        editor.set_server(data, **{field: filename})
        await self._commit(ctx, data, f"{field.capitalize()} du serveur enregistrée (`{filename}`).")

    @server_group.command(name="icon", description="Définit l'icône du serveur (image jointe).")
    async def server_icon(
        self, ctx: commands.Context, image: Optional[discord.Attachment] = None
    ) -> None:
        await self._server_image(ctx, "icon", image)

    @server_group.command(name="banner", description="Définit la bannière du serveur (image jointe).")
    async def server_banner(
        self, ctx: commands.Context, image: Optional[discord.Attachment] = None
    ) -> None:
        await self._server_image(ctx, "banner", image)

    @server_group.command(name="clear", description="Retire l'icône ou la bannière du build.")
    @discord.app_commands.describe(champ="icon ou banner")
    async def server_clear(self, ctx: commands.Context, champ: str) -> None:
        champ = champ.lower().strip()
        if champ not in ("icon", "banner"):
            await ctx.reply(embed=error("Choix : `icon` ou `banner`."), mention_author=False)
            return
        data = self._data(ctx.guild.id)
        editor.set_server(data, **{champ: ""})
        await self._commit(ctx, data, f"{champ.capitalize()} retirée du build.")

    # ── emojis custom ────────────────────────────────────────────────────
    @build.group(name="emoji", description="Gère les emojis custom du build.", invoke_without_command=True)
    async def emoji_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.emoji_list(ctx)

    @emoji_group.command(name="add", description="Ajoute un emoji custom (image jointe).")
    async def emoji_add(
        self,
        ctx: commands.Context,
        nom: str,
        image: Optional[discord.Attachment] = None,
    ) -> None:
        attachment = image or (ctx.message.attachments[0] if ctx.message.attachments else None)
        if attachment is None:
            await ctx.reply(embed=error("Joint une image à la commande."), mention_author=False)
            return
        try:
            filename = await self._store_attachment(ctx, attachment)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        data = self._data(ctx.guild.id)
        try:
            emoji = editor.add_emoji(data, nom, filename)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Emoji **{emoji['name']}** ajouté au build.")

    @emoji_group.command(name="remove", aliases=["delete"], description="Retire un emoji du build.")
    async def emoji_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            emoji = editor.remove_emoji(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Emoji **{emoji['name']}** retiré du build. `!build prune` pour le supprimer de Discord.",
        )

    @emoji_group.command(name="list", description="Liste les emojis du build.")
    async def emoji_list(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        emojis = data.get("emojis", [])
        if not emojis:
            await ctx.reply(embed=info("Aucun emoji. `!build emoji add <nom>` + image."), mention_author=False)
            return
        lines = [f"`{e.get('key')}` · **{e.get('name')}** · {e.get('image')}" for e in emojis]
        await ctx.reply(
            embed=embed("😀 Emojis du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )

    # ── AutoMod ──────────────────────────────────────────────────────────
    @build.group(name="automod", description="Gère les règles AutoMod du build.", invoke_without_command=True)
    async def automod_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await self.automod_list(ctx)

    @automod_group.command(name="add", description="Ajoute une règle AutoMod.")
    @discord.app_commands.describe(
        nom="Nom de la règle",
        type="keyword, mention_spam ou preset",
        action="block, alert ou both",
        valeur="Mots-clés/presets séparés par des virgules, ou limite de mentions",
        salon_alerte="Salon des alertes (action alert/both)",
    )
    async def automod_add(
        self,
        ctx: commands.Context,
        nom: str,
        type: str,
        action: str = "block",
        valeur: str = "",
        salon_alerte: Optional[discord.TextChannel] = None,
    ) -> None:
        kind = type.lower()
        data = self._data(ctx.guild.id)
        kwargs: dict = {"kind": kind, "action": action.lower()}
        if kind == "keyword":
            kwargs["keywords"] = _split(valeur)
        elif kind == "mention_spam":
            kwargs["mention_limit"] = int(valeur) if valeur.isdigit() else 6
        elif kind == "preset":
            kwargs["presets"] = _split(valeur)
        else:
            await ctx.reply(embed=error("Type invalide : `keyword`, `mention_spam` ou `preset`."), mention_author=False)
            return
        if salon_alerte:
            kwargs["alert_channel"] = str(salon_alerte.id)
        try:
            rule = editor.add_automod(data, nom, **kwargs)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(ctx, data, f"Règle AutoMod **{rule['name']}** ajoutée.")

    @automod_group.command(name="remove", aliases=["delete"], description="Retire une règle AutoMod.")
    async def automod_remove(self, ctx: commands.Context, ref: str) -> None:
        data = self._data(ctx.guild.id)
        try:
            rule = editor.remove_automod(data, ref)
        except BuildError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await self._commit(
            ctx,
            data,
            f"Règle AutoMod **{rule['name']}** retirée. `!build prune` pour la supprimer de Discord.",
        )

    @automod_group.command(name="list", description="Liste les règles AutoMod du build.")
    async def automod_list(self, ctx: commands.Context) -> None:
        data = self._data(ctx.guild.id)
        rules = data.get("automod", [])
        if not rules:
            await ctx.reply(embed=info("Aucune règle AutoMod dans le build."), mention_author=False)
            return
        lines = [
            f"`{r.get('key')}` · **{r.get('name')}** · {r.get('kind', 'keyword')}"
            f" · action: {r.get('action', 'block')}"
            for r in rules
        ]
        await ctx.reply(
            embed=embed("🛡️ AutoMod du build", "\n".join(lines)[:4000], color=HEX["violet"]),
            mention_author=False,
        )


    # ── build automatique ────────────────────────────────────────────────
    async def _autobuild_install(self, ctx: commands.Context, *, confirmer: bool) -> None:
        if self.db.get_build(ctx.guild.id) and not confirmer:
            await ctx.reply(
                embed=warning(
                    "Un build existe déjà sur ce serveur.\n"
                    "L'installer va remplacer la configuration par le build automatique "
                    f"**{preset.styled('📕', 'Règles')}**.\n"
                    f"{LINE}\nRelance avec `confirmer:oui` pour confirmer."
                ),
                mention_author=False,
            )
            return
        await ctx.defer()
        autobuild.set_enabled(self.db, ctx.guild.id, True)
        ok = await autobuild.install(self.bot, ctx.guild, force=True)
        if not ok:
            await ctx.reply(
                embed=error(
                    "Le build automatique n'a pas pu être installé. "
                    "Vérifie que le bot a la permission Administrateur."
                ),
                mention_author=False,
            )
            return
        spec = parse_build(self._data(ctx.guild.id))
        await ctx.reply(
            embed=success(
                f"Build automatique installé.\n{spec.summary()}\n{LINE}\n"
                "Les salons PFP ne sont pas créés : occupe-t'en quand tu veux."
            ),
            mention_author=False,
        )

    @commands.hybrid_group(
        name="autobuild",
        description="Gère le build automatique (design .ᐟ.ᐟ | …).",
        invoke_without_command=True,
    )
    @discord.app_commands.describe(confirmer="Oui pour installer le build automatique")
    async def autobuild_cmd(self, ctx: commands.Context, confirmer: bool = False) -> None:
        if ctx.invoked_subcommand is not None:
            return
        await self._autobuild_install(ctx, confirmer=confirmer)

    @autobuild_cmd.command(name="install", description="Installe le build automatique (design .ᐟ.ᐟ | …).")
    @discord.app_commands.describe(confirmer="Oui pour écraser la configuration actuelle")
    async def autobuild_install(self, ctx: commands.Context, confirmer: bool = False) -> None:
        await self._autobuild_install(ctx, confirmer=confirmer)

    @autobuild_cmd.command(name="on", description="Active le build automatique à la prochaine arrivée.")
    async def autobuild_on(self, ctx: commands.Context) -> None:
        autobuild.set_enabled(self.db, ctx.guild.id, True)
        await ctx.reply(
            embed=success("Build automatique activé pour ce serveur."),
            mention_author=False,
        )

    @autobuild_cmd.command(name="off", description="Désactive le build automatique.")
    async def autobuild_off(self, ctx: commands.Context) -> None:
        autobuild.set_enabled(self.db, ctx.guild.id, False)
        await ctx.reply(
            embed=success("Build automatique désactivé pour ce serveur."),
            mention_author=False,
        )

    @autobuild_cmd.command(name="show", description="Affiche les salons du build automatique.")
    async def autobuild_show(self, ctx: commands.Context) -> None:
        spec = parse_build(preset.build_preset())
        lines = []
        for cat in spec.categories:
            names = "\n".join(f"• {c.name}" for c in cat.channels)
            lines.append(f"**{cat.name}**\n{names}")
        await ctx.reply(
            embed=embed(
                title="🏗️ Build automatique",
                description="\n\n".join(lines)[:4000],
                color=HEX["violet"],
                footer="Aucun salon PFP · design .ᐟ.ᐟ | …",
            ),
            mention_author=False,
        )


async def setup(bot) -> None:
    await bot.add_cog(Build(bot))