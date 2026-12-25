import { useState, useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Download,
  ChevronLeft,
  ChevronRight,
  ArrowDown,
  ArrowUp,
  RotateCcw,
} from "lucide-react";
import { request, downloadAlerts } from "../api/client.js";
import { date, label, money, model } from "../utils/transactions.js";
import "./AlertsPage.css";

const sorts = {
  date: "Date de l’achat",
  montant: "Montant",
  ae: "Score AE",
  lstm: "Score LSTM",
};
function useData(path) {
  const [state, set] = useState({}),
    [retry, refresh] = useState(0);
  useEffect(() => {
    if (!path) return;
    const c = new AbortController();
    request(path, { signal: c.signal })
      .then((data) => {
        if (!c.signal.aborted) set({ path, data });
      })
      .catch((e) => {
        if (!c.signal.aborted) set({ path, error: e.message });
      });
    return () => c.abort();
  }, [path, retry]);
  return {
    ...(path === state.path ? state : {}),
    reload: () => {
      set({});
      refresh((n) => n + 1);
    },
  };
}

function ExportButton({ query, disabled }) {
  const [busy, wait] = useState(false),
    [failed, fail] = useState(false);
  async function run() {
    wait(true);
    fail(false);
    try {
      await downloadAlerts(query);
    } catch {
      fail(true);
    } finally {
      wait(false);
    }
  }
  return (
    <div>
      <button className="export" disabled={disabled || busy} onClick={run}>
        <Download />
        {busy ? "Export en cours…" : "Exporter CSV"}
      </button>
      {failed && <span role="alert">Export impossible. Réessayez.</span>}
    </div>
  );
}

function Score({ value, limit }) {
  return (
    <span
      className={value > limit ? "above" : ""}
      title={
        "Seuil " +
        limit.toLocaleString("fr-FR", { maximumSignificantDigits: 5 })
      }
    >
      {value.toLocaleString("fr-FR", { maximumSignificantDigits: 5 })}
    </span>
  );
}
export default function AlertsPage() {
  const [q, navigate] = useSearchParams();
  const table = useRef(null);
  const page = Number(q.get("page") || 1),
    size = Number(q.get("taille") || 15),
    sort = q.get("tri") || "date",
    asc = q.get("asc") === "true";
  const invalid =
    q.get("debut") && q.get("fin") && q.get("debut") > q.get("fin");
  const lots = useData("/imports");
  const { data, error, reload } = useData(invalid ? null : "/alertes?" + q);
  const pages = Math.ceil((data?.total || 0) / size);
  useEffect(() => {
    document.title = "Alertes · FraudShield";
    window.scrollTo(0, 0);
  }, []);
  function change(key, value) {
    const next = new URLSearchParams(q);
    if (key !== "page") next.delete("page");
    if (value) next.set(key, String(value));
    else next.delete(key);
    navigate(next);
    if (key === "page") {
      table.current.focus();
      table.current.scrollIntoView({ block: "start" });
    }
  }
  const bind = (key, fallback = "") => ({
    value: q.get(key) || fallback,
    onChange: (e) => change(key, e.target.value),
  });
  return (
    <main className="alerts-page">
      <div className="alerts-heading">
        <div>
          <h1>Alertes</h1>
          <p>
            Les scores en ambre dépassent le seuil du modèle. AE désigne
            l’autoencodeur.
          </p>
        </div>
        <ExportButton query={q} disabled={!data?.total} />
      </div>
      <section className="alert-filters" aria-label="Filtres">
        <label>
          Import
          <select {...bind("import_id")}>
            <option value="">Tous les imports</option>
            {q.has("import_id") &&
              !lots.data?.imports.some(
                (l) => String(l.id) === q.get("import_id"),
              ) && (
                <option value={q.get("import_id")}>
                  #{q.get("import_id")}
                </option>
              )}
            {lots.data?.imports.map((l) => (
              <option key={l.id} value={l.id}>
                #{l.id} · {date(l.date)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Du
          <input type="date" {...bind("debut")} />
        </label>
        <label>
          Au
          <input type="date" {...bind("fin")} />
        </label>
        <label>
          Déclencheur
          <select {...bind("modele")}>
            <option value="">Tous les modèles</option>
            <option value="AE">Autoencodeur seul</option>
            <option value="LSTM">LSTM seul</option>
            <option value="Duo">AE + LSTM</option>
          </select>
        </label>
        <button onClick={() => navigate({})}>
          <RotateCcw />
          Réinitialiser
        </button>
      </section>
      {lots.error && (
        <div role="alert">
          Liste des imports indisponible.{" "}
          <button onClick={lots.reload}>Réessayer</button>
        </div>
      )}
      <section
        className="results"
        aria-label="Résultats"
        tabIndex={-1}
        ref={table}
      >
        <div className="tools">
          <strong role="status">
            {data
              ? data.total.toLocaleString("fr-FR") +
                " alerte" +
                (data.total === 1 ? "" : "s")
              : invalid || error
                ? "Résultats"
                : "Chargement…"}
          </strong>
          <label>
            Trier par
            <select {...bind("tri", "date")}>
              {Object.entries(sorts).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <button onClick={() => change("asc", asc ? "" : "true")}>
            {asc ? <ArrowUp /> : <ArrowDown />}
            {asc ? "Croissant" : "Décroissant"}
          </button>
        </div>
        {invalid ? (
          <p role="alert">
            La date de début doit précéder ou égaler la date de fin.
          </p>
        ) : error ? (
          <div role="alert">
            {error} <button onClick={reload}>Réessayer</button>
          </div>
        ) : data && !data.items.length ? (
          <div className="no-results">
            <h2>
              {data.total
                ? "Page indisponible"
                : q.size
                  ? "Aucune alerte pour ces critères"
                  : "Aucune alerte enregistrée"}
            </h2>
            {data.total ? (
              <button onClick={() => change("page", 1)}>Première page</button>
            ) : q.size ? (
              <Link to="/alertes">Afficher toutes les alertes</Link>
            ) : (
              <Link to="/imports">Importer des transactions</Link>
            )}
          </div>
        ) : (
          data && (
            <>
              <table>
                <thead>
                  <tr>
                    {[
                      ["date", sorts.date],
                      ["montant", sorts.montant],
                      ["categorie", "Catégorie"],
                      ["ae", sorts.ae],
                      ["lstm", sorts.lstm],
                      ["modele", "Déclencheur"],
                      ["action", "Action"],
                    ].map(([key, name]) => (
                      <th
                        key={key}
                        scope="col"
                        aria-sort={
                          sort === key
                            ? asc
                              ? "ascending"
                              : "descending"
                            : undefined
                        }
                      >
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((a) => (
                    <tr key={a.id}>
                      <td>{date(a.date)}</td>
                      <td>{money(a.montant)}</td>
                      <td data-label="Catégorie">{label(a.categorie)}</td>
                      <td data-label="Score AE">
                        <Score value={a.ae} limit={a.seuil_ae} />
                      </td>
                      <td data-label="Score LSTM">
                        <Score value={a.lstm} limit={a.seuil_lstm} />
                      </td>
                      <td data-label="Déclencheur">
                        <span className="trigger">{model(a.modele)}</span>
                      </td>
                      <td>
                        <Link
                          to={"/alertes/" + a.id + "?" + q}
                          aria-label={"Examiner l’alerte " + a.id}
                        >
                          Examiner <ChevronRight />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="paging">
                <label>
                  Lignes par page
                  <select {...bind("taille", "15")}>
                    {[5, 15, 30, 50, 100].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <div>
                  <button
                    aria-label="Page précédente"
                    disabled={page <= 1}
                    onClick={() => change("page", page - 1)}
                  >
                    <ChevronLeft />
                  </button>
                  <span>
                    Page {page} sur {pages.toLocaleString("fr-FR")}
                  </span>
                  <button
                    aria-label="Page suivante"
                    disabled={page >= pages}
                    onClick={() => change("page", page + 1)}
                  >
                    <ChevronRight />
                  </button>
                </div>
              </div>
            </>
          )
        )}
      </section>
    </main>
  );
}
