"""Commandes d'administration : build, réparation, réglages, modération, logs."""

from __future__ import annotations

import io
import random
from typing import Optional

import discord
from discord.ext import commands

from .. import art
from ..builder import BlueprintBuilder
from ..config import CONFIG
from ..constants import HEX, LINE
from ..ui import embed, error, info, success, warning


class Admin(commands.Cog):
    """Tout ce qui construit et maintient le serveur."""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def db(self):
        return self.bot.db

    # ── construction ─────────────────────────────────────────────────────
    @commands.hybrid_command(name="build", aliases=["setup", "construire"], description="Construit le serveur complet.")
    @commands.has_guild_permissions(administrator=True)
    @commands.bot_has_guild_permissions(manage_channels=True, manage_roles=True)
    @discord.app_commands.describe(confirmer="Confirme la construction complète du serveur")
    async def build(self, ctx: commands.Context, confirmer: bool = False) -> None:
        if ctx.guild is None:
            return
        if not confirmer and not isinstance(ctx.interaction, discord.Interaction):
            # Sécurité : on demande une confirmation explicite en message.
            await ctx.reply(
                embed=warning(
                    "Cette commande va **créer ~45 salons, les rôles, les galeries et les menus**.\n"
                    f"{LINE}\nRelance avec `!build confirmer:oui` pour lancer la construction.\n"
                    "*Rien n'est supprimé : les salons existants sont réutilisés et mis à jour.*",
                    title="Confirmation requise",
                ),
                mention_author=False,
            )
            return
        await ctx.defer(ephemeral=False)
        builder = BlueprintBuilder(self.bot)
        report = await builder.run(ctx.guild)
        self.bot.builder = builder
        e = embed(
            title="🏗️ Serveur construit",
            description=f"{report.summary()}\n{LINE}\n"
            "**Et maintenant ?**\n"
            "• Vérifie que le rôle du bot est **au-dessus** de 👑 Owner\n"
            "• `!refresh` pour republier les messages d'ancrage\n"
            "• `!settings` pour voir la configuration",
            color=HEX["mint"],
        )
        if report.warnings:
            e.add_field(name="⚠️ Avertissements", value="\n".join(f"• {w}" for w in report.warnings[:8]), inline=False)
        if report.errors:
            e.add_field(name="❌ Erreurs", value="\n".join(f"• {x}" for x in report.errors[:8]), inline=False)
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="repair", aliases=["reparer", "fix"], description="Répare les salons manquants.")
    @commands.has_guild_permissions(administrator=True)
    async def repair(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        await ctx.defer()
        builder = BlueprintBuilder(self.bot)
        report = await builder.run(ctx.guild)
        self.bot.builder = builder
        await ctx.reply(
            embed=success(
                f"Réparation terminée : {report.summary()}.\n"
                + ("\n" + "\n".join(f"• {w}" for w in report.warnings[:5]) if report.warnings else ""),
                title="Serveur réparé",
            ),
            mention_author=False,
        )

    @commands.hybrid_command(
        name="buildroles",
        aliases=["roles", "choisissalons", "buildrole"],
        description="Installe le salon « choisis tes salons » (masquer/afficher des catégories).",
    )
    @commands.has_guild_permissions(manage_guild=True)
    async def buildroles(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        perms = ctx.guild.me.guild_permissions if ctx.guild.me else None
        if perms and not (perms.manage_roles and perms.manage_channels):
            await ctx.reply(
                embed=error(
                    "Il me manque les permissions **Gérer les rôles** et **Gérer les salons**. "
                    "Donne-les-moi puis relance `/buildroles`."
                ),
                mention_author=False,
            )
            return
        await ctx.defer()
        result = await self.bot.builder.build_roles(ctx.guild)
        channel = result.get("channel")
        e = success(
            "\n".join(
                [
                    f"**Salon :** {channel.mention if channel else '❌ introuvable'}",
                    f"**Rôles de catégories :** {result['roles_total']} "
                    f"({result['roles_created']} créé(s))",
                    f"**Menu de rôles :** {'✅ publié' if result['roles_panel'] else '⚠️ non publié'}",
                    f"**Panneau « choisis tes salons » :** {'✅ publié' if result['picker'] else '⚠️ non publié'}",
                ]
            )
            + f"\n{LINE}\nTout le monde voit les catégories par défaut : les boutons servent à les **masquer**.",
            title="Salons configurés",
        )
        warnings = [w for w in result.get("warnings", []) if "choisis tes salons" not in w]
        if warnings:
            e.add_field(name="À vérifier", value="\n".join(f"• {w}" for w in warnings[:5]), inline=False)
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="refresh", description="Republie les messages épinglés (règles, rôles, aide).")
    @commands.has_guild_permissions(manage_guild=True)
    async def refresh(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        await ctx.defer()
        from ..builder import BlueprintBuilder

        builder = BlueprintBuilder(self.bot)
        channels = {c.name: c for c in ctx.guild.channels}
        await builder._anchors(ctx.guild, channels)
        await builder.publish_channel_picker(ctx.guild)
        await ctx.reply(embed=success("Messages d'ancrage republiés ✦"), mention_author=False)

    # ── réglages ─────────────────────────────────────────────────────────
    @commands.hybrid_command(name="settings", aliases=["config"], description="Affiche la configuration du serveur.")
    @commands.has_guild_permissions(manage_guild=True)
    async def settings(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        row = self.db.get_guild(ctx.guild.id)
        if row is None:
            await ctx.reply(embed=info("Serveur pas encore configuré. Lance `!build` ✦"), mention_author=False)
            return

        def ch(value):
            c = ctx.guild.get_channel(value) if value else None
            return c.mention if c else "—"

        def role(value):
            r = ctx.guild.get_role(value) if value else None
            return r.mention if r else "—"

        e = embed(
            title=f"⚙️ Configuration de {CONFIG.display_name(ctx.guild)}",
            description=f"Version du build : **{row['build_version']}**\n{LINE}",
            color=HEX["violet"],
            thumbnail=ctx.guild.icon.url if ctx.guild.icon else None,
        )
        e.add_field(name="📜 Règles", value=ch(row["rules_channel"]), inline=True)
        e.add_field(name="⚙️ Logs", value=ch(row["log_channel"]), inline=True)
        e.add_field(name="🎁 Drop", value=ch(row["drop_channel"]), inline=True)
        e.add_field(name="🌟 Vitrine", value=ch(row["gallery_channel"]), inline=True)
        e.add_field(name="📥 Suggestions", value=ch(row["submission_channel"]), inline=True)
        e.add_field(name="🌸 Membre", value=role(row["member_role"]), inline=True)
        e.add_field(name="🛡️ Staff", value=role(row["staff_role"]), inline=True)
        e.set_footer(text="!setlog #salon · !build · !repair")
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="setroles", description="Définit le salon « choisis tes salons » pour ce serveur.")
    @commands.has_guild_permissions(manage_guild=True)
    async def setroles(self, ctx: commands.Context, salon: discord.TextChannel) -> None:
        if ctx.guild is None:
            return
        self.db.set_setting(ctx.guild.id, roles_channel=salon.id)
        ok = await self.bot.builder.publish_channel_picker(ctx.guild, salon)
        if not ok:
            await ctx.reply(embed=error("Le panneau n'a pas pu être publié."), mention_author=False)
        await ctx.reply(
            embed=success(
                f"Le menu de rôles et le panneau **choisis tes salons** vivent désormais dans {salon.mention}."
            ),
            mention_author=False,
        )

    @commands.hybrid_command(name="setlog", description="Définit le salon de logs.")
    @commands.has_guild_permissions(manage_guild=True)
    async def setlog(self, ctx: commands.Context, salon: discord.TextChannel) -> None:
        if ctx.guild is None:
            return
        self.db.set_setting(ctx.guild.id, log_channel=salon.id)
        await ctx.reply(embed=success(f"Les logs seront envoyés dans {salon.mention}."), mention_author=False)

    @commands.hybrid_command(name="setdrop", description="Définit le salon des drops du jour.")
    @commands.has_guild_permissions(manage_guild=True)
    async def setdrop(self, ctx: commands.Context, salon: discord.TextChannel) -> None:
        if ctx.guild is None:
            return
        self.db.set_setting(ctx.guild.id, drop_channel=salon.id)
        await ctx.reply(embed=success(f"Les drops arriveront dans {salon.mention} à 10h."), mention_author=False)

    @commands.hybrid_command(name="setgallery", description="Définit le salon de la vitrine.")
    @commands.has_guild_permissions(manage_guild=True)
    async def setgallery(self, ctx: commands.Context, salon: discord.TextChannel) -> None:
        if ctx.guild is None:
            return
        self.db.set_setting(ctx.guild.id, gallery_channel=salon.id)
        await ctx.reply(embed=success(f"La vitrine sera publiée dans {salon.mention}."), mention_author=False)

    @commands.hybrid_command(name="setsubmit", description="Définit le salon des propositions.")
    @commands.has_guild_permissions(manage_guild=True)
    async def setsubmit(self, ctx: commands.Context, salon: discord.TextChannel) -> None:
        if ctx.guild is None:
            return
        self.db.set_setting(ctx.guild.id, submission_channel=salon.id)
        await ctx.reply(embed=success(f"Les propositions iront dans {salon.mention}."), mention_author=False)

    # ── modération ───────────────────────────────────────────────────────
    @commands.hybrid_command(name="warn", description="Avertit un membre.")
    @commands.has_guild_permissions(moderate_members=True)
    async def warn(self, ctx: commands.Context, membre: discord.Member, *, raison: str = "Non précisée") -> None:
        if ctx.guild is None:
            return
        if membre.bot:
            await ctx.reply(embed=error("Les bots ne sont pas avertis."), mention_author=False)
            return
        wid = self.db.add_warning(ctx.guild.id, membre.id, ctx.author.id, raison)
        total = len(self.db.warnings_for(ctx.guild.id, membre.id))
        e = embed(
            title="⚠️ Avertissement",
            description=f"{membre.mention} a reçu un avertissement.\n{LINE}\n"
            f"**Raison** · {raison}\n**Total** · {total} avertissement(s)\n**ID** · `#{wid}`",
            color=HEX["amber"],
        )
        await ctx.reply(embed=e, mention_author=False)
        try:
            await membre.send(embed=embed("⚠️ Avertissement reçu", f"**Raison** · {raison}", color=HEX["amber"]))
        except discord.HTTPException:
            pass
        await self.bot.send_log(
            ctx.guild,
            embed("⚠️ Avertissement", f"{membre.mention} par {ctx.author.mention}\nRaison : {raison}", color=HEX["amber"]),
        )

    @commands.hybrid_command(name="warnings", description="Liste les avertissements d'un membre.")
    @commands.has_guild_permissions(moderate_members=True)
    async def warnings(self, ctx: commands.Context, membre: discord.Member) -> None:
        if ctx.guild is None:
            return
        rows = self.db.warnings_for(ctx.guild.id, membre.id)
        if not rows:
            await ctx.reply(embed=info(f"{membre.mention} est blanc comme neige ✦"), mention_author=False)
            return
        lines = [f"`#{r['id']}` · {r['reason'][:80]} · <t:{int(discord.utils.snowflake_time(r['id']).timestamp())}:R>" for r in rows]
        e = embed(
            title=f"⚠️ Historique de {membre.display_name}",
            description=f"**{len(rows)}** avertissement(s)\n{LINE}\n" + "\n".join(lines[:15]),
            color=HEX["amber"],
        )
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="clearwarns", description="Efface les avertissements d'un membre.")
    @commands.has_guild_permissions(administrator=True)
    async def clearwarns(self, ctx: commands.Context, membre: discord.Member) -> None:
        if ctx.guild is None:
            return
        n = self.db.clear_warnings(ctx.guild.id, membre.id)
        await ctx.reply(embed=success(f"{n} avertissement(s) effacé(s) pour {membre.mention}."), mention_author=False)

    @commands.hybrid_command(name="purge", aliases=["clear"], description="Supprime des messages.")
    @commands.has_guild_permissions(manage_messages=True)
    async def purge(self, ctx: commands.Context, nombre: int = 10) -> None:
        nombre = max(1, min(100, nombre))
        try:
            await ctx.channel.purge(limit=nombre + (0 if ctx.interaction else 1))
        except discord.HTTPException:
            pass
        await ctx.reply(embed=success(f"**{nombre}** message(s) supprimé(s)."), mention_author=False, delete_after=6)

    @commands.hybrid_command(name="lock", description="Verrouille ou déverrouille un salon.")
    @commands.has_guild_permissions(manage_channels=True)
    async def lock(self, ctx: commands.Context, salon: Optional[discord.TextChannel] = None) -> None:
        salon = salon or ctx.channel  # type: ignore[assignment]
        ow = salon.overwrites_for(ctx.guild.default_role)
        locked = ow.send_messages is False
        ow.send_messages = True if locked else False
        await salon.set_permissions(ctx.guild.default_role, overwrite=ow)
        await ctx.reply(
            embed=success(f"{salon.mention} est maintenant **{'déverrouillé' if locked else 'verrouillé'}**."),
            mention_author=False,
        )

    @commands.hybrid_command(name="mute", description="Rend un membre muet (rôle 🔇 Muted).")
    @commands.has_guild_permissions(moderate_members=True)
    async def mute(self, ctx: commands.Context, membre: discord.Member) -> None:
        role = discord.utils.get(ctx.guild.roles, name="🔇 Muted")
        if role is None:
            await ctx.reply(embed=error("Rôle 🔇 Muted introuvable. Lance `!build`."), mention_author=False)
            return
        await membre.add_roles(role, reason=f"Mute par {ctx.author}")
        await ctx.reply(embed=success(f"{membre.mention} est maintenant muet."), mention_author=False)

    @commands.hybrid_command(name="unmute", description="Rend la parole à un membre.")
    @commands.has_guild_permissions(moderate_members=True)
    async def unmute(self, ctx: commands.Context, membre: discord.Member) -> None:
        role = discord.utils.get(ctx.guild.roles, name="🔇 Muted")
        if role:
            await membre.remove_roles(role, reason=f"Unmute par {ctx.author}")
        await ctx.reply(embed=success(f"{membre.mention} peut de nouveau parler."), mention_author=False)

    # ── anniversaires ────────────────────────────────────────────────────
    @commands.hybrid_command(name="birthday", aliases=["anniv"], description="Enregistre ton anniversaire.")
    async def birthday(self, ctx: commands.Context, jour_mois: str) -> None:
        if ctx.guild is None:
            return
        import re

        m = re.match(r"^(\d{1,2})[\s/.-](\d{1,2})$", jour_mois.strip())
        if not m:
            await ctx.reply(embed=error("Format attendu : `JOUR/MOIS`, par exemple `24/12`."), mention_author=False)
            return
        day, month = int(m.group(1)), int(m.group(2))
        if not (1 <= day <= 31 and 1 <= month <= 12):
            await ctx.reply(embed=error("Cette date n'existe pas 🙃"), mention_author=False)
            return
        self.db.set_birthday(ctx.guild.id, ctx.author.id, day, month)
        await ctx.reply(
            embed=success(f"Anniversaire enregistré : **{day:02d}/{month:02d}** 🎂\nTu seras célébré ce jour-là."),
            mention_author=False,
        )

    @commands.hybrid_command(name="birthdays", aliases=["anniversaires"], description="Les prochains anniversaires.")
    async def birthdays(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        rows = self.db.query(
            "SELECT user_id, day, month FROM birthdays WHERE guild_id = ? ORDER BY month, day", (ctx.guild.id,)
        )
        if not rows:
            await ctx.reply(embed=info("Aucun anniversaire enregistré. `/birthday 24/12` ✦"), mention_author=False)
            return
        import datetime as dt

        today = dt.date.today()
        lines = []
        for r in rows[:20]:
            try:
                date = dt.date(today.year, r["month"], r["day"])
            except ValueError:
                continue
            if date < today:
                date = dt.date(today.year + 1, r["month"], r["day"])
            days = (date - today).days
            lines.append(f"🎂 <@{r['user_id']}> · **{r['day']:02d}/{r['month']:02d}** · dans {days} jour(s)")
        e = embed(title="🎂 Anniversaires", description="\n".join(lines), color=HEX["rose"])
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="resetbirthday", description="Supprime ton anniversaire.")
    async def resetbirthday(self, ctx: commands.Context) -> None:
        if ctx.guild:
            self.db.remove_birthday(ctx.guild.id, ctx.author.id)
        await ctx.reply(embed=success("Ton anniversaire a été retiré."), mention_author=False)

    # ── maintenance ──────────────────────────────────────────────────────
    @commands.hybrid_command(name="export", description="Exporte la galerie en archive JSON.")
    @commands.has_guild_permissions(manage_guild=True)
    async def export(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        import json

        data = {
            "guild": ctx.guild.id,
            "settings": dict(self.db.get_guild(ctx.guild.id) or {}),
            "gallery": [dict(r) for r in self.db.query("SELECT * FROM gallery_items WHERE guild_id = ?", (ctx.guild.id,))],
            "collections": [dict(r) for r in self.db.query("SELECT * FROM collections WHERE guild_id = ?", (ctx.guild.id,))],
        }
        raw = json.dumps(data, indent=2, default=str).encode()
        await ctx.reply(
            embed=success(f"Export de **{len(data['gallery'])}** visuels et **{len(data['collections'])}** entrées de collection."),
            file=discord.File(io.BytesIO(raw), filename=f"pfp_export_{ctx.guild.id}.json"),
            mention_author=False,
        )

    @commands.hybrid_command(name="reset", description="Réinitialise les données du bot (admin).")
    @commands.has_guild_permissions(administrator=True)
    async def reset(self, ctx: commands.Context, confirmer: bool = False) -> None:
        if ctx.guild is None:
            return
        if not confirmer:
            await ctx.reply(
                embed=warning(
                    "Cela effacera **collections, propositions, avertissements, anniversaires** et réglages.\n"
                    "Les salons restent en place. Relance avec `!reset confirmer:oui`."
                ),
                mention_author=False,
            )
            return
        self.db.reset_guild(ctx.guild.id)
        await ctx.reply(embed=success("Données du serveur réinitialisées."), mention_author=False)

    # ── galeries : publier une PFP dans un salon ─────────────────────────
    @commands.hybrid_command(
        name="post",
        aliases=["publier", "addpfp", "galerie"],
        description="Publie une PFP dans un salon galerie (staff).",
    )
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(
        theme="Thème / salon galerie cible",
        image="Image à publier (ou joins-la au message)",
        titre="Titre affiché sur l'embed",
    )
    async def post(
        self,
        ctx: commands.Context,
        theme: Optional[str] = None,
        image: Optional[discord.Attachment] = None,
        *,
        titre: Optional[str] = None,
    ) -> None:
        if ctx.guild is None:
            return
        await ctx.defer()
        from ..ui import SaveView
        from .gallery import THEME_LABELS, resolve_theme

        key = resolve_theme(theme) or "purple"
        label, desc = THEME_LABELS.get(key, ("🌌 Galerie", "Sélection du staff"))
        channel = self.bot.gallery_channel_for(ctx.guild, key)
        if not isinstance(channel, discord.TextChannel):
            await ctx.reply(
                embed=error(f"Salon galerie introuvable pour `{key}`. Lance `!repair`."),
                mention_author=False,
            )
            return

        attachment = image or (ctx.message.attachments[0] if ctx.message.attachments else None)
        if attachment is None and ctx.message.reference and ctx.message.reference.message_id:
            try:
                ref = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                attachment = next(
                    (a for a in ref.attachments if (a.content_type or "").startswith("image/")), None
                )
            except discord.HTTPException:
                attachment = None

        files = []
        e = embed(
            title=f"✦ {titre or label}",
            description=desc,
            color=art.palette_for(key)[1],
            footer=f"{CONFIG.display_name(ctx.guild)} · publié par le staff",
        )
        if attachment is not None:
            raw = await attachment.read()
            files.append(discord.File(io.BytesIO(raw), filename=attachment.filename))
            e.set_image(url=f"attachment://{attachment.filename}")
        else:
            generated = art.make_abstract(1024, key, random.randint(0, 9999))
            files.append(discord.File(io.BytesIO(art.to_bytes(generated)), filename="pfp.png"))
            e.set_image(url="attachment://pfp.png")
        e.add_field(name="Thème", value=f"`{key}`", inline=True)
        e.add_field(name="Sauvegarde", value="Bouton 💎 ou `!save` en réponse", inline=True)

        msg = await channel.send(embed=e, files=files, view=SaveView())
        self.db.add_item(
            ctx.guild.id,
            channel.id,
            msg.id,
            titre or f"{label} · staff",
            key,
            0,
            author_id=ctx.author.id,
            source="staff",
        )
        await ctx.reply(
            embed=success(f"PFP publiée dans {channel.mention} ✦", title="Publiée"),
            mention_author=False,
        )

    @commands.hybrid_command(name="ping", description="Latence du bot.")
    async def ping(self, ctx: commands.Context) -> None:
        ws = round(self.bot.latency * 1000)
        e = embed(
            title="🏓 Pong",
            description=f"WebSocket : **{ws} ms**\n"
            f"Salons : **{len(self.bot.guilds)}**\n"
            f"Membres : **{sum(g.member_count or 0 for g in self.bot.guilds)}**",
            color=HEX["cyan"],
        )
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="preview", description="Aperçu des visuels du serveur (icône, bannière).")
    @commands.has_guild_permissions(manage_guild=True)
    async def preview(self, ctx: commands.Context) -> None:
        icon = art.make_icon(512)
        banner = art.make_banner(960, 540, title=CONFIG.display_name(ctx.guild))
        await ctx.reply(
            embed=embed("✨ Identité visuelle", "Aperçu généré par le bot.", color=HEX["violet"]),
            files=[
                discord.File(io.BytesIO(art.to_bytes(icon)), filename="icon.png"),
                discord.File(io.BytesIO(art.to_bytes(banner)), filename="banner.png"),
            ],
            mention_author=False,
        )


async def setup(bot) -> None:
    await bot.add_cog(Admin(bot))
