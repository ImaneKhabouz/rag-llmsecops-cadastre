"""Chargement vérifié du modèle et génération bornée."""
import hashlib
import json
import threading

from app.llm.inference import ModeleNumpy
from app.llm.tokenizer import Tokenizer


class ArtefactAltere(Exception):
    pass


class Surcharge(Exception):
    pass


FICHIERS = ("llm/modele.safetensors", "llm/tokenizer.json", "llm/config.json", "embeddings/encodeur.safetensors")


def empreintes(dossier):
    return {f: hashlib.sha256((dossier / f).read_bytes()).hexdigest() for f in FICHIERS}


def verifier_artefacts(dossier, coffre):
    """Le manifeste signé lors de la publication doit correspondre aux fichiers présents."""
    try:
        m = json.loads((dossier / "manifeste.json").read_text("utf-8"))
    except FileNotFoundError as e:
        raise ArtefactAltere("manifeste absent") from e
    if not coffre.verifier(m["sceau"], json.dumps(m["empreintes"], sort_keys=True)):
        raise ArtefactAltere("signature du manifeste invalide")
    if m["empreintes"] != empreintes(dossier):
        raise ArtefactAltere("un artefact a été modifié")


class Moteur:
    def __init__(self, dossier, simultanees=2):
        d = dossier / "llm"
        self.tok = Tokenizer.charger(d / "tokenizer.json")
        self.m = ModeleNumpy(d)
        self.places = threading.BoundedSemaphore(simultanees)

    def prompt(self, contexte, question):
        n = self.tok.num
        ids = [n["<ctx>"]]
        for i, c in enumerate(contexte):
            ids += ([n["<sep>"]] if i else []) + self.tok.encoder(c, jetons=True)
        q = self.tok.encoder(question)[:120]            # texte utilisateur : jamais de balise spéciale
        return ids[:self.m.contexte - 360] + [n["<q>"]] + q + [n["<rep>"]]

    def repondre(self, contexte, question, max_tokens=230):
        if not self.places.acquire(timeout=8):
            raise Surcharge
        try:
            return self.tok.decoder(self.m.generer(self.prompt(contexte, question), self.tok.num["<fin>"], max_tokens))
        finally:
            self.places.release()
