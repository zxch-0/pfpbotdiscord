"""Blueprint complet du serveur : catégories + salons avec leurs permissions.

Chaque salon de galerie est en **lecture seule** pour les membres : ils peuvent
voir et lire, mais écrire est réservé au staff. Les membres proposent leurs
PFP via les forums dédiés, et le staff publie la sélection ici.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

RoleKey = Literal["owner", "admin", "mod", "member", "muted", "bot"]
Kind = Literal["text", "forum", "voice"]


@dataclass(frozen=True)
class ChannelSpec:
    name: str
    kind: Kind = "text"
    topic: str = ""
    # Visibilité : qui peut voir le salon ?
    mode: Literal["public", "staff", "admin"] = "public"
    # Écriture : qui peut écrire ?
    write: Literal["staff", "admin", "everyone", "nobody"] = "staff"
    slowmode: int = 0
    seed_key: str = ""  # identifiant pour les visuels d'exemple
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class CategorySpec:
    name: str
    emoji: str
    color: str
    description: str
    channels: tuple[ChannelSpec, ...] = field(default_factory=tuple)
    mode: Literal["public", "staff", "admin"] = "public"


BLUEPRINT: tuple[CategorySpec, ...] = (
    CategorySpec(
        name="🚪 Accueil",
        emoji="🚪",
        color="#8B5CF6",
        description="Le sas d'entrée : règles, annonces et présentations.",
        mode="public",
        channels=(
            ChannelSpec(
                "📜・règles",
                topic="Lis les règles puis clique sur ✅ pour débloquer le serveur.",
                write="staff",
            ),
            ChannelSpec(
                "📢・annonces",
                topic="Les annonces officielles de PFP Haven. Suis le salon pour ne rien manquer !",
                write="staff",
            ),
            ChannelSpec(
                "🎂・anniv-des-membres",
                topic="Les anniversaires de la communauté — le staff t'annonce ici 🎉",
                write="staff",
                slowmode=0,
            ),
            ChannelSpec(
                "👋・introductions",
                topic="Présente-toi : prénom/pseudo, style de PFP préféré, ce que tu cherches ✦",
                write="everyone",
                slowmode=30,
            ),
            ChannelSpec(
                "🎨・choisis-tes-salons",
                topic="Prends tes rôles de style de PFP et débloque tes catégories.",
                write="staff",
            ),
        ),
    ),
    CategorySpec(
        name="🖼️ Galerie — Anime & Manga",
        emoji="🖼️",
        color="#F472B6",
        description="Icônes manga, anime et illustrations. Lecture seule, publication par le staff.",
        mode="public",
        channels=(
            ChannelSpec(
                "🍥・manga-icônes",
                topic="Icônes de personnages manga : regards intenses, contrastes doux. ✦",
                seed_key="manga",
                tags=("Noir & blanc", "Couleur", "Garçon", "Fille"),
            ),
            ChannelSpec(
                "🌸・anime-doux",
                topic="PFP anime pastel, visages lumineux et palettes tendres.",
                seed_key="anime_soft",
                tags=("Pastel", "Kawaii", "Doux", "Fille"),
            ),
            ChannelSpec(
                "⚔️・anime-sombre",
                topic="Icônes sombres, darksiders et personnages badass 🖤",
                seed_key="anime_dark",
                tags=("Dark", "Edgy", "Couleur", "Garçon"),
            ),
            ChannelSpec(
                "👁️・chibi-moe",
                topic="Petits chibis trop mignons et expressions adorable.",
                seed_key="chibi",
                tags=("Chibi", "Kawaii", "Couleur"),
            ),
            ChannelSpec(
                "🦊・personnages-originaux",
                topic="OCs et personnages originaux : donne vie à ton perso 🦊",
                seed_key="character",
                tags=("OC", "Fantasy", "Sci-fi"),
            ),
        ),
    ),
    CategorySpec(
        name="🎨 Galerie — Aesthetic & Vibes",
        emoji="🎨",
        color="#8B5CF6",
        description="Palettes, ciels, nébuleuses et atmosphères. Pour les âmes contemplatives.",
        mode="public",
        channels=(
            ChannelSpec(
                "🌌・ciels-nébuleuses",
                topic="Ciels étoilés, nébuleuses et galaxies — ton PFP vient de l'espace 🪐",
                seed_key="sky",
                tags=("Galaxie", "Ciel", "Nuit"),
            ),
            ChannelSpec(
                "🌅・paysages",
                topic="Paysages, montagnes et horizons : l'esthétique nature.",
                seed_key="landscape",
                tags=("Nature", "Montagne", "Mer"),
            ),
            ChannelSpec(
                "☕・avril-douceur",
                topic="Coffee shop vibes, fins de journée cosy et lumière chaude ☕",
                seed_key="cozy",
                tags=("Chaleureux", "Cosy", "Café"),
            ),
            ChannelSpec(
                "🌊・gradients-ondelettes",
                topic="Dégradés, ondes et formes abstraites pour une PFP épurée.",
                seed_key="gradient",
                tags=("Gradient", "Minimal", "Abstrait"),
            ),
            ChannelSpec(
                "🌙・vintage-moody",
                topic="Grain, films argentiques et nostalgie — les PFP d'époque.",
                seed_key="vintage",
                tags=("Vintage", "Grain", "Rétro"),
            ),
            ChannelSpec(
                "🎧・techwear-gamer",
                topic="Techwear, gaming et street style futuriste 🎮",
                seed_key="techwear",
                tags=("Techwear", "Gaming", "Street"),
            ),
        ),
    ),
    CategorySpec(
        name="🌈 Galerie — Couleurs",
        emoji="🌈",
        color="#22D3EE",
        description="Une PFP par couleur. Fais ton arc-en-ciel personnel.",
        mode="public",
        channels=(
            ChannelSpec(
                "❤️・rouge-carmin",
                topic="Rouge, bordeaux et carmin — la couleur de la passion.",
                seed_key="red",
            ),
            ChannelSpec(
                "🧡・orange-coucher-de-soleil",
                topic="Orange brûlé, abricot et couchers de soleil.",
                seed_key="orange",
            ),
            ChannelSpec(
                "💛・or-et-lumière",
                topic="Or, miel et lumière dorée — éclat garanti.",
                seed_key="yellow",
            ),
            ChannelSpec(
                "💚・vert-menthe",
                topic="Menthe, forêt et lime — frais comme la rosée.",
                seed_key="green",
            ),
            ChannelSpec(
                "💙・bleu-océan",
                topic="Bleu océan, cobalt et glace.",
                seed_key="blue",
            ),
            ChannelSpec(
                "💜・violet-mystique",
                topic="Violet, améthyste et magie — la couleur signature de PFP Haven.",
                seed_key="purple",
            ),
            ChannelSpec(
                "🖤・monochrome-encre",
                topic="Noir, blanc, gris : l'élégance absolue.",
                seed_key="monochrome",
            ),
        ),
    ),
    CategorySpec(
        name="✨ Galerie — Thèmes du moment",
        emoji="✨",
        color="#FBBF24",
        description="Les thèmes qui tournent : saisons, événements et tendances.",
        mode="public",
        channels=(
            ChannelSpec(
                "🎃・halloween",
                topic="Frissons, citrouilles et créatures d'octobre 🎃",
                seed_key="halloween",
            ),
            ChannelSpec(
                "🎄・hiver-noël",
                topic="Neige, guirlandes et chaleur d'hiver ❄️",
                seed_key="winter",
            ),
            ChannelSpec(
                "🌸・printemps-hanami",
                topic="Cerisiers, fleurs et renouveau 🌸",
                seed_key="spring",
            ),
            ChannelSpec(
                "☀️・été-sunset",
                topic="Soleil, plage et néons d'été ☀️",
                seed_key="summer",
            ),
            ChannelSpec(
                "🎮・gaming-esport",
                topic="Avatars de jeux vidéo, logos d'équipe et esport.",
                seed_key="esport",
            ),
            ChannelSpec(
                "🐾・animo-cuteness",
                topic="Chats, chiens, renards et petites bêtes adorables 🐾",
                seed_key="animals",
            ),
        ),
    ),
    CategorySpec(
        name="💎 Atelier & Collection",
        emoji="💎",
        color="#34D399",
        description="Le cœur vivant du serveur : propose, note, collectionne.",
        mode="public",
        channels=(
            ChannelSpec(
                "📥・suggestions-pfp",
                kind="forum",
                topic="Propose une PFP : un message = une image, détaille le style en légende.",
                write="everyone",
                tags=("À valider", "Validée", "Refusée", "Coup de cœur"),
            ),
            ChannelSpec(
                "🌟・vitrine-pfp",
                topic="Les PFP validées de la communauté, mises en avant par le staff.",
                write="staff",
                slowmode=0,
            ),
            ChannelSpec(
                "🎁・drop-du-jour",
                topic="La PFP du jour tombe ici chaque matin à 10h ✦",
                write="staff",
            ),
            ChannelSpec(
                "🧩・atelier-avatar",
                kind="forum",
                topic="Besoin d'aide pour choisir/accorder ta PFP ? Un topic par demande.",
                write="everyone",
                tags=("Accord couleur", "Style", "Avis", "Résolu"),
            ),
            ChannelSpec(
                "🗳️・sondages",
                topic="Élis la PFP de la semaine et vote pour les prochains thèmes.",
                write="staff",
            ),
        ),
    ),
    CategorySpec(
        name="💬 Communauté",
        emoji="💬",
        color="#A78BFA",
        description="On papote, on partage, on s'entraide.",
        mode="public",
        channels=(
            ChannelSpec(
                "💬・général",
                topic="Discussion générale. Pas de drama, que des vibes ✦",
                write="everyone",
                slowmode=5,
            ),
            ChannelSpec(
                "📸・partage-ton-profil",
                topic="Montre ton profil Discord, ta bannière et ta déco.",
                write="everyone",
                slowmode=30,
            ),
            ChannelSpec(
                "🎨・art-corner",
                topic="Dessins, edits et créations de la communauté.",
                write="everyone",
                slowmode=15,
            ),
            ChannelSpec(
                "🎵・musique",
                topic="Partage tes sons du moment et tes playlists.",
                write="everyone",
                slowmode=15,
            ),
            ChannelSpec(
                "❓・aide",
                topic="Une question sur Discord, une PFP, le serveur ? On t'aide ici.",
                kind="forum",
                write="everyone",
                tags=("Discord", "PFP", "Serveur", "Résolu"),
            ),
            ChannelSpec(
                "🤖・pfp-bot",
                topic="Les commandes du bot (préfixe `!`, comme `!help`).",
                write="everyone",
                slowmode=3,
            ),
            ChannelSpec(
                "😂・memes",
                topic="Le flood de memes de qualité douteuse.",
                write="everyone",
                slowmode=20,
            ),
        ),
    ),
    CategorySpec(
        name="🔊 Vocal",
        emoji="🔊",
        color="#22D3EE",
        description="Salons vocaux à thème pour traîner ensemble.",
        mode="public",
        channels=(
            ChannelSpec("💬・salon-vocal", kind="voice"),
            ChannelSpec("🎧・chill-lounge", kind="voice"),
            ChannelSpec("🎮・gaming", kind="voice"),
            ChannelSpec("🎨・atelier-voix", kind="voice"),
            ChannelSpec("🌙・nuit-blanche", kind="voice"),
        ),
    ),
    CategorySpec(
        name="🛡️ Staff",
        emoji="🛡️",
        color="#EF4444",
        description="Espace réservé à l'équipe de modération.",
        mode="staff",
        channels=(
            ChannelSpec(
                "🧠・quartier-général",
                topic="Coordination du staff : idées, plannings, décisions.",
                write="staff",
            ),
            ChannelSpec(
                "📋・file-de-validation",
                topic="Les propositions de PFP en attente de validation.",
                write="staff",
            ),
            ChannelSpec(
                "⚙・logs-bot",
                topic="Journal automatique des actions du bot.",
                write="staff",
            ),
            ChannelSpec("🛠️・sanctions", topic="Historique des avertissements et sanctions.", write="staff"),
        ),
    ),
    CategorySpec(
        name="🗄️ Archives",
        emoji="🗄️",
        color="#64748B",
        description="Les galeries des anciens événements.",
        mode="public",
        channels=(
            ChannelSpec("📦・anciens-thèmes", topic="Thèmes retirés — toujours de bonnes idées.", write="nobody"),
            ChannelSpec("🏆・concours-passés", topic="Les gagnants des concours PFP précédents.", write="nobody"),
        ),
    ),
)

# Les salons "bouclés" : ni lecture ni écriture pour les membres.
ARCHIVED_KEYS = {"anciens-thèmes", "concours-passés"}

# ── Rôles de style (self-assignables via les menus) ──────────────────────
STYLE_ROLES: dict[str, list[str]] = {
    "🎨 Styles de PFP": [
        "🌸 Anime",
        "🖤 Dark",
        "☁️ Pastel",
        "🔮 Aesthetic",
        "🌌 Galaxy",
        "💼 Minimal",
        "🎮 Gaming",
        "🌈 Colors",
    ],
    "🎯 Centres d'intérêt": [
        "🎧 Musique",
        "📚 Lecture",
        "🎬 Ciné & séries",
        "🕹️ Jeux vidéo",
        "✏️ Dessin",
        "💻 Dev",
        "🐾 Animaux",
        "🌙 Noctambule",
    ],
    "📣 Notifications": ["🔔 Annonces", "🎁 Drop du jour", "🗳️ Sondages", "🎉 Événements"],
}
