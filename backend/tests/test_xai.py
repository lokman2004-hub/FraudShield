"""Contrôles numériques et HTTP avec les modèles réels et une base éphémère."""

import math
import secrets
import shutil
from dataclasses import replace

import pytest
import torch
from fastapi.testclient import TestClient
from reportlab import rl_config
from sqlalchemy import text

from backend.app.main import create_app


def _lot(envoyer, achats):
    # Identifiant synthétique propre à chaque lot, jamais imprimé.
    carte = str(secrets.randbits(80))
    csv = "cc_num,trans_date_trans_time,amt,category,trans_num\n"
    for i, (heure, montant, categorie) in enumerate(achats):
        csv += f"{carte},2020-02-01 {heure:02d}:00:00,{montant},{categorie},test-{i}\n"
    response = envoyer(csv)
    assert response.status_code == 200
    assert "cc_num" not in response.text and "carte" not in response.text
    return response.json()["apercu"]


def _modifier(client, sql):
    with client.app.state.db.begin() as conn:
        conn.execute(text(sql))


def _detail(client, identifiant):
    response = client.get(f"/alertes/{identifiant}")
    assert response.status_code == 200
    assert '"carte"' not in response.text and '"cc_num"' not in response.text
    return response.json()


def _verifier_sommes(detail):
    xai = detail["explication"]
    assert xai is not None, detail["indisponibilite"]
    ae, lstm = xai["detail_autoencodeur"], xai["detail_lstm"]
    variables = ae["variables"]
    assert len(variables) == len({e["variable"] for e in variables}) == 16
    assert xai["autoencodeur"] == variables[:5]
    for v in variables:
        assert v["erreur_carree"] == pytest.approx(
            (v["entree"] - v["reconstruction"]) ** 2
        )
        assert v["contribution"] == pytest.approx(v["erreur_carree"] / 16)
    assert sum(v["contribution"] for v in variables) == pytest.approx(
        ae["score_rejoue"]
    )
    assert ae["score_rejoue"] == pytest.approx(detail["ae"], rel=1e-5, abs=1e-7)
    assert ae["score"] == detail["ae"] and ae["seuil"] == detail["seuil_ae"]
    assert ae["declenche"] == (ae["score"] > ae["seuil"])

    assert lstm["sortie_expliquee"] == "logit" and lstm["etapes"] == 128
    assert lstm["score"] == detail["lstm"] and lstm["seuil"] == detail["seuil_lstm"]
    assert lstm["declenche"] == (lstm["score"] > lstm["seuil"])
    assert lstm["score_rejoue"] == pytest.approx(detail["lstm"], abs=1e-5)
    assert 1 / (1 + math.exp(-lstm["logit"])) == pytest.approx(
        lstm["score_rejoue"], abs=1e-7
    )
    termes = lstm["contributions"]
    assert xai["lstm"] == termes[:8]
    assert termes == sorted(termes, key=lambda c: -abs(c["contribution"]))
    n = lstm["longueur"]
    assert n == len(detail["historique"])
    assert len(termes) == n * 16
    assert {(c["position_relative"], c["variable"]) for c in termes} == {
        (p, v["variable"]) for p in range(1 - n, 1) for v in variables
    }
    delta = math.fsum(c["contribution"] for c in termes) - (
        lstm["logit"] - lstm["logit_reference"]
    )
    assert delta == pytest.approx(lstm["delta_convergence"], abs=2e-5)
    assert xai["ecart_approximation"] == abs(lstm["delta_convergence"])


@pytest.mark.parametrize(
    ("categorie", "montant", "modele"),
    [
        ("shopping_net", 240, "AE"),
        ("home", 240, "LSTM"),
        ("shopping_net", 450, "Duo"),
    ],
)
def test_declencheurs_et_sommes(client, envoyer, categorie, montant, modele):
    cible = _lot(envoyer, [(0, montant, categorie)])[0]
    detail = _detail(client, cible["id"])
    assert detail["modele"] == modele
    assert len(detail["historique"]) == 1
    _verifier_sommes(detail)


def test_padding_signes_et_ordre(client, envoyer):
    # Deux achats simultanés ne se voient pas, mais précèdent tous deux la cible.
    cible, _, simultane = _lot(
        envoyer, [(12, 3000, "shopping_net"), (8, 25, "home"), (8, 3000, "home")]
    )
    assert len(_detail(client, simultane["id"])["historique"]) == 1
    model = client.app.state.moteur.analyseur
    entrees = []

    def observer(module, args):
        if not entrees:
            entrees.append(tuple(t.detach().clone() for t in args))

    hook = model.lstm.register_forward_pre_hook(observer)
    try:
        detail = _detail(client, cible["id"])
    finally:
        hook.remove()
    assert [a["id"] for a in detail["historique"]] == [2, 3, 1]
    _verifier_sommes(detail)
    xai = detail["explication"]
    seq, lengths = entrees[0]
    assert lengths.tolist() == [3] and seq.shape == (1, 10, 16)
    assert seq[0, :3, 1].tolist() == [8, 8, 12]
    assert torch.count_nonzero(seq[0, 3:]) == 0
    assert next(
        v["entree"]
        for v in xai["detail_autoencodeur"]["variables"]
        if v["variable"] == "heure"
    ) == pytest.approx(12 / 23)
    with torch.no_grad():
        reference = model.lstm(torch.zeros_like(seq), lengths).item()
    lstm = xai["detail_lstm"]
    assert lstm["logit_reference"] == pytest.approx(reference)
    assert abs(lstm["delta_convergence"]) < 1e-3
    termes = lstm["contributions"]
    assert any(c["contribution"] > 0 and c["signe"] == "positif" for c in termes)
    assert any(c["contribution"] < 0 and c["signe"] == "négatif" for c in termes)
    assert any(c["position_relative"] < 0 and c["contribution"] != 0 for c in termes)


@pytest.mark.parametrize(
    ("sql", "raison"),
    [
        ("UPDATE alertes SET sequence=ARRAY[1] WHERE id=1", "historique"),
        ("UPDATE alertes SET sequence=ARRAY[3,1] WHERE id=1", "Séquence"),
        ("UPDATE alertes SET sequence=ARRAY[999,1] WHERE id=1", "Séquence"),
        ("UPDATE alertes SET modele='AE' WHERE id=1", "Déclenchement"),
        ("UPDATE achats SET ae=ae+0.001 WHERE id=1", "autoencodeur"),
        ("UPDATE achats SET lstm=0.7 WHERE id=1", "LSTM"),
        ("UPDATE imports SET seuil_lstm=0.5", "seuils"),
    ],
)
def test_incoherences(client, envoyer, sql, raison):
    _lot(envoyer, [(12, 3000, "shopping_net"), (8, 25, "home"), (14, 25, "home")])
    _modifier(client, sql)
    detail = _detail(client, 1)
    assert detail["explication"] is None
    assert raison in detail["indisponibilite"]


def test_artefacts_au_redemarrage(client, envoyer, settings, credentials, tmp_path):
    _lot(envoyer, [(0, 240, "home")])
    for name in ("lstm.pt", "autoencodeur.pt", "pretraitement.json"):
        shutil.copyfile(settings.artifacts / name, tmp_path / name)
    # Une modification purement typographique suffit à changer l'empreinte.
    with (tmp_path / "pretraitement.json").open("a") as fichier:
        fichier.write("\n")
    for raison in ("version", "Moteur indisponible"):
        with TestClient(create_app(replace(settings, artifacts=tmp_path))) as session:
            assert session.post("/auth/login", json=credentials).status_code == 200
            detail = _detail(session, 1)
            assert detail["explication"] is None and raison in detail["indisponibilite"]
        if raison == "version":
            (tmp_path / "lstm.pt").rename(tmp_path / "inactif.pt")


def test_pdf_et_permissions(public, credentials, monkeypatch):
    # Lire le texte réel du flux PDF sans décompresser les objets ReportLab.
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    for suffix in ("", "/pdf"):
        assert public.get("/alertes/1" + suffix).status_code == 401
    assert public.post("/auth/login", json=credentials).status_code == 200
    for suffix in ("", "/pdf"):
        assert public.get("/alertes/1" + suffix).status_code == 404

    _lot(
        lambda data: public.post("/imports", files={"fichier": ("lot.csv", data)}),
        [(0, 240, "home")],
    )
    path = "/alertes/1/pdf"
    res = public.get(path)
    assert res.status_code == 200 and res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-") and res.content.rstrip().endswith(b"%%EOF")
    assert b"Reconstruction de la cible" in res.content and b"Captum" in res.content
    assert b"Delta absolu" in res.content and b"Contribution" in res.content
    _modifier(public, "UPDATE alertes SET sequence=ARRAY[999,1]")
    res = public.get(path)
    assert res.status_code == 200 and b"Explications indisponibles" in res.content
    assert b"incompl" in res.content and b"Historique indisponible" in res.content
    assert b"Captum" not in res.content
