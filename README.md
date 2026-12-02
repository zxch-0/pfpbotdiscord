<div align="center">

# ✦ pfpbot

**Un bot Discord 100 % custom : tu définis ton serveur avec des commandes,
et toutes les images viennent de toi.**

Build automatique au design `.ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘` · aucun visuel généré par IA · salons PFP laissés à ta main.

`Python 3.11` · `discord.py 2.x` · `Pillow` · `SQLite` · `Render Blueprint`

</div>

---

## ✨ Principes

| | |
|---|---|
| 🏗️ **Build automatique** | Dès qu'il rejoint un serveur, le bot crée la structure (rôles, catégories, salons, permissions, messages, menu de rôles, AutoMod) avec le design `.ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘`. Aucune commande à taper. Les salons PFP ne sont **pas** créés. |
| 🎛️ **Build modifiable par commandes** | Le build installé reste un build classique : `!build ...` pour ajouter/modifier, `!build apply` pour appliquer, `!autobuild off` pour désactiver l'installation automatique. |
| 🔁 **Modifiable à tout moment** | Chaque élément a une clé stable. Tu changes un nom, un sujet, une permission ou un rôle puis `!build apply` : le bot met à jour l'existant au lieu de dupliquer. `!build prune` supprime ce que tu as retiré. |
| 🖼️ **Images 100 % importées** | `!import` ajoute tes propres visuels à la bibliothèque. `!pfp`, `!gallery`, `!daily`, `!drop`, `!vote` et `!post` utilisent **uniquement** ces images. Aucun visuel d'exemple n'est généré. |
| 🚫 **Zéro action non voulue** | Le build est automatique, mais ensuite le bot n'agit que sur commande : pas de drop programmé, pas de bienvenue automatique, pas de logs automatiques, pas d'icône/bannière/emoji générés. |
| 💎 **Collections** | Chaque membre sauvegarde ses PFP (`!save`, bouton 💎), les retrouve (`!collection`) et génère un mood board (`!showcase`). |
| 📥 **Contributions** | Les membres proposent (`!submit`), le staff valide (`!pending`, `!approve`, `!reject`) et la communauté vote (`!vote`) avec tes images. |
| 🛡️ **Modération** | Avertissements persistants, mute/unmute, purge, lock. Les logs ne partent que si tu configures un salon. |
| 🌐 **Prêt pour Render** | `render.yaml`, health check `/health`, keep-alive anti-veille, disque persistant pour SQLite et les images. |

---

## 🚀 Déploiement

### 1. Créer l'application Discord

1. [Portail développeur Discord](https://discord.com/developers/applications) → **New Application**.
2. Onglet **Bot** → **Reset Token** → copie le token.
3. Active les *Privileged Gateway Intents* :
   - ✅ **Server Members Intent**
   - ✅ **Message Content Intent** *(nécessaire au préfixe `!`)*
4. **OAuth2 → URL Generator** : `bot` + `applications.commands`, permission **Administrator**.
5. Invite le bot sur ton serveur.

### 2. Déployer sur Render

**Blueprint (recommandé)** : publie ce dépôt sur GitHub, puis Render → **New +** →
**Blueprint** → sélectionne le dépôt. Renseigne `DISCORD_TOKEN` (et `GUILD_ID`
pour une synchro instantanée des commandes slash). Le health check `/health`
doit passer au vert.

**Manuel** :

```text
Type          : Web Service
Runtime       : Python 3
Build Command : pip install -r requirements.txt
Start Command : python main.py
Health Check  : /health
```

> 💾 **Persistance** : `render.yaml` monte un disque sur `data/` (base SQLite,
> images importées et fichiers du build).

### 3. Le serveur se construit tout seul

Dès que le bot rejoint ton serveur (ou au premier démarrage s'il y est déjà),
il installe automatiquement le build : rôles, catégories, salons, permissions,
règlement avec bouton d'acceptation, menu de notifications et règles AutoMod.

Le design reprend exactement le modèle demandé :

```text
.ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘
.ᐟ.ᐟ | 📢𝕬𝖓𝖓𝖔𝖓𝖈𝖊𝖘
.ᐟ.ᐟ | 💬𝕲é𝖓é𝖗𝖆𝖑
.ᐟ.ᐟ | 🔊𝕾𝖆𝖑𝖔𝖓 𝖛𝖔𝖈𝖆𝖑
```

**Aucun salon PFP/galerie n'est créé** : tu t'en occupes toi-même.

Tu peux ensuite tout modifier depuis Discord, en administrateur, avec les
commandes `!build ...` puis `!build apply`.

```text
!build role add <nom> [#couleur] [permissions]
!build category add <nom>
!build channel add <catégorie> <nom> [text|voice|forum]
!build perm <salon> <@rôle|@everyone> <permissions> <on|off>
!build set <réglage> <@rôle|#salon>
!build message add <#salon> <titre> [description] [bouton] [etiquette] [emoji]
!build apply confirmer:oui
```

Puis importe tes propres images : `!import <thème>` (pièces jointes), et
utilise-les (`!pfp`, `!gallery`, `!drop`, `!vote`, `!post`).

---

## 🏗️ Commandes de build

Toutes les commandes `!build` sont réservées aux **administrateurs** et
existent aussi en slash (`/build ...`).

### Appliquer

| Commande | Description |
|---|---|
| `!autobuild` | Installe le build automatique (ou `!autobuild install`, `on`, `off`, `show`) |
| `!build show` | Affiche la configuration (rôles, salons, réglages) |
| `!build apply confirmer:oui` | Crée/met à jour le serveur selon ta configuration |
| `!build prune confirmer:oui` | Applique **et supprime** les objets retirés de la configuration |
| `!build reset confirmer:oui [supprimer:oui]` | Efface la configuration (`supprimer:oui` supprime aussi les objets créés par le bot) |

### Rôles

| Commande | Description |
|---|---|
| `!build role add <nom> [couleur] [permissions] [hoist] [mentionable]` | Ajoute un rôle |
| `!build role edit <clé/nom> [nom] [couleur] [permissions] [hoist] [mentionable]` | Modifie un rôle |
| `!build role remove <clé/nom>` | Retire un rôle du build |
| `!build role list` | Liste les rôles |

Les permissions sont séparées par des virgules : `administrator`,
`manage_messages`, `kick_members`, etc. Mets `none` dans `permissions` pour
les retirer.

### Catégories et salons

| Commande | Description |
|---|---|
| `!build category add <nom>` | Ajoute une catégorie |
| `!build category edit <réf> <nom>` | Renomme une catégorie |
| `!build category remove <réf>` | Retire une catégorie (et ses salons du build) |
| `!build channel add <catégorie> <nom> [text\|voice\|forum] [thème]` | Ajoute un salon |
| `!build channel edit <réf> [nom] [topic] [slowmode] [thème] [nsfw]` | Modifie un salon |
| `!build channel remove <réf>` | Retire un salon du build |
| `!build channel list [catégorie]` | Liste les salons |
| `!build category perm <catégorie> <cible> <permissions> <on\|off>` | Permissions d'une catégorie |
| `!build category permclear <catégorie> [cible]` | Efface les permissions de catégorie |

Le **thème** associe un salon à un thème de ta bibliothèque : `!post anime`
et `!drop anime` publieront dans ce salon.

### Permissions

| Commande | Description |
|---|---|
| `!build perm <salon> <@rôle\|nom\|@everyone> <permissions> <on\|off>` | Définit des permissions |
| `!build permclear <salon> [cible]` | Efface les permissions custom |
| `!build perms <salon>` | Affiche les permissions custom |

Les noms de permissions sont séparés par des virgules :

```text
!build perm <salon> <cible> <permission1,permission2> <on|off>
```

### Réglages

| Commande | Description |
|---|---|
| `!build set <réglage> <valeur>` | Associe un rôle/salon à un réglage |
| `!build set <réglage>` | Efface le réglage |

Réglages : `member_role`, `staff_role`, `muted_role`, `log_channel`,
`drop_channel`, `gallery_channel`, `submission_channel`, `welcome_channel`,
`rules_channel`, `roles_channel`.

### Messages, menus, identité, emojis, AutoMod

| Commande | Description |
|---|---|
| `!build message add <#salon> <titre> [description] [bouton] [etiquette] [emoji] [image]` | Message custom (`bouton` : `save`, `rules` ou vide ; l'étiquette et l'emoji d'un bouton sont choisis par toi) |
| `!build message edit <réf> [titre] [description] [bouton] [etiquette] [emoji] [image]` | Modifie un message |
| `!build message remove <réf>` / `!build message list` | Retire / liste |
| `!build menu add <#salon> <titre> <@rôles séparés par virgules> [description]` | Menu de rôles |
| `!build menu edit/remove/list` | Gère les menus |
| `!build server name <nom>` / `description <texte>` | Nom et description du serveur |
| `!build server icon` / `banner` | Icône/bannière **que tu joins** |
| `!build server clear <icon\|banner>` | Retire l'icône ou la bannière du build |
| `!build emoji add <nom>` (image jointe) / `remove` / `list` | Emojis custom |
| `!build automod add <nom> <keyword\|mention_spam\|preset> [action] [valeur] [#alerte]` | Règle AutoMod |
| `!build automod remove/list` | Gère les règles AutoMod |

Un **bouton** (`save` ou `rules`) n'a aucune étiquette par défaut : tu fournis son
texte (`etiquette`) et/ou son emoji (`emoji`). `!build apply` met ensuite le
message à jour sur place, sans le reposter.

---

## 🖼️ Bibliothèque d'images

| Commande | Description |
|---|---|
| `!import [thème]` | Importe les images jointes (ou celles du message auquel tu réponds) |
| `!assets [thème]` | Liste les images importées (ID, thème, titre) |
| `!delasset <id>` | Supprime une image importée |
| `!themes` | Liste les thèmes de ta bibliothèque |
| `!theme <thème>` | Détail d'un thème (nombre d'images, salon associé) |

### Galerie

| Commande | Description |
|---|---|
| `!pfp [thème]` | Une image importée au hasard |
| `!gallery [thème] [2-9]` | Collage de tes images |
| `!daily` | Une image importée en carte |
| `!drop [thème]` | Publie une image importée dans le salon drop (staff) |
| `!post [thème] [image] [titre]` | Publie une image et l'ajoute à la bibliothèque (staff) |
| `!stats` | Statistiques du serveur |

### Collection

| Commande | Description |
|---|---|
| `!save [url]` | Sauvegarde une PFP (réponse, pièce jointe ou lien) |
| `!collection [@membre]` | Affiche la collection |
| `!unsave <id>` | Retire une PFP |
| `!showcase [@membre]` | Mood board de la collection |
| `!top` | Classement des collectionneurs |

### Contributions et social

| Commande | Description |
|---|---|
| `!submit [url] [note]` | Propose une PFP |
| `!pending` | File de validation (staff) |
| `!approve <id>` / `!reject <id> [raison]` | Traiter une proposition (staff) |
| `!vote [thème] [2-5]` | Vote avec tes images importées (staff) |
| `!suggest <idée>` | Suggérer un thème |
| `!profile [@membre] [thème]` | Carte de profil |
| `!av [@membre] [thème]` | Avatar encadré |
| `!rate [@membre]` | Note une PFP (fun) |
| `!poll <question>` | Sondage rapide |
| `!birthday <jj/mm>` · `!birthdays` · `!resetbirthday` | Anniversaires (aucune annonce auto) |
| `!welcome @membre [message]` | Message de bienvenue manuel (staff), sans texte imposé |

### Administration

| Commande | Description |
|---|---|
| `!settings` | Configuration actuelle |
| `!setlog` · `!setdrop` · `!setgallery` · `!setsubmit` | Cibler un salon rapidement |
| `!warn` · `!warnings` · `!clearwarns` | Avertissements |
| `!mute` · `!unmute` · `!lock` · `!purge [n]` | Modération |
| `!wipe confirmer:"<nom du serveur>" [garder:#salon,…]` | Supprime **tous** les salons du serveur (aperçu puis confirmation par le nom exact) |
| `!export` | Exporte les données en JSON |
| `!reset confirmer:oui` | Réinitialise les données du bot |
| `!ping` · `!invite` · `!help` | Utilitaires |

---

## ⚙️ Configuration

Toutes les variables sont optionnelles sauf `DISCORD_TOKEN`.

| Variable | Défaut | Description |
|---|---|---|
| `DISCORD_TOKEN` | — | **Obligatoire.** Token du bot |
| `SERVER_NAME` | nom du serveur Discord | Nom affiché hors serveur (santé, logs) |
| `GUILD_ID` | — | Serveur cible : synchro instantanée des slash commandes |
| `DATA_DIR` | `data` | Dossier SQLite + images importées + fichiers du build |
| `LOG_CHANNEL_ID` | — | Salon de logs si tu ne le configures pas avec `!build set log_channel` |
| `PORT` | `8080` | Port du serveur de santé |
| `SELF_PING_URL` | — | URL publique pour le keep-alive (plan gratuit) |
| `BOT_PRESENCE` | — | Texte de présence du bot (vide = aucune) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

---

## 🏗️ Architecture

```text
main.py                 point d'entrée : health server, client Discord, keep-alive
bot/
  config.py             lecture du .env
  constants.py          palette et décorations (aucun nom de salon/rôle imposé)
  blueprint.py          schéma + validation du build custom (stocké en base)
  preset.py             build automatique au design `.ᐟ.ᐟ | 📕𝕽è𝖌𝖑𝖊𝖘` (sans PFP)
  autobuild.py          installation automatique à l'arrivée et au démarrage
  build_editor.py       manipulation du build par les commandes
  builder.py            applique le build sur Discord (idempotent)
  assets.py             bibliothèque d'images importées
  art.py                rendu des cartes (avatar, collage, drop) — aucune PFP générée
  images.py             cartes de bienvenue, profil, drop, collage
  database.py           SQLite : build, réglages, assets, collections…
  ui.py                 vues persistantes : règles, menus de rôles, aide, votes
  cogs/
    build.py            toutes les commandes !build
    gallery.py          import, pfp, gallery, drops, collections, propositions
    social.py           profil, votes, suggestions, bienvenue manuelle
    admin.py            réglages, modération, publication
    help.py             menu d'aide paginé
tests/test_smoke.py     tests sans token : build, base, assets, images, cogs
```

**Événements automatiques** : le build s'installe à l'arrivée du bot sur un
serveur et au démarrage pour les serveurs sans configuration (une seule fois).
Ensuite, le bot ne réagit qu'aux commandes. Les autres tâches de fond sont le
keep-alive HTTP (optionnel) et la synchro des commandes slash.

**Idempotence** : chaque rôle/salon/message du build a une clé stable. Le builder
retrouve l'objet Discord correspondant et le met à jour. `!build prune` supprime
uniquement ce qui a été retiré de la configuration.

---

## 🧪 Tests

```bash
pip install pytest pyyaml fonttools
pytest -q
```

Les tests vérifient sans token Discord :

- la validation et la persistance du build custom ;
- le build automatique (design, absence de salons PFP, installation unique) ;
- la base SQLite (réglages, assets, collections, avertissements…) ;
- l'import d'images (et le rejet des fichiers non-images) ;
- le rendu des cartes (aucun moteur de PFP générée) ;
- le chargement des cogs et des commandes slash ;
- la validité de `render.yaml`.

---

## ❓ FAQ

**Le bot n'a rien créé à son arrivée ?**
Il lui faut la permission **Administrateur** (ou « Gérer les salons » + « Gérer
les rôles »). Vérifie aussi `!autobuild show` puis force l'installation avec
`!autobuild install confirmer:oui`.

**Comment désactiver l'installation automatique ?**
`!autobuild off` (et `!autobuild on` pour la réactiver).

**Comment changer un salon ou un rôle ?**
`!build channel edit`, `!build role edit`, etc., puis `!build apply`. La clé
stable permet de renommer sans recréer.

**Comment supprimer un salon ?**
`!build channel remove <réf>` puis `!build prune confirmer:oui`.

**Comment repartir de zéro ?**
`!wipe` affiche d'abord combien de salons seraient supprimés (et lesquels tu
gardes), sans rien toucher. Pour supprimer réellement tous les salons :

```text
!wipe
!wipe confirmer:"<nom exact du serveur>" garder:#logs
```

Les catégories partent en dernier, les salons listés dans `garder` sont
conservés, et le rapport final est envoyé dans le salon de logs (ou dans un
salon conservé, sinon en message privé) — puisque le salon d'origine peut
avoir disparu.

**D'où viennent les images de `!pfp` ?**
Uniquement de ta bibliothèque : `!import <thème>` avec tes images jointes.

**Les commandes `!` ne répondent pas ?**
Active le *Message Content Intent* dans le portail Discord, puis redémarre.

**Les slash commandes mettent du temps à apparaître ?**
Renseigne `GUILD_ID` : la synchro devient immédiate. Sinon compte jusqu'à 1 h.

---

## 📄 Licence

Code sous licence MIT. Les polices **Poppins** (`assets/fonts/OFL.txt`) et
**Noto Sans Arabic** (`assets/fonts/OFL-NotoSansArabic.txt`) sont distribuées
sous licence SIL Open Font License.

<div align="center"><sub>Fait avec ✦ pour les chasseurs de belles PFP.</sub></div>