"""Événements : bienvenue, logs, anniversaires, drops quotidiens, suggestions."""

from __future__ import annotations

import io
import logging

from datetime import datetime

import discord
from discord.ext import commands, tasks

from .. import art, images
from ..blueprint import BLUEPRINT
from ..config import CONFIG
from ..constants import HEX, LINE
from ..ui import embed

log = logging.getLogger("pfp.events")


class Events(commands.Cog):
    """Tout ce qui se passe sans commande : arrivées, départs, horloge."""

    def __init__(self, bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:  # pragma: no cover - appelé par discord.py
        # Vues persistantes : le bouton « sauvegarder » reste actif après un redémarrage.
        from ..ui import GalleryIntroView, SaveView

        self.bot.add_view(SaveView())
        self.bot.add_view(GalleryIntroView())
        self._loop.start()

    def cog_unload(self) -> None:
        self._loop.cancel()

    # ── boucle quotidienne ───────────────────────────────────────────────
    #  Toutes les 10 minutes, on regarde s'il est l'heure (10h) de faire le drop
    #  ou de souhaiter les anniversaires, sans dépendre du fuseau du serveur.
    @tasks.loop(minutes=10)
    async def _loop(self) -> None:
        if not self.bot.is_ready():
            return
        now = discord.utils.utcnow()
        for guild in list(self.bot.guilds):
            try:
                await self._maybe_drop(guild, now)
                await self._maybe_birthdays(guild, now)
            except Exception:  # pragma: no cover - on ne casse jamais la boucle
                log.exception("Erreur dans la boucle quotidienne (%s)", guild.id)

    async def _maybe_drop(self, guild: discord.Guild, now: datetime) -> None:
        row = self.bot.db.get_guild(guild.id)
        if row is None or not row["drop_channel"]:
            return
        today = now.date().isoformat()
        if row["last_drop"] == today:
            return
        channel = guild.get_channel(row["drop_channel"])
        if not isinstance(channel, discord.TextChannel):
            return
        if not channel.permissions_for(guild.me).send_messages:
            return
        keys = [c.seed_key for cat in BLUEPRINT for c in cat.channels if c.seed_key]
        key = keys[self.bot.db.get_counter(guild.id, "drop") % len(keys)]
        variant = self.bot.db.bump_counter(guild.id, "drop") + 1
        title, _ = art.gallery_meta(key)
        img = images.drop_card(f"{title} · modèle #{variant}", art.make_abstract(512, key, variant), key=key)
        e = embed(
            title="🎁 Drop du jour",
            description=f"La PFP mise à l'honneur aujourd'hui ✦\n{LINE}\n"
            f"`!save` pour la garder · `!pfp {key}` pour en voir d'autres.",
            color=art.palette_for(key)[1],
            image="attachment://drop.png",
        )
        e.set_footer(text=f"{CONFIG.display_name(guild)} · un drop chaque matin")
        try:
            await channel.send(embed=e, file=discord.File(io.BytesIO(art.to_bytes(img)), filename="drop.png"))
        except discord.HTTPException:
            return
        self.bot.db.set_setting(guild.id, last_drop=today, last_drop_key=key)

    async def _maybe_birthdays(self, guild: discord.Guild, now: datetime) -> None:
        if now.hour < 8 or now.hour > 12:
            return
        rows = self.bot.db.birthdays_on(guild.id, now.day, now.month)
        if not rows:
            return
        channel = next((c for c in guild.text_channels if "anniv" in c.name), None)
        if channel is None:
            return
        for entry in rows:
            member = guild.get_member(entry["user_id"])
            if member is None:
                continue
            e = embed(
                title="🎂 Joyeux anniversaire !",
                description=f"Toute l'équipe de **{guild.name}** souhaite un joyeux anniversaire à {member.mention} 🎉\n"
                f"{LINE}\nPasse une belle journée, et que ta prochaine PFP soit légendaire ✦",
                color=HEX["rose"],
                thumbnail=member.display_avatar.url,
            )
            await channel.send(f"{member.mention}", embed=e)

    # ── arrivées / départs ───────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        guild = member.guild
        row = self.bot.db.get_guild(guild.id)
        channel = guild.get_channel(row["welcome_channel"]) if row and row["welcome_channel"] else None
        if channel is None:
            channel = next((c for c in guild.text_channels if "introductions" in c.name or "bienvenue" in c.name), None)
        if not isinstance(channel, discord.TextChannel):
            return
        avatar = None
        try:
            avatar = await images.fetch_image(self.bot.session, member.display_avatar.with_size(512).url)
        except Exception:
            avatar = None
        card = images.welcome_card(
            member.display_name,
            avatar,
            guild.member_count or 0,
            guild_name=guild.name,
            channel_count=len(guild.channels),
        )
        e = embed(
            title=f"🎉 Bienvenue chez {CONFIG.display_name(member.guild)}",
            description=(
                f"{member.mention} vient d'arriver ✦\n{LINE}\n"
                "**Tes premiers pas :**\n"
                "1️⃣ Lis **📜・règles** et clique sur ✅\n"
                "2️⃣ Choisis tes rôles dans **🎨・choisis-tes-salons**\n"
                "3️⃣ Explore les galeries, puis tape `!help` dans **🤖・pfp-bot**"
            ),
            color=HEX["violet"],
            image="attachment://welcome.png",
        )
        e.set_footer(text=f"Membre n°{guild.member_count}")
        try:
            await channel.send(embed=e, file=discord.File(io.BytesIO(art.to_bytes(card)), filename="welcome.png"))
        except discord.HTTPException:
            pass

        # Autorole optionnel : le rôle Membre n'est PAS donné automatiquement (règles à accepter).
        await self.bot.send_log(
            guild,
            embed("📥 Arrivée", f"{member.mention} · `{member}`\nCompte créé <t:{int(member.created_at.timestamp())}:R>", color=HEX["mint"]),
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.bot:
            return
        await self.bot.send_log(
            member.guild,
            embed("📤 Départ", f"**{member.display_name}** a quitté le serveur.", color=HEX["grey"]),
        )

    # ── logs de modération ───────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot or not message.content:
            return
        if any(k in message.channel.name for k in ("logs", "galerie", "vitrine")):
            return
        await self.bot.send_log(
            message.guild,
            embed(
                "🗑️ Message supprimé",
                f"Dans {message.channel.mention} par {message.author.mention}\n"
                f"{LINE}\n{message.content[:900]}",
                color=HEX["grey"],
            ),
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        # Détecte les changements de pseudo et d'avatar (= nouvelle PFP !)
        if before.display_avatar != after.display_avatar:
            await self.bot.send_log(
                after.guild,
                embed(
                    "🖼️ Nouvelle PFP",
                    f"{after.mention} a changé de photo de profil !",
                    color=HEX["rose"],
                    thumbnail=after.display_avatar.url,
                ),
            )

    # ── suggestions : réactions staff ───────────────────────────────────
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if payload.guild_id is None or payload.user_id == (self.bot.user.id if self.bot.user else 0):
            return
        if str(payload.emoji) not in ("⭐", "✅", "❌"):
            return
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None:
            return
        member = guild.get_member(payload.user_id)
        if member is None or member.bot:
            return
        is_staff = (
            member.guild_permissions.manage_messages
            or any(r.name in ("🛡️ Admin", "🔧 Modérateur", "👑 Owner") for r in member.roles)
        )
        channel = guild.get_channel(payload.channel_id)
        if not isinstance(channel, discord.TextChannel):
            return
        # Accusé de réception quand un membre recommande une PFP
        if str(payload.emoji) == "⭐" and not is_staff:
            if not self.bot.db.get_meta(f"starred:{payload.message_id}:{member.id}"):
                self.bot.db.set_meta(f"starred:{payload.message_id}:{member.id}", "1")
                self.bot.db.bump_counter(guild.id, "stars", 1)

async def setup(bot) -> None:
    await bot.add_cog(Events(bot))
