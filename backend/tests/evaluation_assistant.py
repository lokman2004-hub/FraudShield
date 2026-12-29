"""Évaluation de l'assistant avec le vrai LLM et le vrai index, sur une base temporaire.

Ollama et Qdrant doivent être démarrés et les documents indexés. L'index est
seulement lu. Ce script mesure, il ne remplace pas la relecture des réponses.
"""

import argparse
import secrets
import time
import tomllib
from contextlib import contextmanager
from itertools import islice
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.assistant.controles import _nombres
from backend.app.assistant.rag.retriever import Recherche
from backend.app.core.config import ROOT, ReglagesAssistant, Settings
from backend.app.db.session import make_engine
from backend.app.main import create_app
from backend.app.services.auth_service import creer_analyste
from backend.tests.demo_locale import postgres_temporaire

QUESTIONS = Path(__file__).with_name("questions_evaluation.toml")


@contextmanager
def application(lignes=1000):
    """Application complète sur un PostgreSQL éphémère rempli d'un extrait Sparkov."""
    with postgres_temporaire() as url:
        engine = make_engine(url)
        with engine.begin() as conn:
            cfg = Config(str(ROOT / "alembic.ini"))
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
        compte = {"email": "eval@example.org", "password": secrets.token_urlsafe(24)}
        with Session(engine) as db:
            creer_analyste(db, **compte)
        engine.dispose()
        settings = Settings(
            database_url=url,
            card_secret=secrets.token_bytes(32),
            assistant=ReglagesAssistant.from_env(),
        )
        with TestClient(create_app(settings)) as client:
            client.post("/auth/login", json=compte).raise_for_status()
            with (ROOT / "data/raw/fraudTest.csv").open("rb") as source:
                data = b"".join(islice(source, lignes + 1))
            client.post(
                "/imports", files={"fichier": ("extrait.csv", data, "text/csv")}
            ).raise_for_status()
            yield client


def references(client):
    """Numéros et valeurs exactes, lus par les routes ordinaires de l'API."""

    def premiere(modele):
        items = client.get(f"/alertes?modele={modele}&asc=true").json()["items"]
        return items[0] if items else None

    lstm, duo = premiere("LSTM"), premiere("Duo") or premiere("LSTM")
    stats = client.get("/dashboard").json()
    numeros = {"alerte": lstm["id"], "duo": duo["id"], "absente": 999999}
    valeurs = {
        "transactions": stats["transactions"],
        "alertes_lstm": stats["lstm_seul"] + stats["duo"],
        "score_lstm": lstm["lstm"],
    }
    return numeros, valeurs, duo["modele"] == "Duo"


def present(valeur, reponse):
    for ecrit, lu in _nombres(reponse).items():
        decimales = len(ecrit.replace(",", ".").partition(".")[2])
        if lu == round(valeur, decimales) and (decimales >= 2 or valeur == int(valeur)):
            return True
    return False


def evaluer(cas, corps, valeurs):
    """Critères vérifiables automatiquement. None : non applicable."""
    r = {}
    attendu = cas["type"]
    if attendu == "abstention":
        r["abstention"] = corps["type"] in ("sans_resultat", "clarification")
    else:
        r["type"] = corps["type"] == attendu
    if "sources" in cas:
        attendues = {tuple(s) for s in cas["sources"]}
        trouvees = {(s["fichier"], s["page"]) for s in corps["sources"]}
        citees = {(s["fichier"], s["page"]) for s in corps["sources"] if s["citee"]}
        r["source trouvée"] = bool(attendues & trouvees)
        r["source citée"] = bool(attendues & citees)
    for nom in cas.get("valeurs", []):
        r["valeur exacte"] = present(valeurs[nom], corps["reponse"])
    if "contient" in cas:
        r["texte attendu"] = cas["contient"] in corps["reponse"].lower()
    if corps["type"] in ("donnees", "documents", "mixte"):
        r["nombres fournis"] = not any(
            limite.startswith("Nombres à vérifier") for limite in corps["limites"]
        )
    return r


def recherche_seule(cas_liste):
    """Rappel de la recherche, sans LLM. Quelques secondes."""
    recherche = Recherche(ReglagesAssistant.from_env())
    cas_liste = [c for c in cas_liste if "sources" in c and "{" not in c["question"]]
    ok = 0
    for cas in cas_liste:
        attendues = {tuple(s) for s in cas["sources"]}
        rangs = [
            i
            for i, (p, _) in enumerate(recherche.passages(cas["question"]), 1)
            if (p.fichier, p.page) in attendues
        ]
        ok += bool(rangs)
        print(f"{'OK ' if rangs else 'KO '} rangs {rangs} · {cas['question']}")
    print(f"Source utile parmi les passages : {ok}/{len(cas_liste)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recherche", action="store_true", help="sans LLM ni base")
    parser.add_argument("--reponses", action="store_true", help="afficher les textes")
    parser.add_argument("--filtre", default="", help="questions contenant ce texte")
    args = parser.parse_args()
    cas_liste = tomllib.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    cas_liste = [c for c in cas_liste if args.filtre.lower() in c["question"].lower()]
    if args.recherche:
        return recherche_seule(cas_liste)

    totaux = {}
    with application() as client:
        numeros, valeurs, duo_disponible = references(client)
        if not duo_disponible:
            print("Aucune alerte commune dans l’extrait : question ignorée.")
            cas_liste = [c for c in cas_liste if "{duo}" not in c["question"]]
        for cas in cas_liste:
            question = cas["question"].format(**numeros)
            debut = time.monotonic()
            res = client.post("/assistant/questions", json={"question": question})
            duree = time.monotonic() - debut
            if res.status_code != 200:
                raise SystemExit(f"{res.status_code} {res.json()['detail']}")
            corps = res.json()
            criteres = evaluer(cas, corps, valeurs)
            for nom, valide in criteres.items():
                totaux.setdefault(nom, []).append(valide)
            echecs = [nom for nom, valide in criteres.items() if not valide]
            print(
                f"{'KO' if echecs else 'OK'} {duree:5.1f} s {corps['type']:<13} {question}"
                + (f"  -> {', '.join(echecs)}" if echecs else ""),
                flush=True,
            )
            if args.reponses:
                sources = [
                    f"[{s['numero']}]{'*' if s['citee'] else ''} {s['fichier']} p.{s['page']}"
                    for s in corps["sources"]
                ]
                print(corps["reponse"], sources, corps["limites"], "", sep="\n")
    print("\nCritère            réussis")
    for nom, valides in totaux.items():
        print(f"{nom:<18} {sum(valides)}/{len(valides)}")


if __name__ == "__main__":
    main()
