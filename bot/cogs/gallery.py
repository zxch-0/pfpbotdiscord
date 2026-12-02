"""Galerie 100 % importée : PFP, collages, drops, collections, votes.

Aucun visuel n'est généré : chaque image vient de la bibliothèque importée
avec `!import`.
"""

from __future__ import annotations

import io
import random
from typing import Optional

import discord
from discord.ext import commands

from .. import art, assets as asset_lib, images
from ..config import CONFIG
from ..constants import HEX, LINE
from ..ui import SaveView, embed, error, info, success, warning


def _theme(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    return asset_lib.safe_theme(raw)


def _file_for(row) -> Optional[discord.File]:  # noqa: ANN001 — sqlite3.Row
    data = asset_lib.read_asset(row)
    if data is None:
        return None
    name = str(row["filename"]).rsplit("/", 1)[-1]
    return discord.File(io.BytesIO(data), filename=name)


class Gallery(commands.Cog):
    """Toutes les commandes autour des photos de profil importées."""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def db(self):
        return self.bot.db

    # ── import / bibliothèque ────────────────────────────────────────────
    @commands.hybrid_command(
        name="import",
        aliases=["importer", "addimage"],
        description="Importe tes images dans la bibliothèque (staff).",
    )
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(theme="Thème/catégorie des images")
    async def import_images(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        if ctx.guild is None:
            return
        theme = _theme(theme) or "general"
        attachments = list(ctx.message.attachments)
        if ctx.message.reference and ctx.message.reference.message_id:
            try:
                ref = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                attachments.extend(ref.attachments)
            except discord.HTTPException:
                pass
        attachments = [a for a in attachments if (a.content_type or "").startswith("image/")]
        if not attachments:
            await ctx.reply(
                embed=info(
                    "**Importer tes images**\n"
                    "• `!import <thème>` avec une ou plusieurs images jointes\n"
                    "• ou réponds à un message contenant des images avec `!import <thème>`\n"
                    f"{LINE}\nAucune image n'est générée : tout vient de toi.",
                    title="Import",
                ),
                mention_author=False,
            )
            return
        await ctx.defer()
        imported: list[int] = []
        errors: list[str] = []
        for attachment in attachments:
            try:
                asset_id = await asset_lib.store_attachment(
                    self.db, ctx.guild.id, theme, attachment, author_id=ctx.author.id
                )
                imported.append(asset_id)
            except ValueError as exc:
                errors.append(f"`{attachment.filename}` : {exc}")
        lines = [
            f"**{len(imported)}** image(s) importée(s) dans le thème `{theme}`.",
            f"IDs : {', '.join(f'`#{i}`' for i in imported[:15])}" if imported else "",
        ]
        if errors:
            lines.append("\n".join(errors[:5]))
        await ctx.reply(
            embed=success("\n".join(line for line in lines if line), title="Import terminé"),
            mention_author=False,
        )

    @commands.hybrid_command(name="assets", aliases=["bibliotheque", "library"], description="Liste tes images importées.")
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(theme="Filtre par thème")
    async def assets_list(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        if ctx.guild is None:
            return
        key = _theme(theme)
        rows = self.db.list_assets(ctx.guild.id, key, limit=25)
        if not rows:
            await ctx.reply(
                embed=info("Aucune image importée. Utilise `!import <thème>` avec tes images."),
                mention_author=False,
            )
            return
        total = self.db.count_assets(ctx.guild.id, key)
        lines = [
            f"`#{r['id']}` · `{r['theme']}` · {r['title'] or 'Sans titre'}"
            for r in rows
        ]
        e = embed(
            title="🖼️ Bibliothèque",
            description=f"**{total}** image(s)"
            + (f" · thème `{key}`" if key else "")
            + f"\n{LINE}\n"
            + "\n".join(lines),
            color=HEX["violet"],
        )
        if total > len(rows):
            e.set_footer(text=f"Affichage des {len(rows)} dernières sur {total} · !assets <thème>")
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="delasset", aliases=["removeasset"], description="Supprime une image importée.")
    @commands.has_guild_permissions(manage_messages=True)
    async def delasset(self, ctx: commands.Context, identifiant: int) -> None:
        if ctx.guild is None:
            return
        if asset_lib.delete_asset(self.db, ctx.guild.id, identifiant):
            await ctx.reply(embed=success(f"Image `#{identifiant}` supprimée."), mention_author=False)
        else:
            await ctx.reply(embed=error(f"Image `#{identifiant}` introuvable."), mention_author=False)

    # ── !pfp ─────────────────────────────────────────────────────────────
    @commands.hybrid_command(
        name="pfp", aliases=["p"], description="Affiche une image importée au hasard."
    )
    @discord.app_commands.describe(theme="Thème de l'image (facultatif)")
    async def pfp(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        if ctx.guild is None:
            return
        key = _theme(theme)
        if key and self.db.count_assets(ctx.guild.id, key) == 0:
            await ctx.reply(
                embed=warning(f"Aucune image importée pour le thème **{key}**. `!themes` pour la liste."),
                mention_author=False,
            )
            return
        row = self.db.random_asset(ctx.guild.id, key)
        if row is None:
            await ctx.reply(
                embed=info(
                    "Ta bibliothèque est vide. Importe tes images avec `!import <thème>` "
                    "(images jointes), puis `!pfp`."
                ),
                mention_author=False,
            )
            return
        file = _file_for(row)
        if file is None:
            await ctx.reply(embed=error("Le fichier de cette image est introuvable."), mention_author=False)
            return
        e = embed(
            title=f"✦ {row['title'] or row['theme']}",
            description=f"Thème : `{row['theme']}`\n{LINE}\n`!save` (en réponse) pour la collectionner.",
            color=HEX["violet"],
            image=f"attachment://{file.filename}",
        )
        e.set_footer(text=f"{CONFIG.display_name(ctx.guild)} · image importée")
        await ctx.reply(embed=e, file=file, view=SaveView(), mention_author=False)
        self.db.bump_counter(ctx.guild.id, "pfp_shown")

    @pfp.autocomplete("theme")
    async def pfp_ac(self, interaction: discord.Interaction, current: str):
        return await self._theme_choices(interaction, current)

    async def _theme_choices(self, interaction: discord.Interaction, current: str):
        if interaction.guild is None:
            return []
        cur = current.strip().lower()
        themes = [name for name, _ in self.db.asset_themes(interaction.guild.id)]
        return [
            discord.app_commands.Choice(name=name, value=name)
            for name in themes
            if not cur or cur in name.lower()
        ][:25]

    # ── !gallery ─────────────────────────────────────────────────────────
    @commands.hybrid_command(
        name="gallery", aliases=["collage", "grid"], description="Assemble un collage de tes images."
    )
    @discord.app_commands.describe(theme="Thème du collage", nombre="Nombre d'images (2 à 9)")
    async def gallery(self, ctx: commands.Context, theme: Optional[str] = None, nombre: int = 9) -> None:
        if ctx.guild is None:
            return
        nombre = max(2, min(9, nombre))
        key = _theme(theme)
        rows = self.db.list_assets(ctx.guild.id, key, limit=200)
        if not rows:
            await ctx.reply(
                embed=info("Aucune image importée pour ce collage. Utilise `!import` d'abord."),
                mention_author=False,
            )
            return
        await ctx.defer()
        random.shuffle(rows)
        pics = []
        for row in rows:
            image = asset_lib.load_image(row)
            if image is not None:
                pics.append(image)
            if len(pics) >= nombre:
                break
        if not pics:
            await ctx.reply(embed=error("Les fichiers de ces images sont introuvables."), mention_author=False)
            return
        board = images.collage(pics, size=1024, columns=3 if len(pics) > 4 else 2)
        e = embed(
            title=f"🖼️ Collage · {key or 'bibliothèque'}",
            description=f"**{len(pics)}** image(s) importée(s) ✦",
            color=HEX["violet"],
            image="attachment://collage.png",
        )
        await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(board)), filename="collage.png"),
            mention_author=False,
        )

    @gallery.autocomplete("theme")
    async def gallery_ac(self, interaction: discord.Interaction, current: str):
        return await self._theme_choices(interaction, current)

    # ── !themes / !theme ─────────────────────────────────────────────────
    @commands.hybrid_command(name="themes", aliases=["styles", "list"], description="Liste les thèmes importés.")
    async def themes(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        themes = self.db.asset_themes(ctx.guild.id)
        if not themes:
            await ctx.reply(
                embed=info("Aucun thème. Importe tes images avec `!import <thème>`."),
                mention_author=False,
            )
            return
        lines = [f"`{name}` · **{count}** image(s)" for name, count in themes]
        e = embed(
            title="🎨 Thèmes de ta bibliothèque",
            description=f"{LINE}\n" + "\n".join(lines),
            color=HEX["violet"],
        )
        e.set_footer(text="!pfp <thème> · !gallery <thème> <nombre> · !import <thème>")
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_group(name="theme", description="Infos sur un thème.", invoke_without_command=True)
    async def theme_group(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        if ctx.guild is None:
            return
        key = _theme(theme)
        if not key:
            await ctx.reply(embed=error("Indique un thème (`!themes` pour la liste)."), mention_author=False)
            return
        count = self.db.count_assets(ctx.guild.id, key)
        if count == 0:
            await ctx.reply(embed=error(f"Aucune image importée pour `{key}`."), mention_author=False)
            return
        channel = self.bot.builder.gallery_channel_for(ctx.guild, key)
        e = embed(
            title=f"🎨 {key}",
            description=(
                f"**Images importées** · {count}\n"
                f"**Salon associé** · {channel.mention if channel else '—'}\n"
                f"**Commandes** · `!pfp {key}` · `!gallery {key}` · `!drop {key}`"
            ),
            color=HEX["violet"],
        )
        await ctx.reply(embed=e, mention_author=False)

    @theme_group.command(name="random", description="Une image importée au hasard.")
    async def theme_random(self, ctx: commands.Context) -> None:
        await self.pfp(ctx)

    @theme_group.command(name="list", description="Liste des thèmes.")
    async def theme_list(self, ctx: commands.Context) -> None:
        await self.themes(ctx)

    # ── !stats ───────────────────────────────────────────────────────────
    @commands.hybrid_command(name="stats", aliases=["dashboard"], description="Statistiques du serveur.")
    async def stats(self, ctx: commands.Context) -> None:
        g = ctx.guild
        if g is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        total = self.db.count_assets(g.id)
        collections = self.db.scalar("SELECT COUNT(*) FROM collections WHERE guild_id = ?", (g.id,), 0)
        e = embed(
            title=f"📊 Statistiques {CONFIG.display_name(ctx.guild)}",
            description=f"Voilà l'état de la galerie, {ctx.author.mention} ✦",
            color=HEX["cyan"],
        )
        e.add_field(name="🖼️ Images importées", value=f"**{total}**", inline=True)
        e.add_field(name="🎨 Thèmes", value=f"**{len(self.db.asset_themes(g.id))}**", inline=True)
        e.add_field(name="👥 Membres", value=f"**{g.member_count}**", inline=True)
        e.add_field(name="🎁 Drops", value=f"**{self.db.get_counter(g.id, 'drop')}**", inline=True)
        e.add_field(name="📥 Propositions", value=f"**{self.db.count_submissions(g.id)}**", inline=True)
        e.add_field(name="💎 Collections", value=f"**{collections}**", inline=True)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.set_footer(text="!top pour le classement des collectionneurs")
        await ctx.reply(embed=e, mention_author=False)

    # ── !daily / !drop ───────────────────────────────────────────────────
    @commands.hybrid_command(name="daily", aliases=["jour"], description="Une image importée en carte.")
    async def daily(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        row = self.db.random_asset(ctx.guild.id)
        if row is None:
            await ctx.reply(embed=info("Ta bibliothèque est vide. `!import` pour ajouter tes images."), mention_author=False)
            return
        image = asset_lib.load_image(row)
        if image is None:
            await ctx.reply(embed=error("Le fichier de cette image est introuvable."), mention_author=False)
            return
        card = images.drop_card(row["title"] or row["theme"], image, key=row["theme"])
        e = embed(
            title="🎁 L'image du jour",
            description=f"Tirage dans ta bibliothèque ✦\n{LINE}\n`!save` pour la garder.",
            color=HEX["violet"],
            image="attachment://drop.png",
        )
        await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(card)), filename="drop.png"),
            mention_author=False,
        )

    @commands.hybrid_command(name="drop", description="Publie une image importée dans le salon drop (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    @discord.app_commands.describe(theme="Thème de l'image (facultatif)")
    async def drop(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        if ctx.guild is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        try:
            msg = await self.bot.builder.drop_now(ctx.guild, theme=_theme(theme))
        except Exception as exc:
            await ctx.reply(embed=error(str(exc)), mention_author=False)
            return
        await ctx.reply(
            embed=success(f"Drop publié dans {msg.channel.mention} ✦", title="C'est parti"),
            mention_author=False,
        )

    # ── collection ───────────────────────────────────────────────────────
    @commands.hybrid_command(name="save", aliases=["fav"], description="Garde une PFP dans ta collection.")
    @discord.app_commands.describe(url="Lien de l'image (sinon réponds à un message contenant la PFP)")
    async def save(self, ctx: commands.Context, url: Optional[str] = None) -> None:
        if ctx.guild is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        target = url
        if not target and ctx.message.attachments:
            target = ctx.message.attachments[0].url
        if not target and ctx.message.reference and ctx.message.reference.message_id:
            try:
                ref = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                for att in ref.attachments:
                    if (att.content_type or "").startswith("image/"):
                        target = att.url
                        break
                if not target and ref.embeds:
                    emb = ref.embeds[0]
                    target = (emb.image.url if emb.image else None) or (emb.thumbnail.url if emb.thumbnail else None)
            except discord.HTTPException:
                target = None
        if not target:
            await ctx.reply(
                embed=info(
                    "**Comment sauvegarder ?**\n"
                    "• Réponds à une PFP avec `!save`\n"
                    "• Ou joins l'image à la commande\n"
                    "• Ou donne un lien : `!save https://…`"
                ),
                mention_author=False,
            )
            return
        item_id = self.db.add_collection(ctx.guild.id, ctx.author.id, target, note=str(ctx.message.content)[:120])
        count = self.db.count_collection(ctx.guild.id, ctx.author.id)
        e = embed(
            title="💎 Ajoutée à ta collection",
            description=f"**ID** `#{item_id}` · **{count}** PFP enregistrée(s)\n"
            f"{LINE}\n`!collection` pour revoir · `!showcase` pour le collage · `!unsave {item_id}` pour retirer.",
            color=HEX["mint"],
            image=target if target.startswith("http") else None,
        )
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="collection", aliases=["collec", "saved"], description="Affiche une collection.")
    async def collection(self, ctx: commands.Context, membre: Optional[discord.Member] = None) -> None:
        if ctx.guild is None:
            return
        membre = membre or ctx.author  # type: ignore[assignment]
        rows = self.db.collection(ctx.guild.id, membre.id, 20)
        total = self.db.count_collection(ctx.guild.id, membre.id)
        if not rows:
            await ctx.reply(
                embed=info(f"{membre.mention} n'a rien sauvegardé. Réponds à une PFP avec `!save` ✦"),
                mention_author=False,
            )
            return
        lines = [
            f"`#{r['id']}` · [PFP]({r['url']})" + (f" · {r['note'][:35]}" if r["note"] else "")
            for r in rows[:12]
        ]
        e = embed(
            title=f"💎 Collection de {membre.display_name}",
            description=f"**{total}** photo(s) gardée(s)\n{LINE}\n" + "\n".join(lines),
            color=HEX["mint"],
            thumbnail=membre.display_avatar.url,
        )
        if total > 12:
            e.set_footer(text=f"Affichage des 12 dernières sur {total}")
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="unsave", aliases=["unfav"], description="Retire une PFP de ta collection.")
    async def unsave(self, ctx: commands.Context, identifiant: int) -> None:
        if ctx.guild is None:
            return
        if self.db.remove_collection(ctx.guild.id, ctx.author.id, identifiant):
            await ctx.reply(embed=success(f"La PFP `#{identifiant}` a été retirée."), mention_author=False)
        else:
            await ctx.reply(embed=error(f"Aucune PFP `#{identifiant}` dans ta collection."), mention_author=False)

    @commands.hybrid_command(name="showcase", aliases=["moodboard"], description="Ta collection en collage.")
    async def showcase(self, ctx: commands.Context, membre: Optional[discord.Member] = None) -> None:
        if ctx.guild is None:
            return
        membre = membre or ctx.author  # type: ignore[assignment]
        rows = self.db.collection(ctx.guild.id, membre.id, 9)
        if not rows:
            await ctx.reply(embed=info(f"{membre.mention} n'a rien sauvegardé pour l'instant."), mention_author=False)
            return
        await ctx.defer()
        loaded = await images.fetch_many((r["url"] for r in rows), limit=9)
        if not loaded:
            await ctx.reply(
                embed=error("Les images de cette collection sont inaccessibles."),
                mention_author=False,
            )
            return
        board = images.collage(loaded[:9], size=1024, columns=3)
        e = embed(
            title=f"🎬 Mood board de {membre.display_name}",
            description=f"**{len(loaded)}** PFP dans la planche ✦",
            color=HEX["mint"],
            image="attachment://showcase.png",
        )
        await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(board)), filename="showcase.png"),
            mention_author=False,
        )

    @commands.hybrid_command(name="top", aliases=["leaderboard"], description="Classement des collectionneurs.")
    async def top(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        rows = self.db.query(
            "SELECT user_id, COUNT(*) AS n FROM collections WHERE guild_id = ? GROUP BY user_id ORDER BY n DESC LIMIT 10",
            (ctx.guild.id,),
        )
        if not rows:
            await ctx.reply(embed=info("Aucune collection. Sois le premier avec `!save` ✦"), mention_author=False)
            return
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, row in enumerate(rows):
            member = ctx.guild.get_member(row["user_id"])
            name = member.mention if member else f"<@{row['user_id']}>"
            prefix = medals[i] if i < 3 else f"`{i + 1}.`"
            lines.append(f"{prefix} {name} · **{row['n']}** PFP")
        e = embed(title="🏆 Top collectionneurs", description="\n".join(lines), color=HEX["amber"])
        await ctx.reply(embed=e, mention_author=False)

    # ── propositions ─────────────────────────────────────────────────────
    @commands.hybrid_command(name="submit", aliases=["propose", "proposer"], description="Propose une PFP au staff.")
    async def submit(self, ctx: commands.Context, url: Optional[str] = None, *, note: str = "") -> None:
        if ctx.guild is None:
            return
        channel = self.bot.builder.channel_for_setting(ctx.guild, "submission_channel")
        if channel is None:
            await ctx.reply(
                embed=error("Aucun salon de propositions configuré : `!build set submission_channel #salon`."),
                mention_author=False,
            )
            return
        attachment = ctx.message.attachments[0].url if ctx.message.attachments else url
        if not attachment:
            await ctx.reply(
                embed=info(
                    "**Proposer une PFP**\n"
                    "• Joins l'image à la commande : `!submit` + image\n"
                    "• Ou donne un lien : `!submit <lien> [note]`"
                ),
                mention_author=False,
            )
            return
        thread = None
        if isinstance(channel, discord.ForumChannel):
            try:
                tags = [t for t in channel.available_tags if "attente" in t.name.lower()]
                thread = await channel.create_thread(
                    name=f"PFP de {ctx.author.display_name}"[:90],
                    content=f"{ctx.author.mention} propose cette PFP.\n**Note** · {note or '—'}\n{attachment}",
                    applied_tags=tags[:1],
                )
            except discord.HTTPException:
                thread = None
        if thread is None:
            e = embed(
                title="📥 Nouvelle proposition",
                description=f"De {ctx.author.mention}\n{LINE}\n**Note** · {note or '—'}\n**Lien** · {attachment}",
                color=HEX["violet"],
                image=attachment,
            )
            msg = await channel.send(embed=e)
            for emoji in ("✅", "❌"):
                try:
                    await msg.add_reaction(emoji)
                except discord.HTTPException:
                    pass
        sub_id = self.db.add_submission(ctx.guild.id, ctx.author.id, thread.id if thread else None, note=note[:200])
        await ctx.reply(
            embed=success(
                f"Proposition **#{sub_id}** envoyée au staff ✦\nTu seras prévenu dès qu'elle sera traitée.",
                title="Merci !",
            ),
            mention_author=False,
        )

    @commands.hybrid_command(name="pending", description="File de validation (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    async def pending(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        rows = self.db.pending_submissions(ctx.guild.id, 15)
        if not rows:
            await ctx.reply(embed=info("Aucune proposition en attente ✦"), mention_author=False)
            return
        lines = []
        for r in rows:
            link = (
                f"[topic](https://discord.com/channels/{ctx.guild.id}/{r['thread_id']})" if r["thread_id"] else "—"
            )
            lines.append(f"`#{r['id']}` · <@{r['user_id']}> · {link} · {r['note'][:50] or '—'}")
        e = embed(
            title="📋 File de validation",
            description=f"**{len(rows)}** en attente\n{LINE}\n" + "\n".join(lines),
            color=HEX["amber"],
        )
        e.set_footer(text="!approve <id> · !reject <id> [raison]")
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="approve", aliases=["valider"], description="Valide une proposition (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    async def approve(self, ctx: commands.Context, identifiant: int) -> None:
        if ctx.guild is None:
            return
        rows = self.db.query("SELECT * FROM submissions WHERE id = ? AND guild_id = ?", (identifiant, ctx.guild.id))
        if not rows:
            await ctx.reply(embed=error(f"Proposition `#{identifiant}` introuvable."), mention_author=False)
            return
        row = rows[0]
        self.db.execute("UPDATE submissions SET status = 'approved' WHERE id = ?", (identifiant,))
        if row["thread_id"]:
            try:
                thread = ctx.guild.get_thread(row["thread_id"])
                if thread:
                    await thread.send(embed=embed("✅ Proposition validée", f"Merci <@{row['user_id']}> ✦", color=HEX["mint"]))
                    await thread.edit(locked=True, archived=True)
            except discord.HTTPException:
                pass
        try:
            user = self.bot.get_user(row["user_id"]) or await self.bot.fetch_user(row["user_id"])
            await user.send(embed=embed("✅ Ta PFP est validée !", "Elle rejoint la galerie ✦", color=HEX["mint"]))
        except discord.HTTPException:
            pass
        await ctx.reply(embed=success(f"Proposition `#{identifiant}` validée ✦"), mention_author=False)

    @commands.hybrid_command(name="reject", aliases=["refuser"], description="Refuse une proposition (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    async def reject(self, ctx: commands.Context, identifiant: int, *, raison: str = "Hors thème") -> None:
        if ctx.guild is None:
            return
        rows = self.db.query("SELECT * FROM submissions WHERE id = ? AND guild_id = ?", (identifiant, ctx.guild.id))
        if not rows:
            await ctx.reply(embed=error(f"Proposition `#{identifiant}` introuvable."), mention_author=False)
            return
        row = rows[0]
        self.db.execute("UPDATE submissions SET status = 'rejected' WHERE id = ?", (identifiant,))
        if row["thread_id"]:
            try:
                thread = ctx.guild.get_thread(row["thread_id"])
                if thread:
                    await thread.send(embed=embed("❌ Proposition refusée", f"Raison : {raison}", color="#EF4444"))
                    await thread.edit(locked=True, archived=True)
            except discord.HTTPException:
                pass
        try:
            user = self.bot.get_user(row["user_id"]) or await self.bot.fetch_user(row["user_id"])
            await user.send(embed=embed("❌ Ta PFP n'a pas été retenue", f"Raison : {raison}", color="#EF4444"))
        except discord.HTTPException:
            pass
        await ctx.reply(embed=success(f"Proposition `#{identifiant}` refusée."), mention_author=False)

    # ── fun ──────────────────────────────────────────────────────────────
    @commands.hybrid_command(name="rate", aliases=["note"], description="Note une PFP (pour le fun).")
    async def rate(self, ctx: commands.Context, membre: Optional[discord.Member] = None) -> None:
        membre = membre or ctx.author  # type: ignore[assignment]
        score = random.randint(0, 100)
        e = embed(
            title="⭐ Note de PFP",
            description=f"La PFP de **{membre.display_name}** obtient **{score}/100**.",
            color=HEX["amber"],
            thumbnail=membre.display_avatar.url,
        )
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="av", aliases=["frame"], description="Encadre un avatar, prêt pour ta PFP.")
    async def av(self, ctx: commands.Context, membre: Optional[discord.Member] = None, theme: Optional[str] = None) -> None:
        membre = membre or ctx.author  # type: ignore[assignment]
        key = _theme(theme) or "purple"
        await ctx.defer()
        avatar = None
        if self.bot.session:
            avatar = await images.fetch_image(self.bot.session, membre.display_avatar.with_size(512).url)
        if avatar is None:
            avatar = images.placeholder_avatar(512)
        img = art.make_avatar_frame(avatar, 640, key, transparent=False)
        e = embed(
            title=f"🖼️ Cadre {key}",
            description=f"L'avatar de {membre.mention}, encadré façon galerie ✦",
            color=HEX["violet"],
            image="attachment://frame.png",
        )
        await ctx.reply(
            embed=e,
            file=discord.File(io.BytesIO(art.to_bytes(img)), filename="frame.png"),
            mention_author=False,
        )


async def setup(bot) -> None:
    await bot.add_cog(Gallery(bot))