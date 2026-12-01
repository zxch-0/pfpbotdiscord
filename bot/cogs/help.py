"""Commande d'aide paginée."""

from __future__ import annotations

from discord.ext import commands

from ..config import CONFIG
from ..ui import HelpView, embed


class Help(commands.Cog):
    """Le menu d'aide du bot."""

    def __init__(self, bot) -> None:
        self.bot = bot

    @commands.hybrid_command(
        name="help",
        aliases=["aide", "commandes", "h"],
        description="Affiche la liste des commandes du bot.",
    )
    async def help_cmd(self, ctx: commands.Context) -> None:
        view = HelpView(prefix="!")
        await ctx.reply(embed=view.current_embed(), view=view, mention_author=False)

    @commands.hybrid_command(name="invite", description="Lien d'invitation du bot.")
    async def invite(self, ctx: commands.Context) -> None:
        e = embed(
            title=f"🔗 Inviter {CONFIG.brand}",
            description=f"**[Clique ici pour inviter le bot]\\n{self.bot.invite_url()}\\n\\n"
            "Utilise le lien **Administrateur** pour que `!build` puisse tout construire.",
            color="#8B5CF6",
        )
        await ctx.reply(embed=e, mention_author=False)


async def setup(bot) -> None:
    await bot.add_cog(Help(bot))
