import { jsPDF } from "jspdf";
import { autoTable } from "jspdf-autotable";
import { date, label, money, model } from "./transactions";
import { decimal, contribution, metrics, review, factors } from "./alert";

const clean = (value) => String(value).replace(/[\u202f\u00a0]/g, " ");
export async function saveAlert(x) {
  const doc = new jsPDF({ format: "a4", unit: "mm", compress: true });
  const ink = "#111C2D",
    blue = "#2563EB";
  const title = "Alerte #" + x.id;
  doc.setProperties({ title: "FraudShield - " + title });
  let y = 32;
  function heading(text) {
    if (y > 248) {
      doc.addPage();
      y = 32;
    }
    doc
      .setTextColor(ink)
      .setFont("helvetica", "bold")
      .setFontSize(14)
      .text(text, 16, y);
    y += 5;
  }
  function table(head, rows, numeric = []) {
    autoTable(doc, {
      startY: y,
      margin: { left: 16, right: 16, top: 30, bottom: 22 },
      rowPageBreak: "avoid",
      head: [head],
      body: rows.map((row) => row.map(clean)),
      styles: { fontSize: 10, cellPadding: 3, textColor: ink },
      headStyles: { fillColor: blue, textColor: "#ffffff" },
      alternateRowStyles: { fillColor: "#F4F6F8" },
      didParseCell: (cell) => {
        if (numeric.includes(cell.column.index))
          cell.cell.styles.halign = "right";
      },
    });
    y = doc.lastAutoTable.finalY + 12;
  }
  heading("Transaction cible");
  table(
    ["Import", "Date et heure", "Catégorie", "Montant"],
    [["#" + x.import_id, date(x.date), label(x.categorie), money(x.montant)]],
    [3],
  );
  doc
    .setFont("helvetica", "normal")
    .setFontSize(9)
    .text("Carte pseudonymisée : " + x.carte, 16, y - 4);
  y += 10;
  heading("Déclenchement · " + model(x.modele));
  table(
    ["Modèle", "Indicateur", "Score", "Seuil", "Dépassement"],
    metrics.map(([key, name, caption]) => [
      name,
      caption,
      decimal(x[key]),
      decimal(x["seuil_" + key]),
      x[key] > x["seuil_" + key] ? "Oui" : "Non",
    ]),
    [2, 3],
  );
  heading("Historique utilisé par le LSTM");
  table(
    ["Position", "Date et heure", "Catégorie", "Montant"],
    x.historique.map((t, i) => [
      t.id === x.id ? "Cible" : String(i + 1),
      date(t.date),
      label(t.categorie),
      money(t.montant),
    ]),
    [3],
  );
  doc.addPage();
  y = 32;
  for (const [name, values, caption, format] of [
    [
      "Autoencodeur · Transaction cible",
      x.erreurs,
      "Erreur quadratique",
      decimal,
    ],
    [
      "LSTM · Captum sur toute la séquence",
      x.contributions,
      "Contribution au logit",
      contribution,
    ],
  ]) {
    heading(name);
    const rows = factors(values)
      .slice(0, 6)
      .map(([key, n]) => [key, format(n)]);
    table(
      ["Principales variables", caption],
      rows.length ? rows : [["Indisponible", "-"]],
      [1],
    );
  }
  heading("Revue de l’analyste");
  const fields = review(x);
  if (fields.length) table(["Champ", "Valeur"], fields);
  else
    doc
      .setFont("helvetica", "normal")
      .setFontSize(10)
      .text("Aucune information de revue fournie par le serveur.", 16, y + 3);
  const pages = doc.getNumberOfPages();
  for (let page = 1; page <= pages; page++) {
    doc.setPage(page);
    doc.setFillColor(ink).rect(0, 0, 210, 21, "F");
    doc
      .setTextColor("#ffffff")
      .setFont("helvetica", "bold")
      .setFontSize(15)
      .text("FraudShield", 16, 13);
    doc.setFontSize(12).text(title, 194, 13, { align: "right" });
    doc
      .setFont("helvetica", "normal")
      .setFontSize(9)
      .setTextColor("#52657A")
      .text("Une alerte signale une transaction à examiner.", 16, 286)
      .text(page + " / " + pages, 194, 286, { align: "right" });
  }
  await doc.save("fraudshield-alerte-" + x.id + ".pdf", {
    returnPromise: true,
  });
}
