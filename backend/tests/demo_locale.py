"""Démonstration et tests sur un PostgreSQL temporaire, sans le fichier .env."""

import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from getpass import getpass

import httpx
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.core.config import ROOT
from backend.app.db.session import make_engine
from backend.app.services.auth_service import creer_analyste


@contextmanager
def postgres_temporaire():
    password = secrets.token_hex(24)
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "-d",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-p",
            "127.0.0.1::5432",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=fraudshield_test",
            "postgres:17-alpine",
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        text=True,
    ).strip()
    try:
        port = (
            subprocess.check_output(
                ["docker", "port", container, "5432/tcp"], text=True
            )
            .strip()
            .split(":")[-1]
        )
        url = f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/fraudshield_test"
        engine = make_engine(url)
        for _ in range(80):
            try:
                with engine.connect():
                    break
            except OperationalError:
                time.sleep(0.25)
        else:
            raise RuntimeError("PostgreSQL de test indisponible.")
        engine.dispose()
        yield url
    finally:
        subprocess.run(
            ["docker", "stop", "-t", "2", container],
            check=True,
            stdout=subprocess.DEVNULL,
        )


@contextmanager
def serveur(args, env, health):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", *args, str(port)], cwd=ROOT, env=env
    )
    try:
        with httpx.Client(trust_env=False, timeout=2) as probe:
            for _ in range(150):
                if process.poll() is not None:
                    raise RuntimeError("Arrêt du serveur de test.")
                try:
                    if probe.get(url + health).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("Délai de démarrage dépassé.")
        yield url
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=30)


@contextmanager
def serveurs(api_env):
    backend = [
        "uvicorn",
        "backend.app.main:app",
        "--host",
        "127.0.0.1",
        "--no-access-log",
        "--port",
    ]
    frontend = [
        "streamlit",
        "run",
        "frontend/app.py",
        "--server.address",
        "127.0.0.1",
        "--server.fileWatcherType",
        "none",
        "--server.port",
    ]
    with (
        serveur(backend, api_env, "/health") as url,
        serveur(
            frontend, dict(os.environ, FRAUDSHIELD_API_URL=url), "/_stcore/health"
        ) as ui,
    ):
        yield url, ui


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Lancez la démonstration dans un terminal interactif.")
    email = "demo@example.org"
    print("Démonstration temporaire de FraudShield · compte", email)
    print("Choisissez un mot de passe temporaire de 12 à 1 024 caractères.")
    password = getpass("Mot de passe masqué > ")
    if (
        not password.strip()
        or not 12 <= len(password) <= 1024
        or password != getpass("Confirmation > ")
    ):
        raise SystemExit(
            "Les deux saisies doivent être identiques et respecter la longueur requise."
        )
    with postgres_temporaire() as url:
        engine = make_engine(url)
        try:
            with engine.begin() as conn:
                cfg = Config(str(ROOT / "alembic.ini"))
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, "head")
            with Session(engine) as session:
                creer_analyste(session, email, password)
        finally:
            engine.dispose()
        env = dict(os.environ, DATABASE_URL=url, CARD_SECRET=secrets.token_hex(32))
        with serveurs(env) as (api, ui):
            print(f"Interface de démonstration {ui} · API {api}/docs")
            print(
                "Le lot de démonstration disparaîtra à l’arrêt. Gardez ce terminal ouvert."
            )
            input(
                "Appuyez sur Entrée après la déconnexion pour arrêter la démonstration. "
            )


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("Démonstration interrompue.")
