"""Build automatique installé par le bot, sans commande.

Le design des salons reprend exactement le modèle demandé :

    .ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘

soit le préfixe ``.ᐟ.ᐟ | ``, un emoji, puis le nom en *mathematical bold
fraktur* (les accents et la casse d'origine sont conservés). Les catégories
suivent le même design.

Les salons de PFP / galeries ne font volontairement **pas** partie du preset :
il s'en occupe lui-même. Le preset installe seulement la structure d'accueil,
la communauté, les vocaux et le staff.

La configuration produite est un document de build classique : elle est
validée par ``bot.blueprint.parse_build`` puis appliquée par le builder
habituel (idempotent, clés stables).
"""

from __future__ import annotations

# ── Design ───────────────────────────────────────────────────────────────
PREFIX = ".ᐟ.ᐟ | "
_FRAKTUR_UPPER = 0x1D56C  # 𝕬 MATHEMATICAL BOLD FRAKTUR CAPITAL A
_FRAKTUR_LOWER = 0x1D586  # 𝖆 MATHEMATICAL BOLD FRAKTUR SMALL A


def fraktur(text: str) -> str:
    """Convertit A-Z / a-z en *mathematical bold fraktur*.

    Les autres caractères (accents, chiffres, espaces, ponctuation) restent
    inchangés, comme dans ``Règles`` → ``𝕽è𝖌𝖑𝖊𝖘``.
    """
    out: list[str] = []
    for char in str(text):
        code = ord(char)
        if "A" <= char <= "Z":
            out.append(chr(_FRAKTUR_UPPER + code - ord("A")))
        elif "a" <= char <= "z":
            out.append(chr(_FRAKTUR_LOWER + code - ord("a")))
        else:
            out.append(char)
    return "".join(out)


def styled(emoji: str, label: str) -> str:
    """Nom complet d'un salon ou d'une catégorie au design demandé."""
    return f"{PREFIX}{emoji}{fraktur(label)}"


def auto_build_key(guild_id: int) -> str:
    """Clé meta du réglage « build automatique » d'un serveur."""
    return f"autobuild:{guild_id}"


# ── Permissions réutilisables ────────────────────────────────────────────
READ_ONLY = {
    "view_channel": True,
    "read_message_history": True,
    "send_messages": False,
    "add_reactions": False,
    "create_public_threads": False,
}
MEMBER_READ = {
    "view_channel": True,
    "read_message_history": True,
    "send_messages": False,
}
STAFF_WRITE = {
    "view_channel": True,
    "read_message_history": True,
    "send_messages": True,
    "manage_messages": True,
    "manage_threads": True,
    "attach_files": True,
    "embed_links": True,
    "add_reactions": True,
}
PUBLIC_WRITE = {
    "view_channel": True,
    "read_message_history": True,
    "send_messages": True,
    "add_reactions": True,
    "attach_files": True,
    "embed_links": True,
    "create_public_threads": True,
    "use_application_commands": True,
}
MUTED_TEXT = {
    "send_messages": False,
    "add_reactions": False,
    "create_public_threads": False,
    "attach_files": False,
    "embed_links": False,
}
MUTED_VOICE = {
    "connect": False,
    "speak": False,
}
VOICE_OPEN = {
    "view_channel": True,
    "connect": True,
    "speak": True,
    "stream": True,
    "use_voice_activation": True,
}


def _channel(
    key: str,
    emoji: str,
    label: str,
    *,
    kind: str = "text",
    topic: str = "",
    permissions: dict | None = None,
    tags: list[str] | None = None,
    slowmode: int = 0,
) -> dict:
    channel = {
        "key": key,
        "name": styled(emoji, label),
        "type": kind,
        "topic": topic,
        "permissions": permissions or {},
    }
    if tags:
        channel["tags"] = tags
    if slowmode:
        channel["slowmode"] = slowmode
    return channel


def build_preset() -> dict:
    """Retourne le document de build automatique (validable par ``parse_build``)."""
    roles = [
        {
            "key": "owner",
            "name": "👑 Owner",
            "color": "#FBBF24",
            "permissions": ["administrator"],
            "hoist": True,
        },
        {
            "key": "admin",
            "name": "🛡️ Admin",
            "color": "#F472B6",
            "permissions": ["administrator"],
            "hoist": True,
        },
        {
            "key": "moderateur",
            "name": "🔧 Modérateur",
            "color": "#22D3EE",
            "permissions": [
                "kick_members",
                "moderate_members",
                "manage_messages",
                "manage_threads",
                "view_audit_log",
            ],
            "hoist": True,
        },
        {
            "key": "membre",
            "name": "🌸 Membre",
            "color": "#C4B5FD",
            "permissions": [],
            "hoist": False,
        },
        {
            "key": "muted",
            "name": "🔇 Muted",
            "color": "#64748B",
            "permissions": [],
        },
        {
            "key": "annonces",
            "name": "🔔 Annonces",
            "color": "#8B5CF6",
            "permissions": [],
            "mentionable": True,
        },
        {
            "key": "drops",
            "name": "🎁 Drops",
            "color": "#F472B6",
            "permissions": [],
            "mentionable": True,
        },
        {
            "key": "sondages",
            "name": "🗳️ Sondages",
            "color": "#34D399",
            "permissions": [],
            "mentionable": True,
        },
    ]

    categories = [
        {
            "key": "informations",
            "name": styled("📕", "Informations"),
            "channels": [
                _channel(
                    "regles",
                    "📕",
                    "Règles",
                    topic="Le règlement du serveur. Lis-le puis clique sur le bouton pour accéder au serveur.",
                    permissions={
                        "@everyone": READ_ONLY,
                        "membre": MEMBER_READ,
                        "moderateur": STAFF_WRITE,
                        "admin": STAFF_WRITE,
                    },
                ),
                _channel(
                    "annonces",
                    "📢",
                    "Annonces",
                    topic="Les annonces officielles du serveur.",
                    permissions={
                        "@everyone": READ_ONLY,
                        "membre": MEMBER_READ,
                        "moderateur": STAFF_WRITE,
                        "admin": STAFF_WRITE,
                    },
                ),
                _channel(
                    "roles",
                    "🎭",
                    "Rôles",
                    topic="Choisis tes rôles de notification.",
                    permissions={
                        "@everyone": READ_ONLY,
                        "membre": MEMBER_READ,
                        "moderateur": STAFF_WRITE,
                        "admin": STAFF_WRITE,
                    },
                ),
            ],
        },
        {
            "key": "communaute",
            "name": styled("💬", "Communauté"),
            "channels": [
                _channel(
                    "general",
                    "💬",
                    "Général",
                    topic="Discussion générale — bienvenue à toutes et à tous ✦",
                    slowmode=3,
                    permissions={
                        "@everyone": PUBLIC_WRITE,
                        "muted": MUTED_TEXT,
                    },
                ),
                _channel(
                    "medias",
                    "🖼️",
                    "Médias",
                    topic="Partage tes images, edits et créations.",
                    slowmode=5,
                    permissions={
                        "@everyone": PUBLIC_WRITE,
                        "muted": MUTED_TEXT,
                    },
                ),
                _channel(
                    "commandes",
                    "🤖",
                    "Commandes",
                    topic="Le salon des commandes du bot.",
                    slowmode=3,
                    permissions={
                        "@everyone": PUBLIC_WRITE,
                        "muted": MUTED_TEXT,
                    },
                ),
                _channel(
                    "suggestions",
                    "💡",
                    "Suggestions",
                    kind="forum",
                    topic="Propose une idée pour le serveur. Un sujet par suggestion.",
                    tags=["Idée", "En cours", "Acceptée", "Refusée"],
                    permissions={
                        "@everyone": PUBLIC_WRITE,
                        "muted": MUTED_TEXT,
                    },
                ),
            ],
        },
        {
            "key": "vocal",
            "name": styled("🔊", "Vocal"),
            "channels": [
                _channel(
                    "salon-vocal",
                    "🔊",
                    "Salon vocal",
                    kind="voice",
                    permissions={"@everyone": VOICE_OPEN, "muted": MUTED_VOICE},
                ),
                _channel(
                    "chill",
                    "🎧",
                    "Chill",
                    kind="voice",
                    permissions={"@everyone": VOICE_OPEN, "muted": MUTED_VOICE},
                ),
                _channel(
                    "gaming",
                    "🎮",
                    "Gaming",
                    kind="voice",
                    permissions={"@everyone": VOICE_OPEN, "muted": MUTED_VOICE},
                ),
            ],
        },
        {
            "key": "staff",
            "name": styled("🛡️", "Staff"),
            "permissions": {
                "@everyone": {"view_channel": False},
                "moderateur": {"view_channel": True},
                "admin": {"view_channel": True},
            },
            "channels": [
                _channel(
                    "quartier",
                    "🧠",
                    "Quartier général",
                    topic="Coordination de l'équipe.",
                    permissions={
                        "@everyone": {"view_channel": False},
                        "moderateur": STAFF_WRITE,
                        "admin": STAFF_WRITE,
                    },
                ),
                _channel(
                    "logs",
                    "📋",
                    "Logs",
                    topic="Journal des actions du bot et de la modération.",
                    permissions={
                        "@everyone": {"view_channel": False},
                        "moderateur": STAFF_WRITE,
                        "admin": STAFF_WRITE,
                    },
                ),
                _channel(
                    "sanctions",
                    "🔨",
                    "Sanctions",
                    topic="Historique des avertissements et sanctions.",
                    permissions={
                        "@everyone": {"view_channel": False},
                        "moderateur": STAFF_WRITE,
                        "admin": STAFF_WRITE,
                    },
                ),
            ],
        },
    ]

    return {
        "version": 1,
        "roles": roles,
        "categories": categories,
        "settings": {
            "member_role": "membre",
            "staff_role": "moderateur",
            "muted_role": "muted",
            "rules_channel": "regles",
            "roles_channel": "roles",
            "log_channel": "logs",
        },
        "messages": [
            {
                "key": "reglement",
                "channel": "regles",
                "title": "📕 Règlement du serveur",
                "description": (
                    "Bienvenue ! Pour garder un serveur agréable, merci de respecter ces règles :\n\n"
                    "**1.** Respecte les autres membres — pas d'insultes, de harcèlement ni de discrimination.\n"

                    "**2.** Pas de spam, de publicité ou d'invitations sans autorisation.\n"
                    "**3.** Reste dans le sujet de chaque salon et utilise le salon des commandes pour le bot.\n"
                    "**4.** Pas de contenu NSFW, choquant ou illégal.\n"
                    "**5.** Les décisions du staff sont à respecter ; une question ? Ouvre une suggestion.\n\n"
                    "En cliquant sur le bouton ci-dessous, tu acceptes le règlement et tu débloques le serveur."
                ),
                "color": "#8B5CF6",
                "footer": "Merci et bonne visite ✦",
                "button": "rules",
                "button_label": "Accepter le règlement",
                "button_emoji": "✅",
            },
            {
                "key": "notifications",
                "channel": "roles",
                "title": "📣 Rôles de notification",
                "description": (
                    "Choisis les notifications que tu veux recevoir :\n"
                    "🔔 annonces · 🎁 drops · 🗳️ sondages.\n"
                    "Tu peux changer d'avis à tout moment."
                ),
                "color": "#8B5CF6",
            },
        ],
        "role_menus": [
            {
                "key": "notifications",
                "channel": "roles",
                "title": "📣 Notifications",
                "description": "Sélectionne les rôles à garder.",
                "color": "#8B5CF6",
                "roles": ["annonces", "drops", "sondages"],
            }
        ],
        "automod": [
            {
                "key": "anti-invitations",
                "name": "Anti-invitations",
                "type": "keyword",
                "keywords": ["discord.gg/*", "discord.com/invite/*"],
                "action": "block",
            },
            {
                "key": "anti-spam-mentions",
                "name": "Anti-spam de mentions",
                "type": "mention_spam",
                "mention_limit": 6,
                "action": "block",
            },
        ],
    }