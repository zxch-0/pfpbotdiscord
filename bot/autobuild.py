"""Installation automatique du build au démarrage et à l'arrivée du bot.

Aucune commande n'est nécessaire : dès que le bot est prêt, chaque serveur
sans build reçoit le preset du design ``.ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘`` (structure
d'accueil, communauté, vocaux et staff — jamais les salons PFP).

Le suivi est mémorisé en base (``meta``) : une seule installation par
serveur, et une suppression manuelle ne fait pas tout réapparaître au
redémarrage.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

import discord

from . import preset
from .blueprint import BuildError, save_build
from .builder import BlueprintBuilder

log = logging.getLogger("pfp.autobuild")
_locks: dict[int, asyncio.Lock] = {}


def _lock_for(guild_id: int) -> asyncio.Lock:
    lock = _locks.get(guild_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[guild_id] = lock
    return lock


def can_manage(guild: discord.Guild) -> bool:
    """Le bot a-t-il les permissions minimales pour construire le serveur ?"""
    me = guild.me
    return bool(me and me.guild_permissions.manage_channels and me.guild_permissions.manage_roles)


def is_enabled(db, guild_id: int) -> bool:  # noqa: ANN001 — Database
    """Le build automatique n'est désactivé que par un choix explicite."""
    return db.get_meta(preset.auto_build_key(guild_id), "1") != "0"


def set_enabled(db, guild_id: int, enabled: bool) -> None:  # noqa: ANN001 — Database
    db.set_meta(preset.auto_build_key(guild_id), "1" if enabled else "0")


def mark_done(db, guild_id: int) -> None:  # noqa: ANN001 — Database
    db.set_meta(preset.auto_build_key(guild_id), "done")


def should_install(db, guild_id: int) -> bool:  # noqa: ANN001 — Database
    """Vrai si le serveur n'a jamais reçu le build automatique."""
    if db.get_build(guild_id):
        return False
    return db.get_meta(preset.auto_build_key(guild_id), "1") == "1"


async def install(bot, guild: discord.Guild, *, force: bool = False) -> bool:  # noqa: ANN001 — PfpBot
    """Installe le preset sur ``guild``. Retourne True si le build a été créé."""
    if not force and (not is_enabled(bot.db, guild.id) or not should_install(bot.db, guild.id)):
        return False
    if not can_manage(guild):
        log.warning(
            "Build automatique ignoré sur %s : permissions « Gérer les salons » et"
            " « Gérer les rôles » requises.",
            guild.name,
        )
        return False
    async with _lock_for(guild.id):
        if not force and not should_install(bot.db, guild.id):
            return False
        return await _install_locked(bot, guild)


async def _install_locked(bot, guild: discord.Guild) -> bool:  # noqa: ANN001 — PfpBot
    log.info("Build automatique du serveur %s (%s)", guild.name, guild.id)
    previous = bot.db.get_build(guild.id)
    try:
        save_build(bot.db, guild.id, preset.build_preset())
        builder = BlueprintBuilder(bot)
        report = await builder.run(guild, prune=False)
        bot.builder = builder
        mark_done(bot.db, guild.id)
        log.info("Build automatique terminé pour %s : %s", guild.name, report.summary())
        for warning in report.warnings[:5]:
            log.warning("Build automatique %s : %s", guild.name, warning)
        for err in report.errors[:5]:
            log.error("Build automatique %s : %s", guild.name, err)
        return True
    except (BuildError, discord.HTTPException):
        log.exception("Build automatique impossible sur %s", guild.name)
        # Restaure l'état précédent : une nouvelle tentative sera possible au
        # prochain démarrage ou à la prochaine invitation du bot.
        if previous is None:
            bot.db.delete_build(guild.id)
        else:
            bot.db.set_build(guild.id, previous)
        return False


async def install_missing(bot) -> int:  # noqa: ANN001 — PfpBot
    """Rattrape les serveurs déjà présents au démarrage. Retourne le nombre installé."""
    count = 0
    for guild in list(bot.guilds):
        if not should_install(bot.db, guild.id) or not is_enabled(bot.db, guild.id):
            continue
        if await install(bot, guild):
            count += 1
        await asyncio.sleep(0.5)
    return count


async def install_when_ready(bot, guild_id: int, *, attempts: int = 6) -> bool:  # noqa: ANN001 — PfpBot
    """Attend que le serveur soit dans le cache puis installe le build."""
    for attempt in range(attempts):
        guild = bot.get_guild(guild_id)
        if guild is not None:
            return await install(bot, guild)
        await asyncio.sleep(5 * (attempt + 1))
    return False


def install_task(bot, guild: discord.Guild) -> Optional[asyncio.Task]:  # noqa: ANN001 — PfpBot
    """Planifie l'installation sans bloquer l'événement Discord."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:  # pragma: no cover — hors boucle asyncio
        return None
    return loop.create_task(install_when_ready(bot, guild.id))


__all__ = [
    "can_manage",
    "install",
    "install_missing",
    "install_task",
    "install_when_ready",
    "is_enabled",
    "mark_done",
    "set_enabled",
    "should_install",
]