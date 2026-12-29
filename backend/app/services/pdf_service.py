from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from ..schemas.alert import DetailAlerte


def fiche(alerte: DetailAlerte) -> bytes:
    """Synthèse A4 des deux scores et des principaux termes, sans identifiant de carte."""
    data = BytesIO()
    pdf = canvas.Canvas(data, pagesize=A4)
    pdf.setTitle(f"FraudShield - Alerte {alerte.id}")
    navy, teal, pale = "#132B45", "#006B63", "#EAF3F4"

    def ligne(y, value, *, x=40, size=10, bold=False, color=navy):
        pdf.setFillColor(HexColor(color))
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(x, y, value)

    def bande(y, height):
        pdf.setFillColor(HexColor(pale))
        pdf.rect(32, y, A4[0] - 64, height, fill=1, stroke=0)

    pdf.setFillColor(HexColor("#FFFFFF"))
    pdf.rect(0, 0, *A4, fill=1, stroke=0)
    pdf.setFillColor(HexColor(navy))
    pdf.rect(0, 742, A4[0], 100, fill=1, stroke=0)
    ligne(805, "FraudShield   /   Analyse de transactions", color="#9DE4D9", bold=True)
    ligne(
        766,
        f"Alerte n° {alerte.id}     /     {alerte.modele}",
        size=22,
        color="#FFFFFF",
        bold=True,
    )
    ligne(
        712,
        f"Achat du {alerte.date:%d/%m/%Y à %H:%M:%S}     |     {alerte.categorie}     |     {alerte.montant:,.2f} USD",
        size=11,
        bold=True,
    )
    contexte = (
        f"{len(alerte.historique) - 1} achat(s) antérieur(s)"
        if alerte.historique
        else "Historique indisponible"
    )
    ligne(
        692,
        f"Lot {alerte.import_id} enregistré le {alerte.date_import:%d/%m/%Y à %H:%M:%S %z}     |     {contexte}",
    )
    bande(649, 19)
    for x, label in [
        (40, "Modèle"),
        (206, "Score enregistré"),
        (340, "Seuil"),
        (451, "Déclenchement"),
    ]:
        ligne(655, label, x=x, bold=True)
    for y, nom, score, seuil, code in [
        (631, "Autoencodeur", alerte.ae, alerte.seuil_ae, "AE"),
        (613, "LSTM après sigmoïde", alerte.lstm, alerte.seuil_lstm, "LSTM"),
    ]:
        ligne(y, nom)
        ligne(y, f"{score:.8g}", x=206)
        ligne(y, f"{seuil:.8g}", x=340)
        ligne(y, "Oui" if alerte.modele in (code, "Duo") else "Non", x=451, bold=True)

    xai = alerte.explication
    if xai:
        n = len(xai.detail_autoencodeur.variables)
        ligne(
            578,
            "Autoencodeur   /   Reconstruction de la cible",
            size=12,
            bold=True,
            color=teal,
        )
        ligne(
            559,
            f"Chaque contribution vaut l’erreur carrée divisée par {n}. Les cinq plus grandes sont affichées.",
        )
        bande(531, 18)
        for x, label in [
            (40, "Variable"),
            (196, "Entrée"),
            (266, "Reconstruction"),
            (370, "Erreur carrée"),
            (459, "Contribution"),
        ]:
            ligne(536, label, x=x, size=9, bold=True)
        for i, item in enumerate(xai.autoencodeur):
            y = 516 - i * 16
            ligne(y, item.variable)
            for x, val in [
                (196, item.entree),
                (266, item.reconstruction),
                (370, item.erreur_carree),
                (459, item.contribution),
            ]:
                ligne(y, f"{val:.6g}", x=x, size=9)
        ligne(
            431,
            "Une variable mal reconstruite peut signaler une anomalie sans en révéler la cause.",
            size=9,
        )
        lstm = xai.detail_lstm
        ligne(
            396,
            "LSTM   /   Contributions au logit avant sigmoïde",
            size=12,
            bold=True,
            color=teal,
        )
        ligne(
            377,
            f"Gradients intégrés avec Captum, {lstm.etapes} étapes. Référence nulle de même longueur réelle.",
        )
        ligne(
            360,
            f"Logit de référence {lstm.logit_reference:.6g}     |     Logit de la séquence {lstm.logit:.6g}     |     Delta absolu {xai.ecart_approximation:.4g}",
            size=9,
        )
        bande(332, 18)
        for x, label in [
            (40, "Position"),
            (175, "Variable"),
            (400, "Contribution signée"),
        ]:
            ligne(337, label, x=x, bold=True)
        for i, item in enumerate(xai.lstm):
            y = 316 - i * 16
            ligne(
                y,
                "0  (cible)"
                if not item.position_relative
                else f"{item.position_relative}  (antérieur)",
            )
            ligne(y, item.variable, x=175)
            ligne(y, f"{item.contribution:+.6g}" if item.contribution else "0", x=400)
        ligne(
            178,
            "Le signe indique le sens de la contribution par rapport à la référence artificielle. Ce ne sont pas des probabilités.",
            size=9,
        )
        ligne(
            162,
            "Le delta mesure l’écart sur la somme complète. Il ne valide pas chaque terme de cet extrait.",
            size=9,
        )
    else:
        ligne(560, "Explications indisponibles", size=13, bold=True, color=teal)
        for i, message in enumerate(
            simpleSplit(alerte.indisponibilite or "", "Helvetica", 10, A4[0] - 80)
        ):
            ligne(535 - i * 15, message)

    bande(58, 67)
    ligne(104, "À examiner par un analyste", size=13, bold=True, color=teal)
    ligne(
        85,
        "Les scores ont des échelles différentes. Le score LSTM n’est pas calibré.",
        size=9,
    )
    ligne(70, "Les contributions ne prouvent ni causalité ni fraude.", size=9)
    pdf.showPage()
    pdf.save()
    return data.getvalue()
