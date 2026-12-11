# Cadrage et décisions

Ce document résume l'avant-projet : les décisions prises avec l'utilisateur et leurs raisons.
Pour l'architecture en place, voir [architecture.md](architecture.md).

## Décisions validées

| Sujet | Décision |
|---|---|
| Transaction | Achat uniquement |
| Types de biens | Maisons et terrains |
| Zone | Configurable pour chaque recherche : liste de communes, rayon autour d'un point, ou départements. Département principal : Maine-et-Loire (49) |
| Utilisateurs | Foyer de 2 à 5 comptes. Suivi et notes partagés |
| Collecte | Mix : alertes e-mail des portails lues en IMAP, plus un scraping léger des sites tolérants. Les grands portails interdisent le scraping et sont protégés par des anti-bots |
| Sources | Grands portails, via leurs alertes e-mail. Agences locales, constructeurs et lotisseurs pour les terrains, via scraping |
| Fréquence | Configurable pour chaque recherche et chaque source |
| Doublons | Un même bien publié sur plusieurs sites forme un seul « bien », avec l'historique de ses prix |
| Notifications | E-mail (SMTP) et Telegram : nouveau bien, baisse de prix au-delà d'un seuil |
| Rapports | E-mail HTML à fréquence configurable (quotidienne, hebdomadaire ou mensuelle, jour et heure au choix), archivé sur le site |
| Données de marché | Annonces collectées, DVF (prix de vente réels), Géorisques, DPE ADEME, PLU (Géoportail de l'urbanisme) |
| Accès | Internet via le reverse proxy DSM en HTTPS. Login + 2FA TOTP obligatoire |
| Nom d'hôte | Sous-domaine `immo.` du DDNS Synology. Le domaine racine est réservé à un futur portail qui regroupera les sites hébergés sur le NAS |
| Stack | API FastAPI + SPA Vue 3/Vite, PostgreSQL + PostGIS, GitHub Actions publiant sur GHCR |
| Filtres | Classiques (prix, surfaces, pièces, chambres, zone), terrain (surface, constructible, viabilisé, zone PLU), énergie et état (DPE/GES, travaux, année), équipements (garage, piscine, plain-pied, sous-sol, chauffage, assainissement), mots-clés à inclure ou exclure, exclusion des zones à risque |
| Suivi des biens | Pipeline de statuts : Nouveau → À consulter → Favori → Contacté → Visité → Offre / Écarté. Notes par membre du foyer |
| LLM | Module optionnel, désactivé par défaut. Extraction et résumé si une clé d'API est fournie |
| Livraison | Trois lots, chacun validé par une recette sur le NAS |

## Matériel et hébergement

- **NAS** : Synology **DS224+**, Celeron J4125 (4 cœurs, x86_64), **2 Go de RAM**.
- **Le NAS reste la cible**, plutôt qu'un PC. Le service doit tourner en continu pour les
  collectes planifiées et les alertes. Docker garantit que la même image tourne aussi sur un PC.
- **Budget mémoire** : environ 0,5 Go pour l'application et 0,6 à 0,8 Go pour DSM, ce qui
  tient dans 2 Go. Ni MailPlus ni navigateur headless en V1, car ce sont eux qui feraient
  déborder.
- **Boîte mail des alertes** : boîte externe dédiée en V1, créée par l'utilisateur et lue en
  IMAP avec un mot de passe d'application. Le passage à MailPlus sur le NAS est prévu en V2,
  idéalement avec 6 Go de RAM. Il suffira de changer les paramètres IMAP.

## Feuille de route

### Lot 1 — Socle (fusionné le 11/12/2026, PR JoyceLG/Recherches_Immo#1)
Docker et compose, base et migrations, authentification avec 2FA, comptes, sources, recherches,
connecteurs e-mail (Leboncoin, SeLoger, parser générique) et HTML d'agence, worker et journal
des jobs, sauvegardes, CI, documentation et procédure de recette.

### Lot 2 — Biens et alertes
Livré en deux pull requests, chacune avec sa recette sur le NAS.

**Lot 2a — Biens et résultats** (en recette, branche `claude/lot2-biens-alertes`)
- Géocodage via la BAN / Géoplateforme (centre de la commune quand l'adresse est inconnue).
- Dédoublonnage des annonces en « biens » (prix, surfaces, commune, similarité du texte,
  empreinte de la première photo) et historique des prix par bien.
- Matching des biens avec les critères de chaque recherche, y compris le rayon via PostGIS.
- Pages Résultats (liste, carte, onglets Nouveaux / À consulter / Favoris, vue pipeline),
  Fiche bien (photos, historique des prix, sources) et notes partagées.
- **Appareils de confiance pour la 2FA** : case « Faire confiance à cet appareil » à la saisie
  du code. Sur un appareil de confiance, seul le mot de passe est demandé ; le code TOTP est
  redemandé tous les X jours (30 par défaut, paramétrable par l'administrateur). Liste et
  révocation des appareils dans *Mon compte* ; tous sont révoqués au changement de mot de
  passe ou à la réinitialisation de la 2FA.

**Lot 2b — Alertes et sources**
- Notifications e-mail et Telegram : nouveau bien et baisse de prix au-delà de X %, envoyées
  immédiatement ou en résumé.
- Parsers des autres portails, agences du 49, constructeurs et lotisseurs.

**Décisions de cadrage (11/12/2026)**

| Sujet | Décision |
|---|---|
| Critère absent de l'annonce | Le bien reste dans les résultats avec un badge « à vérifier » (ex. DPE inconnu), repris dans les alertes. On ne rate rien, au prix de quelques faux positifs |
| Statut de suivi | Commun au foyer : un seul statut par bien, historique de qui l'a changé. Les notes sont signées par leur auteur |
| Destinataires des alertes | Chaque membre s'abonne aux recherches qui l'intéressent ; le créateur d'une recherche est abonné d'office |
| Résumé des nouveautés | Quotidien, à 19 h par défaut (heure modifiable) |
| Envoi des e-mails | SMTP de la boîte Gmail dédiée aux alertes (`smtp.gmail.com`, même mot de passe d'application que l'IMAP) |
| Appareils de confiance (2FA) | Demande du 11/12/2026 : ne plus redemander le code TOTP à chaque connexion sur un appareil de confiance, avec revalidation tous les X jours (paramétrable, 30 par défaut). Prévu au lot 2a |

### Lot 3 — Marché et rapports
- Import géo-DVF du 49.
- Enrichissements : Géorisques, DPE ADEME, PLU pour les terrains, avec mise en cache.
- Métriques et tableau de bord : €/m² médian des annonces comparé au DVF, volumes, délais,
  baisses.
- Score de pertinence d'un bien : prix comparé au marché et critères remplis.
- Rapport HTML à fréquence configurable.
- Module LLM optionnel.

### V2
MailPlus sur le NAS, worker « lourd » avec navigateur headless (sur le NAS avec plus de RAM,
ou sur le PC), sources notaires et enchères, fusion et séparation manuelles des doublons.

## Informations à fournir par l'utilisateur
Nom de domaine ou DDNS, identifiants IMAP de la boîte dédiée, serveur SMTP d'envoi, token du
bot Telegram et `chat_id` du foyer, communes et rayons des premières recherches, vrais e-mails
d'alerte (`.eml`) pour ajuster les parsers.
