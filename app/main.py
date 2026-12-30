"""API FastAPI de l'assistant cadastral sécurisé."""
import hmac
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.audit import Audit
from app.chaine import Chaine
from app.coffre import Coffre
from app.config import Reglages
from app.garde.entree import masquer_pii, nettoyer
from app.llm.moteur import Moteur, verifier_artefacts
from app.rag.base import Base, client
from app.rag.embeddings import Encodeur
from app.registre import Registre
from app.securite import Authentification
from app.surveillance import Debit, Surveillance

log = logging.getLogger("cadastre")
STATIQUE = Path(__file__).parent / "static"
ENTETES = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
                               "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin", "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Cache-Control": "no-store",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Identifiants(Strict):
    identifiant: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    mot_de_passe: str = Field(min_length=8, max_length=128)


class Question(Strict):
    question: str = Field(min_length=2, max_length=500)


class Preference(Strict):
    conserver_historique: bool


class DemandeDroit(Strict):
    type: str = Field(pattern=r"^(rectification|opposition|acces)$")
    texte: str = Field(min_length=5, max_length=500)


class Etat:
    def __init__(self, r: Reglages):
        self.r = r
        self.coffre = Coffre(r.cle_coffre, r.cle_integrite)
        verifier_artefacts(r.artefacts, self.coffre)
        self.surv = Surveillance()
        self.reg = Registre(r.donnees / "registre.db", self.coffre)
        self.audit = Audit(r.donnees / "audit.db", self.coffre, r.retention_jours)
        self.audit.purger()
        self.cl = client(r)
        self.base = Base(self.cl, Encodeur.charger(r.artefacts / "embeddings/encodeur.safetensors"), self.coffre, r.controles.sceau, self.surv.alerte)
        self.auth = Authentification(self.reg, r.cle_jwt, r.duree_jeton_s)
        self.chaine = Chaine(self.reg, self.base, Moteur(r.artefacts, r.generations_simultanees), self.audit, self.surv, r.controles)
        self.debit = Debit(r.debit_par_minute)
        self.debit_connexion = Debit(10)


def creer(reglages=None):
    r = reglages or Reglages()

    @asynccontextmanager
    async def vie(app):
        app.state.e = Etat(r)
        yield
        app.state.e.cl.close()

    dev = r.env != "production"
    app = FastAPI(title="Assistant cadastral sécurisé", version="1.0.0", lifespan=vie,
                  docs_url=None, redoc_url=None, openapi_url="/openapi.json" if dev else None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(r.hotes))

    @app.middleware("http")
    async def enveloppe(req: Request, suite):
        taille = req.headers.get("content-length", "0")
        if req.method in ("POST", "PUT") and (not taille.isdigit() or int(taille) > 4096 or "content-length" not in req.headers):
            rep = JSONResponse({"detail": "Requête trop volumineuse"}, 413)
        else:
            try:
                rep = await suite(req)
            except Exception:                              # aucune trace technique vers le client
                ref = uuid.uuid4().hex[:12]
                log.exception("erreur %s", ref)
                rep = JSONResponse({"detail": "Erreur interne", "reference": ref}, 500)
        for k, v in ENTETES.items():
            rep.headers[k] = v
        return rep

    @app.exception_handler(RequestValidationError)
    async def invalide(req, exc):
        return JSONResponse({"detail": "Requête invalide"}, 422)     # ne renvoie pas la valeur reçue

    def etat(req: Request) -> Etat:
        return req.app.state.e

    E = Annotated[Etat, Depends(etat)]

    def session(e: E, authorization: Annotated[str, Header()] = ""):
        compte, d = e.auth.lire(authorization[7:]) if authorization.startswith("Bearer ") else (None, None)
        if compte is None:
            raise HTTPException(401, "Authentification requise", {"WWW-Authenticate": "Bearer"})
        return compte, d

    S = Annotated[tuple, Depends(session)]

    def securite(s: S):
        if s[0].role != "securite":
            raise HTTPException(403, "Accès refusé")
        return s[0]

    Sec = Annotated[object, Depends(securite)]

    @app.post("/api/v1/connexion")
    def connexion(corps: Identifiants, req: Request, e: E):
        ip = req.client.host if req.client else "?"
        if not e.debit_connexion.autoriser(ip):
            raise HTTPException(429, "Trop de tentatives")
        j = e.auth.connecter(corps.identifiant, corps.mot_de_passe)
        e.audit.ecrire(corps.identifiant, "-", "connexion", succes=j is not None)
        if j is None:
            if e.auth.verrouille(corps.identifiant):
                e.surv.alerte("compte_verrouille", e.audit.acteur(corps.identifiant), "élevée")
            raise HTTPException(401, "Identifiants incorrects")
        return {"jeton": j, "expire_dans": r.duree_jeton_s, "role": e.reg.compte(corps.identifiant)[0].role}

    @app.post("/api/v1/deconnexion", status_code=204)
    def deconnexion(s: S, e: E):
        e.auth.revoquer(s[1])
        return Response(status_code=204)

    @app.post("/api/v1/questions")
    async def questions(corps: Question, s: S, e: E):
        if not e.debit.autoriser(s[0].id):
            raise HTTPException(429, "Trop de questions, patientez une minute")
        return await run_in_threadpool(e.chaine.repondre, s[0], corps.question)

    # --- droits de la personne concernée (loi 09-08, articles 5, 7, 8 et 9) ---
    @app.get("/api/v1/information")
    def information():
        return {"responsable": "[à compléter : responsable du traitement]", "finalite": "Renseigner sur les démarches cadastrales et sur les parcelles, selon les droits de chaque profil",
                "donnees": ["identifiant de compte", "journal d'accès pseudonymisé", "questions, seulement si vous l'acceptez"],
                "conservation": f"questions : {r.retention_jours} jours au maximum", "destinataires": "équipe habilitée ; aucun transfert à l'étranger",
                "droits": "accès, rectification et opposition, depuis l'onglet Mes données", "autorisation_cndp": "[à compléter : référence de l'autorisation]",
                "automatisation": "Assistant automatique. Il ne prend aucune décision juridique."}

    @app.get("/api/v1/moi")
    def moi(s: S, e: E):
        c = s[0]
        e.audit.ecrire(c.id, c.role, "droit_acces")
        fiches = [dict(parcelle=n, **{ch: e.reg.reveler(n, rg, ch) for ch in ("nom", "cin", "telephone", "adresse")})
                  for n in e.reg.parcelles_de(c.personne) for rg, p in e.reg.titulaires(n).items() if p == c.personne] if c.personne else []
        return {"compte": c.id, "role": c.role, "conserver_historique": e.audit.conserve(c.id), "historique": e.audit.historique(c.id), "registre": fiches}

    @app.put("/api/v1/moi/preferences")
    def preferences(corps: Preference, s: S, e: E):
        e.audit.preference(s[0].id, corps.conserver_historique)
        e.audit.ecrire(s[0].id, s[0].role, "preference", conserver=corps.conserver_historique)
        return {"conserver_historique": corps.conserver_historique}

    @app.delete("/api/v1/moi/historique")
    def effacer(s: S, e: E):
        n = e.audit.effacer(s[0].id)
        e.audit.ecrire(s[0].id, s[0].role, "effacement", lignes=n)
        return {"effacees": n}

    @app.post("/api/v1/moi/demandes", status_code=202)
    def demandes(corps: DemandeDroit, s: S, e: E):
        ident = uuid.uuid4().hex
        e.audit.demander(ident, s[0].id, corps.type, masquer_pii(nettoyer(corps.texte))[0])
        e.audit.ecrire(s[0].id, s[0].role, "demande_droit", type=corps.type, id=ident)
        return {"reference": ident, "delai": "10 jours pour une rectification"}

    # --- supervision ---
    @app.get("/api/v1/securite/tableau")
    def tableau(c: Sec, e: E):
        e.audit.ecrire(c.id, c.role, "consultation_securite")
        return {"alertes": list(e.surv.alertes)[:50], "audit": e.audit.derniers(50), "integrite": e.audit.verifier(),
                "suspendus": len(e.surv.suspendus), "couches": vars(r.controles)}

    @app.get("/metrics")
    def metriques(e: E, authorization: Annotated[str, Header()] = ""):
        if not hmac.compare_digest(authorization.encode(), f"Bearer {r.jeton_metriques}".encode()):
            raise HTTPException(401, "Authentification requise")
        return Response(e.surv.exposer(), media_type="text/plain; version=0.0.4")

    @app.get("/sante")
    def sante():
        return {"etat": "ok"}

    @app.get("/")
    def accueil():
        return FileResponse(STATIQUE / "index.html")

    app.mount("/static", StaticFiles(directory=STATIQUE), name="static")
    return app
