# Recherches Immobilières

Veille immobilière auto-hébergée, pensée pour un NAS Synology. L'application collecte
périodiquement les annonces de **maisons et terrains à vendre**, garde l'historique des prix,
prévient le foyer des nouveautés et produit des rapports de marché.

> **État : lot 1 (socle).** Collecte, stockage, configuration et interface sont en place. Le
> regroupement des doublons, les alertes (e-mail, Telegram) et les métriques de marché arrivent
> aux lots 2 et 3 (voir la [feuille de route](#feuille-de-route)).

## Fonctionnement

```
 Portails (Leboncoin, SeLoger…) ──alertes e-mail──▶ boîte IMAP dédiée ─┐
 Sites d'agences / lotisseurs ───pages de résultats (scraping léger)────┤
                                                                          ▼
                                     worker (planification, connecteurs, stockage)
                                                                          │
                                              PostgreSQL + PostGIS ◀──────┘
                                                                          │
                          navigateur ◀── HTTPS (reverse proxy DSM) ── web (API FastAPI + front Vue)
```

- **Portails** : leurs CGU interdisent le scraping. On utilise donc leurs **alertes e-mail**,
  envoyées vers une boîte dédiée que l'application lit en IMAP.
- **Agences et lotisseurs** : un scraper générique, configurable depuis l'interface par des
  sélecteurs CSS. Il respecte `robots.txt` et espace ses requêtes.
- Chaque annonce est stockée avec ses **données brutes** (pour pouvoir la retraiter) et son
  **historique de prix**.

## Fonctionnalités du lot 1

- Connexion par compte du foyer, **double authentification TOTP obligatoire**, rôles
  administrateur et membre.
- **Sources** : 7 portails préconfigurés (alertes e-mail), ajout de sites d'agences. Pour chaque
  source : activation, fréquence, bouton « Tester », bouton « Collecter maintenant », état et
  erreurs. Une source est désactivée automatiquement après 5 échecs consécutifs.
- **Recherches** : types de biens, zone (communes, rayon ou départements), budget, surfaces,
  critères de terrain (constructible, viabilisé, PLU), énergie (DPE/GES), équipements,
  mots-clés, risques, réglages d'alerte.
- **Annonces collectées** : liste filtrable avec photo, prix, surfaces et lieu.
- **Journal** des collectes, sauvegarde quotidienne de la base (`pg_dump`, rotation).

## Fonctionnalités du lot 2a

- **Biens** : les annonces d'un même bien publiées sur plusieurs sites sont regroupées, avec
  l'historique des prix et les baisses.
- **Géocodage** à la commune, y compris les anciennes communes fusionnées.
- **Résultats** par recherche : onglets Nouveaux / À consulter / Favoris / Tous / Écartés, vue
  **pipeline** par statut, **carte** (Plan IGN), tri et filtres. Les critères que l'annonce ne
  permet pas de vérifier (DPE inconnu…) sont signalés « à vérifier ».
- **Fiche bien** : photos, caractéristiques, annonces par site, historique des prix, statut de
  suivi commun au foyer et notes.
- **Appareils de confiance** : le code 2FA n'est redemandé que tous les X jours (réglable).

## Démarrage rapide (développement)

Prérequis : Docker, [uv](https://docs.astral.sh/uv/), Node 22.

```bash
docker run -d --name immo-db -e POSTGRES_USER=immo -e POSTGRES_PASSWORD=immo -e POSTGRES_DB=immo -p 5432:5432 postgis/postgis:16-3.4
```

```bash
cd backend && uv sync && cp ../.env.example .env
```

Dans `backend/.env`, renseignez au minimum :
`DATABASE_URL=postgresql+psycopg://immo:immo@localhost:5432/immo`, `SECRET_KEY=dev`,
`COOKIE_SECURE=false`, `ENVIRONMENT=development`, `LOG_JSON=false`. Puis :

```bash
uv run recherches-immo migrate && uv run recherches-immo seed
```

```bash
uv run recherches-immo create-admin --email vous@exemple.fr --name "Votre nom"
```

```bash
uv run uvicorn recherches_immo.api.app:create_app --factory --reload
```

```bash
uv run python -m recherches_immo.worker
```

```bash
cd frontend && npm install && npm run dev
```

L'interface est sur http://localhost:5173 et la documentation de l'API sur
http://localhost:8000/api/docs (en mode développement uniquement).

### Tests

```bash
cd backend && uv run pytest && uv run ruff check src tests && uv run mypy src
```

```bash
cd frontend && npm test && npm run typecheck
```

Les tests du backend utilisent la base `immo_test`, créée automatiquement
(`TEST_DATABASE_URL` pour en changer).

## Déploiement

Voir [docs/deploiement-nas.md](docs/deploiement-nas.md). La même image tourne sur un PC avec
`docker compose`.

## Documentation

- [Cadrage et décisions](docs/decisions.md) : choix validés en avant-projet et feuille de route détaillée.
- [Architecture](docs/architecture.md) : composants, modèle de données, points d'extension.
- [Sources](docs/sources.md) : liste initiale, configuration des alertes et des scrapers.
- [Déploiement sur le NAS](docs/deploiement-nas.md).
- [Recette sur l'environnement réel](docs/recette.md) : procédure de test avant validation
  d'une version, avec le script `scripts/verifier-installation.sh`.

## Feuille de route

| Lot | Contenu | État |
|---|---|---|
| 1 | Socle : Docker, BDD, auth + 2FA, sources, recherches, connecteurs e-mail et HTML, worker, CI | ✅ |
| 2a | Géocodage, dédoublonnage en « biens », historique des prix, matching des recherches, pages Résultats, Fiche bien, pipeline et notes, appareils de confiance | en recette |
| 2b | Alertes e-mail et Telegram, autres portails, agences du 49, constructeurs et lotisseurs | à venir |
| 3 | Import DVF (49), Géorisques, DPE ADEME, PLU, métriques et tableau de bord, score, rapport périodique configurable, module LLM optionnel | à venir |
| V2 | MailPlus sur le NAS, worker « lourd » (navigateur headless), notaires et enchères, fusion manuelle des doublons | plus tard |

## Licence

MIT
