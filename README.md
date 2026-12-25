# FraudShield

Projet de fin d’année de détection de fraudes par carte avec Sparkov, un LSTM
et un autoencodeur, des explications XAI et une application FastAPI et React. Le module RAG est prévu ultérieurement.

## Démarrage

1. Exécuter `uv sync` pour installer les dépendances.
2. Placer `fraudTrain.csv` et `fraudTest.csv` dans `data/raw/`.
3. Ouvrir `notebooks/01_exploration_sparkov.ipynb` dans VS Code.
4. Sélectionner l’environnement Python `.venv`.

## Application locale sur Mac

Démarrer Docker Desktop. Installer uv et Node.js (testé avec Node 26).
Conserver dans `artifacts/` les trois fichiers pretraitement.json,
autoencodeur.pt et lstm.pt. Depuis la racine du dépôt, dans zsh, lancer

```sh
test -f .env || sh init-env.sh
uv sync
docker compose up -d --wait db
uv run --env-file .env alembic upgrade head
uv run --env-file .env uvicorn backend.app.main:app --reload
```

Dans un second terminal, depuis la racine

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --strictPort
```

Ouvrir [FraudShield](http://127.0.0.1:5173) ou [Swagger](http://127.0.0.1:8000/docs).
VITE_API_URL permet de changer l’URL de l’API. Utilisation locale uniquement,
avec session par cookie. Arrêter chaque serveur avec Ctrl+C et PostgreSQL avec
`docker compose stop db`. Conserver le volume et le fichier .env ensemble.
Le script crée les valeurs de .env.example avec des secrets aléatoires.
Changer CARD_SECRET romprait le lien entre les cartes et leurs historiques.

### Compte analyste et session

Après la migration 002, créer une fois le compte de démonstration depuis la racine.

```sh
uv run --env-file .env python -m backend.creer_analyste analyste@example.org
```

Saisir un mot de passe de 12 à 1024 caractères et le confirmer. La saisie
est masquée. La commande accepte aussi ANALYST_PASSWORD dans l’environnement
du processus. Aucun mot de passe par défaut. Ne pas publier cette variable.
Une adresse déjà enregistrée est refusée. Les mots de passe sont hachés avec Argon2id.

Ouvrir [Connexion](http://127.0.0.1:5173/connexion). Dans le menu « Mon compte »,
choisir « Se déconnecter ». Utiliser le même nom d’hôte côté React et API,
soit 127.0.0.1, soit localhost. Le client envoie credentials: "include".
Les origines React autorisées utilisent le port 5173.

| Méthode et chemin | Contrat |
| --- | --- |
| POST /auth/login | JSON avec email et password. Renvoie id, email, expiration et définit le cookie HttpOnly fraudshield_session. HTTP 401 si les identifiants sont incorrects. |
| GET /auth/me | Renvoie les mêmes informations pour la session active. HTTP 401 si elle est absente, révoquée ou expirée. |
| POST /auth/logout | Révoque la session et supprime le cookie. HTTP 204. |

L’expiration est absolue, par défaut 480 minutes. Modifier SESSION_MINUTES
dans .env puis redémarrer le serveur pour les nouvelles sessions. Le cookie
est SameSite=Strict et Secure en HTTPS. PostgreSQL conserve uniquement
l’empreinte du jeton. Les imports, analyses, alertes et exports exigent une
session. GET /health reste public.

Pour tester avec curl, définir API puis saisir le mot de passe au clavier.
Le fichier temporaire contient le cookie de session. Le supprimer après usage.

```sh
API=http://127.0.0.1:8000
JAR=$(mktemp)
python3 -c 'import json,getpass; print(json.dumps(dict(email="analyste@example.org",password=getpass.getpass())))' |
  curl -fsS -c "$JAR" -H 'Content-Type: application/json' --data-binary @- "$API/auth/login"
curl -fsS -b "$JAR" "$API/auth/me"
curl -fsS -b "$JAR" "$API/imports"
curl -i -b "$JAR" -X POST "$API/auth/logout"
curl -i -b "$JAR" "$API/imports" # HTTP 401 attendu
rm "$JAR"
```

### Import et interprétation

Importer un CSV UTF-8 séparé par des virgules via Import CSV ou POST /analyser
(champ multipart fichier). Colonnes attendues en clair à l’entrée uniquement

- cc_num lu comme texte, avec conservation des zéros initiaux
- trans_date_trans_time au format AAAA-MM-JJ HH:MM:SS, heure locale sans fuseau
- amt en dollars, entre 0 et 10¹⁵, avec point décimal
- category parmi les catégories Sparkov du prétraitement

is_fraud est facultatif et ignoré. Le serveur utilise HMAC-SHA256 pour les
cartes et les clés de déduplication. La première occurrence de trans_num prévaut.
Si cet identifiant est absent ou vide, la clé dérive de la carte pseudonymisée,
de la date, du montant numérique et de la catégorie. Deux achats identiques
seront alors confondus. Garder le même mode d’identification entre imports.
Un réimport journalise les doublons sans les rattacher au nouveau lot.

Chaque import est atomique. Les écritures sont sérialisées. Le LSTM utilise
les neuf derniers achats strictement antérieurs de la carte et la cible.
Les ex æquo antérieurs sont ordonnés par insertion. Les alertes conservent
les identifiants de la séquence initiale, même après un ajout rétroactif.
Le détail vérifie la version des artefacts avant le calcul Captum (128 étapes,
référence nulle). Une alerte invite à examiner l’achat. AE et LSTM désignent
les déclenchements individuels, Duo les deux. Le taux global porte sur les
achats uniques. Le graphique montre les jours avec alertes.
Les imports et historiques des cartes concernées sont traités en mémoire.
Privilégier des lots modestes.

### Consulter les imports persistants

La migration Alembic `001` crée les tables imports, achats et alertes.
La contrainte UNIQUE sur achats.cle couvre les transactions et la clé primaire
de la table alertes référence un achat unique. Le volume Docker pgdata
conserve les données après un redémarrage. Ne pas régénérer CARD_SECRET
pour une base existante.

`GET /imports` renvoie les lots du plus récent au plus ancien dans imports,
ainsi que la série des alertes par jour d’achat dans serie.
`GET /imports/{id}` renvoie la date, les compteurs (lignes, transactions,
doublons, alertes), les deux seuils et les dix premiers résultats enregistrés.
Un identifiant inconnu donne HTTP 404. L’aperçu d’un lot entièrement dupliqué
est vide. Utiliser la valeur import_id renvoyée par POST /analyser.

Pour vérifier le réimport après le test des 100 lignes décrit plus bas,
garder le même serveur de test et la même base. Sur une base initialement
vide, le premier import a pour identifiant 1.

```sh
curl -b "$JAR" -fsS http://127.0.0.1:8101/imports/1 | python3 -m json.tool
curl -b "$JAR" -fsS -F 'fichier=@/tmp/fraudshield-100.csv' http://127.0.0.1:8101/analyser
curl -b "$JAR" -fsS http://127.0.0.1:8101/imports | python3 -m json.tool
```

Le deuxième lot contient 100 doublons, zéro nouvelle transaction et zéro
nouvelle alerte. Le premier lot garde ses 100 transactions et 9 alertes.

### Vérifications

Créer la base dédiée une seule fois avec
`docker compose exec -T db createdb -U fraudshield fraudshield_test`.
Chaque test vide les cinq tables du schéma de test et utilise data/raw/fraudTest.csv.

```sh
(
  set -a
  source .env
  export DATABASE_URL="${DATABASE_URL}_test"
  export PGOPTIONS="-c search_path=lots_$$"
  docker compose exec -T db psql -U fraudshield -d fraudshield_test -c "CREATE SCHEMA lots_$$"
  uv run alembic upgrade head
  uv run python -m pytest backend -q
)
(cd frontend && npm run build)
```

Pour les tests navigateur, utiliser React sur 127.0.0.1:5173 et une API
de test sur 8100 avec une base vide. Reprendre le bloc suivant en remplaçant
8101 par 8100. Dans un autre terminal zsh, saisir le même mot de passe de test.

```sh
head -101 data/raw/fraudTest.csv > /private/tmp/fs100.csv
cd frontend
npx playwright install chromium
read -rs 'ANALYST_PASSWORD?Mot de passe de test : '
export ANALYST_PASSWORD
node login.test.mjs
node smoke.mjs /private/tmp/fs100.csv
unset ANALYST_PASSWORD
```

### Vérifier le moteur FastAPI sur 100 transactions

Depuis la racine, avec Docker Desktop ouvert et les artefacts locaux, lancer
ce bloc dans un premier terminal zsh. Chaque exécution crée une base dédiée
au nom unique pour que les imports existants ne modifient pas le résultat.

```sh
(
  set -e
  test -f .env || sh init-env.sh
  uv sync
  docker compose up -d --wait db
  set -a
  source .env
  set +a
  suffixe="analyse_$(date +%s)"
  docker compose exec -T db createdb -U fraudshield "fraudshield_${suffixe}"
  export DATABASE_URL="${DATABASE_URL}_${suffixe}"
  uv run alembic upgrade head
  uv run python -m backend.creer_analyste analyste@example.org
  uv run uvicorn backend.app.main:app --port 8101
)
```

Dans un second terminal à la racine du projet, préparer les deux fichiers et envoyer les requêtes.

```sh
head -n 101 data/raw/fraudTest.csv > /tmp/fraudshield-100.csv
printf 'cc_num,amt,category\n123,10,home\n' > /tmp/fraudshield-invalide.csv
curl -sS http://127.0.0.1:8101/health
JAR=$(mktemp)
python3 -c 'import json,getpass; print(json.dumps(dict(email="analyste@example.org",password=getpass.getpass())))' |
  curl -fsS -c "$JAR" -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:8101/auth/login
curl -b "$JAR" -sS -F 'fichier=@/tmp/fraudshield-100.csv' http://127.0.0.1:8101/analyser | python3 -m json.tool
curl -b "$JAR" -i -F 'fichier=@/tmp/fraudshield-invalide.csv' http://127.0.0.1:8101/analyser
```

Le premier import donne 100 transactions, 9 alertes et 10 résultats dans
`apercu`. Chaque résultat indique les scores `ae` et `lstm` et le champ
`modele` (AE, LSTM, Duo ou null). Une colonne manquante donne HTTP 422.

Pour utiliser [Swagger](http://127.0.0.1:8101/docs), ouvrir GET /health,
puis **Try it out** et **Execute**. Exécuter POST /auth/login avec email et password dans Swagger pour établir le cookie. Pour POST /analyser, cliquer sur
**Try it out**, choisir un fichier dans le champ **fichier** puis **Execute**.
Dans le sélecteur macOS, utiliser Cmd+Maj+G pour ouvrir /tmp.
Si curl a déjà envoyé les mêmes lignes, Swagger signalera 100 doublons.
Pour reproduire les 9 alertes dans Swagger, arrêter le serveur de test
avec Ctrl+C et relancer le premier bloc. Les bases de test restent sur disque.
