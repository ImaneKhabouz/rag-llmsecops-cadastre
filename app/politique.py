"""Moteur de décision : profil + relation à la parcelle + sensibilité du champ. Refus par défaut.

La décision est prise par ce code, jamais par le LLM.
"""
import json
from dataclasses import dataclass

from app.config import RACINE

P = json.loads((RACINE / "data/politique.json").read_text("utf-8"))
SENSIBILITE = P["sensibilite"]
PERSONNELS = {c for c, s in SENSIBILITE.items() if s in ("personnel", "critique")}
TECHNIQUES = {"commune", "superficie", "usage", "titre", "statut"}


@dataclass(frozen=True)
class Decision:
    effet: str      # clair | masque | refus
    motif: str


def decider(compte, champ, parcelle, titulaires, rang, mandat) -> Decision:
    regle = P["roles"].get(compte.role, {}).get(champ)
    if regle is None:
        return Decision("refus", "champ non prévu pour ce profil")
    condition, effet = regle
    ok = {
        "aucune": True,
        "titulaire": compte.personne is not None and compte.personne in titulaires.values(),
        "soi_meme": rang is not None and compte.personne is not None and titulaires.get(rang) == compte.personne,
        "mandat": mandat,
        "ressort": compte.commune is not None and compte.commune == parcelle["commune"],
    }.get(condition, False)
    return Decision(effet if ok else "refus", condition)
