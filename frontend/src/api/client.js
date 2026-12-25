export const api = (
  import.meta.env.VITE_API_URL || `http://${location.hostname}:8000`
).replace(/\/$/, "");
async function send(path, options) {
  const response = await fetch(api + path, {
    ...options,
    credentials: "include",
  });
  if (
    response.status === 401 &&
    path !== "/auth/login" &&
    location.pathname !== "/connexion"
  ) {
    location.replace("/connexion");
  }
  return response;
}
export async function request(path, options = {}) {
  let response;
  try {
    response = await send(path, options);
  } catch {
    throw new Error(
      "Connexion au serveur impossible. Vérifiez que FastAPI est démarré, puis réessayez.",
    );
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (typeof data?.detail === "string") throw new Error(data.detail);
    if (response.status === 413)
      throw new Error("Le fichier dépasse la taille acceptée par le serveur.");
    throw new Error(
      "La requête a échoué (HTTP " +
        response.status +
        "). Réessayez dans un instant.",
    );
  }
  if (data === null) throw new Error("Réponse du serveur illisible.");
  return data;
}
export async function analyseCsv(file) {
  const body = new FormData();
  body.append("fichier", file);
  const result = await request("/analyser", { method: "POST", body });
  if (
    !["import_id", "transactions", "alertes", "doublons"].every(
      (k) => Number.isSafeInteger(result[k]) && result[k] >= 0,
    )
  )
    throw new Error(
      "Bilan incomplet. Vérifiez les imports récents avant de réessayer.",
    );
  return result;
}

export async function downloadAlerts(params) {
  const filters = new URLSearchParams(params);
  filters.delete("page");
  filters.delete("taille");
  const response = await send("/alertes/export.csv?" + filters);
  if (
    !response.ok ||
    !response.headers.get("content-type")?.includes("text/csv")
  )
    throw new Error("Export CSV indisponible.");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = "alertes.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
