"""Configuration par variables d'environnement. En production, un secret absent ou faible arrête le démarrage."""
import os
from dataclasses import dataclass, field
from pathlib import Path

RACINE = Path(__file__).parent.parent


@dataclass(frozen=True)
class Controles:
    """Les couches de défense. Désactivables uniquement pour l'étude d'ablation, jamais en production."""
    acces: bool = True              # politique appliquée avant la recherche
    pseudonymisation: bool = True   # le LLM ne voit que des jetons
    garde_entree: bool = True
    garde_sortie: bool = True
    sceau: bool = True              # signature de chaque passage

    @property
    def complets(self):
        return all(vars(self).values())


def _lire(nom):
    """Un fichier monté (Kubernetes, Docker) est préféré à une variable d'environnement."""
    f = Path(os.environ.get("DOSSIER_SECRETS", "/run/secrets/cadastre")) / nom
    return f.read_text("utf-8").strip() if f.is_file() else os.environ.get(nom, "")


def _secret(nom):
    v = _lire(nom)
    if len(v) < 32:
        raise RuntimeError(f"{nom} doit contenir au moins 32 caractères")
    return v


@dataclass(frozen=True)
class Reglages:
    env: str = field(default_factory=lambda: os.environ.get("APP_ENV", "production"))
    cle_jwt: str = field(default_factory=lambda: _secret("CLE_JWT"), repr=False)
    cle_coffre: str = field(default_factory=lambda: _secret("CLE_COFFRE"), repr=False)
    cle_integrite: str = field(default_factory=lambda: _secret("CLE_INTEGRITE"), repr=False)
    jeton_metriques: str = field(default_factory=lambda: _secret("JETON_METRIQUES"), repr=False)
    donnees: Path = field(default_factory=lambda: Path(os.environ.get("DOSSIER_DONNEES", RACINE / "var")))
    artefacts: Path = field(default_factory=lambda: Path(os.environ.get("DOSSIER_ARTEFACTS", RACINE / "artefacts")))
    qdrant_url: str = field(default_factory=lambda: os.environ.get("QDRANT_URL", ""))
    qdrant_cle: str = field(default_factory=lambda: _lire("QDRANT_CLE"), repr=False)
    hotes: tuple = field(default_factory=lambda: tuple(os.environ.get("HOTES", "localhost,127.0.0.1").split(",")))
    duree_jeton_s: int = 900
    retention_jours: int = 30
    question_max: int = 500
    debit_par_minute: int = 20
    generations_simultanees: int = 2
    controles: Controles = field(default_factory=Controles)

    def __post_init__(self):
        if self.env == "production" and not self.controles.complets:
            raise RuntimeError("Toutes les couches de défense sont obligatoires en production")
