# FraudShield · Interface Streamlit

**Plateforme intelligente de détection des fraudes par carte bancaire et des anomalies transactionnelles**

L’application s’adresse à un analyste qui examine les achats par carte du jeu simulé Sparkov. Une alerte motive un examen humain. Les résultats obtenus sur ces données ne démontrent pas les performances sur les opérations réelles d’une banque.

## Démarrage local sur Mac

Ouvrir Docker Desktop et deux terminaux dans le dossier racine de FraudShield. Les commandes supposent que le fichier `.env` du serveur et les trois artefacts existent déjà. Pour une nouvelle installation, voir [la procédure backend](../backend/README.md#installation-et-lancement).

### Terminal 1 · PostgreSQL et FastAPI

```sh
uv sync --locked
docker compose up -d --wait db
uv run --locked --env-file .env alembic upgrade head
```

Si aucun analyste n’a encore été créé, exécuter une fois la commande suivante. La saisie du mot de passe est masquée.

```sh
uv run --locked --env-file .env python -m backend.creer_analyste analyste@example.org
```

Démarrer ensuite l’API.

```sh
uv run --locked --env-file .env uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

La documentation se trouve sur [Swagger](http://127.0.0.1:8000/docs). La route [health](http://127.0.0.1:8000/health) vérifie uniquement que l’API répond.

### Terminal 2 · Interface

```sh
uv run --locked python -m streamlit run frontend/app.py
```

Ouvrir [FraudShield](http://127.0.0.1:8501), puis saisir l’adresse et le mot de passe du compte analyste. La configuration locale de Streamlit évite d’ouvrir automatiquement le navigateur. Pour utiliser un autre port API, définir par exemple `export FRAUDSHIELD_API_URL=http://127.0.0.1:8100` dans le second terminal avant le lancement et démarrer Uvicorn sur le même port. Ne fournir que l’adresse d’un serveur de confiance, sans identifiants ni paramètres. L’interface ne requiert pas le fichier de secrets du serveur.

Pour arrêter, utiliser **Déconnexion**, puis Ctrl+C dans les deux terminaux et enfin `docker compose stop db`. Conserver le volume des données.

## Architecture

```text
Navigateur → Streamlit sur 8501 → HTTP → FastAPI sur 8000
                                          ├── PyTorch et Captum
                                          └── PostgreSQL
```

Streamlit reçoit le fichier, vérifie sa forme et envoie les données à FastAPI. Le serveur valide les achats, traite les doublons, applique les modèles déjà entraînés et enregistre les résultats. Lors de la consultation d’une alerte, il reconstitue la séquence utilisée et calcule les explications. Streamlit affiche le JSON et propose les fichiers produits par le serveur.

| Fichier ou dossier | Rôle |
| --- | --- |
| `app.py` | Point d’entrée, protection des pages, gestion des erreurs et navigation `st.navigation`. |
| `views/login.py` | Formulaire d’authentification et messages de connexion. |
| `views/dashboard.py` | Statistiques, activité, déclencheurs et derniers lots. |
| `views/import_csv.py` | Dépôt, aperçu et résultat d’analyse. |
| `views/imports_history.py` | Historique paginé et détail par numéro de lot. |
| `views/transactions.py` | Achats, seuils et accès à l’alerte associée. |
| `views/lstm.py`, `views/autoencoder.py` | Pages de détection par modèle dans la rubrique Analyse. |
| `components/detection.py`, `components/explanations.py` | Tableau du modèle sélectionné et explications partagées avec la fiche complète. |
| `services/detection_service.py` | Fusion paginée des alertes du modèle seul et des alertes communes. |
| `views/alerts.py`, `views/alert_detail.py` | Filtres, consultation des scores, séquence et XAI. |
| `views/reports.py` | Rapports disponibles. |
| `views/assistant.py`, `components/conversation.py` | Conversation avec l’assistant, sources et données consultées. |
| `components/layout.py`, `sidebar.py`, `cards.py` | Structure commune, profil, navigation et indicateurs. |
| `components/charts.py`, `tables.py`, `filters.py`, `downloads.py` | Graphiques Plotly, tableaux, pagination, filtres et préparation des fichiers. |
| `services/api_client.py` | Tous les appels HTTP et le contrôle du type des fichiers reçus. Un client unique par session évite de disperser les cookies entre plusieurs services. |
| `services/auth_service.py` | Connexion, fermeture et nettoyage de la session. |
| `utils/formatters.py`, `utils/validation.py` | Libellés français, nombres, dates et contrôles locaux du CSV. |
| `assets/style.css`, `logo.svg`, `carte.svg` | Thème bleu et blanc, logo et illustration locale. |
| `tests/` | Tests du client HTTP, des pages et du contrôle CSV. |
| `../.streamlit/config.toml` | Thème clair, écoute locale et masquage des traces techniques dans le navigateur. |

Les dépendances sont déclarées dans le `pyproject.toml` et le verrou `uv.lock` communs. Streamlit fournit les formulaires et la navigation, Plotly les graphiques interactifs. HTTPX, déjà utilisé en développement, devient une dépendance de l’application pour conserver le cookie et gérer les délais. Le code frontend n’importe ni les modèles de Deep Learning, ni les modules PostgreSQL du projet.

## Détections par modèle

Une alerte indique une transaction à examiner. Elle ne confirme pas une fraude. Les deux pages utilisent les scores et les seuils enregistrés pour chaque lot.

| Page | Déclencheurs inclus par défaut | Score et seuil | Explication de la transaction sélectionnée |
| --- | --- | --- | --- |
| Détection de fraudes — LSTM | `LSTM` et `Duo` | `lstm` et `seuil_lstm` | Integrated Gradients avec Captum, contributions au logit par achat et variable. |
| Détection d’anomalies — Autoencodeur | `AE` et `Duo` | `ae` et `seuil_ae` | Contributions des variables à l’erreur moyenne de reconstruction. |

Une transaction marquée **Détectée par les deux modèles** apparaît une fois dans chaque page. Pour le nombre d’alertes distinctes, consulter **Alertes et XAI** sans filtre de déclencheur. Additionner les deux totaux compterait les alertes communes deux fois.

Dans **Filtres et tri**, choisir un lot et des dates d’achat inclusives, puis éventuellement le modèle seul ou les deux modèles. Le tri global porte sur la date, le montant ou le score de la page, dans les deux sens. Les en-têtes de colonnes trient seulement les lignes visibles. FastAPI ne propose pas de filtre par intervalle de score ou par catégorie sur cette liste.

**Examiner une transaction** appelle `GET /alertes/{id}` à la sélection. Le serveur fournit les deux explications ensemble ou indique pourquoi elles sont indisponibles. La page présente celle du modèle choisi. La fiche complète permet de consulter les deux scores, la séquence et le PDF.

### Limites de la pagination

`GET /alertes` accepte un seul déclencheur exact par requête. Pour inclure les alertes communes, Streamlit demande séparément le modèle seul et `Duo`, avec les mêmes filtres et le même tri. Il additionne leurs totaux disjoints et fusionne les deux listes dans l’ordre de FastAPI, avec l’identifiant croissant en cas d’égalité. Il lit les pages nécessaires de chaque liste jusqu’à la fin de la page demandée, par blocs de 100 lignes maximum. Un filtre exact utilise directement la pagination de FastAPI.

Les pages éloignées peuvent nécessiter plusieurs requêtes. L’API ne garantit pas un instantané commun entre ces appels. Si un autre import intervient pendant la consultation, actualiser les résultats ou sélectionner un lot précis.

## Vérification manuelle

Pour répéter les étapes sur une base vide sans modifier les lots existants, utiliser le [mode de démonstration isolé](../AUDIT.md) depuis la racine avec `uv run --locked python -m backend.tests.demo_locale`. Saisir le mot de passe temporaire dans le terminal et ouvrir l’adresse indiquée. Sur la base habituelle, les transactions déjà présentes comptent comme doublons.

Après connexion, le tableau de bord propose un premier import si la base ne contient aucun lot. Pour une démonstration, préparer un extrait de 100 transactions dans un répertoire privé avec la commande suivante.

```sh
DEMO=$(mktemp -d)
head -n 101 data/raw/fraudTest.csv > "$DEMO/fraudshield-100.csv"
printf '%s\n' "$DEMO/fraudshield-100.csv"
```

1. Ouvrir **Importer un CSV**. Dans le sélecteur macOS, utiliser Cmd+Maj+G et coller le chemin affiché. Vérifier les cinq premières lignes sans identifiant de carte. Le fichier n’est envoyé à FastAPI qu’au clic sur **Lancer l’analyse**. Cet essai ajoute un lot dans la base configurée.
2. Consulter le nombre de lignes, les nouveaux achats, les doublons et les alertes. Un réimport du même fichier crée un nouveau bilan. Les achats déjà enregistrés restent rattachés au lot initial.
3. Dans **Historique des imports**, choisir le numéro du lot. Suivre les liens vers les transactions ou les alertes. Les pages contiennent au maximum 15 éléments. Le tri des en-têtes de tableau agit sur la page visible.
4. Dans **Tableau de bord**, vérifier les totaux avec et sans filtre de lot. Le taux est la part des achats uniques signalés. Le nombre total d’imports et les cinq lots récents restent globaux. Les graphiques distinguent les déclenchements exclusifs et doubles. L’évolution couvre les jours d’achat actifs.
5. Dans les deux pages de détection, choisir **Les deux modèles** sur le même lot. Si le lot contient des alertes communes, comparer les identifiants et sélectionner le même achat dans les deux pages. Vérifier son score, son seuil et son explication avec la fiche complète dans **Alertes et XAI**. Si le lot ne contient aucune alerte commune, les deux listes doivent être vides pour ce filtre.
6. Dans **Rapports**, préparer puis télécharger un fichier. Le PDF contient une alerte. Le CSV contient toutes les alertes correspondant au filtre du rapport, pages suivantes comprises. Les fichiers transitent en mémoire. Éviter les exports trop volumineux et protéger les fichiers téléchargés.
7. Vérifier **Assistant IA**, puis se déconnecter. Un accès direct à une page privée doit redemander une connexion. Supprimer la copie temporaire du CSV après l’essai.

### Contrat CSV

Fichier `.csv` en UTF-8, avec ou sans BOM, séparateur virgule. L’en-tête doit être unique et chaque ligne avoir le même nombre de champs.

| Champ | Format |
| --- | --- |
| `cc_num` | Chiffres lus comme texte, zéros initiaux conservés. |
| `trans_date_trans_time` | Date et heure sans fuseau au format AAAA-MM-JJ HH:MM:SS. |
| `amt` | Montant Sparkov en USD de 0 à 10¹⁵, point décimal facultatif. |
| `category` | Libellé Sparkov exact parmi les 14 catégories indiquées dans la page d’import. |
| `trans_num` | Facultatif, utilisé par l’API pour identifier les doublons. |

`is_fraud` et les autres colonnes sont ignorées pour l’inférence. Le fichier complet sélectionné transite par Streamlit et FastAPI. Préférer les seules colonnes utiles. Les contrôles locaux couvrent la structure, les champs vides, le format de carte, les dates, les montants et le vocabulaire Sparkov actuel. La liste des catégories est celle du [contrat actuel](../backend/README.md#contrat-csv). Si les catégories changent, mettre à jour `CATEGORIES` dans `utils/formatters.py`.

FastAPI applique par défaut 10 Mio et 50 000 lignes de données. La limite historique peut aussi entraîner un refus. Le backend ne publie ni sa configuration active ni une route de prévalidation. Les avertissements de taille utilisent donc les valeurs par défaut. Le sélecteur Streamlit indique sa propre limite dans le panneau de format. Seul FastAPI confirme la validation et les doublons. En cas de délai dépassé, vérifier l’historique avant un nouvel envoi.

### Lecture des explications

- **LSTM** · le score après sigmoïde est comparé au seuil du lot. Sa calibration comme probabilité n’a pas été démontrée. Le graphique présente les huit contributions principales au logit calculées par Captum avec Integrated Gradients. Le bleu indique les contributions positives, le rouge les négatives. La cible est en position 0 et les positions précédentes sont négatives. Le delta mesure l’écart numérique sur la somme complète.
- **Autoencodeur** · les cinq barres principales correspondent aux erreurs carrées de reconstruction divisées par le nombre de variables. La somme complète redonne l’erreur moyenne, aux arrondis près.
- Les panneaux extensibles donnent les valeurs complètes. Ces deux échelles sont différentes. Une attribution ne prouve pas une cause. En cas de rejeu impossible, la page affiche le motif transmis par l’API et conserve les scores enregistrés.

## Sessions et limites

Les appels HTTP sont faits par le serveur Streamlit. Un client HTTPX et son cookie sont conservés dans `st.session_state` pour chaque session, sans cache partagé. Le formulaire efface le mot de passe après envoi. Chaque exécution privée vérifie `GET /auth/me`. Un retour 401 ferme la session locale. **Déconnexion** demande également la révocation au serveur. Si celui-ci est inaccessible, la fermeture locale reste effective et la révocation distante ne peut pas être confirmée.

Un rechargement complet ou un nouvel onglet peut créer une nouvelle session Streamlit. Fermer l’onglet ne garantit pas la révocation immédiate côté API. L’expiration par défaut est de 480 minutes. Les analystes ont accès aux mêmes lots. Cette configuration vise une démonstration sur la machine locale. Un déploiement réel demanderait notamment HTTPS, un contrôle des accès et une politique de traitement des données. Quelques messages natifs de Streamlit ou du navigateur peuvent dépendre de leur version et de leur langue.

L’export Excel attend une route dédiée. L’assistant utilise `GET /assistant` et `POST /assistant/questions`. Son historique reste dans la session Streamlit. Voir le [guide de l’assistant](../ASSISTANT.md).

## Tests

Depuis la racine, les tests frontend utilisent le client de test Streamlit et des réponses HTTP simulées. Ils ne nécessitent aucune base de données.

```sh
uv run --locked python -m pytest frontend/tests -q
uv run --locked ruff check frontend
uv run --locked ruff format --check frontend
```

Pour la régression complète, démarrer Docker Desktop et conserver les artefacts ainsi que le fichier Sparkov local. Les tests backend démarrent leur propre conteneur éphémère.

```sh
uv run --locked python -m pytest frontend/tests backend/tests -q
```

Le parcours Chromium de `backend/tests/browser_audit.py` utilise deux sessions, FastAPI, les modèles locaux et un PostgreSQL temporaire. Il valide notamment l’import, la pagination, la même alerte commune sur les deux pages et les téléchargements. Voir les [commandes et résultats de l’audit](../AUDIT.md). Les 100 premières lignes de test donnent 9 alertes LSTM sans historique externe et une seule avec l’historique d’entraînement et de validation. Aucune n’est étiquetée frauduleuse dans cet extrait.
