import { useEffect, useRef, useState } from "react";
import Plotly from "plotly.js-basic-dist-min";
import { factors, decimal, contribution } from "../utils/alert";

export default function FactorChart({ values, signed = false }) {
  const node = useRef(null);
  const [failed, fail] = useState(false);
  const format = signed ? contribution : decimal;
  const rows = factors(values);
  useEffect(() => {
    const el = node.current;
    if (!el) return;
    const top = factors(values).slice(0, 6);
    const names = top.map(([name]) => name);
    const numbers = top.map(([, n]) => n);
    let active = true;
    Plotly.react(
      el,
      [
        {
          type: "bar",
          orientation: "h",
          x: numbers,
          y: names,
          customdata: numbers.map(format),
          hovertemplate: "%{y}<br>%{customdata}<extra></extra>",
          marker: {
            color: numbers.map((n) => (n < 0 ? "#08776d" : "#2563eb")),
          },
        },
      ],
      {
        height: 260,
        autosize: true,
        margin: { l: 10, r: 16, t: 8, b: 34 },
        showlegend: false,
        font: {
          family: "Inter Variable, sans-serif",
          size: 11,
          color: "#405571",
        },
        separators: ", ",
        xaxis: {
          fixedrange: true,
          nticks: 4,
          gridcolor: "#e1e8ef",
          zerolinecolor: "#53647b",
          automargin: true,
          rangemode: "tozero",
        },
        yaxis: {
          fixedrange: true,
          automargin: true,
          autorange: "reversed",
          tickmode: "array",
          tickvals: names,
          ticktext: names.map((name) =>
            name.length > 16 ? name.replace(" ", "<br>") : name,
          ),
        },
      },
      { displayModeBar: false },
    ).catch(() => {
      if (active) fail(true);
    });
    const observer = new ResizeObserver(() => {
      if (el.isConnected && el.clientWidth) Plotly.Plots.resize(el);
    });
    observer.observe(el);
    return () => {
      active = false;
      observer.disconnect();
      Plotly.purge(el);
    };
  }, [values, format]);
  if (!rows.length) return <p>Aucune explication disponible.</p>;
  return (
    <>
      {failed ? (
        <p role="alert">
          Graphique indisponible. Les valeurs figurent ci-dessous.
        </p>
      ) : (
        <div ref={node} className="factor-chart" aria-hidden="true" />
      )}
      <details open={failed}>
        <summary>Toutes les variables ({rows.length})</summary>
        <dl>
          {rows.map(([name, n]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{format(n)}</dd>
            </div>
          ))}
        </dl>
      </details>
    </>
  );
}
