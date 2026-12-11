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
| SeLoger | `seloger.com` | `seloger` | prêt |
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

> Les parsers Leboncoin et SeLoger ont été écrits à partir d'e-mails d'exemple reconstitués.
> Dès réception des premiers vrais e-mails, ajoutez-en un (anonymisé) dans
> `backend/tests/fixtures/emails/` et ajustez le parser si besoin. La méthode d'extraction (un
> bloc HTML par lien d'annonce) résiste bien aux changements de mise en page.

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
2. `item_selector` : l'élément qui entoure une annonce (une « carte »).
3. `fields` : sélecteurs relatifs à la carte. Le suffixe `@attr` lit un attribut. Un champ absent
   est déduit du texte de la carte (prix, surfaces, pièces, ville, DPE).
4. `external_id_regex` : extrait l'identifiant stable de l'annonce depuis son URL.
5. « Tester » affiche les 5 premières annonces reconnues sans rien enregistrer.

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
