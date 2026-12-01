"""Constantes visuelles : couleurs, emojis, noms de rôles.

Tout ce qui donne son identité au serveur vit ici, pour que tu puisses
changer l'ambiance du serveur en modifiant un seul fichier.
"""

from __future__ import annotations

# ── Identité ─────────────────────────────────────────────────────────────
# Nom affiché partout (icône, bannière, embeds). Surchargé par SERVER_NAME,
# ou remplacé automatiquement par le vrai nom du serveur Discord.
BRAND_NAME = "زاك (pfps)"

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
ROLE_CHANNEL = "🎨・choisis-tes-salons"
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

# ── « Choisis tes salons » : catégories opt-in ──────────────────────────
# L'ordre de ce dictionnaire = l'ordre des rôles et des menus. Les rôles sont
# créés par `!build` et `!buildroles` (aucun n'a de permission spéciale).
OPTIN_CATEGORIES: dict[str, dict[str, object]] = {
    "anime": {
        "label": "🖼️ Galerie Anime & Manga",
        "role": "🖼️ Anime & Manga",
        "emoji": "🍥",
        "description": "Icônes manga, anime, chibis et personnages originaux.",
        "categories": ("Galerie — Anime & Manga",),
    },
    "aesthetic": {
        "label": "🎨 Galerie Aesthetic & Vibes",
        "role": "🎨 Aesthetic & Vibes",
        "emoji": "🌌",
        "description": "Ciels, paysages, douceur, gradients et vintage.",
        "categories": ("Galerie — Aesthetic & Vibes",),
    },
    "couleurs": {
        "label": "🌈 Galerie Couleurs",
        "role": "🌈 Couleurs",
        "emoji": "💜",
        "description": "Une galerie par couleur, du carmin au monochrome.",
        "categories": ("Galerie — Couleurs",),
    },
    "themes": {
        "label": "✨ Galerie Thèmes du moment",
        "role": "✨ Thèmes du moment",
        "emoji": "🎃",
        "description": "Halloween, hiver, printemps, été, esport, animaux…",
        "categories": ("Galerie — Thèmes du moment",),
    },
    "atelier": {
        "label": "💎 Atelier & Collection",
        "role": "💎 Atelier",
        "emoji": "🌟",
        "description": "Drop du jour, vitrine, sondages et suggestions PFP.",
        "categories": ("Atelier & Collection",),
    },
    "communaute": {
        "label": "💬 Communauté",
        "role": "💬 Communauté",
        "emoji": "🎭",
        "description": "Général, partage de profil, art, musique, memes.",
        "categories": ("Communauté",),
    },
    "vocal": {
        "label": "🔊 Vocal",
        "role": "🔊 Vocal",
        "emoji": "🎧",
        "description": "Les salons vocaux : chill, gaming, nuit blanche.",
        "categories": ("Vocal",),
    },
}

# ── Emojis custom à uploader (nom → dessin texte pour Pillow) ───────────
CUSTOM_EMOJIS = ["sparkle", "pfp_heart", "pfp_star", "pfp_moon"]
