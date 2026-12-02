"""Point d'entrée du bot (blueprint « PFP Haven »).

Démarre :
  • un petit serveur HTTP pour le health check Render (`/` et `/health`) ;
  • le client Discord, qui charge les cogs et enregistre les commandes slash ;
  • le keep-alive anti-veille du plan gratuit (si SELF_PING_URL est défini).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from html import escape as html_escape
from pathlib import Path

import aiohttp
import discord
from aiohttp import web
from discord import app_commands
from discord.ext import commands

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import autobuild  # noqa: E402
from bot.builder import BlueprintBuilder  # noqa: E402
from bot.config import CONFIG  # noqa: E402
from bot.database import Database  # noqa: E402
from bot.ui import embed  # noqa: E402

LOG_FORMAT = "%(asctime)s │ %(levelname)-7s │ %(name)-14s │ %(message)s"
logging.basicConfig(level=getattr(logging, CONFIG.log_level, logging.INFO), format=LOG_FORMAT, datefmt="%H:%M:%S")
logging.getLogger("discord.http").setLevel(logging.WARNING)
logging.getLogger("discord.gateway").setLevel(logging.WARNING)
log = logging.getLogger("pfp")


# ─────────────────────────────────────────────────────────────────────────
#  Serveur web (health check Render)
# ─────────────────────────────────────────────────────────────────────────
class HealthServer:
    def __init__(self, bot: "PfpBot") -> None:
        self.bot = bot
        self.runner: web.AppRunner | None = None

    async def start(self) -> None:
        app = web.Application()
        app.add_routes(
            [
                web.get("/", self.index),
                web.get("/health", self.health),
                web.get("/stats", self.stats),
                web.get("/invite", self.invite),
            ]
        )
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "0.0.0.0", CONFIG.port)
        await site.start()
        log.info("Serveur de santé sur http://0.0.0.0:%s", CONFIG.port)

    async def stop(self) -> None:
        if self.runner:
            await self.runner.cleanup()

    async def index(self, request: web.Request) -> web.Response:
        html = HEALTH_HTML.replace("{{STATUS}}", "en ligne" if self.bot.is_ready() else "démarrage").replace(
            "{{BRAND}}", html_escape(self.bot.brand)
        )
        return web.Response(text=html, content_type="text/html")

    async def health(self, request: web.Request) -> web.Response:
        return web.json_response(
            {
                "status": "ok" if self.bot.is_ready() else "starting",
                "latency_ms": round(self.bot.latency * 1000) if self.bot.is_ready() else None,
                "guilds": len(self.bot.guilds),
                "users": sum(g.member_count or 0 for g in self.bot.guilds),
                "uptime_s": int((discord.utils.utcnow() - self.bot.start_time).total_seconds()),
            }
        )

    async def stats(self, request: web.Request) -> web.Response:
        return web.json_response(
            [
                {"name": g.name, "id": g.id, "members": g.member_count, "icon": str(g.icon.url) if g.icon else None}
                for g in self.bot.guilds
            ]
        )

    async def invite(self, request: web.Request) -> web.Response:
        raise web.HTTPFound(self.bot.invite_url())



HEALTH_HTML = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{BRAND}} · bot</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; display: grid; place-items: center;
    font-family: "Segoe UI", system-ui, sans-serif; color: #f8fafc;
    background: radial-gradient(circle at 20% 10%, #3b1d6e 0%, #14121f 55%, #0b0a12 100%);
  }
  .card {
    width: min(560px, 92vw); padding: 36px 32px; border-radius: 24px;
    background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.1);
    backdrop-filter: blur(14px); box-shadow: 0 30px 80px rgba(0,0,0,.45);
  }
  h1 { font-size: 2rem; margin: 0 0 6px; letter-spacing: -.02em; }
  .sub { color: #c4b5fd; margin: 0 0 24px; font-size: .95rem; }
  .status { display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px;
    border-radius: 999px; background: rgba(52,211,153,.14); color: #6ee7b7; font-weight: 600; font-size: .9rem; }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: #34d399; box-shadow: 0 0 12px #34d399; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 24px; }
  .tile { padding: 14px 16px; border-radius: 14px; background: rgba(255,255,255,.05); }
  .tile b { display: block; font-size: 1.4rem; }
  .tile span { color: #94a3b8; font-size: .8rem; }
  a.btn { display: inline-block; margin-top: 24px; padding: 12px 20px; border-radius: 12px;
    background: linear-gradient(90deg, #8b5cf6, #f472b6); color: #fff; text-decoration: none; font-weight: 600; }
  footer { margin-top: 22px; color: #64748b; font-size: .78rem; }
</style></head>
<body><div class="card">
  <h1>✦ {{BRAND}}</h1>
  <p class="sub">Galerie communautaire de photos de profil</p>
  <div class="status"><span class="dot"></span>{{STATUS}}</div>
  <div class="grid">
    <div class="tile"><b id="guilds">—</b><span>serveurs</span></div>
    <div class="tile"><b id="users">—</b><span>membres</span></div>
    <div class="tile"><b id="latency">—</b><span>latence</span></div>
    <div class="tile"><b id="uptime">—</b><span>en ligne</span></div>
  </div>
  <a class="btn" href="/invite">Inviter le bot</a>
  <footer>Bot open source · déployé sur Render · données stockées dans <code>data/</code></footer>
</div>
<script>
  async function refresh(){
    try {
      const r = await fetch('/health'); const d = await r.json();
      guilds.textContent = d.guilds; users.textContent = d.users;
      latency.textContent = d.latency_ms ? d.latency_ms + ' ms' : '—';
      const m = Math.floor(d.uptime_s / 60);
      uptime.textContent = m > 60 ? Math.floor(m/60) + ' h' : m + ' min';
    } catch(e) {}
  }
  refresh(); setInterval(refresh, 15000);
</script>
</body></html>"""


# ─────────────────────────────────────────────────────────────────────────
#  Client
# ─────────────────────────────────────────────────────────────────────────
class PfpBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.guilds = True
        intents.reactions = True
        intents.emojis_and_stickers = True
        intents.voice_states = True
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            case_insensitive=True,
            strip_after_prefix=True,
            activity=(
                discord.Activity(type=discord.ActivityType.watching, name=CONFIG.presence)
                if CONFIG.presence
                else None
            ),
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )
        self.config = CONFIG
        self.brand = CONFIG.brand
        self.db = Database(CONFIG.db_path)
        self.session: aiohttp.ClientSession | None = None
        self.builder = BlueprintBuilder(self)
        self.health = HealthServer(self)
        self.start_time = discord.utils.utcnow()
        self.synced = False
        self.tree.on_error = self.on_app_command_error
        self._views: dict[str, discord.ui.View] = {}
        self._custom_views_ready = False
        self._autobuild_done = False

    # ── cycle de vie ─────────────────────────────────────────────────────
    async def setup_hook(self) -> None:
        self.session = aiohttp.ClientSession()
        self.add_check(self._global_check)

        for cog in ("build", "gallery", "social", "admin", "help"):
            try:
                await self.load_extension(f"bot.cogs.{cog}")
                log.info("Cog chargé : %s", cog)
            except Exception:
                log.exception("Impossible de charger le cog %s", cog)

        self.register_persistent_views()

        if CONFIG.guild_id:
            try:
                guild = discord.Object(id=CONFIG.guild_id)
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                log.info("Commandes slash synchronisées sur le serveur %s : %s", CONFIG.guild_id, len(synced))
                self.synced = True
            except Exception:
                log.exception("Synchronisation des commandes slash impossible")
        if not self.synced:
            try:
                synced = await self.tree.sync()
                log.info("Commandes slash synchronisées globalement : %s", len(synced))
            except Exception:
                log.exception("Synchronisation globale impossible")

        if CONFIG.self_ping_url:
            self.loop.create_task(self._keep_alive())

    async def on_ready(self) -> None:
        log.info("Connecté en tant que %s (%s)", self.user, self.user.id if self.user else "?")
        log.info("Serveurs : %s · Membres : %s", len(self.guilds), sum(g.member_count or 0 for g in self.guilds))
        if CONFIG.guild_id:
            guild = self.get_guild(CONFIG.guild_id)
            if guild and guild.get_member(self.user.id) is None:
                log.warning("Le bot n'est pas (encore) visible sur le serveur %s", CONFIG.guild_id)
        self.register_custom_views()
        if CONFIG.presence:
            await self.change_presence(
                activity=discord.Activity(type=discord.ActivityType.watching, name=CONFIG.presence)
            )
        if not self._autobuild_done:
            self._autobuild_done = True
            self.loop.create_task(self._auto_build_startup())

    async def _auto_build_startup(self) -> None:
        """Build automatique des serveurs sans configuration (aucune commande)."""
        await self.wait_until_ready()
        try:
            count = await autobuild.install_missing(self)
            if count:
                log.info("Build automatique installé sur %s serveur(s).", count)
        except Exception:
            log.exception("Build automatique au démarrage impossible")

    async def on_guild_join(self, guild: discord.Guild) -> None:
        """Le bot construit le serveur dès qu'il est invité."""
        log.info("Nouveau serveur : %s (%s) — build automatique", guild.name, guild.id)
        autobuild.install_task(self, guild)

    async def close(self) -> None:
        try:
            await self.health.stop()
        finally:
            if self.session:
                await self.session.close()
            await super().close()

    async def on_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            msg = "🔒 Tu n'as pas les permissions pour cette commande."
        elif isinstance(error, app_commands.BotMissingPermissions):
            msg = "🔒 Il me manque des permissions (Administrateur recommandé)."
        else:
            log.exception("Erreur slash command", exc_info=error)
            msg = "💥 Une erreur est survenue. Les détails sont dans les logs."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed("⚠️", msg, color="#EF4444"), ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed("⚠️", msg, color="#EF4444"), ephemeral=True)
        except discord.HTTPException:
            pass

    # ── filtres ──────────────────────────────────────────────────────────
    async def _global_check(self, ctx: commands.Context) -> bool:
        if ctx.guild is None and not ctx.author.bot:
            # Commandes utilisables en MP pour la galerie, mais pas l'admin.
            if ctx.command and ctx.command.qualified_name.split()[0] in (
                "build", "settings", "setlog", "setdrop", "setgallery", "setsubmit",
                "reset", "export", "purge", "warn", "warnings", "mute", "unmute",
                "import", "delasset", "post",
            ):
                raise commands.CheckFailure("Cette commande doit être utilisée dans un serveur.")
        return True

    # ── vues persistantes ────────────────────────────────────────────────
    def register_persistent_views(self) -> None:
        from bot.ui import RulesView, SaveView

        rules = RulesView()
        self.add_view(rules)
        self._views["rules"] = rules
        save = SaveView()
        self.add_view(save)
        self._views["save"] = save

    def register_custom_views(self) -> None:
        """Ré-enregistre menus de rôles et boutons du build après un redémarrage."""
        if self._custom_views_ready:
            return
        self._custom_views_ready = True
        from bot.blueprint import load_build
        from bot.builder import build_button_id
        from bot.ui import BuildButtonView, RolesView

        for guild in self.guilds:
            try:
                spec = load_build(self.db, guild.id)
            except Exception:
                continue
            if spec is None:
                continue
            for message in spec.messages:
                if not message.button:
                    continue
                self.add_view(
                    BuildButtonView(
                        message.button,
                        build_button_id(guild.id, message.key),
                        message.button_label,
                        message.button_emoji,
                    )
                )
            for menu in spec.role_menus:
                roles = []
                for ref in menu.roles:
                    role = None
                    if ref.isdigit():
                        role = guild.get_role(int(ref))
                    if role is None:
                        role = discord.utils.get(guild.roles, name=ref)
                    if role:
                        roles.append(role)
                if not roles:
                    continue
                view = RolesView(
                    {menu.title: [r.name for r in roles]},
                    {r.name: r for r in roles},
                    guild.id,
                )
                self.add_view(view)

    # ── utilitaires publics ──────────────────────────────────────────────
    def invite_url(self, permissions: int = 8) -> str:
        if not self.user:
            return "https://discord.com/oauth2/authorize"
        return discord.utils.oauth_url(self.user.id, permissions=discord.Permissions(permissions))

    def gallery_channel_for(self, guild: discord.Guild, key: str):
        return self.builder.gallery_channel_for(guild, key)

    def log_channel_id(self, guild: discord.Guild) -> int | None:
        row = self.db.get_guild(guild.id)
        if row and row["log_channel"]:
            return int(row["log_channel"])
        if CONFIG.log_channel_id:
            return CONFIG.log_channel_id
        return None

    async def send_log(self, guild: discord.Guild, emb: discord.Embed) -> None:
        cid = self.log_channel_id(guild)
        if not cid:
            return
        channel = guild.get_channel(cid)
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.send(embed=emb)
            except discord.HTTPException:
                pass

    # ── help ─────────────────────────────────────────────────────────────
    async def on_message(self, message: discord.Message) -> None:  # noqa: D401
        if message.author.bot or not message.guild:
            return
        await self.process_commands(message)

    # ── erreurs ──────────────────────────────────────────────────────────
    async def on_command_error(self, ctx: commands.Context, exception: Exception) -> None:
        if isinstance(exception, commands.CommandNotFound):
            return
        if isinstance(exception, commands.MissingPermissions):
            await ctx.reply(
                embed=embed("🔒 Accès refusé", "Tu n'as pas les permissions nécessaires pour cette commande.", color="#EF4444"),
                mention_author=False,
            )
            return
        if isinstance(exception, commands.BotMissingPermissions):
            await ctx.reply(
                embed=embed(
                    "🔒 Permission manquante",
                    f"Il me manque : **{', '.join(exception.missing_permissions)}**.\n"
                    "Donne-moi la permission « Administrateur » pour éviter ce souci.",
                    color="#EF4444",
                ),
                mention_author=False,
            )
            return
        if isinstance(exception, commands.CommandOnCooldown):
            await ctx.reply(
                embed=embed("⏳ Doucement", f"Réessaie dans **{exception.retry_after:.1f}s**.", color="#FBBF24"),
                mention_author=False,
            )
            return
        if isinstance(exception, commands.MissingRequiredArgument):
            await ctx.reply(
                embed=embed("❓ Argument manquant", f"Il manque : **{exception.param.display_name}**.\n`!help` pour voir l'usage.", color="#FBBF24"),
                mention_author=False,
            )
            return
        if isinstance(exception, commands.CheckFailure):
            await ctx.reply(embed=embed("⚠️ Condition non remplie", str(exception) or "Cette commande n'est pas disponible ici.", color="#FBBF24"), mention_author=False)
            return
        log.exception("Erreur commande %s", ctx.command, exc_info=exception)
        await ctx.reply(
            embed=embed(
                "💥 Erreur interne",
                "Une erreur inattendue est survenue. Les détails sont dans les logs du bot.",
                color="#EF4444",
            ),
            mention_author=False,
        )

    # ── keep-alive ───────────────────────────────────────────────────────
    async def _keep_alive(self) -> None:
        await self.wait_until_ready()
        url = CONFIG.self_ping_url.rstrip("/") + "/health"
        log.info("Keep-alive actif : %s toutes les 10 min", url)
        while not self.is_closed():
            try:
                if self.session:
                    async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                        if resp.status >= 400:
                            log.debug("Keep-alive : statut %s", resp.status)
            except Exception as exc:  # pragma: no cover
                log.debug("Keep-alive échoué : %s", exc)
            await asyncio.sleep(600)


async def main() -> None:
    if not CONFIG.has_token:
        log.error("DISCORD_TOKEN manquant. Copie .env.example en .env et renseigne le token.")
        log.error("Astuce Render : ajoute DISCORD_TOKEN dans les variables d'environnement du service.")
        raise SystemExit(1)

    bot = PfpBot()
    if os.getenv("DEV_DASHBOARD_ONLY", "").strip() in ("1", "true", "oui"):
        # Mode développement : uniquement le tableau de bord (aucune connexion Discord).
        await bot.health.start()
        log.info("Mode DEV_DASHBOARD_ONLY : tableau de bord seul, Ctrl+C pour quitter.")
        while True:
            await asyncio.sleep(3600)

    # Le serveur de santé démarre AVANT la connexion Discord : Render peut
    # valider le health check même si Discord met du temps à répondre.
    await bot.health.start()
    try:
        await bot.start(CONFIG.token)
    except KeyboardInterrupt:
        pass
    except discord.LoginFailure:
        log.error("Token Discord invalide ou révoqué. Génère-en un nouveau dans le portail développeur.")
    except discord.PrivilegedIntentsRequired:
        log.error("Intents privilégiés désactivés : active « Server Members » et « Message Content ».")
    except aiohttp.ClientError as exc:
        log.error("Connexion à Discord impossible (%s). Nouvelle tentative au prochain redéploiement.", exc)
    except Exception:
        log.exception("Arrêt inattendu du bot")
    finally:
        if not bot.is_closed():
            await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
