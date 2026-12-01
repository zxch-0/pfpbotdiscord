"""Commandes de galerie : PFP, collages, thèmes, drops, collections, votes."""

from __future__ import annotations

import io
import random
from typing import Optional

import discord
from discord.ext import commands

from .. import art, images
from ..blueprint import BLUEPRINT
from ..config import CONFIG
from ..constants import HEX, LINE
from ..ui import embed, error, info, success, warning

# ─────────────────────────────────────────────────────────────────────────
#  Thèmes
# ─────────────────────────────────────────────────────────────────────────
THEME_LABELS: dict[str, tuple[str, str]] = {
    "manga": ("🍥 Manga", "Icônes manga contrastées, regards intenses"),
    "anime_soft": ("🌸 Anime doux", "Pastel, lumineux, kawaii"),
    "anime_dark": ("⚔️ Anime sombre", "Dark, edgy, personnages badass"),
    "chibi": ("👁️ Chibi", "Petits et adorables"),
    "character": ("🦊 Personnages", "OCs, fantasy, sci-fi"),
    "sky": ("🌌 Nébuleuses", "Ciel, galaxies, espace"),
    "landscape": ("🌅 Paysages", "Horizons, montagnes, nature"),
    "cozy": ("☕ Cosy", "Lumière chaude, coffee shop"),
    "gradient": ("🌊 Gradients", "Abstrait, épuré, minimal"),
    "vintage": ("🌙 Vintage", "Grain, argentique, nostalgie"),
    "techwear": ("🎧 Techwear", "Futuriste, gaming, street"),
    "red": ("❤️ Rouge", "Passion, carmin, bordeaux"),
    "orange": ("🧡 Orange", "Coucher de soleil, abricot"),
    "yellow": ("💛 Or", "Miel, lumière dorée"),
    "green": ("💚 Menthe", "Forêt, lime, fraîcheur"),
    "blue": ("💙 Océan", "Cobalt, glace, profondeur"),
    "purple": ("💜 Violet", "La signature de la maison"),
    "monochrome": ("🖤 Monochrome", "Noir, blanc, argent"),
    "halloween": ("🎃 Halloween", "Frissons et créatures"),
    "winter": ("🎄 Hiver", "Neige et guirlandes"),
    "spring": ("🌸 Printemps", "Hanami, cerisiers"),
    "summer": ("☀️ Été", "Sunset, plage, néons"),
    "esport": ("🎮 Esport", "Gaming, logos d'équipe"),
    "animals": ("🐾 Animaux", "Chats, renards, cuteness"),
    "drop": ("🎁 Drop", "La sélection du jour"),
}

THEME_ALIASES: dict[str, str] = {
    "anime": "anime_soft",
    "dark": "anime_dark",
    "sombre": "anime_dark",
    "pastel": "anime_soft",
    "kawaii": "anime_soft",
    "mangas": "manga",
    "oc": "character",
    "originaux": "character",
    "galaxy": "sky",
    "espace": "sky",
    "nebuleuse": "sky",
    "nature": "landscape",
    "paysage": "landscape",
    "cosy": "cozy",
    "gradient": "gradient",
    "degrade": "gradient",
    "retro": "vintage",
    "gaming": "esport",
    "jeu": "esport",
    "rouge": "red",
    "jaune": "yellow",
    "or": "yellow",
    "vert": "green",
    "bleu": "blue",
    "noir": "monochrome",
    "blanc": "monochrome",
    "mono": "monochrome",
    "noel": "winter",
    "printemps": "spring",
    "ete": "summer",
    "animaux": "animals",
    "chat": "animals",
    "chats": "animals",
    "dog": "animals",
}

GALLERY_KEYS = list(THEME_LABELS)
POSTER_EMOJI = "📌"


def resolve_theme(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    key = raw.strip().lower().lstrip("#@")
    if key in THEME_LABELS:
        return key
    if key in THEME_ALIASES:
        return THEME_ALIASES[key]
    for name in THEME_LABELS:
        if key in name:
            return name
    for alias, target in THEME_ALIASES.items():
        if key in alias:
            return target
    return None


def theme_choices(current: str = "") -> list[str]:
    cur = current.strip().lower()
    keys = [k for k in THEME_LABELS if not cur or cur in k or cur in THEME_LABELS[k][0].lower()]
    return keys[:25]


def buf(img) -> io.BytesIO:  # noqa: ANN001
    return io.BytesIO(art.to_bytes(img))


# ─────────────────────────────────────────────────────────────────────────
#  Cog
# ─────────────────────────────────────────────────────────────────────────
class Gallery(commands.Cog):
    """Toutes les commandes autour des photos de profil."""

    def __init__(self, bot) -> None:
        self.bot = bot

    @property
    def db(self):
        return self.bot.db

    # ── outils ───────────────────────────────────────────────────────────
    def gallery_channel(self, guild: Optional[discord.Guild], key: Optional[str]):
        if guild is None or not key:
            return None
        spec = next((c for cat in BLUEPRINT for c in cat.channels if c.seed_key == key), None)
        if spec:
            ch = discord.utils.get(guild.text_channels, name=spec.name)
            if ch:
                return ch
        label = THEME_LABELS.get(key, ("", ""))[0]
        word = label.split(" ", 1)[-1].lower() if label else ""
        for ch in guild.text_channels:
            if word and word in ch.name.lower():
                return ch
        return None

    def pfp_embed(self, key: str, variant: int, *, suffix: str = "", guild=None) -> tuple[discord.Embed, discord.File]:
        label, desc = THEME_LABELS.get(key, ("🌌 Galerie", ""))
        img = art.make_abstract(1024, key, variant)
        filename = f"pfp_{key}_{variant}.png"
        e = embed(
            title=f"{label}{(' · ' + suffix) if suffix else ''}",
            description=f"{desc}\n{LINE}\n`!save` (en réponse) pour la collectionner · `!pfp {key}` pour une autre.",
            color=art.palette_for(key)[1],
            image=f"attachment://{filename}",
        )
        e.set_footer(text=f"{CONFIG.display_name(guild)} · généré pour toi ✦")
        return e, discord.File(buf(img), filename=filename)

    # ── !pfp ─────────────────────────────────────────────────────────────
    @commands.hybrid_command(
        name="pfp", aliases=["p"], description="Affiche une photo de profil au hasard."
    )
    @discord.app_commands.describe(theme="Thème de la PFP (facultatif)")
    async def pfp(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        key = resolve_theme(theme)
        if theme and key is None:
            await ctx.reply(
                embed=warning(
                    f"Le thème **{theme}** n'existe pas.\n`!themes` pour voir la liste complète."
                ),
                mention_author=False,
            )
            return
        key = key or random.choice(GALLERY_KEYS)
        e, file = self.pfp_embed(key, random.randint(0, 9999), guild=ctx.guild)
        await ctx.reply(embed=e, file=file, mention_author=False)
        if ctx.guild:
            self.db.bump_counter(ctx.guild.id, "pfp_shown")

    @pfp.autocomplete("theme")
    async def pfp_ac(self, interaction: discord.Interaction, current: str):
        return [discord.app_commands.Choice(name=THEME_LABELS[k][0], value=k) for k in theme_choices(current)]

    # ── !gallery ─────────────────────────────────────────────────────────
    @commands.hybrid_command(
        name="gallery", aliases=["collage", "grid"], description="Assemble un collage de PFP."
    )
    @discord.app_commands.describe(theme="Thème du collage", nombre="Nombre d'images (2 à 9)")
    async def gallery(self, ctx: commands.Context, theme: Optional[str] = None, nombre: int = 9) -> None:
        nombre = max(2, min(9, nombre))
        key = resolve_theme(theme) or random.choice(GALLERY_KEYS)
        variants = random.sample(range(0, 9999), k=nombre)
        pics = [art.make_abstract(512, key, v) for v in variants]
        board = images.collage(pics, size=1024, columns=3 if nombre > 4 else 2)
        label, desc = THEME_LABELS.get(key, ("🌌 Galerie", ""))
        e = embed(
            title=f"{label} · collage de {nombre}",
            description=f"{desc}\n{LINE}\nThème : `{key}` · `!pfp {key}` pour une seule image.",
            color=art.palette_for(key)[1],
            image="attachment://collage.png",
        )
        await ctx.reply(embed=e, file=discord.File(buf(board), filename="collage.png"), mention_author=False)

    @gallery.autocomplete("theme")
    async def gallery_ac(self, interaction: discord.Interaction, current: str):
        return [discord.app_commands.Choice(name=THEME_LABELS[k][0], value=k) for k in theme_choices(current)]

    # ── !themes ──────────────────────────────────────────────────────────
    @commands.hybrid_command(name="themes", aliases=["styles", "list"], description="Liste tous les thèmes.")
    async def themes(self, ctx: commands.Context) -> None:
        lines = []
        for key, (label, desc) in THEME_LABELS.items():
            count = 0
            if ctx.guild:
                ch = self.gallery_channel(ctx.guild, key)
                if ch:
                    count = self.db.count_items(ctx.guild.id, ch.id)
            suffix = f" · **{count}** visuels" if count else ""
            lines.append(f"{label} · `{key}` · {desc}{suffix}")
        half = (len(lines) + 1) // 2
        e = embed(
            title="🎨 Thèmes de galerie",
            description=f"{LINE}\n" + "\n".join(lines[:half]),
            color=HEX["violet"],
        )
        e.add_field(name="✦ Suite", value="\n".join(lines[half:]) or "—", inline=False)
        e.set_footer(text="!pfp <thème> · !gallery <thème> <nombre>")
        await ctx.reply(embed=e, mention_author=False)

    # ── !theme ───────────────────────────────────────────────────────────
    @commands.hybrid_group(name="theme", description="Infos sur un thème.", invoke_without_command=True)
    async def theme_group(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        key = resolve_theme(theme)
        if not key:
            await ctx.reply(embed=error("Indique un thème : `!theme anime`."), mention_author=False)
            return
        label, desc = THEME_LABELS[key]
        ch = self.gallery_channel(ctx.guild, key)
        total = self.db.count_items(ctx.guild.id, ch.id) if (ctx.guild and ch) else 0
        e = embed(
            title=label,
            description=(
                f"{desc}\n{LINE}\n"
                f"**Clé** · `{key}`\n"
                f"**Salon** · {ch.mention if ch else '—'}\n"
                f"**Visuels publiés** · {total}\n"
                f"**Commandes** · `!pfp {key}` · `!gallery {key}`"
            ),
            color=art.palette_for(key)[1],
        )
        await ctx.reply(embed=e, mention_author=False)

    @theme_group.command(name="random", description="Un thème au hasard avec une image.")
    async def theme_random(self, ctx: commands.Context) -> None:
        key = random.choice(GALLERY_KEYS)
        e, file = self.pfp_embed(key, random.randint(0, 9999), guild=ctx.guild)
        await ctx.reply(embed=e, file=file, mention_author=False)

    @theme_group.command(name="list", description="Liste des thèmes.")
    async def theme_list(self, ctx: commands.Context) -> None:
        await self.themes(ctx)

    @theme_group.command(name="add", description="Ajoute un thème (admin).")
    @commands.has_guild_permissions(manage_guild=True)
    async def theme_add(self, ctx: commands.Context, cle: str, emoji: str, *, nom: str) -> None:
        key = cle.lower().strip().replace(" ", "_")[:24]
        if key in THEME_LABELS:
            await ctx.reply(embed=warning(f"Le thème `{key}` existe déjà."), mention_author=False)
            return
        THEME_LABELS[key] = (f"{emoji} {nom}"[:80], f"Thème personnalisé · ajouté par {ctx.author.display_name}")
        art.PALETTES.setdefault(key, art.PALETTES["default"])
        self.bot.register_theme(key)
        await ctx.reply(
            embed=success(
                f"Thème **{emoji} {nom}** ajouté (`{key}`).\n"
                "`!pfp " + key + "` fonctionne déjà ✦\n"
                "Crée le salon galerie puis lance `!repair` pour l'intégrer."
            ),
            mention_author=False,
        )

    @theme_group.command(name="remove", description="Retire un thème (admin).")
    @commands.has_guild_permissions(manage_guild=True)
    async def theme_remove(self, ctx: commands.Context, cle: str) -> None:
        if THEME_LABELS.pop(cle.lower(), None) is None:
            await ctx.reply(embed=error(f"Thème `{cle}` introuvable."), mention_author=False)
            return
        await ctx.reply(embed=success(f"Thème `{cle}` retiré de la rotation."), mention_author=False)

    # ── !stats ───────────────────────────────────────────────────────────
    @commands.hybrid_command(name="stats", aliases=["dashboard"], description="Statistiques du serveur.")
    async def stats(self, ctx: commands.Context) -> None:
        g = ctx.guild
        if g is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        total = self.db.count_items(g.id)
        collections = self.db.scalar("SELECT COUNT(*) FROM collections WHERE guild_id = ?", (g.id,), 0)
        e = embed(
            title=f"📊 Statistiques {CONFIG.display_name(ctx.guild)}",
            description=f"Voilà l'état de la galerie, {ctx.author.mention} ✦",
            color=HEX["cyan"],
        )
        e.add_field(name="🖼️ Visuels", value=f"**{total}**", inline=True)
        e.add_field(name="🎨 Thèmes", value=f"**{len(THEME_LABELS)}**", inline=True)
        e.add_field(name="👥 Membres", value=f"**{g.member_count}**", inline=True)
        e.add_field(name="🎁 Drops", value=f"**{self.db.get_counter(g.id, 'drop')}**", inline=True)
        e.add_field(name="📥 Propositions", value=f"**{self.db.count_submissions(g.id)}**", inline=True)
        e.add_field(name="💎 Collections", value=f"**{collections}**", inline=True)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.set_footer(text="!top pour le classement des collectionneurs")
        await ctx.reply(embed=e, mention_author=False)

    # ── !daily ───────────────────────────────────────────────────────────
    @commands.hybrid_command(name="daily", aliases=["jour"], description="La PFP du jour.")
    async def daily(self, ctx: commands.Context) -> None:
        key = random.choice(GALLERY_KEYS)
        variant = random.randint(0, 9999)
        pfp = art.make_abstract(512, key, variant)
        img = images.drop_card(f"{THEME_LABELS[key][0]} · #{variant}", pfp, key=key)
        e = embed(
            title="🎁 La PFP du jour",
            description=f"Aujourd'hui, cap sur **{THEME_LABELS[key][0]}** ✦\n"
            f"{LINE}\n`!save` pour la garder · `!drop` (staff) pour la publier.",
            color=art.palette_for(key)[1],
            image="attachment://drop.png",
        )
        e.set_footer(text="Un nouveau drop chaque matin à 10h")
        await ctx.reply(embed=e, file=discord.File(buf(img), filename="drop.png"), mention_author=False)

    @commands.hybrid_command(name="drop", description="Publie le drop du jour (staff).")
    @commands.has_guild_permissions(manage_messages=True)
    async def drop(self, ctx: commands.Context, theme: Optional[str] = None) -> None:
        if ctx.guild is None:
            await ctx.reply(embed=error("Commande réservée aux serveurs."), mention_author=False)
            return
        msg = await self.bot.builder.drop_now(ctx.guild, key=resolve_theme(theme))
        if msg is None:
            await ctx.reply(embed=error("Aucun salon de drop trouvé. Lance `!build` d'abord."), mention_author=False)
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
            # Repli : les PFP d'exemple générées par le bot restent toujours disponibles.
            loaded = [art.make_abstract(512, "purple", r["id"]) for r in rows[:9]]
            note = "Les images d'origine sont inaccessibles : visuels équivalents générés."
        else:
            note = f"**{len(loaded)}** PFP dans la planche ✦"
        while len(loaded) < 9 and len(loaded) < len(rows):
            loaded.append(loaded[len(loaded) % max(1, len(loaded))])
        board = images.collage(loaded[:9], size=1024, columns=3)
        e = embed(
            title=f"🎬 Mood board de {membre.display_name}",
            description=note,
            color=HEX["mint"],
            image="attachment://showcase.png",
        )
        await ctx.reply(embed=e, file=discord.File(buf(board), filename="showcase.png"), mention_author=False)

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
        row = self.db.get_guild(ctx.guild.id)
        channel = ctx.guild.get_channel(row["submission_channel"]) if row and row["submission_channel"] else None
        if channel is None:
            channel = next((c for c in ctx.guild.text_channels if "suggestions" in c.name), None) or ctx.channel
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
        score = random.randint(60, 100)
        verdicts = [
            "incroyable, presque trop",
            "un classique du genre",
            "audacieux, j'aime",
            "pastel parfait",
            "contre toute attente, ça marche",
            "digne de la vitrine",
            "il y a de l'idée",
        ]
        e = embed(
            title="⭐ Note de PFP",
            description=f"La PFP de **{membre.display_name}** obtient **{score}/100**.\n"
            f"{LINE}\n*Verdict : {random.choice(verdicts)}.*",
            color=HEX["amber"],
            thumbnail=membre.display_avatar.url,
        )
        await ctx.reply(embed=e, mention_author=False)

    @commands.hybrid_command(name="av", aliases=["frame"], description="Encadre un avatar, prêt pour ta PFP.")
    async def av(self, ctx: commands.Context, membre: Optional[discord.Member] = None, theme: Optional[str] = None) -> None:
        membre = membre or ctx.author  # type: ignore[assignment]
        key = resolve_theme(theme) or random.choice(GALLERY_KEYS)
        await ctx.defer()
        avatar = None
        if self.bot.session:
            avatar = await images.fetch_image(self.bot.session, membre.display_avatar.with_size(512).url)
        img = art.make_avatar_frame(avatar or art.make_abstract(400, key, 1), 640, key, transparent=False)
        e = embed(
            title=f"🖼️ Cadre {THEME_LABELS.get(key, ('Haven', ''))[0]}",
            description=f"L'avatar de {membre.mention}, encadré façon galerie ✦",
            color=art.palette_for(key)[1],
            image="attachment://frame.png",
        )
        await ctx.reply(embed=e, file=discord.File(buf(img), filename="frame.png"), mention_author=False)


async def setup(bot) -> None:
    await bot.add_cog(Gallery(bot))
