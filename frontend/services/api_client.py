"""Un client HTTP par session Streamlit, sans cache de réponses partagé."""

import os
from urllib.parse import urlsplit

import httpx


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None):
        self.status = status
        super().__init__(message)


class SessionExpired(ApiError):
    pass


class ApiClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        url = os.getenv("FRAUDSHIELD_API_URL", "http://127.0.0.1:8000").rstrip("/")
        try:
            parts = urlsplit(url)
            if (
                parts.scheme not in ("https", "http")
                or not parts.hostname
                or parts.username is not None
                or parts.query
                or parts.fragment
            ):
                raise ValueError
            self._http = httpx.Client(
                base_url=url,
                transport=transport,
                trust_env=False,
                timeout=httpx.Timeout(25, connect=4),
            )
        except (ValueError, httpx.InvalidURL):
            raise ApiError("Vérifiez l’adresse FRAUDSHIELD_API_URL.") from None

    def close(self):
        self._http.cookies.clear()
        self._http.close()

    def _request(self, method, path, **kwargs):
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.TimeoutException:
            message = "Le serveur a mis trop de temps à répondre."
            if method == "POST" and path == "/imports":
                message += " Vérifiez l’historique avant de renvoyer le fichier."
            raise ApiError(message) from None
        except httpx.HTTPError:
            raise ApiError(
                "Impossible de joindre FastAPI. Vérifiez le serveur et l’adresse de l’API."
            ) from None

        if response.is_success:
            return response
        status = response.status_code
        if status == 401:
            if path == "/auth/login":
                raise ApiError("Adresse e-mail ou mot de passe incorrect.", status)
            raise SessionExpired(
                "Session expirée. Reconnectez-vous pour continuer.", status
            )
        messages = {
            403: "Accès refusé.",
            404: "Élément introuvable.",
            413: "Fichier ou historique trop volumineux. Réduisez la taille du lot.",
            422: "Vérifiez les valeurs saisies et les filtres.",
            503: "Service indisponible. Vérifiez le serveur et ses dépendances.",
        }
        message = messages.get(
            status, "La requête n’a pas abouti. Réessayez dans un instant."
        )
        if status == 404 and path.startswith("/alertes/"):
            message = "Alerte introuvable."
        if status == 404 and path.startswith("/imports/"):
            message = "Import introuvable."
        # Ces routes renvoient des messages français sans contenu saisi ni importé.
        if (
            method == "POST"
            and path in ("/imports", "/assistant/questions")
            and status in (413, 422, 503)
        ):
            try:
                detail = response.json().get("detail")
                if isinstance(detail, str) and len(detail) <= 500:
                    message = detail
            except (ValueError, AttributeError):
                pass
        raise ApiError(message, status)

    def _json(self, method, path, **kwargs):
        response = self._request(method, path, **kwargs)
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise TypeError
            return data
        except (ValueError, TypeError):
            raise ApiError(
                "Réponse inattendue du serveur. Vérifiez l’adresse de l’API."
            ) from None

    def login(self, email, password):
        return self._json(
            "POST", "/auth/login", json={"email": email.strip(), "password": password}
        )

    def me(self):
        return self._json("GET", "/auth/me")

    def logout(self):
        self._request("POST", "/auth/logout")

    def dashboard(self, lot=None):
        return self._json("GET", "/dashboard", params={"import_id": lot} if lot else {})

    def page(self, resource, page=1, size=15, **filters):
        return self._json(
            "GET", f"/{resource}", params={"page": page, "taille": size, **filters}
        )

    def upload(self, content: bytes):
        # Le nom local et son chemin ne sont pas nécessaires pour le scoring.
        return self._json(
            "POST",
            "/imports",
            files={"fichier": ("transactions.csv", content, "text/csv")},
            timeout=httpx.Timeout(180, connect=4),
        )

    def batch(self, identifiant):
        return self._json("GET", f"/imports/{identifiant}")

    def alert(self, identifiant):
        return self._json("GET", f"/alertes/{identifiant}")

    def assistant(self):
        return self._json("GET", "/assistant")

    def ask(self, question, previous=()):
        # Le modèle local peut demander plusieurs dizaines de secondes.
        return self._json(
            "POST",
            "/assistant/questions",
            json={"question": question, "precedentes": list(previous)},
            timeout=httpx.Timeout(300, connect=4),
        )

    def pdf(self, identifiant):
        response = self._request("GET", f"/alertes/{identifiant}/pdf")
        if not response.headers.get("content-type", "").startswith(
            "application/pdf"
        ) or not response.content.startswith(b"%PDF-"):
            raise ApiError("La fiche PDF est indisponible.")
        return response.content

    def csv(self, filters):
        response = self._request("GET", "/alertes/export.csv", params=filters)
        if (
            not response.headers.get("content-type", "").startswith("text/csv")
            or not response.content
        ):
            raise ApiError("L’export CSV est indisponible.")
        return response.content
