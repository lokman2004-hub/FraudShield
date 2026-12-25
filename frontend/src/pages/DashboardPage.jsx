import { useEffect, useState, lazy, Suspense } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Layers,
  TriangleAlert,
  Percent,
  FolderOpen,
  RefreshCw,
} from "lucide-react";
import { request } from "../api/client.js";
import "./DashboardPage.css";

const ActivityChart = lazy(() => import("../components/ActivityChart.jsx"));
const number = (n) => n.toLocaleString("fr-FR");
const stamp = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "short",
  timeStyle: "short",
});
function Metric({ icon: Icon, label, value, note }) {
  return (
    <div className="metric">
      <div>
        <Icon aria-hidden="true" />
        {label}
      </div>
      <strong>{value}</strong>
      <small>{note}</small>
    </div>
  );
}

function Overview({ imports }) {
  const transactions = imports.reduce((n, x) => n + x.transactions, 0);
  const alerts = imports.reduce((n, x) => n + x.alertes, 0);
  const rate = transactions
    ? (alerts / transactions).toLocaleString("fr-FR", {
        style: "percent",
        maximumFractionDigits: 2,
      })
    : "—";
  return (
    <>
      <div className="metrics">
        <Metric
          label="Transactions analysées"
          icon={Layers}
          value={number(transactions)}
          note="Hors doublons"
        />
        <Metric
          label="Alertes à examiner"
          icon={TriangleAlert}
          value={number(alerts)}
          note="Toutes les alertes · statut de revue indisponible"
        />
        <Metric
          label="Taux d’alerte"
          icon={Percent}
          value={rate}
          note="Alertes / transactions analysées"
        />
      </div>
      {!imports.length ? (
        <section className="dash-empty">
          <FolderOpen />
          <h2>Aucun import disponible</h2>
          <p>
            Importez un premier fichier CSV pour suivre les transactions et les
            alertes.
          </p>
          <Link to="/imports">
            Choisir un fichier <ArrowRight />
          </Link>
        </section>
      ) : (
        <>
          <section>
            <Suspense fallback={<p role="status">Chargement du graphique…</p>}>
              <ActivityChart imports={imports} />
            </Suspense>
          </section>
          <section>
            <div className="dash-head">
              <h2>Imports récents</h2>
              <Link to="/alertes">
                Toutes les alertes <ArrowRight />
              </Link>
            </div>
            <table>
              <thead>
                <tr>
                  {[
                    "Import",
                    "Date et heure locales",
                    "Transactions",
                    "Alertes",
                    "Action",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {imports.slice(0, 6).map((x) => (
                  <tr key={x.id}>
                    <th scope="row">#{x.id}</th>
                    <td>{stamp.format(new Date(x.date))}</td>
                    <td data-label="Transactions">{number(x.transactions)}</td>
                    <td data-label="Alertes">
                      <span className={x.alertes ? "flagged" : ""}>
                        {number(x.alertes)}
                      </span>
                    </td>
                    <td>
                      <Link
                        aria-label={"Voir les alertes de l’import " + x.id}
                        to={"/alertes?import_id=" + x.id}
                      >
                        Voir les alertes <ArrowRight />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </>
  );
}
export default function DashboardPage() {
  const [state, set] = useState({}),
    [attempt, retry] = useState(0);
  useEffect(() => {
    document.title = "Vue d’ensemble · FraudShield";
    window.scrollTo(0, 0);
    const controller = new AbortController();
    request("/imports", { signal: controller.signal })
      .then(({ imports }) => {
        if (
          !Array.isArray(imports) ||
          imports.some(
            (x) =>
              !Number.isSafeInteger(x.id) ||
              !Number.isSafeInteger(x.transactions) ||
              !Number.isSafeInteger(x.alertes) ||
              !Number.isFinite(Date.parse(x.date)),
          )
        )
          throw Error("Données d’import invalides.");
        if (!controller.signal.aborted) set({ imports });
      })
      .catch((e) => {
        if (!controller.signal.aborted) set({ error: e.message });
      });
    return () => controller.abort();
  }, [attempt]);
  return (
    <main className="dashboard">
      <h1>Vue d’ensemble</h1>
      {state.error ? (
        <section className="dash-empty" role="alert">
          <h2>Impossible de charger les imports</h2>
          <p>{state.error}</p>
          <button
            onClick={() => {
              set({});
              retry(attempt + 1);
            }}
          >
            <RefreshCw />
            Réessayer
          </button>
        </section>
      ) : state.imports ? (
        <Overview imports={state.imports} />
      ) : (
        <p role="status">Chargement des imports…</p>
      )}
    </main>
  );
}
