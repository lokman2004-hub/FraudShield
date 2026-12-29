# FraudShield

**Détection de fraudes par carte bancaire avec Deep Learning, explications XAI et assistant IA local.**

FraudShield aide un analyste à repérer les achats suspects. Il importe un fichier CSV, deux modèles notent chaque transaction, et l’application explique pourquoi une alerte a été déclenchée. Un assistant répond ensuite aux questions sur les données et sur des documents de prévention.

Projet de fin d’année en IA et Data Science, sur le jeu de données simulé [Sparkov](https://www.kaggle.com/datasets/kartik2112/fraud-detection). Tout fonctionne en local.

> Une alerte est une transaction **à examiner**, pas une fraude confirmée. Les scores ne sont pas des probabilités de fraude.

## Fonctionnalités

- **Import CSV** : contrôle du fichier, détection des doublons et historique des lots.
- **Deux modèles complémentaires** : un LSTM et un autoencodeur.
- **Explications (XAI)** : les variables qui ont pesé dans chaque score.
- **Tableau de bord** : statistiques, évolution et répartition des alertes.
- **Rapports** : fiche PDF par alerte et export CSV.
- **Assistant IA** : questions en français, réponses avec leurs sources, en lecture seule.
- **Comptes analystes** : connexion obligatoire et numéros de carte pseudonymisés en base.

## Architecture

```text
Navigateur ──> Streamlit ──> FastAPI ──┬── PostgreSQL        transactions, alertes, comptes
                 :8501        :8000    ├── PyTorch + Captum  scores et explications
                                       └── Assistant         LangGraph et outils MCP
                                             ├── Ollama      qwen3:8b et bge-m3
                                             └── Qdrant      documents indexés
```

| Domaine | Technologies |
| --- | --- |
| Modèles et XAI | PyTorch, Captum, scikit-learn, pandas |
| API | FastAPI, SQLAlchemy, Alembic, PostgreSQL 17 |
| Interface | Streamlit, Plotly |
| Assistant | Ollama, LangChain, LangGraph, Qdrant, PyMuPDF, MCP |
| Outils | Python 3.11, uv, Docker Compose, pytest, Ruff |

## Les modèles

| | LSTM | Autoencodeur |
| --- | --- | --- |
| Question posée | Cet achat ressemble-t-il à une fraude, vu les achats récents de la carte ? | Cet achat ressemble-t-il aux achats légitimes ? |
| Apprentissage | Supervisé, avec les étiquettes de fraude | Sur les achats légitimes uniquement |
| Entrée | L’achat et jusqu’à 9 achats antérieurs de la même carte | L’achat seul |
| Structure | LSTM de 32 unités, puis une couche linéaire | 16 → 8 → 4 → 8 → 16 |
| Score | Sortie entre 0 et 1, non calibrée | Erreur de reconstruction |
| Seuil d’alerte | 0,633228 (99ᵉ percentile) | 0,064894 (95ᵉ percentile) |
| Explication | Integrated Gradients | Erreur de chaque variable |

Les 16 variables sont le montant, l’heure et 14 catégories d’achat. Les seuils sont calculés sur les achats légitimes de la validation, jamais sur le test.

### Résultats sur le test

555 719 transactions, dont 2 145 fraudes. Calcul dans le [notebook 05](notebooks/05_evaluation_xai.ipynb).

| Indicateur | LSTM | Autoencodeur |
| --- | ---: | ---: |
| Fraudes détectées | 2 045 | 826 |
| Fraudes manquées | 100 | 1 319 |
| Fausses alertes | 5 116 | 27 727 |
| Rappel | **95,34 %** | 38,51 % |
| Précision | **28,56 %** | 2,89 % |
| Average precision | **0,9134** | 0,0170 |

Le LSTM retrouve presque toutes les fraudes, mais environ 7 alertes sur 10 sont fausses : les fraudes ne représentent que 0,4 % des achats. L’autoencodeur est nettement moins bon pour cette tâche. Il apporte un second regard sur les achats inhabituels, sans avoir vu d’exemple de fraude.

## Installation

Commandes prévues pour macOS, à lancer depuis la racine du projet.

**Prérequis** : [uv](https://docs.astral.sh/uv/), [Docker Desktop](https://www.docker.com/products/docker-desktop/) ouvert et, pour l’assistant seulement, [Ollama](https://ollama.com/download).

### 1. Dépendances et configuration

```sh
uv sync --locked
test -f .env || sh init-env.sh
```

`init-env.sh` crée un fichier `.env` avec des secrets aléatoires. Ne pas le publier. S’il existe déjà, le garder avec le volume Docker : la base et les historiques de cartes en dépendent.

### 2. Données et modèles

Ces fichiers sont trop volumineux ou générés, donc absents de Git.

- Placer `fraudTrain.csv` et `fraudTest.csv` de [Sparkov](https://www.kaggle.com/datasets/kartik2112/fraud-detection) dans `data/raw/`.
- Placer `autoencodeur.pt`, `lstm.pt` et `pretraitement.json` dans `artifacts/`. Sans ces fichiers, exécuter les notebooks 02, 03 puis 04 pour les produire.

### 3. Base de données et compte

```sh
docker compose up -d --wait db
uv run --locked --env-file .env alembic upgrade head
uv run --locked --env-file .env python -m backend.creer_analyste analyste@example.org
```

La dernière commande demande un mot de passe d’au moins 12 caractères. Elle sert une seule fois par compte.

### 4. Assistant IA (facultatif)

Le reste de l’application fonctionne sans lui.

```sh
docker compose up -d --wait qdrant
ollama pull qwen3:8b     # 5,2 Go
ollama pull bge-m3       # 1,2 Go
uv run --locked python -m backend.indexer_documents
```

## Lancement

Avec Docker Desktop ouvert, et Ollama pour l’assistant.

```sh
# Terminal 1 : bases de données, puis API
docker compose up -d --wait db qdrant
uv run --locked --env-file .env uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```sh
# Terminal 2 : interface
uv run --locked python -m streamlit run frontend/app.py
```

- Application : <http://127.0.0.1:8501>
- Documentation de l’API : <http://127.0.0.1:8000/docs>

Si le port 8501 est déjà pris, Streamlit en choisit un autre et l’affiche dans le terminal.

**Arrêter** : Ctrl+C dans les deux terminaux, puis `docker compose stop`. Ne pas utiliser `docker compose down -v`, qui supprime les données.

### Démonstration sans toucher à la base

Cette commande lance l’application sur une base temporaire et vide. Elle demande un mot de passe pour `demo@example.org`, puis affiche l’adresse à ouvrir.

```sh
uv run --locked python -m backend.tests.demo_locale
```

## Utilisation

1. Se connecter, puis ouvrir **Importer un CSV**. Colonnes obligatoires : `cc_num`, `trans_date_trans_time`, `amt` et `category`. Par défaut, 10 Mio et 50 000 lignes au maximum.
2. Consulter le **Tableau de bord** et les deux pages de détection.
3. Ouvrir une alerte dans **Alertes et XAI** pour voir ses scores, ses seuils et son explication.
4. Télécharger la fiche PDF ou l’export CSV dans **Rapports**.
5. Poser une question dans **Assistant IA**, par exemple :
   - « Combien d’alertes ont été déclenchées par le LSTM ? »
   - « Que faire en cas de perte ou de vol de ma carte bancaire ? »

## Organisation du projet

```text
FraudShield/
├── notebooks/        exploration, prétraitement, entraînement, évaluation
├── deep_learning/    modèles PyTorch, prétraitement, séquences, calcul des scores
├── backend/          API FastAPI, migrations, assistant, tests
├── frontend/         interface Streamlit et tests
├── prompts/          consignes de l’assistant
├── knowledge_base/   documents de l’assistant et leurs fiches
├── data/raw/         fichiers Sparkov (hors Git)
├── artifacts/        modèles entraînés (hors Git)
└── compose.yaml      PostgreSQL et Qdrant
```

Dans VS Code, choisir le noyau `.venv` pour les notebooks. Les notebooks 02 à 04 réécrivent `artifacts/` : ne pas les relancer avant une démonstration. L’API n’entraîne aucun modèle.

## Tests

Docker Desktop doit être ouvert. Les tests utilisent des bases temporaires et ne modifient pas les données de l’application.

```sh
uv run --locked python -m pytest backend/tests frontend/tests -q
uv run --locked ruff check .
```

Les 131 tests passaient le 26 décembre 2026. L’assistant a aussi une [évaluation avec le vrai modèle](ASSISTANT.md#tests-et-évaluation).

## Limites

- **Données simulées.** Les résultats sur Sparkov ne prouvent pas les performances sur de vraies opérations bancaires.
- **Historique nécessaire.** Sans achats antérieurs, le LSTM se trompe davantage : sur les 1 000 premiers achats du test, il déclenche 250 alertes sans historique et 4 avec, alors qu’aucun n’est une fraude.
- **Assistant faillible.** Il cite ses sources, mais peut mal interpréter un passage. Relire l’extrait affiché.
- **Usage local.** L’application n’est pas préparée pour une mise en ligne.
- **Droits des documents.** Le rapport de l’Observatoire de la sécurité des moyens de paiement interdit sa reproduction sans autorisation. Vérifier les droits avant de publier les PDF de `knowledge_base/documents/`.

## Documentation

| Guide | Contenu |
| --- | --- |
| [Backend](backend/README.md) | Routes de l’API, configuration, base de données, méthodes XAI |
| [Interface](frontend/README.md) | Pages, format CSV, parcours de vérification |
| [Assistant IA](ASSISTANT.md) | Architecture, outils MCP, sécurité, évaluation, limites |
| [Audit](AUDIT.md) | Contrôles réalisés et préparation de la soutenance |
