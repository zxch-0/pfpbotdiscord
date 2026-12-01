![زاك (pfps)](docs/banner.png)

<div align="center">

# ✦ زاك (pfps)

**Un bot Discord qui construit un serveur entier dédié aux photos de profil.**
Galerie décorée, salons en lecture seule, menus de rôles, drops quotidiens, collections personnelles.

`Python 3.11` · `discord.py 2.x` · `Pillow` · `SQLite` · `Render Blueprint`

</div>

---

## Sommaire

- [Ce que fait le bot](#-ce-que-fait-le-bot)
- [Aperçu](#-aperçu)
- [Déploiement en 5 minutes](#-déploiement-en-5-minutes)
  - [1. Créer l'application Discord](#1-créer-lapplication-discord)
  - [2. Déployer sur Render](#2-déployer-sur-render)
  - [3. Construire le serveur](#3-construire-le-serveur)
- [Utilisation locale](#-utilisation-locale)
- [Structure du serveur créé](#-structure-du-serveur-créé)
- [Commandes](#-commandes)
- [Configuration](#-configuration)
- [Fonctionnement (architecture)](#-fonctionnement-architecture)
- [Personnalisation](#-personnalisation)
- [Tests](#-tests)
- [FAQ](#-faq)
- [Licence](#-licence)

---

## ✨ Ce que fait le bot

| | |
|---|---|
| 🏗️ **Blueprint complet** | `!build` crée **10 catégories, 52 salons, les rôles, les permissions, l'icône et la bannière** en une commande. Idempotent : `!repair` complète sans jamais dupliquer. |
| 🖼️ **Galeries en lecture seule** | 26 salons de galerie (manga, anime, aesthetic, couleurs, saisons, gaming…) où **les membres peuvent lire mais pas écrire** : seuls les admins/staff publient. |
| 🎨 **Décoration générée** | Icône, bannière, emojis custom, visuels d'exemple et messages d'accueil dessinés par le bot (Pillow) — aucun asset à fournir. |
| 🎁 **Drops quotidiens** | Un « drop du jour » automatique chaque matin à 10 h, et à la demande avec `!drop`. |
| 💎 **Collections** | Chaque membre sauvegarde ses PFP préférées (`!save`, bouton sous chaque visuel), les retrouve (`!collection`) et génère un mood board (`!showcase`). |
| 🪪 **Cartes générées** | Carte de bienvenue, carte de profil, cadre d'avatar, collage de galerie, affiche de drop — tout est rendu à la volée. |
| 🎭 **Menus de rôles** | 20 rôles self-assignables (styles de PFP, centres d'intérêt, notifications) via menus déroulants. |
| 📥 **Workflow de validation** | Les membres proposent une PFP (`!submit`), le staff valide (`!pending`, `!approve`, `!reject`) et la communauté vote (`!vote`). |
| 🛡️ **Modération** | Avertissements persistants, mute/unmute, purge, lock, AutoMod (anti-invite, anti-spam, filtre de langage), logs automatiques. |
| 🎂 **Anniversaires** | `/birthday 24/12` → annonce automatique le jour J. |
| 🌐 **Prêt pour Render** | `render.yaml` (Blueprint), health check `/health`, keep-alive anti-veille, disque persistant pour la base SQLite. |

---

## 📸 Aperçu

| Carte de bienvenue | Carte de profil |
|:---:|:---:|
| ![welcome](docs/welcome.png) | ![profile](docs/profile.png) |

| Drop du jour | Cadres d'avatar |
|:---:|:---:|
| ![drop](docs/drop.png) | ![frames](docs/frames.png) |

| Planche de galerie (visuels générés) |
|:---:|
| ![gallery](docs/gallery.png) |

---

## 🚀 Déploiement en 5 minutes

### 1. Créer l'application Discord

1. Va sur le [portail développeur Discord](https://discord.com/developers/applications) → **New Application**.
2. Onglet **Bot** → **Reset Token** → copie le token (garde-le secret).
3. Toujours dans **Bot**, active les *Privileged Gateway Intents* :
   - ✅ **Server Members Intent**
   - ✅ **Message Content Intent** *(nécessaire au préfixe `!`)*

   > Sans ces deux options, le bot démarre mais ne verra pas les messages ni les arrivées.
4. Onglet **OAuth2 → URL Generator** : coche `bot` + `applications.commands`, puis la permission **Administrator**.
5. Ouvre l'URL générée et invite le bot sur **ton** serveur.

### 2. Déployer sur Render

**Option A — Blueprint (recommandé)**

1. Publie ce dépôt sur GitHub.
2. Sur [Render](https://dashboard.render.com) → **New +** → **Blueprint** → sélectionne le dépôt.
3. Render lit `render.yaml` et crée le service `zack-pfps-bot`.
4. Renseigne les variables demandées :
   - `DISCORD_TOKEN` → le token de l'étape 1
   - `GUILD_ID` *(optionnel)* → l'ID de ton serveur (clic droit sur le serveur → *Copier l'identifiant*)
   - `SELF_PING_URL` *(optionnel)* → `https://<nom-du-service>.onrender.com`
5. **Create** → Render build et démarre le bot. Le health check `/health` doit passer au vert.

**Option B — Service manuel**

```text
Type          : Web Service
Runtime       : Python 3
Build Command : pip install -r requirements.txt
Start Command : python main.py
Health Check  : /health
```

Ajoute au minimum `DISCORD_TOKEN` dans les *Environment Variables*.
Sur le plan gratuit, renseigne `SELF_PING_URL` avec l'URL publique du service : le bot s'auto-ping toutes les 10 minutes pour rester éveillé.

> 💾 **Persistance** : `render.yaml` monte un disque sur `data/` (base SQLite). Sans disque, les collections survivent aux redémarrages mais pas aux redéploiements.

### 3. Construire le serveur

Dans ton serveur Discord, en tant qu'administrateur :

```text
!build              → aperçu + demande de confirmation
!build confirmer:oui → construit tout le serveur (≈ 2-4 minutes)
```

Pendant la construction : rôles, catégories, salons, permissions, galeries pré-remplies,
messages d'ancrage (règles, menu de rôles, aide), AutoMod et emojis.

Ensuite :

```text
!settings   → vérifier la configuration détectée
!refresh    → republier les messages épinglés après une modification
!repair     → recréer les salons manquants (jamais de doublons)
```

> ⚠️ **Important** : le rôle du bot doit être **au-dessus** de `👑 Owner` dans
> *Paramètres du serveur → Rôles*. Sinon il ne peut pas gérer les salons du staff.

---

## 💻 Utilisation locale

```bash
git clone https://github.com/zxch-0/pfpbotdiscord.git
cd pfpbotdiscord

python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env      # puis renseigne DISCORD_TOKEN
python main.py
```

Le bot expose aussi un tableau de bord sur <http://localhost:8080> (statut, latence, serveurs)
et l'API `/health`, `/stats`, `/invite`, `/banner.png`, `/icon.png`.

Pour ne lancer **que** le tableau de bord (sans connexion Discord) :

```bash
DEV_DASHBOARD_ONLY=1 DISCORD_TOKEN=x PORT=8080 python main.py
```

---

## 🗂️ Structure du serveur créé

```text
🚪 Accueil
   📜・règles              ✅ bouton « J'accepte » → rôle 🌸 Membre
   📢・annonces            staff seul
   🎂・anniv-des-membres
   👋・introductions       membres autorisés (30 s de slowmode)
   🎨・choisis-tes-salons  menus de rôles + panneau « choisis tes salons »

🖼️ Galerie — Anime & Manga         5 salons (manga, anime doux, anime sombre, chibi, OC)
🎨 Galerie — Aesthetic & Vibes     6 salons (nébuleuses, paysages, cosy, gradients, vintage, techwear)
🌈 Galerie — Couleurs              7 salons (rouge → monochrome)
✨ Galerie — Thèmes du moment      6 salons (halloween, hiver, printemps, été, esport, animaux)
💎 Atelier & Collection            forums de propositions + vitrine + drop du jour + sondages
💬 Communauté                      général, partage de profil, art, musique, aide, memos, memes
🔊 Vocal                           5 salons vocaux à thème
🛡️ Staff                           quartier général, file de validation, logs, sanctions
🗄️ Archives                        anciens thèmes et concours (lecture seule verrouillée)
```

**Permissions** : dans tous les salons de galerie, `@everyone` a
`Voir le salon ✅ / Envoyer des messages ❌ / Réagir ✅ / Historique ✅` (pour pouvoir réagir ⭐).
Le staff (`🔧 Modérateur`, `🛡️ Admin`, `👑 Owner`) et le bot peuvent publier.

Chaque salon galerie reçoit un message d'introduction + des visuels d'exemple générés
(`GALLERY_SEED_COUNT=2` par défaut), chacun avec un bouton **« Sauvegarder cette PFP »**.

### 🎛️ « Choisis tes salons »

Les catégories restent **visibles par défaut** : sous le panneau de
`🎨・choisis-tes-salons`, un bouton par catégorie permet de **masquer** celle qu'on ne
veut pas voir dans sa barre latérale (re-cliquer la réaffiche, `✨ Tout afficher`
remet tout à zéro). Aucun contenu n'est supprimé : l'état est porté par un rôle par
catégorie (`🖼️ Anime & Manga`, `🌈 Couleurs`, `🔊 Vocal`…), sans aucune permission
spéciale.

`!build` installe ce panneau. Sur un serveur **déjà construit**, `/buildroles`
(l'équivalent `!buildroles`) crée les rôles et le salon manquants puis republie les
deux panneaux — utile aussi pour réparer des boutons après un changement de rôle :
`/setroles #salon` permet de choisir un autre salon d'accueil.

---

## 🧾 Commandes

Préfixe `!` **et** commandes slash `/` (mêmes commandes, autocomplétion incluse).
`!help` affiche le menu paginé.

### Galerie

| Commande | Description |
|---|---|
| `!pfp [thème]` | Une PFP au hasard (ou d'un thème : `!pfp anime`) |
| `!gallery [thème] [2-9]` | Collage de PFP |
| `!themes` | Liste des 25 thèmes disponibles |
| `!theme <thème>` | Détail d'un thème (salon, nombre de visuels) |
| `!theme random` / `!theme add` / `!theme remove` | Rotation et gestion des thèmes (admin pour add/remove) |
| `!daily` | La PFP du jour, en carte |
| `!drop [thème]` | Publie le drop du jour dans 🎁 (staff) |
| `!stats` | Statistiques de la galerie |

### Collection

| Commande | Description |
|---|---|
| `!save [url]` | Sauvegarde une PFP (en réponse à un message, avec pièce jointe ou lien) |
| `!collection [@membre]` | Affiche la collection |
| `!unsave <id>` | Retire une PFP |
| `!showcase [@membre]` | Mood board de la collection |
| `!top` | Classement des collectionneurs |

### Contributions

| Commande | Description |
|---|---|
| `!submit [url] [note]` | Propose une PFP (crée un topic dans le forum) |
| `!pending` | File de validation (staff) |
| `!approve <id>` / `!reject <id> [raison]` | Traiter une proposition (staff) |
| `!suggest <idée>` | Suggérer un thème |
| `!vote [thème] [2-5]` | Vote de la PFP de la semaine (staff) |

### Social

| Commande | Description |
|---|---|
| `!profile [@membre]` | Carte de profil stylisée |
| `!av [@membre] [thème]` | Cadre d'avatar prêt pour ta PFP |
| `!rate [@membre]` | Note une PFP (fun) |
| `!poll <question>` | Sondage oui/non |
| `!birthday <jj/mm>` · `!birthdays` · `!resetbirthday` | Anniversaires |
| `!welcome @membre` | Message de bienvenue (staff) |

### Administration

| Commande | Description |
|---|---|
| `!build [confirmer:oui]` | Construit / met à jour tout le serveur |
| `/buildroles` | Installe le salon « choisis tes salons » (rôles + panneaux) |
| `/setroles #salon` | Change le salon d'accueil des menus de rôles |
| `!repair` | Répare les salons manquants |
| `!refresh` | Republie règles, menu de rôles et aide |
| `!settings` | Configuration actuelle |
| `!setlog` · `!setdrop` · `!setgallery` · `!setsubmit` | Cibler un salon |
| `!warn` · `!warnings` · `!clearwarns` | Avertissements |
| `!mute` · `!unmute` · `!lock` · `!purge [n]` | Modération |
| `!post [thème] [image] [titre]` | Publie une PFP dans la galerie du thème (staff) |
| `!preview` | Aperçu de l'icône et de la bannière |
| `!export` | Export JSON de la galerie et des collections |
| `!reset` | Réinitialise les données (salons conservés) |
| `!ping` | Latence et statistiques |
| `!invite` | Lien d'invitation du bot |

---

## ⚙️ Configuration

Toutes les variables sont optionnelles sauf `DISCORD_TOKEN`.

| Variable | Défaut | Description |
|---|---|---|
| `DISCORD_TOKEN` | — | **Obligatoire.** Token du bot |
| `SERVER_NAME` | `زاك (pfps)` | Nom affiché du serveur (bannière, embeds, cartes). Le nom réel du serveur Discord est utilisé dès que le bot y est connecté |
| `GUILD_ID` | — | Serveur cible : synchronisation instantanée des slash commandes |
| `DATA_DIR` | `data` | Dossier SQLite + cache |
| `LOG_CHANNEL_ID` | — | Salon de logs par défaut (sinon `⚙・logs-bot`) |
| `PORT` | `8080` | Port du serveur de santé (Render l'injecte) |
| `SELF_PING_URL` | — | URL publique pour le keep-alive (plan gratuit) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `GALLERY_SEED_COUNT` | `2` | Visuels d'exemple semés par salon galerie (0-4) |

---

## 🏗️ Fonctionnement (architecture)

```text
main.py                 point d'entrée : health server, client Discord, keep-alive
bot/
  config.py             lecture du .env
  constants.py          palette, emojis, noms de rôles et salons
  blueprint.py          LE plan du serveur : catégories, salons, permissions, rôles
  builder.py            construit / répare le serveur (idempotent), AutoMod, drops
  art.py                moteur graphique : icône, bannière, dégradés, anneaux, grain
  images.py             cartes générées : bienvenue, profil, drop, collage
  database.py           SQLite : réglages, galerie, collections, avertissements…
  ui.py                 vues persistantes : règles, menus de rôles, aide, votes
  cogs/
    gallery.py          pfp, gallery, thèmes, collections, propositions, votes
    social.py           profil, anniversaires, sondages, bienvenue manuelle
    admin.py            build, repair, réglages, modération, export
    events.py           arrivées, départs, logs, drops quotidiens, anniversaires
    help.py             menu d'aide paginé
tests/test_smoke.py     tests sans token : blueprint, base, images, chargement des cogs
```

**Idempotence** : le builder retrouve chaque salon par son nom et le met à jour
au lieu d'en créer un second. `!build` peut être relancé sans risque.

**Génération d'images** : tout est dessiné avec Pillow (formes, dégradés avec
dithering, halos basse résolution agrandis, grain) pour éviter les artefacts de
banding. Les couleurs viennent de `bot/art.py` (`PALETTES`) et de
`bot/constants.py` (`HEX`).

---

## 🎨 Personnalisation

- **Couleurs / noms de rôles** → `bot/constants.py`
- **Salons et permissions** → `bot/blueprint.py` (`ChannelSpec.mode` : `public`/`staff`/`admin`,
  `ChannelSpec.write` : `staff`/`admin`/`everyone`/`nobody`)
- **Palettes de galerie** → `bot/art.py` (`PALETTES`)
- **Textes des embeds** → directement dans les cogs

Après une modification du blueprint, lance `!repair` : les nouveaux salons sont créés,
les permissions mises à jour, rien n'est supprimé.

---

## 🧪 Tests

```bash
pip install pytest pyyaml
pytest -q
```

Les tests vérifient sans token Discord :

- la validité du blueprint (limites Discord, noms uniques, galeries en lecture seule) ;
- la base SQLite (galerie, collections, avertissements, anniversaires) ;
- la génération de toutes les images (PNG valides, rendu déterministe, noms exotiques) ;
- le chargement des 5 cogs et des 40+ commandes slash ;
- la validité de `render.yaml`.

---

## ❓ FAQ

**Le bot dit qu'il manque des permissions ?**
Donne-lui **Administrator** et place son rôle **au-dessus de `👑 Owner`**.

**Les commandes `!` ne répondent pas ?**
Active le *Message Content Intent* dans le portail Discord, puis redémarre le service.

**Les slash commandes mettent du temps à apparaître ?**
Renseigne `GUILD_ID` : la synchronisation devient immédiate. Sinon compte jusqu'à 1 h.

**Les drops ne partent pas ?**
Ils sont envoyés entre 9 h et 10 h UTC quand la date n'a pas encore été traitée.
Vérifie `!settings` (salon 🎁) ou force avec `!drop`.

**Puis-je adapter les salons ?**
Oui : renomme librement les salons existants, le builder les retrouve par nom.
Pour un nom différent, modifie `bot/blueprint.py` puis `!repair`.

**Ça marche sur plusieurs serveurs ?**
Oui, la base est multi-serveurs. Lance `!build` sur chacun.

---

## 📄 Licence

Code sous licence MIT. Les polices **Poppins** (`assets/fonts/OFL.txt`) et
**Noto Sans Arabic** (`assets/fonts/OFL-NotoSansArabic.txt`) sont distribuées avec le
projet sous licence SIL Open Font License.

Le rendu arabe est fait **sans Raqm** : `arabic-reshaper` + `python-bidi` préparent
le texte (formes contextuelles puis ordre visuel) et les glyphes sont dessinés avec
Noto Sans Arabic. Le nom `SERVER_NAME` (arabe, latin ou mixte) s'affiche donc
correctement sur toutes les cartes, l'icône et la bannière, même sur Render.

<div align="center"><sub>Fait avec ✦ pour les chasseurs de belles PFP.</sub></div>
