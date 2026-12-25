import { lazy, Suspense, useState, useEffect } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft, Download, TriangleAlert } from "lucide-react";
import { request } from "../api/client";
import { date, label, money, model } from "../utils/transactions";
import { decimal, metrics, review } from "../utils/alert";
import "./AlertDetailsPage.css";

const FactorChart = lazy(() => import("../components/FactorChart"));
function Export({ item }) {
  const [busy, wait] = useState(false),
    [error, fail] = useState(false);
  async function download() {
    wait(true);
    fail(false);
    try {
      const { saveAlert } = await import("../utils/alertPdf");
      await saveAlert(item);
    } catch {
      fail(true);
    } finally {
      wait(false);
    }
  }
  return (
    <div>
      <button disabled={busy} onClick={download}>
        <Download />
        {busy ? "Création du PDF…" : "Télécharger la fiche PDF"}
      </button>
      {error && <p role="alert">Création du PDF impossible. Réessayez.</p>}
    </div>
  );
}
function Details({ x }) {
  const [selected, select] = useState("");
  const transaction = x.historique.find((t) => String(t.id) === selected);
  const fields = review(x);
  return (
    <>
      <div className="file-head">
        <h1>Alerte #{x.id}</h1>
        <Export item={x} />
      </div>
      <section className="identity">
        <div>
          <strong>{money(x.montant)}</strong>
          <span>
            <TriangleAlert />
            Déclenchement · {model(x.modele)}
          </span>
        </div>
        <p>
          {label(x.categorie)} · {date(x.date)} · Import #{x.import_id}
        </p>
        <small>Carte pseudonymisée · {x.carte}</small>
      </section>
      <div className="file-grid">
        {metrics.map(([key, name, caption]) => {
          const threshold = x["seuil_" + key],
            high = x[key] > threshold;
          return (
            <section key={key}>
              <h2>{name}</h2>
              <p>{caption}</p>
              <div className="comparison">
                <strong>{decimal(x[key])}</strong>
                <span>Seuil {decimal(threshold)}</span>
              </div>
              <b className={high ? "exceeded" : ""}>
                {high ? "Seuil dépassé" : "Seuil non dépassé"}
              </b>
            </section>
          );
        })}
      </div>
      <section>
        <h2>Historique utilisé par le LSTM</h2>
        <p>
          {x.historique.length === 1
            ? "Aucun achat antérieur dans la séquence."
            : "Du plus ancien au plus récent."}
        </p>
        <ol>
          {x.historique.map((t) => (
            <li key={t.id} className={t.id === x.id ? "target" : ""}>
              <time dateTime={t.date}>{date(t.date)}</time>
              <span>{label(t.categorie)}</span>
              {t.id === x.id && <b>Cible</b>}
              <strong>{money(t.montant)}</strong>
            </li>
          ))}
        </ol>
      </section>
      <div className="file-grid">
        <section>
          <h2>Autoencodeur · Reconstruction</h2>
          <p>
            Les six plus grandes erreurs quadratiques par variable pour la
            transaction cible.
          </p>
          <Suspense fallback={<p>Chargement du graphique…</p>}>
            <FactorChart values={x.erreurs} />
          </Suspense>
        </section>
        <section>
          <h2>LSTM · Captum</h2>
          <p>
            Principales contributions au logit par rapport à une séquence nulle.
            Le bleu indique une hausse (+), le vert une baisse (−).
          </p>
          <label>
            Contributions pour
            <select value={selected} onChange={(e) => select(e.target.value)}>
              <option value="">Toute la séquence</option>
              {x.historique.map((t) => (
                <option key={t.id} value={t.id}>
                  {date(t.date)} · {money(t.montant)}
                  {t.id === x.id ? " · Cible" : ""}
                </option>
              ))}
            </select>
          </label>
          <Suspense fallback={<p>Chargement du graphique…</p>}>
            <FactorChart
              signed
              values={transaction ? transaction.contributions : x.contributions}
            />
          </Suspense>
        </section>
      </div>
      <section>
        <h2>Revue de l’analyste</h2>
        {fields.length ? (
          <dl>
            {fields.map(([key, value]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>
            Le serveur ne fournit pas de statut, de décision ou de note pour
            cette alerte.
          </p>
        )}
      </section>
    </>
  );
}
function Record({ id }) {
  const [state, set] = useState({}),
    [attempt, retry] = useState(0);
  useEffect(() => {
    document.title = "Alerte #" + id + " · FraudShield";
    window.scrollTo(0, 0);
    const controller = new AbortController();
    request("/alertes/" + encodeURIComponent(id), { signal: controller.signal })
      .then((item) => {
        if (!Array.isArray(item.historique) || item.id !== Number(id))
          throw Error("Fiche reçue invalide.");
        if (!controller.signal.aborted) set({ item });
      })
      .catch((e) => {
        if (!controller.signal.aborted) set({ error: e.message });
      });
    return () => controller.abort();
  }, [id, attempt]);
  if (state.error)
    return (
      <section role="alert">
        <p>{state.error}</p>
        <button
          onClick={() => {
            set({});
            retry(attempt + 1);
          }}
        >
          Réessayer
        </button>
      </section>
    );
  return state.item ? (
    <Details x={state.item} />
  ) : (
    <p role="status">Chargement de la fiche et calcul des explications…</p>
  );
}
export default function AlertDetailsPage() {
  const { id } = useParams(),
    { search } = useLocation();
  return (
    <main className="alert-file">
      <Link to={"/alertes" + search}>
        <ArrowLeft />
        Retour aux alertes
      </Link>
      <Record key={id} id={id} />
    </main>
  );
}
