"""Pagination des détections à partir des déclencheurs exacts de GET /alertes."""

from datetime import datetime
from heapq import merge
from itertools import islice

from frontend.services.api_client import ApiError


def detection_page(api, detector, page, size=15, **filters):
    if detector not in ("LSTM", "AE") or filters.get("modele") not in (
        None,
        detector,
        "Duo",
    ):
        raise ValueError("Déclencheur incompatible avec cette page.")
    if filters.get("modele"):
        return api.page("alertes", page, size, **filters)

    # Les deux ensembles sont disjoints. Pour obtenir les k premiers éléments
    # de leur union, il suffit de lire au plus les k premiers de chaque liste.
    stop = page * size
    chunk = min(stop, 100)

    def fetch(trigger, index):
        return api.page("alertes", index, chunk, modele=trigger, **filters)

    def rows(trigger, first):
        yield from first["items"]
        for index in range(2, (first["total"] + chunk - 1) // chunk + 1):
            data = fetch(trigger, index)
            if data["total"] != first["total"]:
                raise ApiError("La liste des alertes a changé. Relancez la recherche.")
            yield from data["items"]

    field = filters.get("tri", "date")
    asc = filters.get("asc", False)

    def order(row):
        value = datetime.fromisoformat(row["date"]) if field == "date" else row[field]
        # FastAPI départage toujours les ex æquo par identifiant croissant.
        return value, row["id"] if asc else -row["id"]

    single = fetch(detector, 1)
    duo = fetch("Duo", 1)
    ordered = merge(
        rows(detector, single), rows("Duo", duo), key=order, reverse=not asc
    )
    return {
        "page": page,
        "taille": size,
        "total": single["total"] + duo["total"],
        "items": list(islice(ordered, stop - size, stop)),
    }
