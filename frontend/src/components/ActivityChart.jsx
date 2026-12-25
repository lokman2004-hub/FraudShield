import { useEffect, useMemo, useRef, useState } from "react";
import Plotly from "plotly.js-basic-dist-min";

function group(imports, monthly) {
  const buckets = new Map();
  for (const item of imports) {
    const date = new Date(item.date);
    date.setHours(0, 0, 0, 0);
    if (monthly) date.setDate(1);
    const key = date.getTime();
    const bucket = buckets.get(key) || { transactions: 0, alertes: 0 };
    bucket.transactions += item.transactions;
    bucket.alertes += item.alertes;
    buckets.set(key, bucket);
  }
  const format = new Intl.DateTimeFormat(
    "fr-FR",
    monthly ? { month: "short", year: "numeric" } : { dateStyle: "short" },
  );
  return Array.from(buckets)
    .sort(([a], [b]) => a - b)
    .map(([day, counts]) => ({ label: format.format(day), ...counts }));
}

export default function ActivityChart({ imports }) {
  const [monthly, setMonthly] = useState(false),
    [filter, select] = useState("both");
  const chart = useRef(null);
  const rows = useMemo(() => group(imports, monthly), [imports, monthly]);
  useEffect(() => {
    const node = chart.current;
    const traces = [
      ["transactions", "Transactions", "#2563eb"],
      ["alertes", "Alertes", "#d97706"],
    ]
      .filter(([key]) => filter === "both" || filter === key)
      .map(([key, name, color]) => ({
        type: "bar",
        name,
        x: rows.map((r) => r.label),
        y: rows.map((r) => r[key]),
        marker: { color },
        hovertemplate: "%{x}<br>" + name + " · %{y:,d}<extra></extra>",
      }));
    Plotly.react(
      node,
      traces,
      {
        autosize: true,
        height: 260,
        showlegend: false,
        barmode: "group",
        bargap: rows.length === 1 ? 0.65 : 0.32,
        bargroupgap: 0.12,
        barcornerradius: 5,
        separators: ", ",
        font: {
          family: "Inter Variable, sans-serif",
          size: 12,
          color: "#53647b",
        },
        margin: { t: 12, b: 42, l: 48, r: 10 },
        xaxis: { type: "category", fixedrange: true, automargin: true },
        yaxis: {
          rangemode: "tozero",
          fixedrange: true,
          tickformat: ",d",
          gridcolor: "#e6ebf2",
          zerolinecolor: "#dce3ee",
          automargin: true,
          ...(Math.max(...traces.flatMap((t) => t.y)) < 6 ? { dtick: 1 } : {}),
        },
      },
      { displayModeBar: false, displaylogo: false },
    );
    const observer = new ResizeObserver(() => Plotly.Plots.resize(node));
    observer.observe(node);
    return () => {
      observer.disconnect();
      Plotly.purge(node);
    };
  }, [rows, filter]);
  return (
    <>
      <div className="dash-head">
        <h2>Activité par date d’import</h2>
        <div className="periods" role="group" aria-label="Regroupement">
          <button aria-pressed={!monthly} onClick={() => setMonthly(false)}>
            Jour
          </button>
          <button aria-pressed={monthly} onClick={() => setMonthly(true)}>
            Mois
          </button>
        </div>
      </div>
      <p>
        Nombre de transactions et d’alertes · {monthly ? "Mois" : "Jours"} avec
        import uniquement, heure locale
      </p>
      <div className="series" role="group" aria-label="Séries visibles">
        {[
          ["transactions", "Transactions"],
          ["alertes", "Alertes"],
        ].map(([key, label]) => (
          <button
            key={key}
            aria-pressed={filter === "both" || filter === key}
            disabled={filter === key}
            onClick={() =>
              select(
                filter === "both"
                  ? key === "transactions"
                    ? "alertes"
                    : "transactions"
                  : "both",
              )
            }
          >
            {label}
          </button>
        ))}
      </div>
      <div className="chart" ref={chart} aria-hidden="true" />
      <details>
        <summary>Consulter les valeurs du graphique</summary>
        <ul>
          {rows.map((r) => (
            <li key={r.label}>
              {r.label} · {r.transactions.toLocaleString("fr-FR")} transactions
              · {r.alertes.toLocaleString("fr-FR")} alertes
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}
