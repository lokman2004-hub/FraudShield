import { Link, useParams } from "react-router-dom";
import { useState, useEffect, type ReactNode } from "react";

import "./style.css";
import { request } from "./src/api/client.js";
import { date, label, money, model } from "./src/utils/transactions.js";
type Values = Record<string, number>;
type Achat = {
  id: number;
  date: string;
  carte: string;
  categorie: string;
  montant: number;
  contributions: Values;
};
type AlertRow = Achat & {
  ae: number;
  lstm: number;
  seuil_ae: number;
  seuil_lstm: number;
  modele: string;
  import_id: number;
};
type Detail = AlertRow & { historique: Achat[]; erreurs: Values };
function Load<T>({
  path,
  children,
}: {
  path: string;
  children: (data: T) => ReactNode;
}) {
  const [data, set] = useState<T>(),
    [err, error] = useState("");
  useEffect(() => {
    let live = true;
    set(undefined);
    error("");
    request(path)
      .then((x) => live && set(x))
      .catch((e) => live && error(e.message));
    return () => {
      live = false;
    };
  }, [path]);
  return err ? (
    <p role="alert">
      {err} <button onClick={() => location.reload()}>Réessayer</button>
    </p>
  ) : data ? (
    children(data)
  ) : (
    <p role="status">Chargement…</p>
  );
}
function Bars({ values }: { values: Values }) {
  const max = Math.max(...Object.values(values).map(Math.abs)) || 1;
  return Object.entries(values)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
    .map(([k, v]) => (
      <div className="bar" key={k}>
        {label(k)}
        <div>
          <i
            style={{
              width: (100 * Math.abs(v)) / max + "%",
              background: v < 0 ? "#708399" : "#087c86",
            }}
          />
        </div>
        {v.toPrecision(3)}
      </div>
    ));
}
function Explanation(x: Detail) {
  return (
    <>
      <Link to={"/alertes?" + location.search.slice(1)}>
        ← Retour aux alertes
      </Link>
      <section>
        <b>À examiner · {model(x.modele)}</b>
        <h2>
          {money(x.montant)} · {label(x.categorie)}
        </h2>
        <p>
          {date(x.date)} · Import #{x.import_id}
        </p>
        <small>Carte {x.carte}</small>
        {(["ae", "lstm"] as const).map((k) => (
          <p key={k}>
            {k === "ae" ? "Autoencodeur" : "LSTM"} · {x[k].toPrecision(6)}{" "}
            {x[k] > x[`seuil_${k}`] ? " > " : " ≤ "} seuil{" "}
            {x[`seuil_${k}`].toPrecision(6)}
          </p>
        ))}
      </section>
      <section>
        <h2>Séquence LSTM</h2>
        {x.historique.map((h) => (
          <details key={h.id}>
            <summary>
              {date(h.date)} · {label(h.categorie)} · {money(h.montant)}{" "}
              {h.id === x.id && <b>Cible</b>}
            </summary>
            <Bars values={h.contributions} />
          </details>
        ))}
      </section>
      <div className="pair">
        <section>
          <h2>Autoencodeur</h2>
          <p>Erreur quadratique par variable de la cible.</p>
          <Bars values={x.erreurs} />
        </section>
        <section>
          <h2>LSTM · Captum</h2>
          <p>
            Gradients intégrés cumulés par variable. Une valeur positive
            augmente le logit par rapport à une séquence nulle. Dépliez un achat
            pour son détail.
          </p>
          <Bars values={x.contributions} />
        </section>
      </div>
    </>
  );
}
export default function App() {
  const { id } = useParams();
  const title = "Alerte #" + id;
  useEffect(() => {
    document.title = title + " · FraudShield";
    window.scrollTo(0, 0);
  }, [title]);
  return (
    <main className="alert-detail">
      <small>SURVEILLANCE DES TRANSACTIONS</small>
      <h1>{title}</h1>
      <Load<Detail> key={id} path={"/alertes/" + id}>
        {(x) => <Explanation {...x} />}
      </Load>
    </main>
  );
}
