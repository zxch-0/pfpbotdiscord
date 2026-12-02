"""Suppression massive des salons d'un serveur (commande `!wipe`).

Rien n'est automatique : la commande exige le nom exact du serveur en
confirmation. Ce module ne contient que la logique de planification (pure,
testable sans client Discord) ; les appels à l'API sont faits par la commande.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

import discord

# Libellés lisibles par type de salon : (singulier, pluriel).
TYPE_LABELS = {
    discord.ChannelType.text: ("salon texte", "salons texte"),
    discord.ChannelType.voice: ("salon vocal", "salons vocaux"),
    discord.ChannelType.forum: ("forum", "forums"),
    discord.ChannelType.stage_voice: ("conférence", "conférences"),
    discord.ChannelType.category: ("catégorie", "catégories"),
    discord.ChannelType.news: ("salon d'annonces", "salons d'annonces"),
    discord.ChannelType.media: ("salon médias", "salons médias"),
}

_FALLBACK_LABEL = ("autre salon", "autres salons")


def is_category(channel: Any) -> bool:
    """Vrai si `channel` est une catégorie (sans dépendre d'une instance réelle)."""
    if isinstance(channel, discord.CategoryChannel):
        return True
    return getattr(channel, "type", None) == discord.ChannelType.category


def plan_deletions(channels: Iterable[Any], keep_ids: Iterable[int] = ()) -> list[Any]:
    """Salons à supprimer, **catégories en dernier** (leurs enfants partent avant)."""
    keep = {int(value) for value in keep_ids}
    targets = [channel for channel in channels if int(channel.id) not in keep]
    return [c for c in targets if not is_category(c)] + [c for c in targets if is_category(c)]


def count_by_type(channels: Iterable[Any]) -> Counter[tuple[str, str]]:
    """Compte les salons par type, avec son libellé (singulier, pluriel)."""
    counter: Counter[tuple[str, str]] = Counter()
    for channel in channels:
        counter[TYPE_LABELS.get(getattr(channel, "type", None), _FALLBACK_LABEL)] += 1
    return counter


def summary(channels: Iterable[Any]) -> str:
    """Résumé « 3 salons texte · 1 catégorie » (vide si aucun salon)."""
    counter = count_by_type(channels)
    parts = []
    for (singular, plural), count in counter.most_common():
        parts.append(f"**{count}** {singular if count == 1 else plural}")
    return " · ".join(parts)
