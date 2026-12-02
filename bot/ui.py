"""Composants Discord interactifs : embeds, menus de rôles, règles, aide, votes."""

from __future__ import annotations

import discord

from .config import CONFIG
from .constants import DEFAULT_COLOR, ERROR_COLOR, LINE, SUCCESS_COLOR, WARNING_COLOR, HEX


# ─────────────────────────────────────────────────────────────────────────
#  Embeds utilitaires
# ─────────────────────────────────────────────────────────────────────────
def embed(
    title: str | None = None,
    description: str | None = None,
    *,
    color: str | discord.Colour | int = DEFAULT_COLOR,
    footer: str | None = None,
    thumbnail: str | None = None,
    image: str | None = None,
    author: tuple[str, str | None] | None = None,
) -> discord.Embed:
    col = discord.Colour.from_str(color) if isinstance(color, str) else color
    e = discord.Embed(title=title, description=description, colour=col)
    if footer:
        e.set_footer(text=footer)
    if thumbnail:
        e.set_thumbnail(url=thumbnail)
    if image:
        e.set_image(url=image)
    if author and author[0]:
        e.set_author(name=author[0], icon_url=author[1] if len(author) > 1 else None)
    return e


def success(text: str, title: str = "C'est fait") -> discord.Embed:
    return embed(title=f"✅ {title}", description=text, color=SUCCESS_COLOR)


def error(text: str, title: str = "Oups") -> discord.Embed:
    return embed(title=f"⚠️ {title}", description=text, color=ERROR_COLOR)


def warning(text: str, title: str = "Attention") -> discord.Embed:
    return embed(title=f"❗ {title}", description=text, color=WARNING_COLOR)


def info(text: str, title: str | None = None) -> discord.Embed:
    return embed(title=title, description=text, color=DEFAULT_COLOR)


def bar(value: int, total: int, length: int = 12, filled: str = "▰", empty: str = "▱") -> str:
    if total <= 0:
        return empty * length
    n = round(max(0.0, min(1.0, value / total)) * length)
    return filled * n + empty * (length - n)


# ─────────────────────────────────────────────────────────────────────────
#  Menus de rôles custom (définis par les commandes !build menu)
# ─────────────────────────────────────────────────────────────────────────
class RoleSelect(discord.ui.Select):
    """Menu multi-sélection : on sélectionne les rôles à garder."""

    def __init__(
        self,
        group: str,
        options: list[str],
        roles: dict[str, discord.Role],
        placeholder: str,
        custom_id: str | None = None,
    ) -> None:
        self.group = group
        self.group_roles = [roles[name] for name in options if name in roles]
        opts = [
            discord.SelectOption(label=r.name, value=str(r.id), description="Prendre ou retirer ce rôle")
            for r in self.group_roles
        ]
        kwargs: dict = {}
        if custom_id:
            kwargs["custom_id"] = custom_id
        super().__init__(
            placeholder=placeholder,
            min_values=0,
            max_values=max(1, min(len(opts), 25)),
            options=opts[:25],
            **kwargs,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        member = interaction.user
        if not isinstance(member, discord.Member):
            return
        selected = {int(v) for v in self.values}
        added: list[str] = []
        removed: list[str] = []
        for role in self.group_roles:
            if role.id not in selected and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Menu de rôles")
                    removed.append(role.name)
                except discord.HTTPException:
                    pass
        for role in self.group_roles:
            if role.id in selected and role not in member.roles:
                try:
                    await member.add_roles(role, reason="Menu de rôles")
                    added.append(role.name)
                except discord.HTTPException:
                    pass
        parts = []
        if added:
            parts.append("**Ajoutés :** " + ", ".join(added))
        if removed:
            parts.append("**Retirés :** " + ", ".join(removed))
        text = "\n".join(parts) if parts else "Aucun changement — tes rôles sont déjà à jour."
        await interaction.response.send_message(
            embed=embed("🎭 Rôles mis à jour", text, color=HEX["lilac"]), ephemeral=True
        )


class RolesView(discord.ui.View):
    """Menus de rôles persistants (custom_id stable par serveur)."""

    def __init__(self, groups: dict[str, list[str]], roles: dict[str, discord.Role], guild_id: int = 0) -> None:
        super().__init__(timeout=None)
        self.roles = roles
        self.guild_id = guild_id
        for index, (group, options) in enumerate(groups.items()):
            self.add_item(
                RoleSelect(
                    group,
                    options,
                    roles,
                    group,
                    custom_id=f"pfp_roles_{guild_id}_{index}",
                )
            )


# ─────────────────────────────────────────────────────────────────────────
#  Galerie : bouton persistant « sauvegarder cette PFP »
# ─────────────────────────────────────────────────────────────────────────
class SavePfpButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Sauvegarder cette PFP",
            emoji="💎",
            style=discord.ButtonStyle.secondary,
            custom_id="pfp_save",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await save_this_pfp(interaction)


class SaveView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(SavePfpButton())


async def save_this_pfp(interaction: discord.Interaction) -> None:
    """Ajoute l'image du message à la collection (logique partagée)."""
    message = interaction.message
    url = None
    if message and message.embeds:
        emb = message.embeds[0]
        url = (emb.image.url if emb.image else None) or (emb.thumbnail.url if emb.thumbnail else None)
    if not url and message and message.attachments:
        url = message.attachments[0].url
    if not url or interaction.guild_id is None:
        await interaction.response.send_message(
            embed=error("Impossible de récupérer l'image de ce message."), ephemeral=True
        )
        return
    db = interaction.client.db  # type: ignore[attr-defined]
    existing = db.query(
        "SELECT id FROM collections WHERE guild_id = ? AND user_id = ? AND url = ? LIMIT 1",
        (interaction.guild_id, interaction.user.id, url),
    )
    if existing:
        await interaction.response.send_message(
            embed=info(f"Cette PFP est déjà dans ta collection (`#{existing[0]['id']}`) 💎"),
            ephemeral=True,
        )
        return
    item_id = db.add_collection(interaction.guild_id, interaction.user.id, url)
    count = db.count_collection(interaction.guild_id, interaction.user.id)
    await interaction.response.send_message(
        embed=embed(
            "💎 Sauvegardée !",
            f"**ID** `#{item_id}` · **{count}** PFP dans ta collection.\n{LINE}\n`!collection` pour les revoir.",
            color=SUCCESS_COLOR,
        ),
        ephemeral=True,
    )


async def accept_rules(interaction: discord.Interaction) -> None:
    """Donne le rôle membre configuré (logique partagée)."""
    if not isinstance(interaction.user, discord.Member) or interaction.guild is None:
        return
    role = None
    try:
        row = interaction.client.db.get_guild(interaction.guild_id)  # type: ignore[attr-defined]
        if row and row["member_role"]:
            role = interaction.guild.get_role(int(row["member_role"]))
    except Exception:
        role = None
    if role is None:
        await interaction.response.send_message(
            embed=error("Aucun rôle membre configuré. Un admin doit faire `!build set member_role @rôle`."),
            ephemeral=True,
        )
        return
    if role in interaction.user.roles:
        await interaction.response.send_message(embed=info("Tu as déjà ce rôle ✦"), ephemeral=True)
        return
    try:
        await interaction.user.add_roles(role, reason="Bouton du build")
    except discord.HTTPException:
        await interaction.response.send_message(
            embed=error("Impossible de te donner le rôle. Préviens un admin."), ephemeral=True
        )
        return
    await interaction.response.send_message(
        embed=success(
            f"Le rôle {role.mention} t'a été donné. Bienvenue sur "
            f"**{CONFIG.display_name(interaction.guild)}** ✦",
            title="Accès débloqué",
        ),
        ephemeral=True,
    )


class BuildButton(discord.ui.Button):
    """Bouton dont l'étiquette, l'emoji et l'action viennent du build."""

    def __init__(self, action: str, custom_id: str, label: str, emoji: str) -> None:
        kwargs: dict = {"style": discord.ButtonStyle.secondary, "custom_id": custom_id}
        if emoji:
            kwargs["emoji"] = emoji
        if label:
            kwargs["label"] = label
        super().__init__(**kwargs)
        self.action = action

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.action == "save":
            await save_this_pfp(interaction)
        elif self.action == "rules":
            await accept_rules(interaction)


class BuildButtonView(discord.ui.View):
    """Vue persistante d'un message du build (custom_id stable)."""

    def __init__(self, action: str, custom_id: str, label: str, emoji: str) -> None:
        super().__init__(timeout=None)
        self.add_item(BuildButton(action, custom_id, label, emoji))


# ─────────────────────────────────────────────────────────────────────────
#  Règles : bouton d'acceptation (rôle configuré via !build set member_role)
# ─────────────────────────────────────────────────────────────────────────
class RulesView(discord.ui.View):
    def __init__(self, member_role_id: int | None = None) -> None:
        super().__init__(timeout=None)
        self.member_role_id = member_role_id

    @discord.ui.button(
        label="J'accepte les règles",
        emoji="✅",
        style=discord.ButtonStyle.success,
        custom_id="pfp_rules_accept",
    )
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await accept_rules(interaction)


# ─────────────────────────────────────────────────────────────────────────
#  Aide paginée
# ─────────────────────────────────────────────────────────────────────────
PAGES: list[tuple[str, str]] = [
    (
        "🏗️ Build custom",
        "`!build show` · configuration actuelle\n"
        "`!build apply` · applique le build sur le serveur\n"
        "`!build prune` · supprime ce qui a été retiré du build\n"
        "`!build role add/edit/remove/list`\n"
        "`!build category add/edit/remove/list/perm/permclear`\n"
        "`!build channel add/edit/remove/list`\n"
        "`!build perm` · `!build perms` · `!build permclear`\n"
        "`!build set <réglage> <valeur>`\n"
        "`!build message add/edit/remove/list`\n"
        "`!build menu add/edit/remove/list`\n"
        "`!build server name/description/icon/banner/clear`\n"
        "`!build emoji add/remove/list` · `!build automod add/remove/list`",
    ),
    (
        "🖼️ Images importées",
        "`!import [thème]` · importe tes images (pièces jointes)\n"
        "`!assets [thème]` · liste tes images\n"
        "`!delasset <id>` · supprime une image\n"
        "`!pfp [thème]` · une image importée au hasard\n"
        "`!gallery [thème] [2-9]` · collage de tes images\n"
        "`!daily` · une image importée en carte\n"
        "`!drop [thème]` · publie une image importée (staff)\n"
        "`!themes` · thèmes de ta bibliothèque",
    ),
    (
        "💎 Collection",
        "`!save [url]` · ajoute une PFP à ta collection\n"
        "`!collection [@membre]` · affiche ta collection\n"
        "`!unsave <id>` · retire une PFP de ta collection\n"
        "`!showcase [@membre]` · ta collection en collage\n"
        "`!top` · classement des collectionneurs",
    ),
    (
        "📥 Contributions",
        "`!submit [url] [note]` · propose une PFP\n"
        "`!pending` · file de validation (staff)\n"
        "`!approve <id>` / `!reject <id> [raison]`\n"
        "`!vote [thème] [2-5]` · vote avec tes images (staff)\n"
        "`!suggest <idée>` · suggère un thème",
    ),
    (
        "🛠️ Administration",
        "`!settings` · configuration actuelle\n"
        "`!setlog` · `!setdrop` · `!setgallery` · `!setsubmit`\n"
        "`!post [thème] [image] [titre]` · publie ta PFP (staff)\n"
        "`!warn` · `!warnings` · `!clearwarns`\n"
        "`!mute` · `!unmute` · `!lock` · `!purge [n]`\n"
        "`!wipe` · supprime tous les salons (confirmation par nom)\n"
        "`!export` · exporte les données\n"
        "`!reset` · réinitialise les données du bot",
    ),
    (
        "🎭 Social",
        "`!profile [@membre]` · carte de profil\n"
        "`!av [@membre]` · avatar encadré\n"
        "`!rate [@membre]` · note une PFP (fun)\n"
        "`!poll <question>` · sondage rapide\n"
        "`!birthday <jj/mm>` · enregistre ton anniversaire\n"
        "`!birthdays` · les anniversaires enregistrés\n"
        "`!welcome @membre [message]` · bienvenue manuelle (staff)",
    ),
]


class HelpView(discord.ui.View):
    def __init__(self, prefix: str = "!") -> None:
        super().__init__(timeout=180)
        self.prefix = prefix
        self.index = 0
        self._sync()

    def _sync(self) -> None:
        self.previous.disabled = self.index == 0
        self.next.disabled = self.index == len(PAGES) - 1
        self.counter.label = f"{self.index + 1} / {len(PAGES)}"

    def current_embed(self) -> discord.Embed:
        title, body = PAGES[self.index]
        e = embed(
            title=f"✦ Aide — {title}",
            description=f"{body}\n{LINE}\n`{self.prefix}help` pour revoir ce menu.",
            color=HEX["violet"],
        )
        e.set_footer(text=f"{CONFIG.brand} · build automatique + custom")
        return e

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = max(0, self.index - 1)
        self._sync()
        await interaction.response.edit_message(embed=self.current_embed(), view=self)

    @discord.ui.button(label="1 / 6", style=discord.ButtonStyle.primary, disabled=True)
    async def counter(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:  # pragma: no cover
        pass

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = min(len(PAGES) - 1, self.index + 1)
        self._sync()
        await interaction.response.edit_message(embed=self.current_embed(), view=self)


# ─────────────────────────────────────────────────────────────────────────
#  Vote de PFP (candidats = images importées)
# ─────────────────────────────────────────────────────────────────────────
class VoteView(discord.ui.View):
    def __init__(self, candidates: list[str], timeout: float = 300) -> None:
        super().__init__(timeout=timeout)
        self.votes: dict[int, int] = {}
        self.candidates = candidates
        for i in range(min(len(candidates), 5)):
            self.add_item(AnonymousVoteButton(i, self))

    def tally(self) -> list[tuple[int, int]]:
        counts: dict[int, int] = {}
        for choice in self.votes.values():
            counts[choice] = counts.get(choice, 0) + 1
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))

    def results_embed(self) -> discord.Embed:
        tally = self.tally()
        total = len(self.votes)
        lines = []
        for rank, (idx, count) in enumerate(tally, start=1):
            medal = ["🥇", "🥈", "🥉"][rank - 1] if rank <= 3 else "▫️"
            lines.append(f"{medal} **PFP {idx + 1}** · {count} vote{'s' if count > 1 else ''} {bar(count, max(1, total))}")
        if not tally:
            lines.append("Aucun vote — tout le monde a voté blanc 🤍")
        return embed(
            title="🗳️ Résultats du vote",
            description="\n".join(lines) + f"\n\n**{total}** votant(s)",
            color=HEX["cyan"],
        )


class AnonymousVoteButton(discord.ui.Button):
    def __init__(self, index: int, parent: VoteView) -> None:
        super().__init__(
            label=f"PFP {index + 1}",
            emoji=["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"][index],
            style=discord.ButtonStyle.primary,
            custom_id=f"pfp_vote_{index}",
        )
        self.index = index
        self.parent_view = parent

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.parent_view.votes.get(interaction.user.id) == self.index:
            self.parent_view.votes.pop(interaction.user.id, None)
            await interaction.response.send_message(
                embed=info(f"Ton vote pour la **PFP {self.index + 1}** a été retiré."), ephemeral=True
            )
            return
        self.parent_view.votes[interaction.user.id] = self.index
        await interaction.response.send_message(
            embed=success(
                f"Ton vote pour la **PFP {self.index + 1}** est enregistré. Tu peux changer d'avis en recliquant."
            ),
            ephemeral=True,
        )