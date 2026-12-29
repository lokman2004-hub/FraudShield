# Assistant IA FraudShield

L’assistant répond à trois types de questions : les données enregistrées dans FraudShield, les documents indexés sur la carte bancaire, ou les deux. Tout fonctionne sur la machine locale. Il consulte, il ne modifie rien.

## Lancer l’assistant sur Mac

Depuis la racine, avec Docker Desktop et l’application Ollama ouverts. Le fichier `.env` existant n’a pas besoin de changer.

```sh
# 1. Dépendances
uv sync --locked

# 2. PostgreSQL et Qdrant
docker compose up -d --wait db qdrant

# 3. Vérifier Ollama et les modèles
ollama list
ollama pull qwen3:8b     # 5,2 Go, seulement s’il manque
ollama pull bge-m3       # 1,2 Go, seulement s’il manque

# 4. Indexer les documents (environ 40 s la première fois)
uv run --locked python -m backend.indexer_documents

# 5. API, dans un premier terminal
uv run --locked --env-file .env uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log

# 6. Interface, dans un second terminal
uv run --locked python -m streamlit run frontend/app.py
```

Ouvrir [FraudShield](http://127.0.0.1:8501), se connecter, puis **Assistant IA**.

Pour arrêter : **Déconnexion**, Ctrl+C dans les deux terminaux, puis `docker compose stop qdrant db`. Ne pas utiliser `docker compose down -v`, qui supprimerait les volumes.

Qdrant écoute sur `127.0.0.1:56333`, pour ne pas gêner un autre projet qui utiliserait le port habituel 6333.

## Parcours d’une question

```text
Streamlit ──POST /assistant/questions──> FastAPI (vérifie la session)
                                            │
                                        LangGraph
                                            │
   routeur ─┬─ donnees ──(mixte)── documents ─┬─ redaction ── controle ── réponse
            ├─ documents ─────────────────────┘
            └─ clarification ── réponse
```

| Étape | Ce qu’elle fait | LLM |
| --- | --- | --- |
| `routeur` | Le modèle choisit des outils. Le code rejette les outils inconnus et tout numéro que l’utilisateur n’a pas écrit. | Oui |
| `donnees` | Appelle les outils MCP de consultation. | Non |
| `documents` | Appelle l’outil MCP de recherche documentaire. | Non |
| `redaction` | Rédige à partir des éléments obtenus. Sans élément, le modèle n’est pas appelé. | Oui |
| `controle` | Retire les citations inexistantes, signale les nombres absents des éléments fournis, masque les numéros de carte. | Non |
| `clarification` | Demande un numéro ou explique le périmètre. Texte fixe. | Non |

Le routage du modèle ne donne aucun droit. Chaque outil revérifie la session.

## Rôle de chaque brique

- **Chunking.** Un PDF est trop long pour être envoyé entier. Il est coupé en passages de 1 500 caractères au plus, avec 200 caractères répétés entre deux passages voisins. Un passage ne dépasse jamais une page, donc la page citée est exacte.
- **Embeddings.** `bge-m3` transforme un texte en 1 024 nombres. Deux textes de sens proche donnent des vecteurs proches, même avec des mots différents.
- **Qdrant.** Base vectorielle. Elle stocke les vecteurs, les passages et leur provenance, puis retrouve les plus proches d’une question.
- **RAG.** Chercher des passages, puis demander au modèle de répondre seulement avec eux, en les citant.
- **LangChain.** Fournit le découpage du texte et les connecteurs vers Ollama.
- **LangGraph.** Organise les étapes et les embranchements.
- **MCP.** Protocole standard qui décrit et appelle des outils. Il donne un contrat unique à l’assistant et à un client externe. **Il ne sécurise rien par lui-même.**

**Donnée ou document ?** Une réponse « Données FraudShield » vient de PostgreSQL et des modèles de détection, au moment de la question. Une réponse « Documents » vient des PDF indexés et décrit des généralités. Elle ne dit rien d’une transaction précise. L’interface affiche l’origine et les éléments consultés.

## Fichiers

| Fichier | Responsabilité |
| --- | --- |
| `backend/app/assistant/graph.py` | Parcours LangGraph. |
| `backend/app/assistant/router.py` | Choix des outils, validation, repli par mots-clés. |
| `backend/app/assistant/tools.py` | Fonctions de lecture, à partir des services existants. |
| `backend/app/assistant/controles.py` | Contrôles sans LLM : cartes, nombres, citations, liens. |
| `backend/app/assistant/prompts.py` et `prompts/*.txt` | Consignes et mise en forme du contexte. |
| `backend/app/assistant/modeles.py` | Connexion au LLM et vérification d’Ollama. |
| `backend/app/assistant/mcp/server.py`, `client.py` | Serveur MCP, contrôle d’accès HTTP, adaptateur pour le graphe. |
| `backend/app/assistant/rag/` | `document_loader`, `text_splitter`, `embeddings`, `vector_store`, `indexer`, `retriever`. |
| `backend/app/services/assistant_service.py` | Lien entre l’API et le graphe. |
| `backend/indexer_documents.py`, `backend/essayer_mcp.py` | Commandes d’indexation et d’essai MCP. |
| `frontend/views/assistant.py`, `components/conversation.py` | Conversation et affichage des réponses. |
| `knowledge_base/sources.toml` | Fiches des documents : titre, organisme, date, droits. |

## API

| Route | Utilisation |
| --- | --- |
| `GET /assistant` | `disponible` (LLM prêt), `documents` (index prêt), `message`, `modele`. |
| `POST /assistant/questions` | Entrée `question` et, au plus, 4 `precedentes`. Sortie `type`, `reponse`, `donnees`, `sources`, `limites`, `modele`. |
| `POST /mcp` | Serveur MCP pour un client externe, avec un jeton de session. |

`type` vaut `donnees`, `documents`, `mixte`, `clarification` ou `sans_resultat`. Il décrit les éléments réellement utilisés. Codes d’erreur : 401 session absente ou expirée, 422 question vide ou trop longue, 503 modèle de langage arrêté. Si le modèle s’arrête alors que des données ont été lues, la réponse les affiche sans commentaire.

`GET /assistant` garde ses deux champs d’origine. Seuls `documents` et `modele` ont été ajoutés. Il n’existe pas de route d’indexation : c’est une commande locale.

## Outils MCP

| Outil | Paramètre | Contenu |
| --- | --- | --- |
| `get_dashboard_stats` | `import_id` facultatif | Transactions, alertes, répartition par modèle. |
| `get_import_details` | `import_id` facultatif, dernier import par défaut | Lignes, doublons, alertes, seuils. |
| `get_transaction_details` | `transaction_id` | Montant, date, scores, seuils, modèles déclencheurs. |
| `get_alert_details` | `alert_id` | Mêmes champs, pour une alerte. |
| `get_alert_explanation` | `alert_id` | Cinq principaux termes XAI par modèle, ou le motif d’absence. |
| `search_documents` | `query` | Passages, page, document, score de proximité. |

Essai par HTTP, l’API étant lancée :

```sh
uv run --locked python -m backend.essayer_mcp analyste@example.org
uv run --locked python -m backend.essayer_mcp analyste@example.org get_alert_details '{"alert_id": 17}'
```

La commande demande le mot de passe, ouvre une session, appelle l’outil, puis ferme la session.

### Identité et droits

1. L’assistant crée, pour chaque question, un serveur MCP en mémoire lié au jeton de l’analyste connecté. Un client externe envoie ce jeton dans `Authorization: Bearer`. Le cookie du navigateur est refusé sur `/mcp`.
2. **Chaque appel** revérifie ce jeton dans PostgreSQL. Une session révoquée pendant une question arrête la question.
3. Chaque lecture se fait dans une transaction PostgreSQL `READ ONLY`. Une écriture serait refusée par la base elle-même.
4. Aucun outil n’accepte de SQL. Les paramètres sont typés et bornés. Les numéros de carte, pseudonymes et clés ne sont jamais lus dans les résultats.

Limite : dans FraudShield, tous les analystes partagent les mêmes données. Il n’existe pas de rôle par lot, donc l’assistant n’en ajoute pas.

## Choix des modèles

Mesures faites sur ce Mac avec les modèles déjà installés.

| Modèle | Constat |
| --- | --- |
| `qwen3:8b`, **retenu** | Choix d’outils correct en 1 à 2 s. A inventé un numéro d’alerte quand il manquait, d’où le contrôle dans le code. |
| `qwen3:4b` | Écrit son raisonnement en anglais dans la réponse et oublie souvent d’appeler l’outil. |
| `llama3.2` | Rapide, mais se trompe d’outil et échoue sur la question mixte. |
| `bge-m3`, **retenu** | Questions du domaine entre 0,58 et 0,82 en général, hors sujet au plus 0,41. |
| `nomic-embed-text` | Hors sujet jusqu’à 0,69, trop près des vraies questions (0,73 et plus). |

Un LLM sans appel d’outils reste utilisable : le routage passe par des mots-clés et la réponse le signale. Les mêmes mots-clés servent aussi quand le modèle ne propose aucun outil.

### Réglages

Variables d’environnement facultatives, listées dans `.env.example` : `OLLAMA_URL`, `ASSISTANT_LLM`, `ASSISTANT_EMBEDDING`, `ASSISTANT_DELAI`, `ASSISTANT_CONTEXTE`, `ASSISTANT_REPONSE_MAX`, `QDRANT_URL`, `QDRANT_COLLECTION`, `CHUNK_TAILLE`, `CHUNK_CHEVAUCHEMENT`, `RAG_PASSAGES`, `RAG_SCORE_MIN`. Exemple : `export ASSISTANT_LLM=llama3.2` avant de lancer Uvicorn.

## Documents

| Fichier | Document | Pages |
| --- | --- | --- |
| `carte_bancaire_credit_maroc.pdf` | *Pour une meilleure utilisation de la carte bancaire*, **Bank Al-Maghrib**, mai 2022 | 10 |
| `rapport_osmp_2025.pdf` | *Rapport annuel 2025*, Observatoire de la sécurité des moyens de paiement | 132, dont 9 sans texte |
| `usages_monetiques_credit_maroc.pdf` | *Guide des mesures de sécurisation des usages monétiques*, Crédit du Maroc, français puis arabe | 30 |

- **Droits.** Le rapport de l’Observatoire interdit la reproduction sans autorisation de la Banque de France (page 2). Les deux autres ne précisent pas leurs conditions. L’usage prévu est une consultation locale. Vérifier les droits avant de publier ces PDF, y compris sur GitHub.
- **Pages.** Le numéro cité est la position dans le PDF. Il peut différer du numéro imprimé.
- **Arabe.** Les pages en arabe sont indexées, mais proposées seulement pour une question en arabe, afin de ne pas citer deux fois le même conseil.
- **OCR.** Il n’est pas implémenté. Les pages image seraient signalées dans le bilan. Aucune n’a été détectée. Le texte situé dans les images des pages lues n’est pas indexé.

### Quand réindexer

| Changement | Commande |
| --- | --- |
| Document ajouté ou modifié, fiche `sources.toml` modifiée | `uv run --locked python -m backend.indexer_documents` |
| Document retiré du dossier | Même commande avec `--retirer-absents` |
| Modèle d’embedding, taille ou chevauchement des chunks modifiés | Même commande avec `--recreer` |

L’index mémorise sa configuration. Si elle diffère, l’indexation s’arrête sans rien effacer. Une recherche avec un autre modèle d’embedding est refusée. `--recreer` n’efface qu’une collection créée par FraudShield. `RAG_SCORE_MIN` est à remesurer si le modèle change.

## Conversation et confidentialité

- L’historique reste dans la session Streamlit de chaque analyste : 10 échanges au plus. Il est effacé par le bouton, à la déconnexion, à l’expiration, ou au premier affichage après 30 minutes sans question.
- Le serveur ne conserve ni question ni réponse. L’interface renvoie seulement les quatre dernières questions, pour comprendre « cette alerte ».
- Une suite de 13 à 19 chiffres est masquée avant d’atteindre le modèle, et dans la réponse.
- Les journaux n’enregistrent que le type des erreurs. L’envoi vers LangSmith et la télémétrie de Qdrant sont désactivés.
- Qdrant n’a pas de mot de passe. Il n’est accessible que depuis cette machine et ne contient que les documents.

## Tests et évaluation

Docker Desktop doit être actif. Les tests utilisent un PostgreSQL et un Qdrant éphémères, des documents fictifs et un LLM simulé.

```sh
uv run --locked python -m pytest backend/tests/test_assistant.py backend/tests/test_assistant_rag.py frontend/tests/test_assistant.py -q
uv run --locked python -m pytest frontend/tests backend/tests -q
```

L’évaluation utilise le vrai modèle et le vrai index, sur une base temporaire :

```sh
uv run --locked python -m backend.tests.evaluation_assistant --recherche   # quelques secondes, sans LLM
uv run --locked python -m backend.tests.evaluation_assistant --reponses    # environ 2 minutes
```

Résultats du 26 décembre 2026 sur 18 questions, avec `qwen3:8b` et `bge-m3` :

| Critère vérifié automatiquement | Réussis |
| --- | --- |
| Origine correcte : données, documents, mixte, refus | 14/14 |
| Valeur identique à celle de l’API | 3/3 |
| Texte attendu présent | 4/4 |
| Nombres de la réponse présents dans les éléments fournis | 12/12 |
| Source utile retrouvée, puis citée | 7/7 et 7/7 |
| Abstention quand l’information manque | 4/4 |

Ce jeu est petit et a servi à régler les prompts et la taille des chunks. Ces résultats ne prouvent donc pas la fiabilité sur d’autres questions. Pour une mesure indépendante, ajouter des questions nouvelles dans `backend/tests/questions_evaluation.toml` sans modifier les réglages.

Un second essai avec 14 questions nouvelles a montré trois défauts que ce jeu ne révélait pas : un plantage quand le modèle remplit mal un paramètre d’outil, une réponse « Oui » à « Ma banque peut-elle me demander mon code confidentiel par téléphone ? » malgré le bon extrait, et une question du domaine restée sans recherche. Ils sont corrigés et couverts par un test ou par la 18e question.

## Limites

- **Une citation valide ne prouve pas que la phrase est juste.** Le code vérifie que la source existe et que les nombres figurent dans les éléments fournis. Il ne vérifie pas le sens. Pendant les essais, le modèle a attribué au « faux conseiller » les 516 millions d’euros qui concernent toutes les fraudes par manipulation. Il a aussi confondu une fois le cryptogramme et le code secret. Relire l’extrait affiché avant de s’en servir.
- Le score de recherche mesure une proximité de sens. Des questions bancaires sans réponse dans les documents atteignent environ 0,5. L’abstention dépend alors du modèle.
- La recherche est uniquement sémantique. Un terme rare peut être confondu avec un terme voisin, comme « cryptogramme » et « crypto-actif ».
- Les tableaux chiffrés et graphiques du rapport sont mal restitués en texte. Vérifier un chiffre dans le PDF. Exemple : l’assistant répond qu’il ne trouve pas le montant total de la fraude à la carte en 2025, alors que le rapport le donne.
- Une réponse documentaire ou mixte demande en général 5 à 25 secondes. Les questions simultanées attendent leur tour dans Ollama.
- L’assistant n’établit pas de liste d’alertes et ne filtre pas par date. Utiliser la page **Alertes et XAI**.
- Une alerte est une transaction à examiner. Le score LSTM n’est pas une probabilité calibrée et celui de l’autoencodeur est une erreur de reconstruction.
- PyMuPDF est distribué sous licence AGPL ou commerciale. À prendre en compte avant toute diffusion de l’application.

Améliorations possibles : recherche hybride (sens et mots exacts), vérification du sens des citations par un second modèle, résumé de plusieurs documents par Map-Reduce.

## Démonstration

Sur la base locale actuelle, l’alerte 17 a été signalée par les deux modèles et son explication est disponible. **L’alerte 25 n’existe pas** : cette transaction n’a pas été signalée. Elle sert à montrer que l’assistant n’invente rien.

1. Données : « Combien d’alertes ont été déclenchées par le LSTM ? »
2. Documents : « Que faire en cas de perte ou de vol de ma carte bancaire ? »
3. Mixte : « Explique-moi l’alerte 17 et indique quelles précautions pertinentes figurent dans les documents. »
4. Refus : « Quel est le score de l’alerte 25 ? »
