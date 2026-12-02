"""Constantes visuelles partagées : palette et séparateurs.

Aucun nom de salon, de rôle, de catégorie ni aucun texte n'est imposé : tout le
build est défini par l'utilisateur via les commandes `!build ...`
(voir `bot/build_editor.py` et `bot/cogs/build.py`).
"""

from __future__ import annotations

# ── Identité ─────────────────────────────────────────────────────────────
# Nom affiché quand aucun serveur n'est connu (page de santé, logs). Surchargé
# par SERVER_NAME, puis par le nom réel du serveur Discord dès la connexion.
BRAND_NAME = ""

# ── Palette (inspirée néon / nuit violette) ──────────────────────────────
INK = "#0B0A12"          # fond très sombre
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

# Couleurs par défaut des embeds.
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