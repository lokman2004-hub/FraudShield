"""Parcours Chromium optionnel. Lancer explicitement avec uv et Playwright."""

import csv
import io
import os
import secrets
import subprocess
import sys
from itertools import islice

import httpx
from playwright.sync_api import sync_playwright

from backend.app.core.config import ROOT
from backend.tests.demo_locale import serveurs


def connexion(browser, url, email, password):
    page = browser.new_page(viewport={"width": 1440, "height": 990}, locale="fr-FR")
    page.set_default_timeout(15000)
    page.goto(url)
    page.locator("input[type=password]").wait_for()
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Se connecter").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1440, "height": 990})
    page.locator("input").first.fill(email)
    page.locator("input[type=password]").fill(password)
    page.get_by_role("button", name="Se connecter").click()
    page.get_by_text("Commencez par importer un CSV").wait_for()
    page.locator(".fs-profile").get_by_text(email).wait_for()
    return page


def navigation(page, label):
    page.locator("[data-testid=stSidebar]").get_by_text(label, exact=True).click()
    page.locator("h1").filter(has_text=label).first.wait_for()


def envoyer(page, data, numero):
    page.locator("input[type=file]").set_input_files(
        {"name": "extrait.csv", "mimeType": "text/csv", "buffer": data}
    )
    page.get_by_role("button", name="Lancer l’analyse").click()
    page.get_by_text("Import enregistré.", exact=True).wait_for()
    page.get_by_text(f"Lot n° {numero}", exact=True).first.wait_for()


def telecharger(page, label):
    page.get_by_role("button", name="Préparer " + label).click()
    with page.expect_download() as download:
        page.get_by_role("button", name="Télécharger " + label).click()
    return download.value.path().read_bytes()


def parcours(page, api):
    with (ROOT / "data/raw/fraudTest.csv").open("rb") as source:
        first = b"".join(islice(source, 101))
        thousand = first + b"".join(islice(source, 900))
    navigation(page, "Importer un CSV")
    envoyer(page, first, 1)
    stats = api.get("/dashboard").raise_for_status().json()
    assert stats["transactions"] == 100
    print("Chromium, 100 achats", {k: v for k, v in stats.items() if k != "evolution"})
    navigation(page, "Tableau de bord")
    page.locator("[data-testid=stPlotlyChart]").first.wait_for()
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".fs-metrics").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1440, "height": 990})
    navigation(page, "Importer un CSV")
    envoyer(page, thousand, 2)
    lot = api.get("/imports/2").raise_for_status().json()
    assert (lot["lignes"], lot["transactions"], lot["doublons"]) == (1000, 900, 100)
    stats = api.get("/dashboard").raise_for_status().json()
    print(
        "Chromium, 1000 achats uniques",
        {k: v for k, v in stats.items() if k != "evolution"},
    )
    assert stats["transactions"] == 1000 and stats["duo"] > 0
    navigation(page, "Historique des imports")
    page.get_by_text("Lot n° 2", exact=True).first.wait_for()
    navigation(page, "Transactions")
    page.get_by_role("button", name="Suivante").click()
    page.get_by_text("Page 2 sur", exact=False).first.wait_for()
    selected = []
    for title, method in [
        ("Détection de fraudes — LSTM", "Integrated Gradients · Captum"),
        ("Détection d’anomalies — Autoencodeur", "Erreur de reconstruction"),
    ]:
        navigation(page, title)
        trigger = page.locator("[data-testid=stSelectbox]").first.locator(
            "[role=combobox]"
        )
        trigger.click()
        trigger.press_sequentially("Les deux")
        page.get_by_role("option").filter(has_text="Les deux modèles").first.click()
        page.get_by_text(f"{stats['duo']} résultat(s)", exact=False).first.wait_for()
        page.locator("[data-testid=stSelectbox]").last.click()
        page.get_by_role("option").filter(has_text="Les deux modèles").first.click()
        panel = page.locator(".st-key-panel_explanation")
        panel.get_by_text(method, exact=True).first.wait_for()
        panel.get_by_text("Détectée par les deux modèles", exact=False).first.wait_for()
        selected.append(panel.locator("h3").first.inner_text())
    assert selected[0] == selected[1]
    navigation(page, "Alertes et XAI")
    page.get_by_role("button", name="Consulter l’alerte").click()
    page.get_by_text("Integrated Gradients · Captum", exact=True).first.wait_for()
    page.get_by_text("Erreur de reconstruction", exact=True).first.wait_for()
    pdf = telecharger(page, "le PDF")
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    navigation(page, "Rapports")
    data = telecharger(page, "le CSV")
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    assert len(rows) == len({row["id"] for row in rows}) == stats["alertes"]
    assert set(rows[0]) == {
        "id",
        "date",
        "import_id",
        "montant",
        "categorie",
        "ae",
        "lstm",
        "modele",
        "seuil_ae",
        "seuil_lstm",
    }
    navigation(page, "Assistant IA")
    page.get_by_text("Assistant IA FraudShield").wait_for()
    page.get_by_role("button", name="Déconnexion").click()
    page.get_by_role("button", name="Se connecter").wait_for()
    assert page.locator("input[type=password]").input_value() == ""


def test_navigateur(settings, credentials):
    # La fixture settings construit son propre schéma dans PostgreSQL éphémère.
    env = dict(
        os.environ,
        DATABASE_URL=settings.database_url,
        CARD_SECRET=secrets.token_hex(32),
    )
    other = {"email": "second@example.org", "password": secrets.token_urlsafe(24)}
    for user in (credentials, other):
        subprocess.run(
            [sys.executable, "-m", "backend.creer_analyste", user["email"]],
            env={**env, "ANALYST_PASSWORD": user["password"]},
            cwd=ROOT,
            check=True,
        )
    with (
        serveurs(env) as (url, ui),
        httpx.Client(base_url=url, trust_env=False) as api,
        sync_playwright() as pw,
    ):
        api.post("/auth/login", json=credentials).raise_for_status()
        browser = pw.chromium.launch()
        try:
            page = connexion(browser, ui, **credentials)
            second = connexion(browser, ui, **other)
            second.get_by_role("button", name="Déconnexion").click()
            second.get_by_role("button", name="Se connecter").wait_for()
            parcours(page, api)
            assert api.get("/auth/me").status_code == 200
        finally:
            browser.close()
