from datetime import date

import httpx
import pytest

from frontend.services.api_client import ApiClient, ApiError
from frontend.services.detection_service import detection_page


@pytest.mark.parametrize(
    ("detector", "field"),
    [("LSTM", "date"), ("AE", "montant"), ("LSTM", "lstm"), ("AE", "ae")],
)
@pytest.mark.parametrize("asc", [False, True])
def test_global_order_across_api_pages(detector, field, asc):
    # Les ex æquo traversent les pages API et les deux types de déclenchement.
    rows = [
        {
            "id": i,
            "modele": ("Duo", "LSTM", "AE")[i % 3],
            "date": f"2020-06-{1 + i % 9:02d}T00:00:00",
            "montant": i % 5,
            "ae": i % 11 / 30,
            "lstm": i % 7 / 10,
        }
        for i in range(1, 340)
    ]
    ordered = sorted(rows, key=lambda row: row[field], reverse=not asc)
    expected = [r for r in ordered if r["modele"] in (detector, "Duo")]
    calls = set()

    def respond(request):
        assert request.url.path == "/alertes"
        params = request.url.params
        assert params["debut"] == "2020-06-01" and params["fin"] == "2020-06-09"
        assert params["import_id"] == "7"
        assert params["tri"] == field and params["asc"] == str(asc).lower()
        trigger = params["modele"]
        assert trigger in (detector, "Duo")
        page, size = int(params["page"]), int(params["taille"])
        assert 0 < size <= 100
        calls.add((trigger, page))
        subset = [r for r in ordered if r["modele"] == trigger]
        return httpx.Response(
            200,
            json={
                "items": subset[(page - 1) * size : page * size],
                "total": len(subset),
                "page": page,
                "taille": size,
            },
        )

    api = ApiClient(httpx.MockTransport(respond))
    try:
        found = []
        for page in range(1, 17):
            result = detection_page(
                api,
                detector,
                page,
                import_id=7,
                debut=date(2020, 6, 1),
                fin=date(2020, 6, 9),
                tri=field,
                asc=asc,
            )
            assert result["total"] == len(expected)
            assert len(result["items"]) <= 15
            found.extend(result["items"])
        assert found == expected
        assert calls == {(detector, 1), ("Duo", 1), (detector, 2), ("Duo", 2)}
    finally:
        api.close()


def test_incomplete_merge_raises_on_api_failure():
    def respond(request):
        if request.url.params["modele"] == "Duo":
            return httpx.Response(503)
        return httpx.Response(200, json={"items": [], "total": 0})

    api = ApiClient(httpx.MockTransport(respond))
    try:
        with pytest.raises(ApiError, match="indisponible"):
            detection_page(api, "LSTM", 1)
    finally:
        api.close()
