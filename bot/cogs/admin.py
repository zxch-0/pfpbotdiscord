"""Commandes d'administration : réglages, modération, publication."""

from __future__ import annotations

import asyncio
import io
import re
from typing import Optional

import discord
from discord.ext import commands

from .. import art, cleanup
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

    def _muted_role(self, guild: discord.Guild):
        """Rôle muet : uniquement celui configuré (`!build set muted_role`)."""
        row = self.db.get_guild(guild.id)
        if row and row["muted_role"]:
            return guild.get_role(int(row["muted_role"]))
        return None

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
        e.set_footer(text="!build show · !build apply · !setlog #salon")
        await ctx.reply(embed=e, mention_author=False)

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

    # ── suppression massive des salons ───────────────────────────────────
    def _kept_channels(self, guild: discord.Guild, raw: Optional[str]) -> list:
        """Résout `garder` : mentions `<#id>`, identifiants ou noms de salons."""
        if not raw:
            return []
        kept: list = []
        for part in re.split(r"[,;]", raw):
            part = part.strip()
            if not part:
                continue
            match = re.match(r"^<#(\d+)>$", part)
            channel = None
            if match:
                channel = guild.get_channel(int(match.group(1)))
            elif part.isdigit():
                channel = guild.get_channel(int(part))
            else:
                name = part.lstrip("#").strip().lower()
                channel = discord.utils.find(lambda c: c.name.lower() == name, guild.channels)
            if channel is not None and channel not in kept:
                kept.append(channel)
        return kept

    @commands.hybrid_command(
        name="wipe",
        aliases=["nuke", "wipechannels", "supprimer-salons"],
        description="Supprime TOUS les salons du serveur (confirmation par nom).",
    )
    @commands.has_guild_permissions(administrator=True)
    @discord.app_commands.describe(
        confirmer="Nom exact du serveur, pour confirmer la suppression",
        garder="Salons à conserver (mentions, IDs ou noms séparés par des virgules)",
    )
    async def wipe(
        self,
        ctx: commands.Context,
        confirmer: Optional[str] = None,
        *,
        garder: Optional[str] = None,
    ) -> None:
        if ctx.guild is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        guild = ctx.guild
        kept = self._kept_channels(guild, garder)
        targets = cleanup.plan_deletions(guild.channels, [channel.id for channel in kept])
        kept_text = ", ".join(channel.mention for channel in kept) or "aucun"

        if confirmer is None or confirmer.strip().lower() != guild.name.strip().lower():
            if confirmer is not None:
                await ctx.reply(
                    embed=error(
                        f"Confirmation invalide : écris exactement `{guild.name}` "
                        "pour supprimer les salons."
                    ),
                    mention_author=False,
                )
                return
            await ctx.reply(
                embed=warning(
                    f"Cette commande va supprimer **{len(targets)}** salon(s) de "
                    f"**{guild.name}** :\n{cleanup.summary(targets)}\n{LINE}\n"
                    f"Conservés : {kept_text}\n"
                    f"Rien n'est supprimé sans confirmation.\n"
                    f'Relance avec `!wipe confirmer:"{guild.name}"`.',
                    title="⚠️ Suppression de tous les salons",
                ),
                mention_author=False,
            )
            return

        if not targets:
            await ctx.reply(embed=info("Aucun salon à supprimer."), mention_author=False)
            return

        await ctx.defer()
        deleted = 0
        failed: list[str] = []
        # Petits lots : évite de saturer le rate limit de suppression.
        for index in range(0, len(targets), 3):
            batch = targets[index : index + 3]
            results = await asyncio.gather(
                *(channel.delete(reason=f"!wipe par {ctx.author}") for channel in batch),
                return_exceptions=True,
            )
            for channel, result in zip(batch, results):
                if isinstance(result, BaseException):
                    failed.append(channel.name)
                else:
                    deleted += 1
            await asyncio.sleep(0.6)

        e = embed(
            title="🧨 Salons supprimés",
            description=(
                f"**{deleted}** salon(s) supprimé(s) sur {len(targets)} demandé(s).\n"
                f"Conservés : {kept_text}"
            ),
            color=HEX["rose"] if failed else HEX["mint"],
        )
        if failed:
            e.add_field(
                name="❌ Non supprimés",
                value="\n".join(f"• {name}" for name in failed[:15])[:1024],
                inline=False,
            )
        # Le salon d'origine peut avoir disparu : rapport dans les logs, dans un
        # salon conservé, sinon en message privé.
        destination = self.bot.builder.channel_for_setting(guild, "log_channel")
        if not isinstance(destination, discord.TextChannel):
            destination = next(
                (c for c in kept if isinstance(c, discord.TextChannel)), None
            )
        if destination is not None:
            try:
                await destination.send(embed=e)
                return
            except discord.HTTPException:
                pass
        try:
            await ctx.author.send(embed=e)
        except discord.HTTPException:
            pass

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

    @commands.hybrid_command(name="mute", description="Rend un membre muet (rôle configuré).")
    @commands.has_guild_permissions(moderate_members=True)
    async def mute(self, ctx: commands.Context, membre: discord.Member) -> None:
        role = self._muted_role(ctx.guild)
        if role is None:
            await ctx.reply(
                embed=error("Aucun rôle muet configuré : `!build set muted_role @rôle`."),
                mention_author=False,
            )
            return
        await membre.add_roles(role, reason=f"Mute par {ctx.author}")
        await ctx.reply(embed=success(f"{membre.mention} est maintenant muet."), mention_author=False)

    @commands.hybrid_command(name="unmute", description="Rend la parole à un membre.")
    @commands.has_guild_permissions(moderate_members=True)
    async def unmute(self, ctx: commands.Context, membre: discord.Member) -> None:
        role = self._muted_role(ctx.guild)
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
            embed=success(f"Anniversaire enregistré : **{day:02d}/{month:02d}** 🎂\nAucune annonce automatique."),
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

    # ── galeries : publier une PFP importée dans un salon ───────────────
    @commands.hybrid_command(
        name="post",
        aliases=["publier", "addpfp", "galerie"],
        description="Publie une image importée dans un salon galerie (staff).",
    )
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(
        theme="Thème / salon galerie cible",
        image="Image à publier (obligatoire, ou joins-la au message)",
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
        from .. import assets as asset_lib
        from ..ui import SaveView

        key = asset_lib.safe_theme(theme) if theme else ""
        channel = self.bot.builder.gallery_channel_for(ctx.guild, key or None)
        if not isinstance(channel, discord.TextChannel):
            await ctx.reply(
                embed=error(
                    f"Aucun salon galerie pour `{key}`. Configure `!build set gallery_channel #salon` "
                    "ou le thème d'un salon (`!build channel edit`)."
                ),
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
        if attachment is None:
            await ctx.reply(
                embed=error("Aucune image fournie. Joint ton image à la commande `!post`."),
                mention_author=False,
            )
            return

        raw = await attachment.read()
        try:
            asset_lib.store_bytes(
                self.db,
                ctx.guild.id,
                key,
                raw,
                attachment.filename,
                title=titre or attachment.filename,
                author_id=ctx.author.id,
            )
        except ValueError as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return

        e = embed(
            title=f"✦ {titre or key}",
            description=f"Image importée · thème `{key}`",
            color=art.palette_for(key)[1],
            footer=f"{CONFIG.display_name(ctx.guild)} · publié par le staff",
        )
        e.set_image(url=f"attachment://{attachment.filename}")
        e.add_field(name="Thème", value=f"`{key}`", inline=True)
        e.add_field(name="Sauvegarde", value="Bouton 💎 ou `!save` en réponse", inline=True)

        msg = await channel.send(
            embed=e,
            file=discord.File(io.BytesIO(raw), filename=attachment.filename),
            view=SaveView(),
        )
        self.db.add_item(
            ctx.guild.id,
            channel.id,
            msg.id,
            titre or key,
            author_id=ctx.author.id,
            source="staff",
        )
        await ctx.reply(
            embed=success(f"Image publiée dans {channel.mention} et ajoutée à la bibliothèque ✦", title="Publiée"),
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

async def setup(bot) -> None:
    await bot.add_cog(Admin(bot))
