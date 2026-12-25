import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import {
  UploadCloud,
  FileSpreadsheet,
  ArrowRight,
  LoaderCircle,
  CheckCircle2,
  CircleAlert,
  ListChecks,
  X,
} from "lucide-react";
import { analyseCsv } from "../api/client.js";
import "./ImportPage.css";

const fields = [
  ["cc_num", "Numéro de carte"],
  ["trans_date_trans_time", "Date et heure"],
  ["amt", "Montant en dollars"],
  ["category", "Catégorie Sparkov"],
];
function Report({ result }) {
  return (
    <div className="csv-report">
      <h2>
        <CheckCircle2 />
        Import #{result.import_id} terminé
      </h2>
      <dl>
        {[
          ["Transactions analysées", result.transactions],
          ["Doublons ignorés", result.doublons],
          ["Alertes à examiner", result.alertes],
        ].map(([label, n]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{n.toLocaleString("fr-FR")}</dd>
          </div>
        ))}
      </dl>
      {!result.transactions ? (
        <p>
          Toutes les transactions étaient déjà enregistrées. Aucune nouvelle
          analyse.
        </p>
      ) : (
        !result.alertes && <p>Aucune alerte pour les nouvelles transactions.</p>
      )}
      <Link
        className="csv-primary"
        to={"/alertes?import_id=" + result.import_id}
      >
        Voir les alertes de cet import <ArrowRight />
      </Link>
    </div>
  );
}
export default function ImportPage() {
  const [file, setFile] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [result, setResult] = useState(null),
    [drag, setDrag] = useState(false);
  const picker = useRef(null);
  useEffect(() => {
    document.title = "Imports · FraudShield";
    window.scrollTo(0, 0);
  }, []);
  function select(files) {
    if (busy) return;
    setResult(null);
    setFile(null);
    setError("");
    if (!files.length) return;
    const candidate = files[0];
    if (files.length !== 1) setError("Sélectionnez un seul fichier à la fois.");
    else if (!/\.csv$/i.test(candidate.name))
      setError("Format incorrect. Sélectionnez un fichier .csv.");
    else if (!candidate.size)
      setError(
        "Ce fichier est vide. Choisissez un CSV contenant des transactions.",
      );
    else setFile(candidate);
  }
  async function run() {
    if (!file || busy || result) return;
    setBusy(true);
    setError("");
    try {
      setResult(await analyseCsv(file));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="import-page">
      <h1>Importer des transactions</h1>
      <p>
        Analysez un fichier CSV pour identifier les transactions à examiner.
      </p>
      <div className="csv-grid">
        <section aria-label="Import CSV">
          <input
            hidden
            ref={picker}
            type="file"
            accept=".csv,text/csv"
            disabled={busy}
            onChange={(e) => {
              if (e.target.files.length) select(e.target.files);
              e.target.value = "";
            }}
          />
          <div
            className={"csv-zone" + (drag ? " hovering" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              if (!busy) setDrag(true);
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) setDrag(false);
            }}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              select(e.dataTransfer.files);
            }}
          >
            {file ? <FileSpreadsheet /> : <UploadCloud />}
            <h2>
              {drag
                ? "Déposez le fichier ici"
                : file?.name || "Glissez votre fichier CSV ici"}
            </h2>
            <p>
              {file
                ? new Intl.NumberFormat("fr-FR", {
                    style: "unit",
                    unit: "kilobyte",
                    maximumFractionDigits: 2,
                  }).format(file.size / 1000)
                : "Un fichier à la fois, au format UTF-8"}
            </p>
            <div className="csv-actions">
              <button disabled={busy} onClick={() => picker.current.click()}>
                {result
                  ? "Nouvel import"
                  : file
                    ? "Changer de fichier"
                    : "Sélectionner un fichier"}
              </button>
              {file && !result && (
                <button
                  disabled={busy}
                  aria-label="Retirer le fichier"
                  onClick={() => select([])}
                >
                  <X />
                </button>
              )}
            </div>
          </div>
          {error && (
            <div role="alert">
              <CircleAlert />
              {error}
            </div>
          )}
          <div role="status" aria-live="polite">
            {busy && <p>Analyse en cours… Gardez cette page ouverte.</p>}
            {result && <Report result={result} />}
          </div>
          {!result && (
            <div className="csv-footer">
              <button
                className="csv-primary"
                disabled={!file || busy}
                onClick={run}
              >
                {busy ? (
                  <>
                    <LoaderCircle className="spin" />
                    Analyse en cours…
                  </>
                ) : (
                  <>
                    Analyser le fichier <ArrowRight />
                  </>
                )}
              </button>
            </div>
          )}
        </section>
        <aside>
          <h2>
            <ListChecks />
            Format attendu
          </h2>
          <p>
            Séparez les colonnes par des virgules et conservez ces quatre
            en-têtes.
          </p>
          <dl>
            {fields.map(([name, label]) => (
              <div key={name}>
                <dt>
                  <code>{name}</code>
                </dt>
                <dd>{label}</dd>
              </div>
            ))}
          </dl>
          <p>
            Exemple de date et d’heure
            <br />
            <code>2020-06-21 12:30:00</code>
          </p>
          <p>
            Conservez <code>trans_num</code> pour identifier les doublons. La
            colonne <code>is_fraud</code> est facultative.
          </p>
        </aside>
      </div>
    </main>
  );
}
