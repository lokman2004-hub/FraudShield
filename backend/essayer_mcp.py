"""Essai des outils MCP par HTTP, avec les droits d'un compte analyste.

Exemples :
  python -m backend.essayer_mcp analyste@example.org
  python -m backend.essayer_mcp analyste@example.org get_alert_details '{"alert_id": 17}'
"""

import argparse
import json
import os
from getpass import getpass

import anyio
import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from backend.app.core.security import COOKIE


async def essayer(url: str, jeton: str, outil: str | None, arguments: dict):
    entetes = {"Authorization": f"Bearer {jeton}"}
    async with (
        httpx2.AsyncClient(headers=entetes, timeout=60, trust_env=False) as http,
        Client(streamable_http_client(f"{url}/mcp", http_client=http)) as client,
    ):
        if outil is None:
            for o in (await client.list_tools()).tools:
                print(f"- {o.name}({', '.join(o.input_schema['properties'])})")
                print(f"  {o.description}")
            return True
        result = await client.call_tool(outil, arguments)
        if result.structured_content is not None:
            print(json.dumps(result.structured_content, ensure_ascii=False, indent=2))
        else:
            print(*(getattr(bloc, "text", "") for bloc in result.content))
        return not result.is_error


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("email")
    parser.add_argument("outil", nargs="?", help="sans ce nom, liste les outils")
    parser.add_argument("arguments", nargs="?", default="{}", help="objet JSON")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    try:
        arguments = json.loads(args.arguments)
        if not isinstance(arguments, dict):
            raise TypeError
    except (ValueError, TypeError):
        parser.error("Les arguments doivent être un objet JSON.")
    password = os.getenv("ANALYST_PASSWORD") or getpass("Mot de passe : ")
    try:
        with httpx.Client(base_url=args.url, trust_env=False, timeout=30) as api:
            res = api.post(
                "/auth/login", json={"email": args.email, "password": password}
            )
            if res.status_code != 200:
                parser.exit(1, f"Connexion refusée ({res.status_code}).\n")
            try:
                reussi = anyio.run(
                    essayer, args.url, api.cookies[COOKIE], args.outil, arguments
                )
            finally:
                api.post("/auth/logout")  # Le jeton de l'essai ne survit pas.
    except httpx.HTTPError:
        parser.exit(1, "FastAPI ne répond pas à cette adresse.\n")
    if not reussi:
        parser.exit(1)


if __name__ == "__main__":
    main()
