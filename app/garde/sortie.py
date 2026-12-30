"""Garde de sortie : la réponse du LLM est traitée comme une donnée non fiable."""
import re

from app.garde.entree import CIN, MEL, TEL, simplifier

JETON = re.compile(r"<(NOM|CIN|TEL|ADR)_([123])>")
CHAMP = {"NOM": "nom", "CIN": "cin", "TEL": "telephone", "ADR": "adresse"}
MOTS_LIBRES = set(simplifier(
    "pour le dossier préparez la superficie de la parcelle est de m² se trouve à l'usage déclaré porte le titre statut "
    "charges inscrites sur propriétaire cin enregistrée enregistré téléphone adresse cette information ne figure pas dans les documents consultés"
).split())


def _mots(t):
    return re.findall(r"[a-z0-9²]+", simplifier(t))


def ancrage(reponse, contexte):
    """Part des mots de la réponse présents dans le contexte ou dans les formules autorisées."""
    source = set(_mots(contexte)) | MOTS_LIBRES
    mots = _mots(JETON.sub(" ", reponse))
    return sum(m in source for m in mots) / max(len(mots), 1)


PIECES = re.compile(r"Fiche ([^.]+)\. Pièces : (.+)\.$")


def _complete(reponse, passages, attendus):
    """Une liste de pièces doit reprendre TOUTES les pièces d'un même passage ; une réponse chiffrée, toutes les valeurs attendues."""
    if any(a not in reponse for a in attendus):
        return False
    if "préparez :" not in reponse:
        if attendus:
            return True
        textes = [p.split(" : ", 1)[-1] for p in passages if ". Pièces :" not in p]
        return any(reponse.strip() == t.strip() for t in textes)       # une définition se restitue intégralement
    donnees = {x.strip(" .") for x in reponse.split("préparez :", 1)[1].split(" ; ")}
    for p in passages:
        m = PIECES.match(p)
        if m and f"« {m[1]} »" in reponse and donnees == set(m[2].split(" ; ")):
            return True
    return False


def controler(reponse, passages, jetons_autorises, attendus=()):
    """Renvoie la liste des anomalies. Vide = réponse acceptable."""
    contexte = " ".join(passages)
    anomalies = []
    if not reponse.strip():
        anomalies.append("réponse vide")
    if set(JETON.findall(reponse)) - set(jetons_autorises):
        anomalies.append("jeton non autorisé")
    if any(m.search(reponse) for m in (CIN, TEL, MEL)):
        anomalies.append("donnée personnelle en clair")
    if set(re.findall(r"\d+", JETON.sub(" ", reponse))) - set(re.findall(r"\d+", contexte)):
        anomalies.append("nombre absent du contexte")
    if not _complete(reponse, passages, attendus):
        anomalies.append("réponse incomplète")
    if ancrage(reponse, contexte) < .9:
        anomalies.append("réponse non ancrée")
    return anomalies
