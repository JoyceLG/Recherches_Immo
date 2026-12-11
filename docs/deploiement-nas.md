# Déploiement sur le Synology DS224+

Cible : DSM 7.2 avec **Container Manager**. Le site est publié en HTTPS par le reverse proxy de
DSM. Les conteneurs n'écoutent que sur le NAS lui-même (`127.0.0.1`).

## 1. Prérequis

- **Container Manager** installé (Centre de paquets).
- Le nom de domaine **`votre-nom.synology.me`** (DDNS Synology, dans *Panneau de
  configuration › Accès externe › DDNS*), qui pointe vers l'adresse publique de votre box.
- Sur la **box** (exemple de la Livebox d'Orange : http://192.168.1.1, *Paramètres avancés ›
  Réseau* ; les autres box ont des réglages équivalents) :
  - onglet *DHCP* : une **adresse IP fixe** pour le NAS (bail statique) ;
  - onglet *NAT/PAT* : ports **80** et **443** (TCP) redirigés vers cette adresse, port
    externe = port interne. Le port 80 sert à Let's Encrypt pour délivrer le certificat.
- **Boîte mail dédiée aux alertes** (Gmail, OVH, Orange…), avec IMAP actif. Pour Gmail :
  activer la validation en deux étapes, puis créer un *mot de passe d'application*, à mettre
  dans `IMAP_PASSWORD`.
- Facultatif mais conseillé : accès SSH au NAS (*Panneau de configuration › Terminal et SNMP*)
  pour les commandes d'administration.

## 2. Préparer le dossier du projet

1. Dans File Station, créez `docker/recherches-immo` (sur `/volume1`).
2. Déposez-y `compose.yaml` et `.env.example` (tirés du dépôt), puis renommez `.env.example` en
   `.env` et complétez-le :
   - `POSTGRES_PASSWORD` et `SECRET_KEY` : deux longues valeurs aléatoires, par exemple
     `openssl rand -hex 32` ;
   - `PUBLIC_URL` : `https://immo.votre-nom.synology.me` ;
   - `IMAP_*` : la boîte dédiée.
3. Créez le sous-dossier `backups` et donnez-lui le droit d'écriture. Le conteneur écrit avec
   l'utilisateur d'UID 1000, qui n'est pas un compte DSM : sur un partage Synology, ce sont les
   ACL qui comptent, et le dossier hérite de celles du partage `docker` (lecture seule pour
   « Everyone »). Un `chown` ne suffit donc pas. Dans File Station : clic droit sur `backups` ›
   *Propriétés* › onglet *Autorisation* › *Créer* :
   - Utilisateur ou groupe : **Everyone** ; Type : **Autoriser** ;
   - Appliquer à : **Ce dossier, les sous-dossiers et les fichiers** ;
   - Autorisation : **Lecture** et **Écriture** ; puis *OK* et *Enregistrer*.

   Une fois le projet démarré (étape 4), vérifiez en SSH depuis le dossier du projet :
   `sudo docker compose exec -T worker sh -c 'touch /data/backups/.verif && rm /data/backups/.verif && echo ECRITURE_OK'`
   doit afficher `ECRITURE_OK`.

> Si Container Manager ne détecte pas le fichier, renommez `compose.yaml` en
> `docker-compose.yml`.

## 3. Accès à l'image (GHCR)

L'image est publiée par GitHub Actions sur `ghcr.io/joycelg/recherches_immo`.

- Si le paquet est **public** (*GitHub › Packages › recherches_immo › Package settings*), il n'y
  a rien à faire.
- S'il est **privé** : créez sur GitHub un *Personal access token (classic)* avec le droit
  `read:packages`. Puis, en SSH :

```bash
sudo docker login ghcr.io -u JoyceLG
```

(collez le jeton quand le mot de passe est demandé.)

## 4. Créer le projet

*Container Manager › Projet › Créer* :

- Nom : `recherches-immo` ;
- Chemin : `/docker/recherches-immo` ;
- Source : « Utiliser le fichier docker-compose existant » ;
- Ne pas configurer de portail web Web Station : le reverse proxy est configuré à l'étape 6.

Au premier démarrage, le conteneur `web` applique les migrations et crée les sources initiales.
Vérifiez dans *Projet › recherches-immo › Journal* que `web` affiche `Application startup
complete`.

## 5. Créer le premier administrateur

En SSH :

```bash
sudo docker exec -it recherches-immo-web-1 entrypoint.sh cli create-admin --email vous@exemple.fr --name "Votre nom"
```

Le mot de passe est demandé (12 caractères minimum). À la première connexion, le site impose
la configuration de la double authentification (Google Authenticator, Aegis…).

Les autres membres du foyer se créent ensuite depuis la page **Utilisateurs**.

> Téléphone perdu : la même commande avec `--reset-totp` réinitialise le mot de passe et la 2FA
> d'un administrateur.

## 6. Publier le site en HTTPS

Le site sera accessible à **`https://immo.votre-nom.synology.me`**. Le DDNS Synology fait pointer
tous les sous-domaines (`*.votre-nom.synology.me`) vers le NAS : chaque application hébergée a son
sous-domaine, et le domaine racine `votre-nom.synology.me` est réservé au futur portail qui
regroupera les sites du NAS. DSM reste accessible en local sur le port 5001.

Avant de commencer, vérifiez que :

- *Panneau de configuration › Accès externe › DDNS* affiche `votre-nom.synology.me` avec
  l'état **Normal** ;
- la box redirige les ports **80** et **443** vers le NAS (étape 1) ;
- le conteneur `web` tourne (étape 4) : `curl http://127.0.0.1:8000/api/health` en SSH répond
  `{"status":"ok",…}`.

### 6.1 Certificat Let's Encrypt

*Panneau de configuration › Sécurité › Certificat*.

Le certificat doit couvrir `immo.votre-nom.synology.me`. Sélectionnez le certificat
`votre-nom.synology.me` s'il existe et regardez son *Autre nom de l'objet* : s'il contient
`immo.votre-nom.synology.me` ou `*.votre-nom.synology.me`, passez à 6.2.

Sinon : *Ajouter*, puis *Ajouter un nouveau certificat* (ou *Remplacer un certificat existant*
et choisissez celui de `votre-nom.synology.me`) › *Obtenir un certificat auprès de Let's Encrypt* :

| Champ | Valeur |
|---|---|
| Nom de domaine | `votre-nom.synology.me` |
| E-mail | votre adresse personnelle (avis d'expiration) |
| Autre nom de l'objet | `immo.votre-nom.synology.me` |

Pour chaque nouveau site hébergé, on ajoutera son sous-domaine dans *Autre nom de l'objet*,
séparé par un point-virgule.

**Attendu :** le certificat apparaît dans la liste avec une date d'expiration à 3 mois ; DSM le
renouvelle seul. En cas d'erreur, Let's Encrypt n'a pas pu joindre le NAS sur le port 80 depuis
Internet : revoyez la redirection de ports de la box.

### 6.2 Proxy inversé

*Panneau de configuration › Portail de connexion › onglet Avancé › Proxy inversé › Créer*.

Onglet **Général** :

| Champ | Valeur |
|---|---|
| Nom de la règle | `recherches-immo` |
| Source › Protocole | HTTPS |
| Source › Nom d'hôte | `immo.votre-nom.synology.me` |
| Source › Port | `443` |
| Source › Activer HSTS | coché |
| Destination › Protocole | HTTP |
| Destination › Nom d'hôte | `localhost` |
| Destination › Port | `8000` (ou la valeur de `WEB_PORT`) |

Onglet **En-tête personnalisé** : cliquez trois fois sur *Créer* (pas sur *WebSocket*) et
saisissez :

| Nom de l'en-tête | Valeur |
|---|---|
| `X-Forwarded-For` | `$proxy_add_x_forwarded_for` |
| `X-Forwarded-Proto` | `$scheme` |
| `X-Real-IP` | `$remote_addr` |

Puis *Enregistrer*. Ces en-têtes transmettent la vraie adresse IP du visiteur à l'application,
qui s'en sert pour bloquer les tentatives de connexion répétées.

### 6.3 Associer le certificat

*Panneau de configuration › Sécurité › Certificat › bouton Paramètres*. Sur la ligne du service
`immo.votre-nom.synology.me` (votre proxy inversé), choisissez le certificat
`votre-nom.synology.me`, puis *OK*.

### 6.4 Protection

- *Panneau de configuration › Sécurité › Protection* : cochez **Activer le blocage
  automatique**.
- Sur la box, ne redirigez **jamais** les ports 5000 et 5001 : l'interface DSM ne doit pas
  être accessible depuis Internet.

L'application verrouille déjà un compte pendant 15 minutes après 5 échecs de connexion.

### 6.5 Domaine racine

Tant que le portail n'existe pas, ouvrez aussi `https://votre-nom.synology.me` depuis la 4G : la page de
connexion de DSM ne doit **pas** s'afficher. Si une règle de proxy inversé existe déjà pour le
domaine racine (installation précédente), laissez-la en place : elle sera remplacée par celle du
portail.

### 6.6 Vérifier

1. Dans `.env`, vérifiez `PUBLIC_URL=https://immo.votre-nom.synology.me` et
   `COOKIE_SECURE=true`. Si vous les modifiez, appliquez avec
   `sudo docker compose up -d` depuis le dossier du projet.
2. Depuis un téléphone **en 4G** (Wi-Fi coupé), ouvrez `https://immo.votre-nom.synology.me` :
   cadenas valide et page de connexion de l'application.
3. En SSH, lancez le script de vérification (ci-dessous) : la section « Accès public » doit être
   au vert.

> Depuis le réseau de la maison, le test peut échouer alors que tout fonctionne : beaucoup de box
> gèrent mal l'accès à leur propre adresse publique, et un VPN actif sur le PC fausse aussi le
> résultat. Testez toujours depuis la 4G.

## Vérifier l'installation

Copiez `scripts/verifier-installation.sh` dans le dossier du projet, puis en SSH :

```bash
cd /volume1/docker/recherches-immo && sudo sh verifier-installation.sh
```

Pour tester une version avant de la valider, suivez [recette.md](recette.md).

## 7. Mises à jour

Chaque push sur `main` publie l'image `latest`, chaque tag `vX.Y.Z` une version figée, et
chaque pull request une image de recette `pr-<numéro>`.
Pour une version figée, renseignez `IMAGE_TAG=0.2.0` dans `.env`.

En SSH :

```bash
cd /volume1/docker/recherches-immo && sudo docker compose pull && sudo docker compose up -d
```

Depuis l'interface : *Projet › Action › Arrêter*, puis *Action › Construire* (télécharge la
nouvelle image). Les migrations de base sont appliquées automatiquement au démarrage.

## 8. Sauvegardes et restauration

- Chaque nuit (vers 3 h 17, `BACKUP_HOUR`), le worker écrit `backups/immo-AAAAMMJJ-HHMM.dump`
  et garde les 14 derniers (`BACKUP_KEEP`).
- Ajoutez `docker/recherches-immo` (dumps, `compose.yaml` et `.env`) à une tâche **Hyper
  Backup**.

Pour restaurer, en SSH, depuis le dossier du projet :

```bash
sudo docker compose stop web worker
```

```bash
sudo docker compose exec -T db pg_restore -U immo -d immo --clean --if-exists < backups/immo-20261210-0317.dump
```

```bash
sudo docker compose start web worker
```

## 9. Surveillance

- **Journal** de l'application : collectes, erreurs par source.
- *Container Manager › Conteneur* : état, mémoire. Limites : base 320 Mo, web et worker 256 Mo
  chacun.
- *Moniteur de ressources* de DSM : avec 2 Go, gardez au moins 300 Mo libres. Pour MailPlus
  ou le worker navigateur (V2), passez à 6 Go (barrette DDR4 SO-DIMM de 4 Go).

## Déployer sur un PC

Même procédure, sans les étapes 4 et 6 : `docker compose up -d` dans le dossier contenant
`compose.yaml` et `.env`. Pour un accès sans HTTPS, en local uniquement, mettez
`COOKIE_SECURE=false`. Attention : un PC éteint ou en veille ne collecte rien et n'envoie pas
d'alerte.
