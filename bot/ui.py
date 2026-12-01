"""Composants Discord interactifs : menus de rôles, règles, aides, votes."""

from __future__ import annotations

import discord

from .config import CONFIG
from .constants import (
    DEFAULT_COLOR,
    ERROR_COLOR,
    LINE,
    OPTIN_CATEGORIES,
    SUCCESS_COLOR,
    WARNING_COLOR,
    HEX,
)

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
#  Vue de rôles par menus déroulants
# ─────────────────────────────────────────────────────────────────────────
class RoleSelect(discord.ui.Select):
    """Menu multi-sélection : on sélectionne ce qu'on veut garder."""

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
        self.group_ids = {r.id for r in self.group_roles}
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

        # Retire les rôles de CE groupe qui ne sont plus sélectionnés.
        for role in self.group_roles:
            if role.id not in selected and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Menu de rôles")
                    removed.append(role.name)
                except discord.HTTPException:
                    pass

        # Ajoute les rôles sélectionnés (uniquement ceux de ce groupe).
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
                    f"{group} — choisis tes rôles",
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


class SaveView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(SavePfpButton())


# ─────────────────────────────────────────────────────────────────────────
#  Règles : bouton d'acceptation
# ─────────────────────────────────────────────────────────────────────────
class RulesView(discord.ui.View):
    def __init__(self, member_role_id: int | None = None) -> None:
        super().__init__(timeout=None)
        self.member_role_id = member_role_id

    @discord.ui.button(label="J'accepte les règles", emoji="✅", style=discord.ButtonStyle.success, custom_id="pfp_rules_accept")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not isinstance(interaction.user, discord.Member) or interaction.guild is None:
            return
        # On cherche d'abord le rôle enregistré en base (le plus fiable après redémarrage).
        role = None
        try:
            row = interaction.client.db.get_guild(interaction.guild_id)  # type: ignore[attr-defined]
            if row and row["member_role"]:
                role = interaction.guild.get_role(int(row["member_role"]))
                self.member_role_id = int(row["member_role"])
        except Exception:
            role = None
        if role is None and self.member_role_id:
            role = interaction.guild.get_role(self.member_role_id)
        if role is None:
            role = discord.utils.get(interaction.guild.roles, name="🌸 Membre")
        if role is None:
            await interaction.response.send_message(
                embed=error("Le rôle Membre est introuvable. Préviens un admin."), ephemeral=True
            )
            return
        if role in interaction.user.roles:
            await interaction.response.send_message(
                embed=info("Tu as déjà accès au serveur ✦"), ephemeral=True
            )
            return
        await interaction.user.add_roles(role, reason="Acceptation des règles")
        await interaction.response.send_message(
            embed=success(
                f"Bienvenue sur **{CONFIG.display_name(interaction.guild)}** ! Le rôle {role.mention} t'a été donné.\n\n"
                f"{LINE}\nPasse par **🎨・choisis-tes-salons** pour prendre tes rôles de style, "
                f"puis explore les galeries et fais `!help` pour découvrir les commandes.",
                title="Accès débloqué",
            ),
            ephemeral=True,
        )


# ─────────────────────────────────────────────────────────────────────────
#  « Choisis tes salons » : masquer/afficher des catégories entières
# ─────────────────────────────────────────────────────────────────────────
# `discord.ui.ChannelSelect` ne gère que des salons : on expose donc un bouton
# par catégorie du blueprint. L'état est porté PAR LES RÔLES : un membre qui a
# le rôle voit la catégorie, sinon elle est masquée à son niveau. Le serveur
# reste lisible pour tout le monde grâce à cet opt-in explicite.
def optin_role_name(key: str) -> str:
    meta = OPTIN_CATEGORIES.get(key, {})
    return str(meta.get("role", f"📂 {key}"))


def optin_has_access(member: discord.Member, key: str) -> bool:
    """True si le membre n'a pas explicitement masqué la catégorie."""
    role = discord.utils.get(member.roles, name=optin_role_name(key))
    return role is None


class OptinButton(discord.ui.Button):
    """Bouton persistant d'une catégorie « choisis tes salons »."""

    def __init__(self, key: str, shown: bool, row: int = 0) -> None:
        meta = OPTIN_CATEGORIES.get(key, {})
        super().__init__(
            label=str(meta.get("label", key))[:80],
            emoji=str(meta.get("emoji", "📂")),
            style=discord.ButtonStyle.secondary,
            custom_id=f"pfp_optin_{key}",
            row=row,
        )
        self.key = key

    async def callback(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or interaction.guild is None:
            return
        meta = OPTIN_CATEGORIES.get(self.key, {})
        label = str(meta.get("label", self.key))
        role = discord.utils.get(interaction.guild.roles, name=optin_role_name(self.key))
        if role is None:
            await interaction.response.send_message(
                embed=error(f"Le rôle **{optin_role_name(self.key)}** est introuvable. Lance `/buildroles`."),
                ephemeral=True,
            )
            return
        try:
            if role in interaction.user.roles:
                await interaction.user.remove_roles(role, reason="Choisis tes salons")
                msg = f"**{label}** est maintenant masquée pour toi. Clique à nouveau pour la retrouver."
            else:
                await interaction.user.add_roles(role, reason="Choisis tes salons")
                msg = f"**{label}** est maintenant visible. Clique à nouveau pour la masquer."
        except discord.HTTPException:
            await interaction.response.send_message(
                embed=error("Impossible de modifier tes accès. Réessaie dans un instant."), ephemeral=True
            )
            return
        await interaction.response.send_message(
            embed=embed("🎛️ Tes salons", msg, color=HEX["lilac"]),
            ephemeral=True,
        )


class OptinResetButton(discord.ui.Button):
    """Restaure toutes les catégories (retire les rôles de masquage)."""

    def __init__(self, row: int = 2) -> None:
        super().__init__(label="Tout afficher", emoji="✨", style=discord.ButtonStyle.primary, custom_id="pfp_optin_all", row=row)

    async def callback(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or interaction.guild is None:
            return
        names = {optin_role_name(k) for k in OPTIN_CATEGORIES}
        roles = [r for r in interaction.user.roles if r.name in names]
        if not roles:
            await interaction.response.send_message(
                embed=info("Toutes les catégories sont déjà visibles ✦"), ephemeral=True
            )
            return
        try:
            await interaction.user.remove_roles(*roles, reason="Choisis tes salons (reset)")
        except discord.HTTPException:
            await interaction.response.send_message(embed=error("Modification impossible, réessaie."), ephemeral=True)
            return
        await interaction.response.send_message(
            embed=success("Toutes les catégories sont de nouveau visibles ✦", title="Réinitialisé"), ephemeral=True
        )


class ChannelPickerView(discord.ui.View):
    """Panneau persistant « choisis tes salons » (un bouton par catégorie)."""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        # 5 boutons maximum par rangée (limite Discord)
        for index, key in enumerate(OPTIN_CATEGORIES):
            self.add_item(OptinButton(key, shown=False, row=index // 5))
        self.add_item(OptinResetButton(row=len(OPTIN_CATEGORIES) // 5))


def channel_picker_embed(guild=None) -> discord.Embed:  # noqa: ANN001
    """Embed du panneau « choisis tes salons »."""
    lines = [
        f"- {meta['emoji']} **{meta['label']}** — {meta['description']}"
        for meta in OPTIN_CATEGORIES.values()
    ]
    return embed(
        title="🎛️ Choisis tes salons",
        description=(
            "Toutes les catégories sont **visibles par défaut** : tu choisis ici lesquelles\n"
            "garder dans ta barre latérale. Rien n'est perdu, tu peux revenir quand tu veux ✦\n"
            f"{LINE}\n" + "\n".join(lines) + f"\n{LINE}\n"
            "Clique sur une catégorie pour la **masquer** (re-clique pour la retrouver).\n"
            "Les rôles de style se choisissent juste au-dessus 👆"
        ),
        color=HEX["violet"],
    )


# ─────────────────────────────────────────────────────────────────────────
#  Galerie : panneau d'accueil persistant
# ─────────────────────────────────────────────────────────────────────────
class GalleryIntroView(discord.ui.View):
    """Panneau présent en tête de chaque galerie : recommandation + rappel."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Recommander au staff",
        emoji="⭐",
        style=discord.ButtonStyle.secondary,
        custom_id="pfp_highlight",
    )
    async def highlight(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if guild is None or channel is None:
            return
        embed_out = embed(
            "⭐ Merci !",
            "Ta recommandation a été transmise au staff ✦\n"
            f"{LINE}\n"
            "Elle pourra être publiée dans **🌟・vitrine-pfp** et proposée au vote de la semaine.\n"
            "Astuce : utilise **📥・suggestions-pfp** pour proposer tes propres visuels.",
            color=HEX["amber"],
        )
        log_channel = interaction.client.log_channel_id(guild)  # type: ignore[attr-defined]
        target = guild.get_channel(log_channel) if log_channel else None
        if isinstance(target, discord.TextChannel):
            try:
                recommendations = interaction.client.db  # type: ignore[attr-defined]
                count = recommendations.bump_counter(guild.id, "recommendations")
                await target.send(
                    embed=embed(
                        "⭐ Recommandation de PFP",
                        f"{interaction.user.mention} recommande une PFP de {channel.mention}.\n"
                        f"**Total de recommandations** · {count}",
                        color=HEX["amber"],
                        thumbnail=interaction.user.display_avatar.url,
                    )
                )
            except discord.HTTPException:
                pass
        await interaction.response.send_message(embed=embed_out, ephemeral=True)


# ─────────────────────────────────────────────────────────────────────────
#  Règles : bouton d'acceptation
# ─────────────────────────────────────────────────────────────────────────
PAGES: list[tuple[str, str]] = [
    (
        "🎨 Galerie",
        "`!pfp` · une PFP au hasard\n"
        "`!pfp <salon>` · une PFP d'un thème précis\n"
        "`!gallery [thème] [n]` · collage de 2 à 9 PFP\n"
        "`!theme <thème>` · tout sur un thème de galerie\n"
        "`!themes` · liste des thèmes disponibles\n"
        "`!daily` · le drop du jour\n"
        "`!stats` · statistiques du serveur",
    ),
    (
        "🎛️ Mes salons",
        "`/buildroles` · installe le salon « choisis tes salons » (admin)\n"
        "`🎨・choisis-tes-salons` · menus de rôles de style\n"
        "Boutons sous le panneau · masquent/affichent une catégorie\n"
        "`✨ Tout afficher` · réinitialise tes catégories\n"
        "Rien n'est définitif : re-clique pour revenir en arrière",
    ),
    (
        "💎 Collection",
        "`!save [url]` · ajoute une PFP à ta collection\n"
        "`!collection [@membre]` · affiche ta collection\n"
        "`!unsave <id>` · retire une PFP de ta collection\n"
        "`!showcase [@membre]` · ta collection en collage\n"
        "`!top` · classement des collectionneurs\n"
        "`!fav` · ta PFP préférée (la dernière ajoutée)",
    ),
    (
        "📥 Contributions",
        "`!submit` · comment proposer une PFP\n"
        "`!propose <lien> [note]` · envoie une proposition\n"
        "`!pending` · file de validation (staff)\n"
        "`!approve <id>` · valide une proposition (staff)\n"
        "`!reject <id> [raison]` · refuse une proposition (staff)\n"
        "`!drop [thème]` · publie un drop (staff)",
    ),
    (
        "🛠️ Administration",
        "`!build` · construit le serveur complet\n"
        "`!repair` · répare les salons manquants\n"
        "`!refresh` · republie les ancres des galeries\n"
        "`!theme add/remove/list` · gère les thèmes\n"
        "`!setlog #salon` · salon de logs\n"
        "`!settings` · configuration actuelle\n"
        "`!help admin` · commandes d'admin complètes",
    ),
    (
        "🎭 Fun & social",
        "`!profile [@membre]` · carte de profil stylisée\n"
        "`!birthday <jj/mm>` · enregistre ton anniversaire\n"
        "`!birthdays` · les anniversaires à venir\n"
        "`!av [@membre]` · avatar encadré, prêt à l'emploi\n"
        "`!rate [@membre]` · note ta PFP (fun)\n"
        "`!warn/@warn` · gestion des avertissements (staff)",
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
        e.set_footer(text=f"{CONFIG.brand} · bot de galerie de photos de profil")
        return e

    @discord.ui.button(label="◀", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = max(0, self.index - 1)
        self._sync()
        await interaction.response.edit_message(embed=self.current_embed(), view=self)

    @discord.ui.button(label="1 / 5", style=discord.ButtonStyle.primary, disabled=True)
    async def counter(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:  # pragma: no cover
        pass

    @discord.ui.button(label="▶", style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = min(len(PAGES) - 1, self.index + 1)
        self._sync()
        await interaction.response.edit_message(embed=self.current_embed(), view=self)


# ─────────────────────────────────────────────────────────────────────────
#  Vote de la PFP de la semaine
# ─────────────────────────────────────────────────────────────────────────
class VoteView(discord.ui.View):
    def __init__(self, candidates: list[str], timeout: float = 300) -> None:
        super().__init__(timeout=timeout)
        self.votes: dict[int, int] = {}
        self.candidates = candidates
        for i, url in enumerate(candidates[:5]):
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
