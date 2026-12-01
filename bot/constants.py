"""Constantes visuelles : couleurs, emojis, noms de rôles.

Tout ce qui donne son identité au serveur vit ici, pour que tu puisses
changer l'ambiance du serveur en modifiant un seul fichier.
"""

from __future__ import annotations

# ── Palette (inspirée néon / nuit violette) ──────────────────────────────
INK = "#0B0A12"          # fond très sombre (icône, bannières)
NIGHT = "#14121F"        # nuit
VIOLET = "#8B5CF6"       # violet signature
LILAC = "#C4B5FD"        # lilas
ROSE = "#F472B6"         # rose néon
CYAN = "#22D3EE"         # cyan
MINT = "#34D399"         # menthe
AMBER = "#FBBF24"        # or
SILVER = "#CBD5E1"       # argent
WHITE = "#F8FAFC"
GREY = "#64748B"

HEX = {
    "ink": INK,
    "night": NIGHT,
    "violet": VIOLET,
    "lilac": LILAC,
    "rose": ROSE,
    "cyan": CYAN,
    "mint": MINT,
    "amber": AMBER,
    "silver": SILVER,
    "white": WHITE,
    "grey": GREY,
}

# Couleur utilisée par défaut dans les embeds.
DEFAULT_COLOR = VIOLET
ERROR_COLOR = "#EF4444"
SUCCESS_COLOR = MINT
WARNING_COLOR = AMBER

# ── Emojis de décoration (unicode : lisibles partout, même sans Nitro) ──
SPARK = "✦"
STAR = "★"
DOT = "•"
ARROW = "→"
HEART = "♥"
DIAMOND = "◆"
FLOWER = "❀"
WAVE = "⌁"
PIXEL = "▚"
GRADIENT = "░▒▓"
LINE = "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"

# ── Rôles du serveur ────────────────────────────────────────────────────
# (nom, couleur, permissions spéciales, hoist)
STAFF_ROLE_NAME = "👑 Owner"
ADMIN_ROLE_NAME = "🛡️ Admin"
MOD_ROLE_NAME = "🔧 Modérateur"
MEMBER_ROLE_NAME = "🌸 Membre"
PING_ROLE_NAME = "🔔 Annonces"
ARTIST_ROLE_NAME = "🎨 Artiste"
CURATOR_ROLE_NAME = "💎 Curateur"

# ── Noms de salons ──────────────────────────────────────────────────────
RULES_CHANNEL = "📜・règles"
ANNOUNCE_CHANNEL = "📢・annonces"
LOG_CHANNEL = "⚙・logs-bot"
PFP_BOT_CHANNEL = "🤖・pfp-bot"
HELP_CHANNEL = "❓・aide"
INTRO_CHANNEL = "👋・introductions"
GENERAL_CHANNEL = "💬・général"
DROP_CHANNEL = "🎁・drop-du-jour"
FEED_CHANNEL = "📥・suggestions-pfp"
SHOWCASE_CHANNEL = "🌟・vitrine-pfp"
ADMIN_ROOM = "🧠・quartier-général"

# ── Emojis custom à uploader (nom → dessin texte pour Pillow) ───────────
CUSTOM_EMOJIS = ["sparkle", "pfp_heart", "pfp_star", "pfp_moon"]
