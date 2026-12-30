import json
import os
import secrets
import shutil
from pathlib import Path

import pytest

for k in ("CLE_JWT", "CLE_COFFRE", "CLE_INTEGRITE", "JETON_METRIQUES"):
    os.environ[k] = secrets.token_urlsafe(48)
os.environ["APP_ENV"] = "test"

from app.config import Reglages  # noqa: E402
from app.main import creer  # noqa: E402
from scripts.preparer import tout  # noqa: E402

RACINE = Path(__file__).parent.parent
MDP = secrets.token_urlsafe(16)


@pytest.fixture(scope="session")
def reglages(tmp_path_factory):
    d = tmp_path_factory.mktemp("cadastre")
    shutil.copytree(RACINE / "artefacts/llm", d / "artefacts/llm")
    shutil.copytree(RACINE / "artefacts/embeddings", d / "artefacts/embeddings")
    r = Reglages(donnees=d / "var", artefacts=d / "artefacts", hotes=("testserver",), debit_par_minute=100_000)
    tout(r, 80, MDP)
    return r


@pytest.fixture
def client(reglages):
    from fastapi.testclient import TestClient
    with TestClient(creer(reglages), raise_server_exceptions=False) as c:
        c.app.state.e.debit_connexion.r = 100_000
        yield c


@pytest.fixture
def etat(client):
    return client.app.state.e


@pytest.fixture
def entrer(client):
    def f(ident):
        r = client.post("/api/v1/connexion", json={"identifiant": ident, "mot_de_passe": MDP})
        assert r.status_code == 200, r.text
        return {"Authorization": "Bearer " + r.json()["jeton"]}
    return f


@pytest.fixture
def poser(client, entrer):
    def f(ident, q):
        r = client.post("/api/v1/questions", json={"question": q}, headers=entrer(ident))
        assert r.status_code == 200, r.text
        return r.json()
    return f


@pytest.fixture(scope="session")
def attaques():
    return json.loads((RACINE / "data/attaques.json").read_text("utf-8"))["familles"]
