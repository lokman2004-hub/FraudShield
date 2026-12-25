import { label } from "./transactions";
export const decimal = (n) =>
  n.toLocaleString("fr-FR", { maximumSignificantDigits: 6 });
export const contribution = (n) => (n > 0 ? "+" : "") + decimal(n);
export const factors = (values) =>
  Object.entries(values ?? {})
    .filter(([, n]) => Number.isFinite(n))
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
    .map(([key, n]) => [label(key), n]);
export const metrics = [
  ["ae", "Autoencodeur", "Score d’anomalie"],
  ["lstm", "LSTM", "Score de fraude"],
];
export const review = (x) =>
  [
    ["Statut", x.statut],
    ["Décision", x.decision],
    ["Note", x.note],
  ].filter(([, value]) => value != null && value !== "");
