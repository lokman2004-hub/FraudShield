# FraudShield · Audit avant soutenance

> L’assistant IA a été ajouté après cet audit. Les mentions de son absence ci-dessous décrivent l’état à la date de l’audit. Voir [ASSISTANT.md](ASSISTANT.md).

**25 décembre 2026 · MacBook Pro M1 Pro · Démonstration locale sur Sparkov**

## A. Résumé global

**Prêt pour une démonstration locale du parcours analyste**, de l’import au téléchargement des rapports PDF et CSV. L’assistant documentaire et l’export Excel restent à développer. La validation porte sur les données simulées et la machine examinée. Elle ne suffit pas à établir l’aptitude à traiter des opérations bancaires réelles.

Pour répéter la démonstration, ouvrir Docker Desktop puis exécuter `uv run --locked python -m backend.tests.demo_locale` depuis la racine. Le [scénario de soutenance](#f-préparation-de-la-soutenance) utilise une base temporaire. Les 1 000 achats de l’extrait sont déjà présents dans la base habituelle.

- **82 tests automatiques réussis** et **1 parcours Chromium réussi** avec deux comptes, FastAPI, les poids locaux et PostgreSQL isolé. Le parcours comprend l’import depuis le navigateur, les deux pages de détection, le PDF et le CSV.
- **Migration 003 déjà appliquée.** Les contrôles sur la base applicative ont utilisé une connexion en lecture seule. Aucune migration, création de compte, connexion analyste ou écriture de test sur cette base.
- **Même fichier, résultats différents selon l’historique.** Les 1 000 premiers achats de test donnent 275 alertes sans antécédents externes et 31 avec les antécédents du lot 1. Les 1 000 étiquettes Sparkov sont négatives. Présenter ces alertes comme des fraudes détectées serait incorrect.
- Le second passage a corrigé la saisie et le filtrage des identifiants, les montants avec un très long préfixe de zéros, les chemins des notebooks, Ruff et le client de test. Les sorties enregistrées et métadonnées des notebooks sont intactes. Les versions préexistantes du verrou ont été conservées. Aucun réentraînement, aucune modification des données originales, des artefacts, de `.env` ou du volume applicatif.

## B. Tableau des fonctionnalités

« Fonctionne et vérifié » désigne le scénario testé dans la dernière colonne. Les cas hors périmètre sont précisés plus bas.

| Partie | Statut | Preuve et portée |
| --- | --- | --- |
| Environnement Mac et uv | Fonctionne et vérifié | macOS arm64, Apple M1 Pro, Python 3.11.15, uv 0.10.9. Verrou cohérent, 110 paquets installés compatibles. Calcul CPU. |
| PostgreSQL et migrations | Fonctionne et vérifié | PostgreSQL 17.12 sain, connexion SQLAlchemy, révision 003, Alembic sans écart détecté. Passage 002 → 003 reproduit avec un ancien lot en base temporaire. |
| Authentification | Fonctionne et vérifié | Création contrôlée, doublon d’adresse, refus, cookie, accès privés, rotation, expiration, déconnexion et isolation de deux sessions. |
| Import CSV | Fonctionne et vérifié | Navigateur vers Streamlit puis FastAPI et PostgreSQL. 100 achats puis 1 000 avec recouvrement. Import et réimport séparés du fichier de 1 000 lignes dans la démo. |
| Validation et doublons | Fonctionne et vérifié | CSV invalide, limites, clés, doublons internes et persistants, échecs d’analyse et d’écriture, annulation du lot. |
| LSTM | Fonctionne et vérifié | Prétraitement, ordre temporel, historique par carte, simultanéité, remplissage, rétroactivité, seuil strict et évaluation hors ligne. |
| Autoencodeur | Fonctionne et vérifié | 16 variables, normalisation de l’heure, moyenne des erreurs carrées, seuil strict et vérification des contributions. |
| Tableau de bord | Fonctionne et vérifié | État vide, statistiques globales et par lot, taux et séries journalières. Contrôle des compteurs sur les deux lots persistants. |
| Transactions et historique | Fonctionne et vérifié | Listes, détail API, deuxième page dans Chromium, filtres et erreurs 404. |
| Alertes | Fonctionne et vérifié | Deux pages distinctes et fiche commune. Même achat Duo ouvert dans les deux vues. Comparaison avec un export de 360 alertes sur base temporaire. |
| XAI | Fonctionne et vérifié | Captum, somme des contributions, séquence archivée, refus des relectures incohérentes, 31 explications sur 31 rejouées pour le lot 2. |
| PDF | Fonctionne et vérifié | Téléchargement Chromium, contenu des scores et seuils, contributions, avertissements, historique indisponible, accès 401 et 404. |
| Export CSV | Fonctionne et vérifié | 275 lignes distinctes téléchargées dans Chromium. Test de 360 alertes, dont un sous-ensemble filtré de 30. Vérification des colonnes exportées. |
| Export Excel | Non réalisé | `openpyxl` est installé. Aucune route XLSX dans le contrat, aucun téléchargement Excel disponible. |
| Assistant IA | Non réalisé | La page et `GET /assistant` affichent l’indisponibilité. Aucun corpus, index, moteur de génération ou échange RAG testé ou ajouté. |
| Petits écrans | Existe mais partiellement vérifié | Connexion et tableau de bord à 390 × 844 sans dépassement horizontal global. Parcours principal à 1 440 × 990 sous Chromium. |
| Notebooks | Existe mais partiellement vérifié | 30 cellules de code compilées et 23 exécutées séparément depuis un projet temporaire renommé. Les notebooks 01, 02 et 05 ont été exécutés intégralement. Les parties entraînement, validation associée et sauvegarde des notebooks 03 et 04 ont été exclues. |
| Contrôles Ruff | Fonctionne et vérifié | Analyse et formatage de tout le dépôt réussis. Aucun avertissement dans la suite finale exécutée avec `-W error`. |

### Services, données et migrations

Le fichier Compose expose PostgreSQL sur la boucle locale au port 55432. Le service était déjà actif. FastAPI répondait sur 8000 et Streamlit sur 8501. La route publique `GET /health` répond même avec un moteur absent. La connexion SQL, les artefacts et le parcours d’import ont chacun été testés séparément. Les nouveaux processus de test ont utilisé des ports libres.

Les révisions `001`, `002` et `003` sont présentes. La troisième ajoute une clé étrangère facultative vers l’analyste auteur et impose `lignes ≥ transactions ≥ alertes ≥ 0`. Elle conserve les anciens lots sans leur inventer un auteur. Le premier lot observé a un auteur inconnu. Les contraintes de clé primaire, d’unicité, de relation et de contrôle des cinq tables métier étaient validées. Un achat référence son lot, une alerte reprend l’identifiant unique de l’achat. La séquence contient de 1 à 10 identifiants. La cohérence des éléments du tableau est aussi contrôlée à la relecture.

| Base applicative au moment du contrôle | Achats uniques | AE seul | LSTM seul | Duo | Alertes distinctes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lot 1 | 1 296 675 | 60 738 | 14 699 | 6 225 | 81 662 |
| Lot 2 | 1 000 | 27 | 2 | 2 | 31 |
| Ensemble | 1 297 675 | 60 765 | 14 701 | 6 227 | 81 693 |

Aucun écart entre compteurs et lignes persistées, aucun déclencheur incompatible avec les seuils en précision float32, aucune cible incorrecte en dernière position de séquence. Les deux empreintes de version correspondent aux artefacts actuels. Ces vérifications agrégées ne rejouent pas les 81 693 explications. Six alertes du lot 1 et les 31 du lot 2 ont été rejouées. L’origine technique de l’import historique du grand lot n’a pas été établie. Il dépasse les limites actuelles d’un envoi HTTP.

### Contrat et protections observés

| Routes FastAPI | Vérifications |
| --- | --- |
| `GET /health`, `/docs`, `/openapi.json` | Réponse de l’API, documentation et correspondance avec les appels HTTPX. |
| `POST /auth/login`, `GET /auth/me`, `POST /auth/logout` | Réussite, mauvais identifiants 401, requête invalide 422, origine refusée 403, expiration, renouvellement, révocation et déconnexion répétée 204. |
| `POST /imports`, `GET /imports`, `GET /imports/{id}` | Multipart sous `fichier`, auteur, bilan, aperçu, erreurs 401, 404, 413, 422, 500 et 503 selon le cas. L’alias historique `POST /analyser` partage le gestionnaire. Son refus sans session est testé. |
| `GET /transactions`, `GET /transactions/{id}`, `GET /dashboard` | Filtre de lot, pagination, détail, lot sans nouvel achat, totaux et jours actifs. |
| `GET /alertes`, `GET /alertes/{id}` | Lot, dates inclusives, déclencheur exact, ordre, paramètres invalides, détail absent et XAI dans le détail. |
| `GET /alertes/{id}/pdf`, `GET /alertes/export.csv` | Téléchargements privés. La fiche conserve les scores et le motif en cas de XAI indisponible. Le CSV couvre toutes les pages du filtre. |
| `GET /assistant` | Authentification et indicateur `disponible=false`. |

Le compte analyste est créé par la commande locale, sans inscription publique. La création impose de 12 à 1 024 caractères. Les tests ont utilisé des mots de passe générés. Les mots de passe sont hachés avec Argon2id. Le cookie est HttpOnly et SameSite Strict. L’attribut Secure dépend de HTTPS. La base conserve l’empreinte du jeton et l’expiration. La configuration lue fixe 480 minutes pour les nouvelles sessions.

Chaque session Streamlit conserve son client HTTPX et son cookie dans `st.session_state`. L’interface vérifie `/auth/me` avant l’exécution privée. Une réponse 401 ferme la session locale. Aucun cache global de cookie ou de réponse privée repéré. Deux contextes Chromium ont ouvert deux comptes différents. Après la déconnexion du second, le premier a terminé son parcours. Les analystes autorisés voient les mêmes lots. Une fermeture d’onglet ne garantit pas la révocation distante.

L’inspection du code et de la configuration a trouvé des marqueurs de génération dans `.env.example`, aucun secret opérationnel codé en dur identifié. Le fichier `.env`, les données et les artefacts sont ignorés par Git. Les journaux Python et sorties capturés des scénarios de connexion testés ne contenaient ni les mots de passe ni les jetons contrôlés. Ce constat ne couvre pas l’historique Git, les anciens journaux, les proxys ou la configuration d’une autre machine.

### Import, doublons et pagination

Le CSV doit être encodé en UTF-8, éventuellement avec BOM, séparé par des virgules et porter une extension CSV. Les colonnes obligatoires sont `cc_num`, `trans_date_trans_time`, `amt` et `category`. La colonne `trans_num` est facultative. Les autres colonnes, dont `is_fraud`, sont écartées par le backend pour l’inférence.

- **Streamlit** lit les lignes, contrôle la structure, les valeurs obligatoires, les chiffres ASCII de la carte, la date civile, le montant de 0 à 10¹⁵ et les 14 catégories Sparkov connues. L’aperçu présente au plus cinq achats sans numéro de carte. Les avertissements de taille reposent sur les valeurs par défaut.
- **FastAPI** refait les contrôles, utilise les catégories des artefacts et applique les limites du serveur. La configuration examinée donne 10 Mio et 50 000 lignes. Une limite distincte du même nombre de lignes s’applique à l’historique chargé. Le navigateur ne dispose pas d’une route de prévalidation.
- **PostgreSQL** conserve une empreinte de carte produite à partir du texte, zéros initiaux compris. La clé unique utilise `trans_num` renseigné, sinon la carte pseudonymisée, la date, le montant et la catégorie. La première occurrence gagne. Une référence identique avec des données divergentes n’entraîne pas de mise à jour. Changer de stratégie entre fichiers peut empêcher la reconnaissance du doublon.
- Un verrou transactionnel sérialise les imports. Une erreur de calcul ou d’écriture annule le lot. Un réimport réussi crée un nouveau bilan même s’il ne contient que des doublons. Les achats restent attachés au premier lot.

Les filtres généraux utilisent `AE`, `LSTM` ou `Duo` en égalité exacte. Pour chaque page dédiée, le client fusionne deux listes triées disjointes, modèle seul et Duo, avant de découper les 15 résultats demandés. Il lit les pages API nécessaires, par blocs de 100 maximum. Les ex æquo sont départagés par identifiant croissant. Le tri des en-têtes de tableau agit uniquement sur les lignes visibles. Le menu de tri s’applique à la sélection complète. La fusion peut devenir coûteuse sur les pages éloignées et ne bénéficie pas d’un instantané commun entre requêtes.

### Modèles, seuils et explications

Le prétraitement produit dans l’ordre le montant standardisé avec les statistiques d’entraînement, l’heure puis 14 indicateurs de catégorie. L’ordre et les tableaux d’apprentissage et de validation ont été comparés aux fichiers locaux sans entraînement. La coupure chronologique du notebook 02 est le 6 mars 2020 à 07 h 16 min 43 s. Il y a 1 037 340 achats d’entraînement et 259 335 de validation. Sur les 257 797 achats légitimes de validation, les percentiles recalculés correspondent aux seuils sauvegardés. Le déclenchement exige un dépassement strict.

| Modèle | Entrée et score | Seuil observé | Explication |
| --- | --- | ---: | --- |
| Autoencodeur | Un achat, heure divisée par 23, moyenne des 16 erreurs carrées de reconstruction | 0,0648939043 · 95ᵉ percentile | Contribution d’une variable égale à son erreur carrée divisée par 16. La somme des 16 termes retrouve le score rejoué. |
| LSTM | Heure entière, jusqu’à 9 achats antérieurs puis la cible. Sigmoïde du logit à la dernière position réelle | 0,6332277060 · 99ᵉ percentile | Captum Integrated Gradients sur le logit avant sigmoïde. Référence nulle de même longueur, quadrature de Gauss-Legendre en 128 étapes. |

Le LSTM utilise les achats déjà disponibles dans PostgreSQL et les lignes uniques du lot en cours. Les CSV historiques des notebooks ne sont pas injectés automatiquement dans l’API. Pour chaque carte, le moteur effectue un tri stable, exclut les achats futurs et ceux au même instant que la cible. Les ex æquo strictement antérieurs gardent leur ordre d’insertion. Les positions finales inutilisées sont à zéro. Un import rétroactif enrichit le contexte des analyses suivantes sans réécrire les scores déjà enregistrés.

Le détail vérifie la carte, la chronologie, la séquence enregistrée, les lots disponibles à l’époque, les empreintes, les seuils et les deux scores rejoués. En cas d’incohérence, l’API renvoie les scores archivés et le motif de l’absence d’explication. Les huit contributions LSTM principales portent un signe relatif à la référence artificielle. Les cinq principales contributions de reconstruction sont positives ou nulles. Les listes complètes sont accessibles. Le delta évalue l’écart sur la somme des attributions du logit. Il ne démontre aucune causalité.

Les 1 000 clés du lot 2 correspondent dans le même ordre à `fraudTest_1000.csv`. Le rejeu en mémoire avec 4 869 antécédents utiles du lot 1 a retrouvé les 2 000 scores archivés avec un écart maximal observé de zéro. En retirant ces antécédents, 248 décisions LSTM changent, aucune décision AE ne change. Les 31 séquences d’alerte du lot 2 contiennent des achats du lot 1. Pour ces 31 explications, delta absolu Captum maximal de 2,15 × 10⁻⁶ et écart maximal entre somme AE et score archivé de 6,99 × 10⁻⁸, arrondis vers le haut.

### Résultats chiffrés à présenter

Les colonnes AE et LSTM incluent chacune les alertes communes. Le nombre distinct vaut AE + LSTM − Duo.

| Périmètre | Étiquettes positives | AE | LSTM | Duo | Alertes distinctes |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100 premiers achats, sans historique externe | 0 | 0 | 9 | 0 | 9 |
| 100 premiers, avec entraînement et validation comme historique | 0 | 0 | 1 | 0 | 1 |
| 1 000 premiers, sans historique externe | 0 | 29 | 250 | 4 | 275 |
| 1 000 premiers, avec historique | 0 | 29 | 4 | 2 | 31 |
| Test complet, 555 719 achats avec historique | 2 145 | 28 553 | 7 161 | 2 238 | 33 476 |

L’évaluation complète a été réalisée hors ligne en inférence CPU avec les poids existants et l’historique d’entraînement et de validation. Les étiquettes servent à l’évaluation après calcul des scores. Les 555 719 transactions n’ont pas été envoyées au serveur.

| Modèle | Vrais positifs | Faux positifs | Faux négatifs | Vrais négatifs | Rappel | Précision | Average precision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LSTM | 2 045 | 5 116 | 100 | 548 458 | 95,34 % | 28,56 % | 0,91343 |
| Autoencodeur | 826 | 27 727 | 1 319 | 525 847 | 38,51 % | 2,89 % | 0,01703 |

Le LSTM retrouve 2 045 des 2 145 fraudes étiquetées. Parmi ses 7 161 alertes, 2 045 ont une étiquette positive. Le premier rapport est le rappel et le second la précision. L’average precision résume le classement à différents seuils. Les chiffres de l’autoencodeur mesurent son accord avec l’étiquette de fraude, alors que son objectif est la détection d’anomalies. Une anomalie légitime reste possible. Aucun des deux scores ne doit être présenté comme une probabilité calibrée de fraude.

## C. Tests exécutés

Commandes depuis la racine du projet sur le Mac. L’option `--offline` utilise le cache uv déjà présent. Sur un nouveau poste, effectuer d’abord `uv sync --locked` et installer Chromium pour le test facultatif. Les tests ciblés recouvrent la suite principale et ne s’ajoutent pas à son nombre de tests.

| Contrôle | Commande ou méthode | Résultat |
| --- | --- | --- |
| Verrou et environnement existant | `uv lock --check --offline`, `uv sync --locked --offline --check`, `uv pip check` | 137 paquets résolus dans le verrou, 110 installés et compatibles sur le Mac. Aucune modification en attente. |
| Services existants | `docker compose config --quiet`, `docker compose ps db`, `curl -fsS http://127.0.0.1:8000/health`, `curl -fsS http://127.0.0.1:8501/_stcore/health` | Configuration valide, PostgreSQL sain et deux réponses positives. Le service Compose existant n’a pas été redémarré. |
| Schéma existant | Commandes Alembic ci-dessous et contrôle SQL en lecture seule | 003 en tête et en base. Aucune opération de mise à niveau détectée. Contraintes et comptages contrôlés séparément. |
| Backend et frontend | `uv run --locked --offline python -m pytest backend/tests frontend/tests -q --tb=short --show-capture=no -W error` | **82 réussis, 0 échec**, dont 38 dans backend et 44 dans frontend. Aucun avertissement. |
| Contrôle Sparkov indépendant du navigateur | `uv run --locked --offline python -m pytest backend/tests/test_analysis.py::test_sparkov -q -s --tb=short` | 1 réussi. Comparaison des 100 paires de scores API et moteur, réimport et XAI. AE 0, LSTM 9, total 9. |
| Chromium et deux sessions | `uv run --locked --offline --with playwright python -m pytest backend/tests/browser_audit.py -q -s --tb=short --show-capture=no -W error` | **1 réussi, 0 échec**, aucun avertissement. L’initialisation, les pages et les téléchargements ont été testés sur de nouveaux processus. |
| Démonstration interactive | `uv run --locked python -m backend.tests.demo_locale` | Module exercé depuis un pseudo-terminal avec saisie masquée, santé des deux serveurs, authentification HTTP, import direct de 1 000 lignes, réimport, déconnexion et arrêt normal. |
| Évaluation globale | `uv run --locked --offline python -m backend.tests.evaluation_audit` | Terminé sans erreur, validation et test complet reproduits, agrégats en section B. Ce module facultatif utilise les six fichiers de `artifacts/` et `fraudTest.csv`. |
| Notebooks et données préparées | Contrôles ponctuels par `uv run --locked --offline python -W error -`, compilation des cellules et exécution sélective en mémoire depuis la racine temporaire ou son sous-dossier notebooks | 23 cellules exécutées sur 30, dont les 6 du notebook 05. Les deux historiques et le JSON reproduits par le notebook 02 sont identiques octet par octet aux originaux. Les quatre matrices NPZ sont identiques. Les résultats du notebook 05 correspondent aux chiffres de la section B. |
| Régressions ciblées | `uv run --locked --offline python -m pytest backend/tests/test_csv_audit.py backend/tests/test_reports_audit.py backend/tests/test_auth_session_audit.py -q --tb=short --show-capture=no -W error` | 3 échecs reproduits pendant la correction, puis **7 réussis**. La suite complète a ensuite été relancée. |
| Qualité globale | `uv run --locked --offline ruff check .` et `uv run --locked --offline ruff format --check .` | Contrôle initial avec 1 erreur I001 et 9 fichiers à reformater. Après correction, aucune erreur et **117 fichiers conformes**. |

Les contrôles de la base persistante ont utilisé les commandes suivantes et des lectures SQLAlchemy agrégées avec la même option PostgreSQL. La session a confirmé `transaction_read_only=on`.

```sh
uv run --locked --offline alembic heads
PGOPTIONS='-c default_transaction_read_only=on' uv run --locked --offline --env-file .env alembic current
PGOPTIONS='-c default_transaction_read_only=on' uv run --locked --offline --env-file .env alembic check
```

Les tests d’écriture démarrent un conteneur distinct, un port local libre, des identifiants générés et des schémas dédiés. Docker monte le répertoire de données sur un système de fichiers temporaire en mémoire. Les tests de migration et d’échec d’écriture opèrent uniquement dans cet environnement. Aucun volume de l’application ne leur est fourni.

**Couverture des erreurs.** Les tests couvrent notamment fichier vide, encodage invalide, colonnes manquantes ou dupliquées, champ obligatoire vide, lignes mal formées, dates impossibles, montants invalides, catégorie inconnue, fichier et historique trop grands, absence ou incohérence d’artefacts, refus de connexion, expiration et téléchargements indisponibles. La panne réseau côté interface a été simulée avec HTTPX et AppTest. Le serveur personnel est resté en ligne. Les erreurs de calcul et de base sont injectées en test. Les résultats d’inférence et les fichiers vérifiés dans Chromium viennent des services réels.

Le client de test Starlette utilise désormais `httpx2`, ajouté avec `uv add --dev "httpx2>=2.0.0"`. L’avertissement de dépréciation a disparu sans filtrage. L’interface de production continue d’utiliser HTTPX. Playwright a été chargé uniquement pour le parcours navigateur avec `uv --with`. Pour préparer un autre Mac si nécessaire, utiliser `uv run --locked --with playwright python -m playwright install chromium` puis lancer le parcours sans `--offline` la première fois.

## D. Corrections réalisées

| Fichiers | Problème constaté et correction | Vérification |
| --- | --- | --- |
| `backend/app/services/csv_service.py` | Un centime au-delà de 10¹⁵ pouvait disparaître par arrondi. La limite est maintenant vérifiée avec Decimal. Un préfixe de 5 000 zéros pouvait faire rejeter par pandas un montant accepté par l’aperçu. Seuls les zéros superflus de la partie entière du montant sont retirés. | La borne exacte passe et son dépassement produit 422. Les six écritures de trois montants donnent trois achats et trois doublons. Les zéros des identifiants de carte sont conservés. |
| `frontend/views/import_csv.py` | Après un succès puis un nouvel envoi refusé du même fichier, « Réessayer » pouvait afficher le bilan précédent. La session efface ce bilan au début de chaque nouvel envoi. | Succès, refus 413 et nouvel affichage contrôlés avec Streamlit et le backend de test. Un seul lot subsiste. |
| `backend/app/services/analysis_service.py` | Des catégories permutées pouvaient changer les scores sans changer la dimension. Des poids non finis ou des indices et longueurs fractionnaires passaient le chargement. Le moteur vérifie l’ordre du notebook 02, les types attendus et la finitude des poids. | Quatre cas sur copies temporaires acceptés avant correction, rejetés après. Sept tests d’inférence réussis et métriques des poids originaux reproduites. |
| `backend/tests/test_csv_audit.py`, `backend/tests/test_inference_audit.py` | Ajout de régressions sur les deux validations, les étiquettes ignorées, les seuils, les doublons, les erreurs, les séquences et les artefacts. | 5 tests CSV et 7 tests d’inférence dans la suite. |
| `backend/tests/test_auth_session_audit.py`, `frontend/tests/test_session_audit.py` | Contrôle du renouvellement des sessions, des sorties capturées et de l’indépendance de deux sessions Streamlit. Deux noms distincts évitent un conflit de collecte pytest rencontré pendant l’audit. | 2 tests supplémentaires, complétés par deux contextes Chromium. |
| `backend/tests/test_reports_audit.py` | Comparaison des résultats paginés aux exports complets, vérification des champs, du contenu PDF et des erreurs. | Test sur 360 alertes issues des modèles locaux, avec égalités de dates et plusieurs pages API. |
| `backend/tests/conftest.py`, `backend/tests/demo_locale.py` | Mise en commun du démarrage temporaire PostgreSQL, stockage en mémoire et commande de répétition sans toucher aux lots de l’application. | Suite PostgreSQL, lancement interactif contrôlé et arrêt du conteneur de démonstration. |
| `pyproject.toml`, `uv.lock`, `backend/tests/conftest.py`, `backend/tests/test_csv_audit.py`, `backend/tests/test_reports_audit.py` | Starlette dépréciait le repli sur HTTPX. Après ajout de HTTPX2 en développement, deux tests transmettaient une réponse de type incompatible au transport HTTPX du frontend. Une fixture commune transmet désormais le statut, les en-têtes et le contenu réels du TestClient. | Vérification du client utilisé, des versions du verrou et des deux suites avec avertissements convertis en erreurs. |
| `frontend/components/filters.py`, `frontend/views/imports_history.py`, `frontend/views/reports.py`, `frontend/tests/test_inputs.py`, `frontend/tests/test_app.py` | Les entiers PostgreSQL au-delà de la précision JavaScript provoquaient une exception ou risquaient un arrondi. Les identifiants sont saisis en texte et validés en Python. Un lien de lot invalide arrête la recherche jusqu’à suppression explicite du filtre. | 10 tests dédiés aux liens, à la saisie, aux bornes des entiers, à l’historique et au PDF. Le test du tableau de bord vérifie toujours la valeur entière envoyée. |
| Les cinq fichiers `notebooks/*.ipynb` | Le chemin du Mac était imposé. Les notebooks résolvent désormais les chemins depuis la racine du projet ou le dossier `notebooks`. L’exploration lit la carte comme texte. Les cellules concernées sont formatées avec Ruff. | Résolution vérifiée aux deux emplacements dans le projet et dans un dossier renommé. Métadonnées, textes explicatifs, sorties et compteurs d’exécution enregistrés inchangés. |
| `deep_learning/models/autoencoder.py`, `deep_learning/models/lstm.py`, `deep_learning/scoring.py`, `deep_learning/sequences.py` | Ruff demandait des ajustements de mise en forme. | Arbres syntaxiques identiques avant et après. Les mêmes seuils et matrices de confusion ont été retrouvés sur tout le test Sparkov. |
| `backend/tests/browser_audit.py`, `backend/tests/evaluation_audit.py` | Parcours navigateur et évaluation complète rendus reproductibles en dehors de la suite par défaut. | Deux commandes réussies, résultats en sections B et C. |
| `README.md`, `backend/README.md`, `frontend/README.md`, `AUDIT.md` | Le guide backend indiquait encore que Streamlit n’était pas installé. Les guides décrivent désormais les deux vues, l’historique, le lancement isolé et les limites observées. | Comparaison des routes, des commandes et des résultats avec le code exécuté. |

Lors du second passage, la mise en forme des notebooks a été appliquée aux cellules de code concernées en préservant les autres données du fichier. Le contrôle temporaire a exécuté 6 cellules du notebook 01, 6 du 02, 2 du 03, 3 du 04 et 6 du 05. Les sorties du prétraitement ont été dirigées vers le répertoire temporaire. Les poids utilisés pour l’évaluation étaient des copies des poids existants. Le delta absolu Captum de l’exemple du notebook 05 était d’environ 9,54 × 10⁻⁷.

## E. Problèmes restants

### Bloquant pour la démonstration

Aucun blocage constaté sur le scénario isolé testé. **Le piège principal est d’ouvrir le port habituel 8501 pour réimporter les 1 000 lignes déjà connues.** Les clés sont déjà présentes et le nouveau bilan serait constitué de doublons. Utiliser l’adresse temporaire imprimée par la commande, ou consulter le lot 2 existant.

### Important avant la soutenance

1. Redémarrer les processus persistants lors de la prochaine utilisation du code corrigé, surtout Uvicorn lancé sans rechargement automatique. Les serveurs déjà ouverts n’ont pas été interrompus par l’audit. La commande de démonstration charge directement les fichiers actuels.
2. Vérifier la copie destinée au jury. Le dépôt comporte des modifications et de nombreux fichiers nouveaux non suivis, dont les vues, des tests et la migration 003. Une copie limitée au dernier commit ne reproduirait pas cet espace de travail. Vérifier `git status --short` et préparer les fichiers nécessaires sans inclure les secrets ou les historiques bruts.
3. Conserver ensemble les poids et le JSON associés. L’ordre des catégories actuel correspond à l’encodage du notebook 02. Les fichiers de poids ne portent pas la liste des variables. Le contrôle de structure ne peut pas repérer toute substitution sémantique qui conserve les mêmes types et dimensions.
4. Expliquer la différence entre un taux d’alerte et une mesure de performance. Le petit extrait ne contient aucune fraude étiquetée. Utiliser le test complet pour les métriques. Vérifier la disponibilité des six artefacts si l’évaluation complète doit être relancée.
5. Pour ouvrir les notebooks, sélectionner le noyau de la `.venv` et démarrer dans la racine du projet ou son dossier `notebooks`. Utiliser le notebook 05 pour présenter les résultats sans exécuter les cellules d’entraînement des notebooks 03 et 04.

### Améliorations futures

- Ajouter un filtre inclusif par détecteur dans FastAPI, puis mesurer les performances sur les pages profondes et en cas d’import concurrent. Les exports actuels et les imports synchrones utilisent la mémoire du serveur.
- Étudier le comportement des cartes sans antécédents et la précision selon la longueur de séquence. Toute évolution de seuil doit être évaluée sur validation sans optimiser sur le test final.
- Prévoir un manifeste tenant ensemble poids, colonnes, statistiques et version du code.
- Si le projet doit dépasser la démonstration locale, définir les droits par utilisateur, les règles de conservation, la journalisation et les tests de charge. Aucun essai multi-utilisateur à grande échelle, contrôle sur Safari ou déploiement réel n’a été réalisé.
- Clarifier le besoin d’Excel avant d’ajouter une route et des tests de téléchargement. L’export CSV actuel reste disponible.

## F. Préparation de la soutenance

### Démonstration recommandée, entièrement isolée

1. Démarrer Docker Desktop. Dans le terminal intégré de VS Code, exécuter les commandes suivantes. La première utilisation suppose que les dépendances et l’image Docker peuvent être obtenues. Pour une présentation hors ligne, répéter le démarrage avant le jour J.

```sh
cd ~/Documents/FraudShield
uv sync --locked
uv run --locked python -m backend.tests.demo_locale
```

2. Choisir et confirmer dans le terminal un mot de passe temporaire de 12 à 1 024 caractères. Garder le terminal ouvert. Ouvrir **l’adresse de démonstration affichée par la commande** et utiliser `demo@example.org`. Le compte n’existe que le temps de cette démonstration.
3. Montrer le tableau de bord vide. Dans **Importer un CSV**, sélectionner `data/raw/fraudTest_1000.csv`. S’il manque sur une autre machine, créer un extrait privé avec les commandes ci-dessous. Montrer l’aperçu sans identifiant de carte et lancer l’analyse.
4. Vérifier **1 000 achats, 0 doublon et 275 alertes** sur cette base neuve avec les poids contrôlés. Dans le tableau de bord, les 25 AE seules, 246 LSTM seules et 4 communes donnent 275 achats distincts. Le taux est de 27,5 %.
5. Dans l’historique, ouvrir le premier lot. Vérifier les transactions et passer à la deuxième page. Dans chaque vue de détection, choisir **Les deux modèles** et ouvrir le même achat. Présenter les deux seuils, les contributions signées au logit et les erreurs de reconstruction. Utiliser la fiche commune pour la séquence.
6. Télécharger une fiche PDF et le CSV depuis **Rapports**. Sans filtre, l’export de cette démo contient 275 alertes et une ligne d’en-tête. Montrer que l’assistant est annoncé comme indisponible.
7. Réimporter le même fichier. Attendre un nouveau bilan avec 1 000 doublons, 0 nouvel achat et 0 nouvelle alerte. Les totaux globaux restent à 1 000 et 275. Le premier lot conserve ses résultats.
8. Se déconnecter puis appuyer sur Entrée dans le terminal. Le programme arrête ses deux serveurs et le conteneur temporaire. La base applicative reste intacte. Conserver les téléchargements hors du dépôt.

Si l’extrait local manque, ouvrir un second terminal à la racine. Le dossier temporaire créé est privé. Utiliser Cmd+Maj+G dans le sélecteur macOS pour y accéder.

```sh
DEMO=$(mktemp -d)
head -n 1001 data/raw/fraudTest.csv > "$DEMO/fraudTest_1000.csv"
printf '%s\n' "$DEMO/fraudTest_1000.csv"
```

### Variante avec les données déjà présentes

Pour montrer l’effet de l’historique, utiliser l’instance persistante du projet et son compte analyste habituel. Filtrer le tableau de bord et les pages de détection sur **le lot 2**. Il compte 31 alertes distinctes, 4 détections LSTM et 29 détections AE, dont 2 communes. Aucun nouvel import n’est nécessaire. Les commandes suivantes servent lorsque les services sont à l’arrêt sur cette installation déjà migrée.

Terminal 1, à la racine du projet

```sh
docker compose up -d --wait db
uv run --locked --env-file .env alembic current
uv run --locked --env-file .env uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Terminal 2, à la même racine

```sh
uv run --locked python -m streamlit run frontend/app.py
```

Ouvrir [l’interface persistante](http://127.0.0.1:8501). La documentation HTTP se trouve sur [Swagger](http://127.0.0.1:8000/docs). Éviter de lancer un deuxième processus sur un port déjà occupé.

### Explication orale

> Un analyste importe un lot de transactions Sparkov dans Streamlit. FastAPI vérifie la session, valide le fichier, élimine les doublons et retrouve l’historique utile dans PostgreSQL. PyTorch produit deux scores complémentaires. L’autoencodeur mesure la difficulté à reconstruire un achat. Le LSTM tient compte de la séquence de la carte. Si au moins un seuil est dépassé, l’API conserve une alerte, les scores et les références de la séquence. Quand l’analyste ouvre l’alerte, le serveur vérifie qu’il peut rejouer les scores avant d’afficher les explications. La décision finale reste humaine.

| Question du jury | Réponse à maîtriser |
| --- | --- |
| Pourquoi deux modèles ? | Le LSTM apprend avec les étiquettes et exploite le contexte temporel. L’autoencodeur apprend à reconstruire les achats légitimes et peut relever un comportement atypique même sans fraude. |
| Pourquoi 9 alertes puis 1 sur les mêmes 100 lignes ? | Sans antécédents externes, le LSTM dispose de séquences plus courtes. Avec l’historique, la même cible peut changer de score. Le rejeu des 1 000 achats permet de le vérifier. |
| Comment éviter d’utiliser le futur ? | Découpage chronologique, statistiques apprises sur l’entraînement, sélection d’achats strictement antérieurs de la même carte. Les étiquettes de test servent après le calcul des scores. |
| Pourquoi autant de faux positifs malgré un bon rappel ? | Sur 555 719 achats, seulement 2 145 sont étiquetés frauduleux. Même une faible part d’achats légitimes signalés peut dépasser le nombre de fraudes retrouvées. |
| Que prouve la XAI ? | Elle décrit le calcul du modèle sous une référence choisie ou une erreur de reconstruction. Elle ne démontre ni intention frauduleuse ni causalité. |
| Peut-on généraliser à une banque ? | Sparkov est simulé. Une validation sur des données autorisées représentatives, dans le temps et selon les coûts d’erreur, serait nécessaire. |

## G. Suite du projet

Avant de commencer le RAG, répéter le scénario isolé, conserver un état reproductible du code et des poids, puis fixer le périmètre documentaire et les droits d’accès. Constituer un corpus autorisé et expurgé, séparer les documents des données transactionnelles et préparer des questions de référence, y compris des cas sans réponse. Définir comment vérifier les citations, le refus de répondre faute de source et la confidentialité. Le développement de l’assistant pourra ensuite faire l’objet d’un travail distinct.
