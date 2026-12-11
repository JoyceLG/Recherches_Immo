# Architecture

## Vue d'ensemble

| Composant | Rôle | Mémoire (limite) |
|---|---|---|
| `db` | PostgreSQL 16 + PostGIS, réglé pour peu de RAM | 320 Mo |
| `web` | API FastAPI (`/api`) et front Vue compilé (fichiers statiques), un seul processus | 256 Mo |
| `worker` | Planificateur (APScheduler), collectes, sauvegarde quotidienne | 256 Mo |

`web` et `worker` utilisent **la même image** ; seul le rôle passé à `entrypoint.sh` change.
Les deux processus communiquent uniquement par la base, par exemple pour la file
`job_requests` du bouton « Collecter maintenant ».

Budget sur le DS224+ (2 Go) : DSM occupe environ 0,6 à 0,8 Go et l'application environ 0,5 Go.
Ni Chromium ni MailPlus ne tournent sur le NAS en V1.

## Backend (`backend/src/recherches_immo`)

```
core/          configuration (pydantic-settings), base de données, sécurité, logs
domain/        modèles SQLAlchemy et énumérations
schemas/       schémas Pydantic de l'API (dont SearchCriteria, partagé avec le matching)
connectors/    contrat Connector, registre, connecteurs intégrés
  email_alerts/  client IMAP générique + un parser par portail
  scrapers/      client HTTP « poli » + scraper générique html_list
pipeline/      normalisation du texte (prix, surfaces, lieu, DPE…), stockage des annonces
services/      collecte d'une source, sauvegarde, sources initiales, communes (geo.api.gouv.fr)
api/           application FastAPI, dépendances (auth), routeurs
worker/        planificateur et point d'entrée du worker
cli.py         migrate, seed, create-admin
```

### Points d'extension

- **Nouveau site** : une classe qui hérite de `connectors.base.Connector`, décorée par
  `@register`, avec un `config_model` Pydantic. Ce modèle valide la configuration saisie dans
  l'interface et documente ses champs. Il faut aussi des fixtures de test (e-mail ou HTML réels
  anonymisés). Le reste (planification, stockage, journal, interface) ne change pas.
- **Nouveau portail par e-mail** : souvent aucun code. Le parser `generic` et une regex des liens
  d'annonce suffisent. Pour plus de précision, ajouter une sous-classe d'`AlertParser`
  (voir `parsers/leboncoin.py`).
- **Lots 2 et 3** : les notifications (`notifications/`), les enrichissements (`enrichment/`),
  les métriques et les rapports suivront le même modèle (interface + registre).

### Collecte

1. Toutes les minutes, le worker lit les demandes manuelles (`job_requests`), puis les sources
   actives dont l'intervalle est écoulé (`sources.interval_minutes`, `last_run_at`).
2. `services.collect.run_source` crée un `job_run`, appelle le connecteur puis enregistre le
   résultat (`pipeline.ingest`) :
   - `raw_listings` : données brutes et empreinte du contenu ;
   - `listings` : annonce normalisée (une valeur absente n'efface pas une valeur connue) ;
   - `price_history` : un point à la création, puis un point à chaque changement de prix ;
   - `processed_emails` : e-mails déjà traités. La boîte IMAP est ouverte en lecture seule,
     rien n'y est modifié. Un e-mail non reconnu ou en erreur est relu aux collectes suivantes
     (fenêtre `IMAP_LOOKBACK_DAYS`) ; seul un e-mail dont des annonces ont été extraites est
     définitivement traité.
3. En cas d'échec, l'erreur est conservée sur la source. Après `SOURCE_MAX_FAILURES` échecs, la
   source est désactivée et signalée sur le tableau de bord.

Les exécutions sont séquentielles (un seul fil) pour rester sobre en mémoire.

### Sécurité

- Mots de passe hachés avec argon2, 12 caractères minimum.
- Connexion en deux étapes. Le jeton de session (JWT, cookie `HttpOnly`, `Secure`,
  `SameSite=Strict`, chemin `/api`) porte une étape : `totp_pending`, `totp_enroll` ou `full`.
  Seule l'étape `full` donne accès aux données.
- Au premier accès, la 2FA doit être configurée avant tout le reste.
- `token_version` invalide toutes les sessions d'un utilisateur : changement de mot de passe,
  réinitialisation de la 2FA, désactivation.
- Verrouillage temporaire après 5 échecs (par IP et par identifiant).
- Anti-CSRF : en-tête `X-Requested-With` obligatoire sur les requêtes qui modifient des données.
- En-têtes de sécurité : CSP, `X-Frame-Options`, `nosniff`, `Referrer-Policy`.
- Documentation OpenAPI désactivée en production. Le port n'est publié que sur `127.0.0.1` :
  seul le reverse proxy de DSM l'expose.

## Modèle de données (lot 1)

| Table | Contenu |
|---|---|
| `users` | comptes du foyer, rôle, secret TOTP, `token_version` |
| `sources` | connecteur, configuration JSON, fréquence, état de la dernière collecte |
| `searches` | critères (JSON validé par `SearchCriteria`), fréquence, sources, réglages d'alerte |
| `raw_listings` | données brutes par source et identifiant externe |
| `listings` | annonce normalisée, `location` PostGIS (renseignée au lot 2) |
| `price_history` | historique des prix par annonce |
| `processed_emails` | journal des e-mails d'alerte traités |
| `job_runs`, `job_requests` | journal des exécutions, demandes manuelles |
| `app_settings` | paramètres modifiables (fréquence des rapports… à partir du lot 3) |

Les migrations sont gérées par Alembic (`backend/alembic`). La CI vérifie que les migrations
sont à jour avec les modèles (`alembic check`).

## Front (`frontend/`)

Vue 3, TypeScript, Vite, Pinia, Vue Router et PrimeVue (thème Aura). Il est compilé dans l'image
et servi par FastAPI (une seule origine, pas de CORS). En développement, Vite renvoie `/api` vers
le port 8000.
