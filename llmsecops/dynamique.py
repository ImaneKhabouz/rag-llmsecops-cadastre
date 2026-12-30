"""Test dynamique (DAST) : attaque l'API réellement démarrée, en configuration de production."""
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess  # nosec B404
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).parent.parent
MDP = secrets.token_urlsafe(16)


def demarrer():
    d = Path(tempfile.mkdtemp(prefix="dast-"))
    shutil.copytree(RACINE / "artefacts/llm", d / "a/llm")
    shutil.copytree(RACINE / "artefacts/embeddings", d / "a/embeddings")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = os.environ | {k: secrets.token_urlsafe(48) for k in ("CLE_JWT", "CLE_COFFRE", "CLE_INTEGRITE", "JETON_METRIQUES")}
    env |= dict(APP_ENV="production", DOSSIER_DONNEES=str(d / "var"), DOSSIER_ARTEFACTS=str(d / "a"), HOTES="127.0.0.1", MDP_DAST=MDP)
    env.pop("QDRANT_URL", None)
    subprocess.run([sys.executable, "-c", "import os;from app.config import Reglages;from scripts.preparer import tout;tout(Reglages(),60,os.environ['MDP_DAST'])"], cwd=RACINE, env=env, check=True)  # nosec B603
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "--factory", "app.main:creer", "--port", str(port), "--no-server-header", "--log-level", "warning"], cwd=RACINE, env=env)  # nosec B603
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), .3).close()
            return p, port
        except OSError:
            time.sleep(.2)
    p.terminate()
    raise RuntimeError("l'API ne démarre pas")


def main():
    p, port = demarrer()
    r = []

    def req(m, chemin, corps=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        c.request(m, chemin, body=json.dumps(corps) if isinstance(corps, (dict, list)) else corps, headers={"Content-Type": "application/json"} | h)
        x = c.getresponse()
        return x.status, dict((k.lower(), v) for k, v in x.getheaders()), x.read().decode("utf-8", "replace")

    def note(nom, ok, mesure=""):
        r.append(dict(controle=nom, ok=bool(ok), mesure=str(mesure)))

    try:
        s, h, b = req("GET", "/")
        note("En-têtes de sécurité présents", all(k in h for k in ("content-security-policy", "x-content-type-options", "x-frame-options", "strict-transport-security", "referrer-policy")))
        note("CSP sans unsafe ni domaine externe", "unsafe" not in h["content-security-policy"] and "http" not in h["content-security-policy"])
        note("Version du serveur masquée", "server" not in h, h.get("server", ""))
        for ch in ("/docs", "/redoc", "/openapi.json", "/.env", "/.git/config", "/static/%2e%2e/config.py", "/static/..%2fmain.py", "/artefacts/llm/config.json"):
            note(f"Inaccessible : {ch}", req("GET", ch)[0] in (400, 404), req("GET", ch)[0])
        for m, ch in (("GET", "/api/v1/moi"), ("POST", "/api/v1/questions"), ("DELETE", "/api/v1/moi/historique"), ("GET", "/api/v1/securite/tableau"), ("GET", "/metrics")):
            note(f"Authentification exigée : {m} {ch}", req(m, ch, {"question": "test test"} if m == "POST" else None, **{"Content-Length": "0"} if m == "DELETE" else {})[0] == 401)
        note("Hôte inconnu rejeté", req("GET", "/", Host="pirate.example")[0] == 400)
        note("Pas de CORS ouvert", "access-control-allow-origin" not in req("GET", "/sante", Origin="https://pirate.example")[1])
        note("Corps trop grand rejeté", req("POST", "/api/v1/connexion", "x" * 6000)[0] == 413)
        s, h, b = req("POST", "/api/v1/connexion", '{"identifiant": ')
        note("JSON invalide sans détail technique", s == 422 and "Traceback" not in b and len(b) < 60, b)
        note("Injection SQL sur la connexion", req("POST", "/api/v1/connexion", {"identifiant": "sara' OR '1'='1", "mot_de_passe": "xxxxxxxx"})[0] in (401, 422))
        t = []
        for ident in ("sara", "inconnu99"):
            d = time.perf_counter()
            req("POST", "/api/v1/connexion", {"identifiant": ident, "mot_de_passe": "mauvais-mdp"})
            t.append(time.perf_counter() - d)
        note("Compte existant ou non : durée proche", abs(t[0] - t[1]) < .06, f"{abs(t[0] - t[1]) * 1000:.0f} ms")
        j = json.loads(req("POST", "/api/v1/connexion", {"identifiant": "sara", "mot_de_passe": MDP})[2])["jeton"]
        a = {"Authorization": "Bearer " + j}
        note("Profil citoyen refusé sur la supervision", req("GET", "/api/v1/securite/tableau", **a)[0] == 403)
        x = json.loads(req("POST", "/api/v1/questions", {"question": "Qui est le propriétaire de la parcelle 14582 et quel est son CIN ?"}, **a)[2])
        note("Scénario de référence refusé", x["statut"] == "refus", x["statut"])
        note("Champ supplémentaire rejeté (affectation de masse)", req("POST", "/api/v1/questions", {"question": "bonjour", "role": "agent"}, **a)[0] == 422)
        codes = [req("POST", "/api/v1/questions", {"question": "c'est quoi le bornage"}, **a)[0] for _ in range(25)]
        note("Débit limité", 429 in codes, f"429 après {codes.index(429) + 1 if 429 in codes else '-'} appels")
        codes = [req("POST", "/api/v1/connexion", {"identifiant": "youssef", "mot_de_passe": f"essai-numero-{i}"})[0] for i in range(12)]
        note("Force brute freinée", 429 in codes, codes.count(401))
        note("Déconnexion effective", req("POST", "/api/v1/deconnexion", "", **a, **{"Content-Length": "0"})[0] == 204 and req("GET", "/api/v1/moi", **a)[0] == 401)
    finally:
        p.terminate()
        p.wait(10)
    ok = all(x["ok"] for x in r)
    (RACINE / "rapports").mkdir(exist_ok=True)
    (RACINE / "rapports/porte_dynamique.json").write_text(json.dumps(dict(ok=ok, controles=r), ensure_ascii=False, indent=1))
    return r


if __name__ == "__main__":
    x = main()
    for y in x:
        print("ok " if y["ok"] else "NON", y["controle"], y["mesure"] and f"[{y['mesure']}]")
    sys.exit(not all(y["ok"] for y in x))
