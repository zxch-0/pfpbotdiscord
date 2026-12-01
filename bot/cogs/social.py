"""Cog social : bienvenue, profil, avis, votes, suggestions automatiques."""

from __future__ import annotations

import io
import random
from typing import Optional

import discord
from discord.ext import commands

from .. import art, images
from ..constants import HEX, LINE
from ..ui import VoteView, embed, error, success


class Social(commands.Cog):
    """Accueil des membres, cartes de profil et votes."""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def db(self):
        return self.bot.db

    # ── !profile ─────────────────────────────────────────────────────────
    @commands.hybrid_command(name="profile", aliases=["carte", "card"], description="Carte de profil stylisée.")
    async def profile(self, ctx: commands.Context, membre: Optional[discord.Member] = None) -> None:
        if ctx.guild is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        membre = membre or ctx.author  # type: ignore[assignment]
        await ctx.defer()
        key = random.choice(["purple", "sky", "anime_soft"])
        avatar = None
        if self.bot.session:
            avatar = await images.fetch_image(self.bot.session, membre.display_avatar.with_size(512).url)
        collection = self.db.count_collection(ctx.guild.id, membre.id)
        warnings = len(self.db.warnings_for(ctx.guild.id, membre.id))
        top_roles = [r.mention for r in reversed(membre.roles) if not r.is_default() and not r.managed][:2]
        tag = " ".join(top_roles) if top_roles else "Nouveau membre"
        joined = membre.joined_at.strftime("%d/%m/%Y") if membre.joined_at else "—"
        stats = [
            ("PFP collectionnées", str(collection)),
            ("Propositions", str(self.db.scalar("SELECT COUNT(*) FROM submissions WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, membre.id), 0))),
            ("Avertissements", str(warnings)),
            ("Niveau", str(1 + collection // 5)),
            ("Membre depuis", joined),
            ("Boost", "💎" if membre.premium_since else "—"),
        ]
        card = images.profile_card(
            membre.display_name,
            avatar,
            tag=tag,
            stats=stats,
            key=key,
            subtitle=(membre.activity.name if membre.activity else "en train de choisir une PFP…"),
        )
        e = embed(
            title="🪪 Carte de profil",
            description=f"{membre.mention} · {LINE}\n`!profile @membre` pour voir une carte.",
            color=HEX[key] if key in HEX else HEX["violet"],
            image="attachment://profile.png",
        )
        await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(card)), filename="profile.png"),
            mention_author=False,
        )

    # ── !av / avatar déjà dans gallery ───────────────────────────────────

    # ── !vote : PFP de la semaine ────────────────────────────────────────
    @commands.hybrid_command(name="vote", aliases=["sondage-pfp", "concours"], description="Lance un vote de PFP (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(theme="Thème des candidats", candidats="Nombre de candidats (2 à 5)")
    async def vote(self, ctx: commands.Context, theme: Optional[str] = None, candidats: int = 4) -> None:
        if ctx.guild is None:
            return
        from .gallery import THEME_LABELS, resolve_theme

        key = resolve_theme(theme) or random.choice(list(THEME_LABELS))
        n = max(2, min(5, candidats))
        variants = random.sample(range(0, 9999), k=n)
        sheet = images.candidates_sheet([art.make_abstract(512, key, v) for v in variants])
        view = VoteView([f"candidat_{i + 1}" for i in range(n)], timeout=300)
        e = embed(
            title="🗳️ Vote · PFP de la semaine",
            description=f"Thème : **{THEME_LABELS[key][0]}**\n{LINE}\n"
            "Clique sur le bouton du **numéro** de ta PFP préférée (2 à 5).\n"
            "Vote anonyme, modifiable, résultats à la fin du vote.",
            color=art.palette_for(key)[1],
            image="attachment://candidats.png",
        )
        e.set_footer(text=f"Lancement par {ctx.author.display_name} · 5 minutes")
        msg = await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(sheet)), filename="candidats.png"),
            view=view,
            mention_author=False,
        )

        async def on_timeout() -> None:
            try:
                results = view.results_embed()
                await msg.edit(embed=results, view=None)
                tally = view.tally()
                if tally:
                    idx, count = tally[0]
                    await ctx.send(
                        embed=embed(
                            "🏆 PFP de la semaine",
                            f"La **PFP {idx + 1}** l'emporte avec **{count}** vote(s) ✦\n"
                            f"`!pfp {key}` pour en générer d'autres dans ce thème.",
                            color=HEX["amber"],
                        )
                    )
            except discord.HTTPException:
                pass

        view.on_timeout = on_timeout  # type: ignore[method-assign]

    # ── !suggest : suggestions de thèmes ────────────────────────────────
    @commands.hybrid_command(name="suggest", description="Suggère un thème de galerie à la communauté.")
    async def suggest(self, ctx: commands.Context, *, idee: str) -> None:
        if ctx.guild is None:
            return
        channel = next((c for c in ctx.guild.text_channels if "suggestions" in c.name), None)
        if channel is None:
            await ctx.reply(embed=error("Salon de suggestions introuvable. Lance `!build`."), mention_author=False)
            return
        e = embed(
            title="💡 Nouvelle idée de thème",
            description=f"De {ctx.author.mention}\n{LINE}\n> {idee[:1500]}",
            color=HEX["violet"],
            thumbnail=ctx.author.display_avatar.url,
        )
        msg = await channel.send(embed=e)
        for emoji in ("👍", "👎"):
            try:
                await msg.add_reaction(emoji)
            except discord.HTTPException:
                pass
        await ctx.reply(embed=success(f"Ta suggestion a été publiée dans {channel.mention} ✦"), mention_author=False)

    # ── !poll ───────────────────────────────────────────────────────────
    @commands.hybrid_command(name="poll", aliases=["sondage-rapide"], description="Sondage oui/non express.")
    async def poll(self, ctx: commands.Context, *, question: str) -> None:
        e = embed(title="🗳️ Sondage", description=f"**{question}**\n{LINE}\n👍 Oui · 👎 Non · 🤷 Sans avis", color=HEX["cyan"])
        e.set_footer(text=f"Proposé par {ctx.author.display_name}")
        msg = await ctx.reply(embed=e, mention_author=False)
        for emoji in ("👍", "👎", "🤷"):
            try:
                await msg.add_reaction(emoji)
            except discord.HTTPException:
                pass

    # ── commande de bienvenue manuelle ──────────────────────────────────
    @commands.hybrid_command(name="welcome", description="Souhaite la bienvenue à un membre.")
    @commands.has_guild_permissions(manage_messages=True)
    async def welcome(self, ctx: commands.Context, membre: discord.Member) -> None:
        if ctx.guild is None:
            return
        await ctx.defer()
        avatar = None
        if self.bot.session:
            avatar = await images.fetch_image(self.bot.session, membre.display_avatar.with_size(512).url)
        card = images.welcome_card(
            membre.display_name,
            avatar,
            ctx.guild.member_count or 0,
            guild_name=ctx.guild.name,
            channel_count=len(ctx.guild.channels),
        )
        e = embed(
            title="🎉 Bienvenue !",
            description=f"{membre.mention} rejoint la galerie ✦\n"
            f"{LINE}\nPrends tes rôles dans **🎨・choisis-tes-salons** et présente-toi dans **👋・introductions**.",
            color=HEX["violet"],
            image="attachment://welcome.png",
        )
        await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(card)), filename="welcome.png"),
            mention_author=False,
        )


async def setup(bot) -> None:
    await bot.add_cog(Social(bot))
