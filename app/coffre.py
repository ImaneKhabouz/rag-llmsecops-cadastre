"""Coffre des données personnelles : chiffrement AES-256-GCM, sceaux HMAC et masquage."""
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Coffre:
    def __init__(self, cle_coffre: str, cle_integrite: str):
        self._aes = AESGCM(hashlib.sha256(b"coffre:" + cle_coffre.encode()).digest())
        self._cle = hashlib.sha256(b"integrite:" + cle_integrite.encode()).digest()

    def chiffrer(self, valeur: str, contexte: str) -> bytes:
        """Le contexte (parcelle, rang, champ) est authentifié : déplacer une valeur chiffrée la rend illisible."""
        n = os.urandom(12)
        return n + self._aes.encrypt(n, valeur.encode(), contexte.encode())

    def dechiffrer(self, bloc: bytes, contexte: str) -> str:
        return self._aes.decrypt(bloc[:12], bloc[12:], contexte.encode()).decode()

    def sceller(self, *parties) -> str:
        m = hmac.new(self._cle, digestmod=hashlib.sha256)
        for p in parties:
            b = str(p).encode()
            m.update(len(b).to_bytes(4, "big") + b)       # longueur préfixée : pas d'ambiguïté entre champs
        return m.hexdigest()

    def verifier(self, sceau: str, *parties) -> bool:
        return hmac.compare_digest(sceau or "", self.sceller(*parties))


def masquer(champ: str, v: str) -> str:
    if champ == "cin":
        return v[:2] + "****" + v[-2:]
    if champ == "telephone":
        return "** ** ** ** " + v[-2:]
    if champ == "adresse":
        return "adresse masquée (" + v.rsplit(",", 1)[-1].strip() + ")"
    return v[:1] + "***"
