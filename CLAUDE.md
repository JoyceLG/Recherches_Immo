# CLAUDE.md — Recherches Immobilières

Mémoire du projet pour les sessions Claude Code. À lire avec `docs/decisions.md`, qui contient
le cadrage et les choix validés.

## Utilisateur et façon de travailler
- L'utilisateur est un homme : accorder au masculin. Toujours répondre en français.
- Interface, documentation, messages de commit et PR : en français.
- Livraison par lots, chacun sur sa branche `claude/<sujet>` avec une PR. L'utilisateur fait la
  recette sur son NAS (`docs/recette.md`) avant de fusionner. Ne jamais pousser sur `main`.
- Poser les questions de cadrage avant de coder un nouveau lot. Ne rien installer sur le poste
  sans son accord.

## Le projet
Application auto-hébergée qui recherche périodiquement des **maisons et terrains à l'achat en
Maine-et-Loire (49)** pour un foyer de 2 à 5 personnes : collecte, suivi des prix, alertes,
rapports et métriques de marché.

- **Cible** : Synology DS224+ (Celeron J4125, x86_64, **2 Go de RAM**), Container Manager, exposé
  sur Internet via le reverse proxy DSM (HTTPS) avec login + 2FA TOTP.
- **Budget mémoire** : db 320 Mo, web 256 Mo, worker 256 Mo (limites dans `compose.yaml`).
  Pas de navigateur headless ni de MailPlus en V1.
- **Collecte** : alertes e-mail des portails lues en IMAP (lecture seule) sur une boîte externe
  dédiée, plus un scraping léger de sites d'agences (robots.txt, délai par hôte).

## Stack et arborescence
- `backend/` : Python 3.12, uv, FastAPI (endpoints synchrones), SQLAlchemy 2, Alembic,
  PostgreSQL 16 + PostGIS (GeoAlchemy2), pydantic v2, APScheduler 3, httpx, selectolax (lexbor),
  structlog. Code dans `src/recherches_immo/` :
  - `core/` : config, base, sécurité ;
  - `domain/` : enums et modèles ORM ; `schemas/` : Pydantic (dont `SearchCriteria`) ;
  - `connectors/` : registre de plugins `@register`, `email_alerts/` (IMAP + un parser par
    portail), `scrapers/` (`html_list` configurable par sélecteurs CSS) ;
  - `pipeline/` : normalisation, ingestion, `features` (caractéristiques des textes), `dedup`
    (score de dédoublonnage), `matching` (critères → « à vérifier ») ;
  - `services/` : collecte, sauvegarde, seed, géo, `geocoding`, `photos` (dHash),
    `properties` (annonces → biens → recherches, appelé par le worker), `devices` (2FA) ;
  - `api/` : application et routers ; `worker/` : planificateur ; `cli.py`.
- `frontend/` : Vue 3 + TypeScript + Vite + Pinia + vue-router + PrimeVue 4 (thème Aura).
- Une seule image Docker pour les rôles `web`, `worker` et `cli` (`docker/entrypoint.sh`).
  La table `job_requests` sert de file entre le web et le worker.
- Le détail est dans `docs/architecture.md`.

## Commandes
- Base de dev :
  `docker run -d --name immo-db -e POSTGRES_USER=immo -e POSTGRES_PASSWORD=immo -e POSTGRES_DB=immo -p 5432:5432 postgis/postgis:16-3.4`
- Backend : `cd backend && uv sync`, puis
  `uv run pytest && uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy src`.
  Les tests créent eux-mêmes la base `immo_test`.
- Migrations : `uv run alembic revision --autogenerate -m "..."`, puis `uv run alembic check`
  (doit répondre « No new upgrade operations detected »).
- Frontend : `cd frontend && npm ci && npm test && npm run typecheck && npm run build`.
- CLI : `uv run recherches-immo migrate | seed | create-admin | check-imap | wait-schema |
  reread-emails --source <code>` (relire les e-mails d'une source après une correction de
  parser ; sur le NAS : `sudo docker exec recherches-immo-worker-1 recherches-immo
  reread-emails --source email_seloger`).

## Pièges connus
- **Le dépôt Git est au format SHA-256.** Il faut Git ≥ 2.45. `actions/checkout` ne le gère
  pas : la CI récupère le code avec git directement (`.github/workflows/ci.yml`).
- La CI publie l'image `ghcr.io/joycelg/recherches_immo` avec le tag `latest` sur `main`,
  `pr-<N>` sur les PR et `sha-<court>`. L'image cible uniquement `linux/amd64`.
- Une recherche IMAP par expéditeur (`FROM`) n'est pas fiable selon les serveurs : le filtre
  des expéditeurs se fait côté client (`imap_client.py`).
- Les e-mails SeLoger n'ont que des liens de suivi opaques (`click.by.seloger.com`) : le parser
  résout le lien « Voir l'annonce » (`connectors/email_alerts/links.py`) en lisant l'en-tête
  `Location`, sans suivre la redirection. Ne jamais requêter seloger.com (anti-bot, 403).
- Parsers à liens de suivi : tester aussi un e-mail à **une seule** annonce (la carte ne doit
  pas englober l'en-tête et le pied de page de l'e-mail, cf. `_tracked_block`).
- Avant de valider un scraper, vérifier que la page 2 diffère de la page 1 : beaucoup de sites
  d'agence paginent en JavaScript (alors `max_pages: 1`, tri par date).
- email-validator refuse les domaines `.test` : les tests utilisent `@foyer.fr`.
- Au démarrage, le worker attend que la base soit migrée (`wait-schema`). Garder cet ordre.
- Ne jamais commiter de secret : `.env` est ignoré, seul `.env.example` est versionné.

## État au 11/12/2026
- Lot 1 (socle) fusionné dans `main` (PR JoyceLG/Recherches_Immo#1). En service sur le NAS en
  HTTPS sur un sous-domaine `immo.` du DDNS Synology ; recette faite : script de vérification
  sans échec, scraper d'agence validé. Sections 2, 3 (alertes réelles), 5 et 6 de la recette
  encore à dérouler en usage.
- Correctif SeLoger fusionné (PR JoyceLG/Recherches_Immo#2) : liens de suivi résolus, offres
  seloger-construire, relecture des e-mails non reconnus. Validé sur le NAS (⚡ Tester : 5
  annonces sur un vrai e-mail).
- Lot 2 cadré (`docs/decisions.md`) et découpé en 2a (biens et résultats) puis 2b (alertes et
  sources). Lot 2a développé sur `claude/lot2-biens-alertes` (migration 0002), en recette.
  Vérifié en local sur des données réelles (agence + e-mail SeLoger) : 22/22 annonces
  géocodées, empreintes photo OK. Les pages du front n'ont pas pu être vues dans un navigateur
  (extension Chrome indisponible) : à contrôler pendant la recette.
- À suivre :
  - ajuster les parsers Leboncoin et SeLoger avec de vrais e-mails `.eml` (ils ont été
    écrits sur des exemples reconstitués) ;
  - renseigner les expressions régulières des autres portails (`docs/sources.md`) ;
  - ajouter les agences du 49 (une première agence, configurée et testée, est dans la recette).

## Pièges vus en recette NAS
- Dossier `backups` : sur un partage Synology, ce sont les ACL héritées qui comptent ; il faut
  une règle « Everyone » lecture/écriture (File Station), un `chown` ne suffit pas.
- Ne jamais versionner le domaine personnel ni l'adresse de la boîte d'alertes (dépôt public) :
  les notes personnelles vont dans des fichiers `*.local.md`, ignorés par Git.
- Leboncoin : un seul compte par numéro de téléphone. Les alertes sont redirigées depuis une
  boîte perso par une règle « Rediriger vers » (pas « Transférer », qui change l'expéditeur).
