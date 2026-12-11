# Sources

## Principe

| Famille | Méthode | Pourquoi |
|---|---|---|
| Grands portails | **Alertes e-mail** lues en IMAP | Le scraping est interdit par leurs CGU et bloqué par des anti-bots. Les alertes sont un usage normal du service. |
| Agences et lotisseurs | **Scraping léger** des pages de résultats | Peu d'annonces, des sites simples. Les requêtes respectent `robots.txt` et sont espacées (5 s par défaut). |

Avant d'activer un scraper, vérifiez les CGU et le `robots.txt` du site. En cas de doute,
préférez les alertes e-mail du site quand elles existent.

## Portails (préconfigurés, désactivés au départ)

| Source | Expéditeur filtré | Parser | État |
|---|---|---|---|
| Leboncoin | `leboncoin.fr` | `leboncoin` | prêt |
| SeLoger | `seloger.com` | `seloger` | prêt (liens de suivi résolus) |
| Bien'ici | `bienici.com` | `generic` | regex à renseigner |
| Logic-Immo | `logic-immo.com` | `generic` | regex à renseigner |
| Ouest-France Immo | `ouestfrance-immo.com` | `generic` | regex à renseigner |
| Figaro Immobilier | `lefigaro.fr` | `generic` | regex à renseigner |
| Green-Acres | `green-acres.com`, `green-acres.fr` | `generic` | regex à renseigner |

### Mise en place d'un portail

1. Créez un compte sur le portail avec l'adresse de la **boîte dédiée**.
2. Créez une alerte (achat, maison et/ou terrain, vos communes, votre budget), envoi immédiat ou
   quotidien. Les critères fins (DPE, mots-clés…) seront appliqués par l'application.
3. Dans **Sources**, activez la source du portail. Le bouton « Tester » lit les 3 derniers
   e-mails sans rien enregistrer.
4. **Parser `generic`** : dès le premier e-mail reçu, regardez l'adresse d'un lien d'annonce et
   renseignez `listing_url_regex`. C'est une expression régulière dont le premier groupe est
   l'identifiant de l'annonce, par exemple `bienici\.com/annonce/vente/[^/]+/[^/]+/([\w-]+)`.
   Les liens de suivi (redirections) sont décodés automatiquement.

> Le parser Leboncoin a été écrit à partir d'un e-mail d'exemple reconstitué. Dès réception
> des premiers vrais e-mails, ajoutez-en un (anonymisé) dans `backend/tests/fixtures/emails/`
> et ajustez le parser si besoin. La méthode d'extraction (un bloc HTML par lien d'annonce)
> résiste bien aux changements de mise en page.

**SeLoger** (vérifié sur un vrai e-mail en décembre 2026) : tous les liens de l'e-mail passent
par le service de suivi `click.by.seloger.com`, sans l'adresse de l'annonce. Le parser repère
chaque annonce par son lien « Voir l'annonce » et demande au service de suivi l'adresse de
destination (une requête par annonce, sans suivre la redirection : la page de SeLoger n'est
jamais chargée). La surface habitable est déduite du prix et du prix au m² affiché ; les offres
« Terrain+Maison » des constructeurs mènent au site seloger-construire et sont classées en
maisons. Une destination d'un format inconnu ne bloque pas l'e-mail : l'annonce est gardée avec
son adresse réelle.

Un e-mail non reconnu ou en erreur (lien de suivi injoignable, parser à corriger) est relu à
chaque collecte tant qu'il a moins de `IMAP_LOOKBACK_DAYS` jours : une correction de parser
s'applique donc aux e-mails déjà reçus.

Pour relire des e-mails **déjà traités** (annonces extraites mais mal lues), en SSH sur le NAS :

```bash
sudo docker exec recherches-immo-worker-1 recherches-immo reread-emails --source email_seloger
```

Les e-mails de la source encore dans la fenêtre de lecture sont relus à la collecte suivante,
lancée dans la minute. Les annonces existantes sont corrigées sur place, sans doublon. Les codes
des sources e-mail sont `email_leboncoin`, `email_seloger`, `email_bienici`, etc.

## Agences et lotisseurs du Maine-et-Loire (à configurer)

Réseaux à couvrir en priorité, avec la page de résultats filtrée sur « vente, maison/terrain,
Maine-et-Loire » :

- Orpi, Century 21, Laforêt, Guy Hoquet, Square Habitat (Crédit Agricole Anjou Maine) ;
- agences indépendantes de votre secteur ;
- terrains : aménageurs et lotisseurs locaux, constructeurs de maisons proposant des terrains.

Ces sites n'ont pas pu être consultés depuis l'environnement de développement. Leurs sélecteurs
CSS sont donc à établir lors de la mise en service, en suivant la méthode ci-dessous.

### Configurer un scraper `html_list`

```json
{
  "start_urls": ["https://www.agence-exemple.fr/vente/maison/maine-et-loire"],
  "item_selector": ".annonce",
  "link_selector": "a[href]",
  "fields": {
    "title": ".titre",
    "price": ".prix",
    "surface": ".surface",
    "location": ".ville",
    "image": "img@src"
  },
  "external_id_regex": "(\\d{4,})(?:\\D*)$",
  "next_page_selector": "a.page-suivante",
  "max_pages": 3,
  "min_delay_s": 5
}
```

1. Ouvrez la page de résultats dans un navigateur, puis l'inspecteur (clic droit → Inspecter).
   Triez-la par **date (plus récentes d'abord)** si le site le permet.
2. `item_selector` : l'élément qui entoure une annonce (une « carte »).
3. `fields` : sélecteurs relatifs à la carte. Le suffixe `@attr` lit un attribut. Un champ absent
   est déduit du texte de la carte (prix, surfaces, pièces, ville, DPE).
4. `external_id_regex` : extrait l'identifiant stable de l'annonce depuis son URL.
5. **Pagination** : ouvrez la page 2 avec JavaScript désactivé (ou comparez ses premières
   annonces avec celles de la page 1). Si c'est la même liste, la pagination se fait en
   JavaScript : supprimez `next_page_selector`, mettez `max_pages` à 1 et gardez le tri par date.
   La collecte régulière de la première page suffit alors pour repérer les nouveautés.
6. « Tester » affiche les 5 premières annonces reconnues sans rien enregistrer.

#### Exemple réel : agence Nicole Joubert (Angers et alentours)

Site WordPress, annonces en HTML, pagination en JavaScript, tri par défaut « Plus récents ».
Une page de départ par type de bien (le filtre du site n'en accepte qu'un) :

```json
{
  "start_urls": [
    "https://www.nicole-joubert.fr/nos-biens/?transaction=vente&type=maison&tri=recent",
    "https://www.nicole-joubert.fr/nos-biens/?transaction=vente&type=terrain&tri=recent"
  ],
  "item_selector": "article.card:not(.om-wall)",
  "link_selector": "a.card__link",
  "fields": {
    "title": ".title",
    "price": ".price",
    "surface": ".specs",
    "location": ".loc",
    "image": "img.lazyload@data-src"
  },
  "external_id_regex": "/annonces/([^/?#]+)/?$",
  "max_pages": 1,
  "min_delay_s": 5
}
```

Les photos sont chargées en différé : l'image réelle est dans `data-src`, pas dans `src`. Les
cartes `.om-wall` sont des encarts publicitaires.

Si un site affiche ses annonces en JavaScript (page vide sans navigateur), il faudra le worker
« navigateur » prévu en V2. Utilisez son alerte e-mail en attendant.

## Données ouvertes (lots 2 et 3)

| Donnée | Source | Usage |
|---|---|---|
| Communes, codes INSEE, centres | geo.api.gouv.fr | formulaire de recherche (déjà utilisé) |
| Géocodage | Base Adresse Nationale (Géoplateforme) | position des annonces, recherche par rayon |
| Ventes réelles | DVF géolocalisées (data.gouv.fr), département 49 | prix au m² vendu, comparables, tendance |
| Risques | API Géorisques | inondation, argiles… |
| DPE | API ADEME | DPE des logements |
| Urbanisme | API Carto, Géoportail de l'urbanisme | zone PLU des terrains |
