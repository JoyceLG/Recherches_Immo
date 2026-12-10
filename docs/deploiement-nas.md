# Déploiement sur le Synology DS224+

Cible : DSM 7.2 avec **Container Manager**. Le site est publié en HTTPS par le reverse proxy de
DSM. Les conteneurs n'écoutent que sur le NAS lui-même (`127.0.0.1`).

## 1. Prérequis

- **Container Manager** installé (Centre de paquets).
- Un nom de domaine qui pointe vers votre box : DDNS Synology (`xxx.synology.me`, dans
  *Panneau de configuration › Accès externe › DDNS*) ou votre propre domaine.
- Sur la box : ports **443** (et **80**, pour Let's Encrypt) redirigés vers le NAS.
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
   - `PUBLIC_URL` : `https://immo.votre-domaine.fr` ;
   - `IMAP_*` : la boîte dédiée.
3. Créez le sous-dossier `backups`. Le conteneur écrit avec l'utilisateur d'UID 1000 : en SSH,
   lancez `sudo chown 1000:1000 /volume1/docker/recherches-immo/backups`. Sans SSH : dans
   File Station, *Propriétés › Permissions*, donnez lecture/écriture à « Everyone » sur ce
   dossier.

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

1. **Certificat** : *Panneau de configuration › Sécurité › Certificat › Ajouter › Let's
   Encrypt*, pour `immo.votre-domaine.fr`.
2. **Reverse proxy** : *Panneau de configuration › Portail de connexion › Avancé › Proxy
   inversé › Créer*.
   - Source : HTTPS, nom d'hôte `immo.votre-domaine.fr`, port 443, HSTS activé.
   - Destination : HTTP, `localhost`, port `8000` (ou `WEB_PORT`).
   - *En-tête personnalisé* : ajoutez `X-Forwarded-For` = `$proxy_add_x_forwarded_for`,
     `X-Forwarded-Proto` = `$scheme` et `X-Real-IP` = `$remote_addr`.
3. Associez le certificat à cette entrée (*Certificat › Paramètres*).
4. **Protection** : activez *Sécurité › Protection › Blocage automatique* et le pare-feu. N'ouvrez
   pas l'interface DSM (5000/5001) sur Internet.

L'application verrouille déjà un compte pendant 15 minutes après 5 échecs de connexion.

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
