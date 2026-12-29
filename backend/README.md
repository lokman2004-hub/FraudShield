# Guide du backend FraudShield

Toutes les commandes partent de la racine du projet dans zsh. L’application cible une démonstration locale avec des données simulées.

## Installation et lancement

1. Démarrer Docker Desktop. Utiliser le Python 3.11 indiqué par `.python-version`. Installer les dépendances verrouillées et préparer la configuration.

   ```sh
   uv sync --locked
   test -f .env || sh init-env.sh
   docker compose config --quiet
   ```

   Le script existant crée uniquement un nouveau fichier, avec des valeurs aléatoires à la place des marqueurs de `.env.example`. Garder le fichier existant si PostgreSQL a déjà été initialisé. Un changement de mot de passe dans un fichier ne modifie pas le mot de passe déjà enregistré par PostgreSQL. Ne pas publier le fichier, ni le charger dans une interface utilisateur.

2. Vérifier la présence des trois artefacts de confiance, démarrer PostgreSQL 17, puis appliquer les migrations.

   ```sh
   ls artifacts/autoencodeur.pt artifacts/lstm.pt artifacts/pretraitement.json
   docker compose up -d --wait db
   uv run --locked --env-file .env alembic upgrade head
   uv run --locked --env-file .env alembic current
   uv run --locked --env-file .env alembic check
   ```

   Le service `db` du fichier Compose existant écoute sur `127.0.0.1:55432`. La révision `001` crée les imports, achats et alertes. La `002` ajoute les analystes et sessions. La `003` vérifie les compteurs et ajoute l’auteur de chaque nouvel import. Pour un ancien lot, l’auteur reste inconnu. Les versions `001` et `002` ont été reprises à l’identique depuis Git. Conserver le volume `pgdata` et le secret des cartes ensemble. Sauvegarder toute base importante avant migration.

3. Créer un compte si nécessaire, puis lancer le serveur.

   ```sh
   uv run --locked --env-file .env python -m backend.creer_analyste analyste@example.org
   uv run --locked --env-file .env uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
   ```

   Le mot de passe est saisi deux fois, sans affichage, entre 12 et 1 024 caractères. La commande refuse les adresses déjà utilisées. L’option `ANALYST_PASSWORD` est réservée à l’injection temporaire par un processus de test. Aucune inscription publique. Dans [Swagger](http://127.0.0.1:8000/docs), exécuter `POST /auth/login` avec les champs JSON `email` et `password`. Le navigateur conserve le cookie pour les appels suivants.

4. Pour arrêter proprement, utiliser Ctrl+C dans le terminal Uvicorn puis `docker compose stop db`. Au prochain démarrage, reprendre les étapes 2 et 3 en sautant la création du compte. Ne pas supprimer le volume.

### Configuration

| Variable | Rôle |
| --- | --- |
| `POSTGRES_PASSWORD` | Mot de passe utilisé par Compose lors de l’initialisation. |
| `DATABASE_URL` | URL PostgreSQL au format SQLAlchemy avec le pilote `postgresql+psycopg`. Le script emploie le même mot de passe que Compose. |
| `CARD_SECRET` | Clé aléatoire pour les empreintes HMAC. Générée à partir de 32 octets aléatoires. La modifier casserait le rapprochement historique et la déduplication. |
| `SESSION_MINUTES` | Expiration absolue des nouvelles sessions, 480 minutes par défaut. |
| `CORS_ORIGINS` | Origines explicites séparées par des virgules, par défaut `http://127.0.0.1:5173,http://localhost:5173`. Sans barre finale. |
| `MAX_CSV_BYTES` | 10 485 760 octets par défaut, soit 10 Mio. L’enveloppe multipart dispose de 64 Kio supplémentaires. |
| `MAX_CSV_ROWS` | 50 000 achats par fichier par défaut. La même borne s’applique séparément au nombre d’achats historiques chargés. |

Les réglages de l’assistant ont des valeurs par défaut, décrites dans [son guide](../ASSISTANT.md#réglages). Les trois derniers paramètres du tableau sont facultatifs. Pour les changer sans toucher au fichier existant, utiliser par exemple `export MAX_CSV_BYTES=5242880` avant de relancer Uvicorn. La génération de fiches utilise **ReportLab**, ajouté avec `uv add reportlab`. Elle dessine le PDF A4 en mémoire avec ses polices intégrées. uv a aussi résolu sa dépendance `charset-normalizer`. Les autres bibliothèques étaient déjà déclarées.

## Organisation

```text
backend/
├── creer_analyste.py
├── indexer_documents.py, essayer_mcp.py
├── app/
│   ├── main.py
│   ├── assistant/           graphe, routeur, outils, contrôles, mcp/ et rag/
│   ├── core/                config.py, security.py
│   ├── db/                  base.py, session.py
│   ├── models/              user.py, import_batch.py, transaction.py, alert.py
│   ├── schemas/             auth, user, import_batch, transaction, alert, page, dashboard, assistant
│   ├── api/
│   │   ├── dependencies.py
│   │   └── routes/          health, auth, imports, transactions, alerts, dashboard, assistant
│   ├── repositories/        accès aux quatre ressources et pagination
│   └── services/            auth, CSV, import, analyse, alertes, explications, PDF, dashboard, assistant
├── migrations/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/            001, 002_sessions, 003_auteur
└── tests/                   tests API, migrations, inférence, XAI, exports et parcours Chromium
```

`main.py` assemble l’application et charge le moteur une fois par processus. `core` centralise les réglages et la protection des identifiants. `db` fournit une session SQLAlchemy par requête. Les modèles ORM décrivent les tables et les schémas Pydantic définissent les données acceptées et renvoyées. Les routes vérifient les accès et délèguent le travail aux services. Les dépôts regroupent les requêtes SQL. Les fichiers dédiés au CSV et au PDF séparent la lecture et le rendu de l’analyse. Alembic fait évoluer le schéma. Les tests exercent toute la chaîne sur une base éphémère.

## Routes

Swagger est disponible sur `/docs`, le contrat JSON sur `/openapi.json` et ReDoc sur `/redoc`. Les données sont réservées aux analystes connectés.

| Méthode et chemin | Utilisation |
| --- | --- |
| `GET /health` | Public. Confirme que l’API répond. Aucun test de la base ou des modèles. |
| `POST /auth/login` | Public. Vérifie les identifiants et crée le cookie. |
| `GET /auth/me` | Renvoie id, email et expiration. |
| `POST /auth/logout` | Révoque le jeton et efface le cookie. Retour 204, même sans session. |
| `POST /imports` | Envoie le CSV multipart sous `fichier`. Retourne id, import_id, date, auteur, compteurs, seuils et aperçu. L’ancien chemin `POST /analyser` reste accepté. |
| `GET /imports` | Liste les lots, les plus récents en premier. |
| `GET /imports/{id}` | Détail du lot et dix premières nouvelles transactions au maximum. |
| `GET /transactions` | Liste les résultats par date d’achat décroissante. Filtre `import_id` facultatif. |
| `GET /transactions/{id}` | Montant, date, catégorie, scores, seuils, lot et déclencheur éventuel. |
| `GET /alertes` | Liste filtrée et triée des alertes. |
| `GET /alertes/{id}` | Scores, historique utilisé, explications ou raison de leur indisponibilité. L’id est celui de l’achat. |
| `GET /alertes/{id}/pdf` | Télécharge la fiche de l’alerte. |
| `GET /alertes/export.csv` | Exporte toutes les alertes du filtre, sans pagination. Réserver aux volumes modestes. |
| `GET /dashboard` | Statistiques de toute la base ou du lot `import_id`. |
| `GET /assistant` | État du modèle local et de l’index documentaire. |
| `POST /assistant/questions` | Pose une question. Réponse, origine, données, sources et limites. |
| `POST /mcp` | Serveur MCP en lecture seule. Jeton de session dans `Authorization: Bearer`. |

Les listes utilisent `page` à partir de 1 et `taille` de 1 à 100, par défaut 20. Réponse commune avec `items`, `total`, `page` et `taille`. Les alertes acceptent `import_id`, `debut` et `fin` au format AAAA-MM-JJ inclus, `modele` exact parmi `AE`, `LSTM`, `Duo`, `tri` parmi `date`, `montant`, `ae`, `lstm`, et `asc=true` pour l’ordre croissant. Exemple de filtre utilisable dans Swagger ou dans un client connecté, `/alertes?modele=LSTM&tri=montant&taille=10`.

Les erreurs métier renvoient un message français dans `detail`. Les codes principaux sont 401 pour une session invalide, 403 pour une origine refusée, 404 pour un objet inconnu, 413 pour une limite dépassée, 422 pour une saisie invalide, 500 pour une erreur de calcul et 503 pour un moteur ou une base indisponible. Si les modèles sont absents, les résultats déjà enregistrés restent consultables avec la base active. Restaurer les trois fichiers cohérents puis relancer l’API. Le chargeur contrôle notamment les dimensions, la finitude des poids, les indices et l’ordre lexical des catégories issu du notebook 02. Les poids actuels ne contiennent pas la liste des variables. Conserver le JSON et les deux modèles ensemble.

## Essai sur 100 achats

La commande de test isolée ci-dessous compare chaque score de l’API à celui de `AnalyseurFraude` sur les 100 premières transactions. Elle fonctionne sans lancer le service Compose du projet.

```sh
uv run --locked python -m pytest backend/tests/test_analysis.py::test_sparkov -q -s
```

Pour essayer l’interface Swagger sur la base locale, préparer un extrait privé. Cet essai ajoute un lot persistant et ses éventuels nouveaux achats.

```sh
DEMO=$(mktemp -d)
head -n 101 data/raw/fraudTest.csv > "$DEMO/fraudshield-100.csv"
printf '%s\n' "$DEMO/fraudshield-100.csv"
```

Dans Swagger, après connexion, ouvrir `POST /imports`, choisir **Try it out**, puis sélectionner le fichier avec Cmd+Maj+G et le chemin affiché. Exécuter la requête. Réutiliser `import_id` pour le tableau de bord, puis un id renvoyé par `GET /alertes` pour le détail et le PDF. Un deuxième envoi du même extrait doit donner 100 doublons. Supprimer ensuite la copie locale de l’extrait.

Pour un petit exemple sans données personnelles, le contenu suivant peut être enregistré dans `exemple.csv`. Les montants sont artificiels et servent à tester le circuit de traitement.

```csv
cc_num,trans_date_trans_time,amt,category,trans_num
000123,2020-06-21 10:30:00,14.50,home,demo-1
000123,2020-06-21 11:00:00,99999.00,shopping_net,demo-2
```

### Contrat CSV

Le fichier doit avoir l’extension `.csv`, être encodé en UTF-8 avec ou sans BOM et utiliser la virgule. En-têtes exacts et uniques, lignes de même largeur. Les espaces extérieurs des valeurs sont retirés. Le CSV complet de test dépasse les limites par défaut. Préférer de petits lots chronologiques.

| Champ | Validation |
| --- | --- |
| `cc_num` | Chiffres ASCII, lus en texte. `000123` et `123` restent deux cartes différentes. |
| `trans_date_trans_time` | Date civile valide au format `AAAA-MM-JJ HH:MM:SS`, sans fuseau ni fraction de seconde. Employer la même convention horaire pour tous les lots. |
| `amt` | Montant Sparkov en USD de 0 à 10¹⁵ inclus. Chiffres avec point décimal facultatif. Valeurs infinies, signe, exposant et virgule décimale refusés. |
| `category` | Libellé exact présent dans le fichier de prétraitement. |
| `trans_num` | Identifiant de transaction facultatif, utilisé seulement pour les doublons. |

Les quatre premières colonnes sont celles du moteur. Le contrat d’import impose aussi le format numérique des cartes, des montants bornés et des catégories connues pour éviter un encodage ambigu. Les autres champs, notamment `is_fraud`, sont ignorés. Les 14 catégories des artefacts actuellement fournis sont `entertainment`, `food_dining`, `gas_transport`, `grocery_net`, `grocery_pos`, `health_fitness`, `home`, `kids_pets`, `misc_net`, `misc_pos`, `personal_care`, `shopping_net`, `shopping_pos`, `travel`.

### Stockage, confidentialité et doublons

- Le mot de passe est haché avec Argon2id. Un jeton aléatoire de 32 octets est stocké dans un cookie `fraudshield_session` HttpOnly, SameSite Strict, Secure en HTTPS. PostgreSQL conserve son empreinte SHA-256 et son expiration. Ce choix permet de révoquer immédiatement la session à la déconnexion. Les sessions expirées sont refusées puis nettoyées lors des connexions et révocations.
- Tous les analystes ont accès à l’espace commun. Le service est prévu sur la boucle locale. Avant exposition publique, prévoir HTTPS obligatoire, limitation des tentatives, politiques d’accès, journal d’audit, gestion des secrets et politique de conservation.
- Le fichier source n’est pas archivé. Le lecteur multipart peut employer un fichier temporaire pendant la requête. Une empreinte HMAC-SHA256 stable sert à retrouver les achats d’une carte en base. Ni cette empreinte ni le numéro de carte ne sont renvoyés. Le montant, la catégorie et l’heure restent lisibles en base et dans les fiches. Cette pseudonymisation permet encore de relier des achats.
- La première occurrence de `trans_num` gagne, même si un montant change. Si ce champ manque ou est vide, la clé est calculée sur la carte pseudonymisée, la date, le montant numérique et la catégorie. Deux vrais achats identiques sans identifiant peuvent se confondre. Changer de méthode entre deux fichiers peut produire un doublon non reconnu. La clé reste unique en base. Les montants sont en double précision, adaptée au calcul de scores mais insuffisante pour une comptabilité exacte.
- Le serveur valide tout le CSV, puis sérialise les imports par verrou transactionnel PostgreSQL. Un échec annule toutes les écritures du lot. Un réimport valide crée un nouveau bilan, sans déplacer les anciens achats. Les erreurs de validation ne créent aucun lot. Les traitements sont synchrones et en mémoire.

## Soutenance

**Que regardent les modèles ?** Le même code `deep_learning/` sert à l’analyse directe et au backend. Le montant est centré et réduit avec la moyenne et l’écart type d’entraînement. L’heure et 14 indicateurs de catégorie complètent les 16 variables. L’autoencodeur divise l’heure par 23 et calcule la moyenne des erreurs au carré. Le LSTM utilise l’heure entière et applique une sigmoïde au score brut. Son score entre 0 et 1 n’a pas été calibré comme probabilité. Chaque modèle déclenche si son score dépasse strictement son seuil chargé depuis le fichier de poids. Avec les fichiers vérifiés, les seuils sont environ 0,064894 et 0,633228.

**Comment éviter de regarder le futur ?** Pour chaque cible, l’API combine les achats connus en base et les nouvelles lignes uniques du CSV. Le moteur trie par date, conserve les neuf derniers achats de la même carte strictement antérieurs puis ajoute la cible. Les achats au même instant que la cible sont exclus. Pour une cible plus tardive, ces ex æquo gardent l’ordre d’insertion, puis l’ordre du fichier. Sans historique, seule la cible est réelle. Les autres positions sont remplies de zéros et le LSTM lit la dernière position réelle. Un import rétroactif enrichit les analyses suivantes. Les anciens scores restent figés avec la liste des achats utilisée à l’époque. Les historiques d’entraînement et de validation du notebook 05 ne sont pas ajoutés automatiquement. Le contexte diffère donc de l’évaluation complète.

**Comment lire une alerte ?** Voir [les méthodes XAI et les exemples de réponse](#xai-des-alertes). Une transaction donne au maximum une alerte. `AE` désigne l’autoencodeur seul, `LSTM` le LSTM seul, `Duo` un dépassement des deux seuils. Pour expliquer les deux scores, le serveur vérifie l’empreinte des artefacts et rejoue la séquence enregistrée. Il refuse de fournir des contributions quand les scores ne correspondent plus. L’autoencodeur détaille les 16 contributions à l’erreur moyenne et en affiche cinq dans le PDF. Le LSTM utilise les gradients intégrés de Captum sur 128 étapes depuis une référence nulle, comme dans le notebook 05. Le PDF affiche les huit contributions les plus fortes en valeur absolue avec leur signe. La position 0 est la cible, −1 l’achat précédent. Le signe indique le sens de la contribution au score brut. L’écart d’approximation porte sur toutes les contributions. La référence est artificielle et la sélection affichée est partielle. Aucune contribution ne démontre une cause ou une fraude. Le PDF rappelle le rôle de l’analyste.

**Que mesure le tableau de bord ?** `transactions` compte les achats uniques, `alertes` les achats signalés et `taux_alertes_pct` vaut 100 × alertes / transactions, avec 0 pour un ensemble vide. Les trois compteurs `ae_seul`, `lstm_seul` et `duo` sont disjoints. Pour compter tous les déclenchements d’un modèle, ajouter `duo` à son compteur seul. La série `evolution` donne les deux effectifs par jour d’achat, y compris les jours actifs sans alerte. Les jours sans transaction sont absents. Le filtrage par lot ne compte que ses nouveaux achats. Le taux d’alertes ne mesure ni le taux de fraude confirmé ni la précision.

## Tests

Le [rapport d’audit](../AUDIT.md) donne les commandes de démonstration isolée, d’évaluation complète hors ligne et de test Chromium. La commande de démonstration utilise des ports libres et une base en mémoire.

Docker Desktop doit être actif. Le jeu de test exige les trois artefacts et `data/raw/fraudTest.csv`. Les tests lancent un conteneur éphémère `postgres:17-alpine` avec un répertoire PostgreSQL en mémoire sur un port local libre avec un mot de passe généré. Ils ignorent la base applicative, utilisent des schémas de test séparés et arrêtent le conteneur à la fin.

```sh
uv run --locked python -m pytest backend/tests -q -s
uv run --locked ruff check backend
uv run --locked ruff format --check backend
```

La suite couvre les sessions, les origines, le compte local, Swagger, les imports et erreurs, la persistance, les doublons, les séquences, les scores réels, le tableau de bord, la XAI, le PDF et les migrations. Sur les 100 premières transactions du fichier local avec historique vide, le moteur et l’API ont produit 0 alerte AE, 9 LSTM et 9 au total. La comparaison utilise les scores calculés à l’exécution. Le résultat dépend des poids, de l’échantillon, des achats disponibles et des arrondis numériques. Ce petit contrôle d’intégration ne mesure pas la performance du modèle sur tout Sparkov.

## XAI des alertes

Une alerte signale un dépassement de seuil. La XAI aide à voir ce que le modèle a mal reconstruit ou quels éléments de la séquence ont contribué à sa sortie. Elle ne détermine pas si la transaction est frauduleuse. Les deux scores ont des échelles différentes. Éviter de les additionner ou de comparer directement leurs valeurs.

### Rejouer une alerte

1. L’import conserve les scores, les seuils du lot, le déclencheur (`AE`, `LSTM` ou `Duo`), l’empreinte SHA-256 des trois artefacts et les identifiants ordonnés des achats utilisés, cible comprise. L’application charge les fichiers une fois au démarrage. Un changement sur disque prend effet après redémarrage.
2. Le serveur lit la trace et contrôle la carte pseudonymisée, la cible, les dates, l’ordre et l’absence de doublons. Une requête indépendante retrouve les neuf derniers achats strictement antérieurs de la même carte parmi les lots disponibles à l’époque. Elle inclut le lot de la cible, y compris les lignes situées après elle dans le CSV, et exclut les imports ultérieurs. Ce contrôle repose sur la sérialisation des imports et leurs identifiants croissants. Les ex æquo antérieurs gardent l’ordre d’insertion. Deux achats simultanés ne se voient pas mutuellement.
3. Le serveur compare la version des artefacts et les seuils, vérifie les déclencheurs, puis réutilise `preparer_transactions` et `construire_sequences`. Les positions réelles doivent correspondre aux identifiants archivés. Le code compare ensuite les deux scores rejoués aux scores stockés. Les calculs en float32 peuvent varier légèrement entre une transaction isolée et un lot. La tolérance absolue est de 10⁻⁵ pour le LSTM. Pour l’autoencodeur, elle est de 10⁻⁷ avec une tolérance relative de 10⁻⁵.
4. Si un contrôle échoue, le détail reste accessible sans contribution. La fiche PDF indique la raison. Les poids historiques et les tenseurs d’origine ne sont pas archivés par le backend. Conserver ensemble les trois artefacts de chaque version. Ces contrôles permettent de repérer les incohérences courantes, sans garantir la détection de toute modification de la base.

### Autoencodeur

Pour la cible, le montant est standardisé, l’heure divisée par 23 et les 14 indicateurs de catégorie encodés séparément. Pour chacune des 16 variables, le JSON expose l’entrée transformée, la reconstruction et deux valeurs distinctes.

- `erreur_carree` vaut `(entree - reconstruction)²`.
- `contribution` vaut `erreur_carree / nombre_de_variables`. La somme sur toutes les variables redonne la moyenne des erreurs carrées, à l’arrondi près.

Une contribution s’exprime dans l’unité du score d’anomalie. Aucun regroupement de catégories ni conversion en pourcentage. Une catégorie absente, encodée à zéro, peut être mal reconstruite. Elle peut donc contribuer à l’erreur.

### LSTM et gradients intégrés

Le LSTM lit l’heure entière et utilise la dernière position réelle. Pour une carte inconnue, la séquence contient la cible et neuf positions de remplissage. Le calcul utilise la longueur réelle, contrôle que les positions de remplissage reçoivent zéro attribution et les exclut de la réponse.

Le score enregistré est `sigmoïde(logit)`. Captum explique le **logit avant sigmoïde**. Integrated Gradients suit un chemin rectiligne depuis une séquence nulle, avec la même longueur réelle, et intègre les gradients par quadrature de Gauss-Legendre en 128 étapes. Ce choix reprend le notebook 05. Le montant standardisé nul correspond à la moyenne d’entraînement, l’heure à minuit et tous les indicateurs de catégorie sont nuls. Cette référence artificielle représente un point de comparaison. Elle ne décrit pas nécessairement un achat plausible. Son logit peut être différent de zéro.

Chaque terme associe une variable à une position. La cible est en position 0, l’achat juste avant en −1. Un signe positif contribue à augmenter le logit par rapport à la référence, un signe négatif contribue à le diminuer. Les contributions dépendent de la référence et du chemin suivi. Elles ne mesurent ni une probabilité ni l’effet causal d’une modification de l’achat.

```text
delta_convergence = somme de toutes les contributions − (logit − logit_reference)
ecart_approximation = valeur absolue du delta
```

Un petit delta indique un bon accord numérique global. Des erreurs individuelles peuvent se compenser. Même un delta nul ne garantit ni l’exactitude de chaque attribution ni celle de la prédiction.

### Contrat HTTP et exemples

Après `POST /auth/login`, utiliser le même cookie pour `GET /alertes`, `GET /alertes/{id}` et `GET /alertes/{id}/pdf`. Le détail et le PDF renvoient 401 sans session ou 404 pour un identifiant inconnu. Le PDF est une pièce jointe `application/pdf`. Swagger décrit les schémas sur `/docs`.

Le détail fournit les scores stockés même quand la XAI est indisponible. Les deux scores sont expliqués lorsque le rejeu est possible, même si un seul a franchi son seuil. Lire `declenche` dans chaque bloc. Les champs `explication.autoencodeur` et `explication.lstm` conservent les aperçus historiques de cinq et huit termes. Pour vérifier les sommes, utiliser les listes complètes dans `detail_autoencodeur.variables` et `detail_lstm.contributions`.

Extrait obtenu par l’API avec les poids locaux sur trois transactions de test contrôlées. Les deux achats antérieurs ont eu lieu à 8 h et la cible à midi. Les listes sont abrégées et les valeurs arrondies pour la lecture.

```json
{
  "modele": "LSTM",
  "explication": {
    "detail_autoencodeur": {
      "score": 0.0575956404,
      "score_rejoue": 0.0575955063,
      "seuil": 0.0648939043,
      "declenche": false,
      "variables": [
        {"variable": "cat_shopping_net", "entree": 1.0, "reconstruction": 0.29666263, "erreur_carree": 0.49468344, "contribution": 0.03091772}
      ]
    },
    "detail_lstm": {
      "score": 0.9662599564,
      "score_rejoue": 0.9662599564,
      "seuil": 0.6332277060,
      "declenche": true,
      "sortie_expliquee": "logit",
      "reference": "Séquence de zéros de même longueur réelle, avec le même remplissage.",
      "etapes": 128,
      "longueur": 3,
      "longueur_max": 10,
      "logit": 3.3547461,
      "logit_reference": 0.5723810,
      "delta_convergence": 7.1525574e-7,
      "contributions": [
        {"position_relative": -1, "variable": "montant_standardise", "contribution": 3.11440372, "signe": "positif"},
        {"position_relative": 0, "variable": "montant_standardise", "contribution": 2.22885776, "signe": "positif"},
        {"position_relative": -1, "variable": "heure", "contribution": -0.831308, "signe": "négatif"}
      ]
    }
  },
  "indisponibilite": null
}
```

La somme des 16 contributions de reconstruction vaut environ 0,0575955052. Celle des 48 attributions LSTM vaut environ 2,78236574. Le delta est calculé par Captum en précision flottante sur les valeurs complètes, avant arrondi pour l’affichage.

Extrait de la réponse HTTP 200 après simulation d’un historique incomplet dans la base de test. Si seuls les artefacts manquent, l’historique structurellement valide peut rester visible.

```json
{
  "historique": [],
  "explication": null,
  "indisponibilite": "Séquence incomplète ou incohérente avec la carte, la date ou le lot de la cible."
}
```

### Essai sur Mac

Depuis la racine avec Docker Desktop actif, les artefacts et `data/raw/fraudTest.csv` en place, lancer les tests ciblés. Ils utilisent PostgreSQL temporaire et ne nécessitent ni fichier de secrets ni compte de démonstration.

```sh
uv sync --locked
uv run --locked python -m pytest backend/tests/test_xai.py backend/tests/test_analysis.py -q -s
```

Pour un essai interactif, suivre les étapes d’installation puis ouvrir Swagger. Exécuter `POST /auth/login`, sélectionner une alerte via `GET /alertes`, reporter son id dans les deux routes de détail et de téléchargement. Sur une base vide, importer d’abord un extrait comme dans [l’essai sur 100 achats](#essai-sur-100-achats).

### Interface Streamlit

Le [guide frontend](../frontend/README.md) décrit l’interface installée. Le serveur Streamlit maintient un client HTTPX par session, vérifie `GET /auth/me` et ferme la session locale sur 401. Le cookie reste côté serveur Streamlit. Les appels HTTP de cette interface ne nécessitent pas d’ajouter son port aux origines CORS du navigateur.

Les pages **Détection de fraudes — LSTM** et **Détection d’anomalies — Autoencodeur** interrogent `GET /alertes` avec le déclencheur exact et, par défaut, une deuxième fois avec le filtre `Duo`. La fusion conserve le tri et la pagination des détections communes. La sélection d’une transaction interroge `GET /alertes/{id}`. La fiche **Alertes et XAI** affiche les deux échelles, le contexte, les explications disponibles ou le motif de leur absence. Le PDF et l’export CSV sont préparés à la demande. Excel reste indisponible.

Les deux routes sont des fonctions synchrones exécutées par FastAPI dans des threads de travail. Le calcul CPU ne s’exécute pas dans la boucle asynchrone. La liste d’alertes ne lance pas Captum. Chaque détail et chaque PDF recalculent la XAI à la demande. Cela convient à la démo locale, avec un coût supplémentaire si plusieurs utilisateurs ouvrent simultanément de nombreuses fiches.

## Connexion facultative depuis un navigateur

1. Conserver le même nom d’hôte côté client et API, par exemple `127.0.0.1` sur les ports 5173 et 8000. Définir uniquement l’URL publique de l’API côté client.
2. Envoyer `credentials: "include"` à chaque appel, y compris la connexion. Vérifier `/auth/me` au chargement et revenir à la connexion sur 401. Ne pas recopier le cookie dans le stockage du navigateur.
3. Utiliser `FormData` avec la clé `fichier`. Laisser le navigateur générer le Content-Type multipart. Afficher les erreurs `detail` et actualiser l’historique et les statistiques après l’import.
4. Charger les champs paginés `items` et `total`. Pour les téléchargements, lire la réponse comme un Blob. Afficher `indisponibilite` si `explication` vaut null.

## Assistant IA

L’assistant utilise les services de ce backend en lecture seule, par des outils MCP, et un index documentaire Qdrant. Le [guide de l’assistant](../ASSISTANT.md) décrit son lancement, son architecture, ses droits d’accès, son évaluation et ses limites.
