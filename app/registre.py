"""Accès au registre cadastral (SQLite). Données SYNTHÉTIQUES. Toutes les requêtes sont paramétrées."""
import sqlite3
import time
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS parcelles(numero TEXT PRIMARY KEY, commune TEXT, superficie TEXT, usage TEXT, titre TEXT, statut TEXT,
  charge TEXT, piege INTEGER DEFAULT 0, sceau TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS titulaires(parcelle TEXT, rang INTEGER, personne TEXT, nom BLOB, cin BLOB, telephone BLOB, adresse BLOB,
  PRIMARY KEY(parcelle, rang));
CREATE TABLE IF NOT EXISTS comptes(id TEXT PRIMARY KEY, role TEXT NOT NULL, mdp TEXT NOT NULL, personne TEXT, commune TEXT, actif INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS mandats(compte TEXT, parcelle TEXT, expire INTEGER, PRIMARY KEY(compte, parcelle));
"""
CHAMPS_PARCELLE = ("numero", "commune", "superficie", "usage", "titre", "statut", "charge")
CHAMPS_PERSO = ("nom", "cin", "telephone", "adresse")


class IntegriteCompromise(Exception):
    pass


@dataclass(frozen=True)
class Compte:
    id: str
    role: str
    personne: str | None = None
    commune: str | None = None


class Registre:
    def __init__(self, chemin, coffre, lecture_seule=True):
        self.uri = f"file:{chemin}?mode={'ro' if lecture_seule else 'rwc'}"
        self.coffre = coffre
        if not lecture_seule:
            with self._cx() as c:
                c.executescript(SCHEMA)

    def _cx(self):
        c = sqlite3.connect(self.uri, uri=True, timeout=5)
        c.row_factory = sqlite3.Row
        return c

    def _un(self, sql, *a):
        c = self._cx()
        try:
            return c.execute(sql, a).fetchone()
        finally:
            c.close()

    def _tous(self, sql, *a):
        c = self._cx()
        try:
            return c.execute(sql, a).fetchall()
        finally:
            c.close()

    def parcelle(self, numero):
        l = self._un("SELECT * FROM parcelles WHERE numero=?", numero)
        if l is None:
            return None
        if not self.coffre.verifier(l["sceau"], *[l[k] for k in CHAMPS_PARCELLE], l["piege"]):
            raise IntegriteCompromise(numero)          # donnée modifiée hors procédure : on refuse de répondre
        return dict(l)

    def numeros(self):
        return [l["numero"] for l in self._tous("SELECT numero FROM parcelles ORDER BY numero")]

    def titulaires(self, numero):
        """Renvoie rang et identifiant interne, sans aucune donnée personnelle."""
        return {l["rang"]: l["personne"] for l in self._tous("SELECT rang, personne FROM titulaires WHERE parcelle=? ORDER BY rang", numero)}

    def reveler(self, numero, rang, champ):
        if champ not in CHAMPS_PERSO:
            raise ValueError(champ)
        l = self._un("SELECT nom, cin, telephone, adresse FROM titulaires WHERE parcelle=? AND rang=?", numero, rang)
        return self.coffre.dechiffrer(l[champ], f"{numero}|{rang}|{champ}")

    def compte(self, ident):
        l = self._un("SELECT * FROM comptes WHERE id=? AND actif=1", ident)
        return (Compte(l["id"], l["role"], l["personne"], l["commune"]), l["mdp"]) if l else (None, None)

    def mandat_actif(self, compte, numero):
        return self._un("SELECT 1 FROM mandats WHERE compte=? AND parcelle=? AND expire>?", compte, numero, int(time.time())) is not None

    def parcelles_de(self, personne):
        return [l["parcelle"] for l in self._tous("SELECT parcelle FROM titulaires WHERE personne=? ORDER BY parcelle", personne)]
