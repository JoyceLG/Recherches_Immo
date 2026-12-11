# Recette sur l'environnement réel (NAS)

Cette procédure valide une version avant de fusionner sa pull request. Comptez environ 1 h pour
l'installation et les tests, puis 24 à 48 h d'observation (alertes réelles, sauvegarde de la
nuit).

Chaque étape indique le **résultat attendu**. Notez les écarts dans la pull request, avec une
capture et les logs si possible.

## 0. Préparer la version à tester

À chaque pull request, la CI publie une image de recette `pr-<numéro>`, par exemple `pr-1` (onglet
*Checks* de la PR : job « image » au vert).

1. Suivez [deploiement-nas.md](deploiement-nas.md), étapes 1 à 4, avec `IMAGE_TAG=pr-1` dans
   `.env`.
2. Copiez aussi `scripts/verifier-installation.sh` dans le dossier du projet.

> Pour un premier essai sans Internet ni reverse proxy, vous pouvez mettre
> `COOKIE_SECURE=false` et passer par un tunnel SSH :
> `ssh -L 8000:127.0.0.1:8000 admin@nas`, puis ouvrir http://localhost:8000. Remettez `true`
> avant l'ouverture sur Internet.

## 1. Vérification automatique

En SSH, depuis `/volume1/docker/recherches-immo` :

```bash
sudo sh verifier-installation.sh
```

**Attendu :** `0 échec(s)`. Le script contrôle les conteneurs, l'API, la protection des données,
l'accès public HTTPS et ses en-têtes de sécurité, le dossier de sauvegarde, `pg_dump`, les logs
du worker, la connexion IMAP (avec le nombre d'e-mails par portail) et la mémoire.

Relancez-le après chaque étape importante (reverse proxy, alertes créées, lendemain matin).

## 2. Comptes et sécurité

| # | Action | Résultat attendu |
|---|---|---|
| 2.1 | Créer l'admin (`create-admin`, étape 5 du guide), se connecter | Écran de configuration de la 2FA avec QR code |
| 2.2 | Scanner le QR code, saisir le code | Arrivée sur le tableau de bord |
| 2.3 | Se déconnecter, se reconnecter | Code à 6 chiffres demandé après le mot de passe |
| 2.4 | 5 mauvais mots de passe de suite | 6ᵉ essai refusé : « Trop de tentatives » pendant 15 min |
| 2.5 | *Utilisateurs* › ajouter un membre ; se connecter avec lui (navigation privée) | 2FA imposée ; le menu *Utilisateurs* est absent pour un membre |
| 2.6 | *Mon compte* › changer de mot de passe | L'autre session ouverte (autre navigateur) est déconnectée |
| 2.7 | En admin : réinitialiser la 2FA du membre | Le membre doit la reconfigurer à sa prochaine connexion |
| 2.8 | Depuis un téléphone en 4G : ouvrir `https://immo.votre-nom.synology.me` | Cadenas valide, page de connexion |
| 2.9 | Ouvrir `https://immo.votre-nom.synology.me/api/docs` | Page « Not Found » (documentation désactivée) |
| 2.10 | Connexion : cocher « Faire confiance à cet appareil » à la saisie du code ; se déconnecter, se reconnecter | Seul le mot de passe est demandé ; *Mon compte* liste l'appareil (« Cet appareil ») |
| 2.11 | Depuis un autre navigateur ou en navigation privée | Le code reste demandé |
| 2.12 | *Mon compte* › retirer l'appareil, puis se reconnecter | Le code est de nouveau demandé |
| 2.13 | *Utilisateurs* › *Appareils de confiance* : mettre 0 jour | La case n'est plus proposée à la saisie du code ; remettre 30 |

## 3. Boîte mail et alertes des portails

1. Créez les alertes sur **Leboncoin** et **SeLoger** avec l'adresse de la boîte dédiée :
   achat, maison et terrain, Maine-et-Loire ou vos communes, envoi immédiat. Élargissez un peu
   les critères pour recevoir des e-mails rapidement.
2. Attendez le premier e-mail de chaque portail, puis :

| # | Action | Résultat attendu |
|---|---|---|
| 3.1 | `sudo docker exec recherches-immo-worker-1 recherches-immo check-imap` | Connexion OK ; au moins 1 e-mail pour Leboncoin et SeLoger |
| 3.2 | *Sources* › Leboncoin › ⚡ *Tester* | « N annonce(s) reconnue(s) » ; titres, prix, surfaces et villes cohérents avec l'e-mail |
| 3.3 | Même test pour SeLoger | Idem |
| 3.4 | Activer les deux sources, puis ▶ *Collecter maintenant* | Dans la minute, *Journal* : collecte « Manuel », statut « Réussie » |
| 3.5 | *Annonces* | Les annonces apparaissent, avec photo et lien vers le portail |
| 3.6 | Relancer ▶ *Collecter maintenant* | « Nouvelles : 0 » (les e-mails déjà traités sont ignorés) |
| 3.7 | Le lendemain | Collectes planifiées chaque heure dans le *Journal*, nouvelles annonces ajoutées |

**Contrôle de qualité de l'extraction** : comparez 5 annonces avec leurs e-mails (prix, surface
habitable, terrain, ville, type). Signalez tout écart et joignez l'e-mail d'origine.

**Pour améliorer les parsers**, envoyez-moi 1 ou 2 vrais e-mails d'alerte par portail. Dans
Gmail : *⋮ › Télécharger le message* (fichier `.eml`). Retirez les données personnelles (votre
adresse, les liens de désinscription). Ils serviront de fixtures de test.

### Autres portails (facultatif à ce stade)

Pour Bien'ici, Logic-Immo, etc. : créez l'alerte, attendez un e-mail, puis renseignez
`listing_url_regex` dans la source (procédure dans [sources.md](sources.md)) et testez avec ⚡.
Si ça bloque, envoyez-moi l'e-mail : je fournirai la regex.

## 4. Site d'une agence (scraper)

| # | Action | Résultat attendu |
|---|---|---|
| 4.1 | Choisir une agence du 49 ; vérifier son `robots.txt` (`https://site/robots.txt`) | Pas de `Disallow` sur les pages de résultats |
| 4.2 | *Sources* › *Nouvelle source* (connecteur « Page de résultats HTML »), régler les sélecteurs ([sources.md](sources.md)) | Enregistrement accepté |
| 4.3 | ⚡ *Tester* | Annonces reconnues, prix et surfaces corrects |
| 4.4 | Activer la source (toutes les 6 h), attendre une collecte | *Journal* : « Réussie » |

Si la page de résultats est vide sans JavaScript, notez le site : il relèvera du worker
« navigateur » (V2).

## 5. Recherches

| # | Action | Résultat attendu |
|---|---|---|
| 5.1 | *Recherches* › *Nouvelle recherche*, zone « Communes » : taper « Angers » | Suggestions de communes avec code postal |
| 5.2 | Zone « Rayon » autour d'une commune, 20 km, budget, 3 chambres, DPE ≤ D, exclure « viager » | Enregistrement, la recherche apparaît dans la liste |
| 5.3 | Rouvrir la recherche | Toutes les valeurs saisies sont conservées |
| 5.4 | Mettre en pause, réactiver, supprimer une recherche de test | OK |

Les alertes (e-mail, Telegram) arrivent au lot 2b.

## 5 bis. Biens et résultats (lot 2a)

Au premier démarrage de la version, le worker traite toutes les annonces déjà collectées
(géocodage, regroupement, rapprochement des recherches) : comptez quelques minutes.

| # | Action | Résultat attendu |
|---|---|---|
| 5b.1 | *Résultats*, « Tous les biens » | Les biens apparaissent avec photo, prix, surfaces, commune (noms officiels, accents compris) |
| 5b.2 | Choisir une recherche dans la liste en haut | Seuls les biens correspondants ; les critères invérifiables sont listés en jaune (« DPE inconnu »…) |
| 5b.3 | Vérifier 3 biens écartés à tort ou retenus à tort | Aucun : un bien n'est écarté que si une information connue contredit un critère |
| 5b.4 | Un même bien publié par l'agence et sur un portail | Un seul bien, badge « 2 sites », les deux annonces dans la fiche |
| 5b.5 | Onglet *Carte* | Fond IGN, points colorés par statut au centre des communes ; clic → fiche |
| 5b.6 | Fiche : changer le statut en « Favori », ajouter une note | Statut et note visibles par les autres membres, avec auteur et date ; onglet *Favoris* à jour |
| 5b.7 | Onglet *Pipeline* | Une colonne par statut ; changer le statut d'une carte la déplace |
| 5b.8 | Modifier le budget d'une recherche, attendre une minute | Les résultats de la recherche sont recalculés |
| 5b.9 | Le lendemain : une annonce dont le prix a baissé | Badge « −x % » sur la carte, point ajouté à l'historique des prix de la fiche |
| 5b.10 | Écarter un bien, puis onglet *Écartés* › « Reprendre » | Le bien quitte *Écartés* et revient dans *À consulter* ; l'historique des statuts garde la trace |

Signalez tout regroupement erroné (deux biens différents fusionnés, ou un même bien en double)
avec les deux fiches : les seuils du dédoublonnage s'ajustent.

## 6. Robustesse

| # | Action | Résultat attendu |
|---|---|---|
| 6.1 | *Container Manager* › redémarrer le projet | Tout revient ; le *Journal* reprend ; aucune donnée perdue |
| 6.2 | Redémarrer le NAS | Les conteneurs redémarrent seuls (`restart: unless-stopped`) |
| 6.3 | Mettre un faux `IMAP_PASSWORD` dans `.env`, puis `sudo docker compose up -d` (recrée les conteneurs) ; cliquer 5 fois sur ▶ *Collecter maintenant* pour Leboncoin, en attendant chaque exécution | Erreur visible sur la source et le tableau de bord ; source désactivée automatiquement au 5ᵉ échec. Remettre le bon mot de passe, `up -d`, réactiver la source |
| 6.4 | Le lendemain : `ls backups/` | Un fichier `immo-AAAAMMJJ-0317.dump` |
| 6.5 | Test de restauration (facultatif) : voir deploiement-nas.md, étape 8 | Données restaurées à l'identique |

## 7. Ressources

Après 24 h, dans le *Moniteur de ressources* de DSM et avec le script de vérification :

- **Attendu :** web et worker entre 60 et 150 Mo, base 50 à 200 Mo ; au moins 300 Mo de RAM
  libre sur le NAS ; CPU au repos proche de 0, avec de brefs pics lors des collectes.

## 8. Validation

La version est validée si :

- `verifier-installation.sh` affiche 0 échec ;
- les sections 2, 3 (Leboncoin et SeLoger), 5, 5 bis (à partir du lot 2a) et 6 sont
  conformes ;
- aucun écart bloquant n'est relevé sur l'extraction des annonces.

Fusionnez alors la pull request : l'image `latest` est publiée. Repassez ensuite
`IMAGE_TAG=latest` (ou le tag de version) dans `.env` et mettez à jour (deploiement-nas.md,
étape 7).

## Informations utiles en cas de problème

```bash
sudo docker compose logs --since 2h web worker > logs-recherches-immo.txt
```

Joignez ce fichier, la sortie de `verifier-installation.sh` et une capture. Les logs ne
contiennent pas de mot de passe ; relisez-les quand même avant de les partager.
