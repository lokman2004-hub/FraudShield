import csv
import hashlib
import io
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal

import pandas as pd
import torch
from captum.attr import IntegratedGradients
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from deep_learning.preprocessing import (
    COLONNE_DATE,
    preparer_transactions,
)
from deep_learning.scoring import AnalyseurFraude

from .database import db
from .routes import analyse, auth, imports

artifacts = Path(__file__).resolve().parents[2] / "artifacts"


@asynccontextmanager
async def lifespan(app):
    app.state.version = hashlib.sha256(
        b"".join(
            (artifacts / f).read_bytes()
            for f in ["autoencodeur.pt", "lstm.pt", "pretraitement.json"]
        )
    ).hexdigest()
    app.state.engine = AnalyseurFraude(artifacts)
    yield
    db.dispose()


app = FastAPI(title="FraudShield", lifespan=lifespan)
origines = ["http://localhost:5173", "http://127.0.0.1:5173"]


@app.exception_handler(RequestValidationError)
async def validation(request: Request, exc: RequestValidationError):
    # Les erreurs de validation standard peuvent inclure la saisie brute.
    if request.url.path == "/auth/login":
        return JSONResponse(
            {"detail": "Vérifiez l’adresse e-mail et le mot de passe."}, status_code=422
        )
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def origine_et_cache(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method == "POST"
        and origin
        and origin not in origines
        and origin != str(request.base_url).rstrip("/")
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=origines,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"statut": "ok"}


app.include_router(auth.router)
protege = APIRouter(dependencies=[Depends(auth.analyste)])
protege.include_router(analyse.router)
protege.include_router(imports.router)


def query(sql, **args):
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), args).mappings()]


fields = "a.id,a.import_id,a.date,a.carte,a.montant,a.categorie,a.ae,a.lstm,b.modele,i.seuil_ae,i.seuil_lstm"
source = " from achats a join alertes b on a.id=b.id join imports i on i.id=a.import_id where "


@protege.get("/alertes")
@protege.get("/alertes/export.csv")
def liste(
    request: Request,
    import_id: int | None = None,
    debut: date | None = None,
    fin: date | None = None,
    modele: Literal["AE", "LSTM", "Duo"] | None = None,
    tri: Literal["date", "montant", "ae", "lstm"] = "date",
    asc: bool = False,
    page: int = Query(1, ge=1),
    taille: int = Query(15, ge=1, le=100),
):
    clauses = ["true"]
    args = {}
    for clause, key, value in [
        ("a.import_id=:lot", "lot", import_id),
        ("a.date>=:d", "d", debut),
        ("a.date<:f + interval '1 day'", "f", fin),
        ("b.modele=:m", "m", modele),
    ]:
        if value is not None:
            clauses.append(clause)
            args[key] = value
    base = source + " and ".join(clauses)
    sql = (
        "select " + fields + base + f" order by a.{tri} {'asc' if asc else 'desc'},a.id"
    )
    if request.url.path.endswith(".csv"):
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([c.split(".")[-1] for c in fields.split(",")])
        writer.writerows(r.values() for r in query(sql, **args))
        return Response(
            buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=alertes.csv"},
        )
    return {
        "total": query("select count(*) as n" + base, **args)[0]["n"],
        "items": query(
            sql + " limit :lim offset :off", lim=taille, off=(page - 1) * taille, **args
        ),
    }


@protege.get("/alertes/{id}")
def detail(id: int):
    found = query(
        "select " + fields + ",b.sequence,i.version" + source + "a.id=:id", id=id
    )
    if not found:
        raise HTTPException(404, "Alerte introuvable.")
    r = found[0]
    if r.pop("version") != app.state.version:
        raise HTTPException(409, "Les modèles de cet import ont changé.")
    historique = query(
        "select id,date,montant,categorie,carte from achats where id=any(:ids) order by array_position(cast(:ids as bigint[]),id)",
        ids=r.pop("sequence"),
    )
    m = app.state.engine
    df = pd.DataFrame(historique).rename(
        columns={
            "date": COLONNE_DATE,
            "montant": "amt",
            "categorie": "category",
            "carte": "cc_num",
        }
    )
    _, x = preparer_transactions(df, m.parametres)
    seq = torch.zeros(1, m.config_lstm["longueur_max"], x.shape[1])
    seq[0, : len(x)] = torch.from_numpy(x)
    ae = seq[0, -1 + len(x)].clone().unsqueeze(0)
    ae[:, m.config_ae["indice_colonne_heure"]] /= m.config_ae["diviseur_heure"]
    with torch.no_grad():
        errors = (ae - m.autoencodeur(ae)).square()[0]
    attr = IntegratedGradients(m.lstm).attribute(
        seq,
        baselines=torch.zeros_like(seq),
        additional_forward_args=(torch.tensor([len(x)]),),
        n_steps=128,
    )[0, : len(x)]
    names = m.parametres["colonnes"]
    for achat, v in zip(historique, attr):
        achat["contributions"] = dict(zip(names, v.tolist()))
    return dict(
        **r,
        historique=historique,
        erreurs=dict(zip(names, errors.tolist())),
        contributions=dict(zip(names, attr.sum(0).tolist())),
    )


app.include_router(protege)
