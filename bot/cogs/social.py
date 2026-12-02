"""Cog social : profil, votes et suggestions (aucune action automatique)."""

from __future__ import annotations

import io
import random
from typing import Optional

import discord
from discord.ext import commands

from .. import art, assets as asset_lib, images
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
    @discord.app_commands.describe(theme="Palette de la carte")
    async def profile(
        self,
        ctx: commands.Context,
        membre: Optional[discord.Member] = None,
        theme: Optional[str] = None,
    ) -> None:
        if ctx.guild is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        membre = membre or ctx.author  # type: ignore[assignment]
        await ctx.defer()
        key = (theme or "violet").strip().lower()
        if key not in HEX:
            key = "violet"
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

    # ── !vote : PFP de la semaine (images importées) ─────────────────────
    @commands.hybrid_command(name="vote", aliases=["sondage-pfp", "concours"], description="Lance un vote de PFP (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(theme="Thème des candidats", candidats="Nombre de candidats (2 à 5)")
    async def vote(self, ctx: commands.Context, theme: Optional[str] = None, candidats: int = 4) -> None:
        if ctx.guild is None:
            return
        key = asset_lib.safe_theme(theme) if theme else None
        n = max(2, min(5, candidats))
        rows = self.db.list_assets(ctx.guild.id, key, limit=200)
        if len(rows) < n:
            await ctx.reply(
                embed=error(
                    f"Il faut au moins **{n}** images importées"
                    + (f" dans `{key}`" if key else "")
                    + " pour un vote. Utilise `!import`."
                ),
                mention_author=False,
            )
            return
        await ctx.defer()
        chosen = random.sample(rows, k=n)
        pics = []
        for row in chosen:
            image = asset_lib.load_image(row)
            if image is not None:
                pics.append(image)
        if len(pics) < 2:
            await ctx.reply(embed=error("Les fichiers de ces images sont introuvables."), mention_author=False)
            return
        sheet = images.candidates_sheet(pics, columns=len(pics))
        view = VoteView([f"candidat_{i + 1}" for i in range(len(pics))], timeout=300)
        e = embed(
            title="🗳️ Vote · PFP de la semaine",
            description=f"Thème : **{key or 'bibliothèque'}**\n{LINE}\n"
            "Clique sur le bouton du **numéro** de ta PFP préférée.\n"
            "Vote anonyme, modifiable, résultats à la fin du vote.",
            color=HEX["violet"],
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
                            f"La **PFP {idx + 1}** l'emporte avec **{count}** vote(s) ✦",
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
        channel = self.bot.builder.channel_for_setting(ctx.guild, "submission_channel")
        if channel is None:
            await ctx.reply(
                embed=error("Aucun salon de suggestions : `!build set submission_channel #salon`."),
                mention_author=False,
            )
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
    @discord.app_commands.describe(message="Texte affiché sur la carte (facultatif)")
    @commands.has_guild_permissions(manage_messages=True)
    async def welcome(
        self, ctx: commands.Context, membre: discord.Member, *, message: Optional[str] = None
    ) -> None:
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
            message=message or "",
        )
        description = f"{membre.mention} rejoint le serveur."
        if message:
            description = f"{description}\n{LINE}\n{message}"
        e = embed(
            title="🎉 Bienvenue !",
            description=description,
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
