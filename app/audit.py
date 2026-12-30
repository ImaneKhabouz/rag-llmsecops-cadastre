"""Journal d'audit chaîné (chaque ligne scelle la précédente) et historique séparé, à durée limitée."""
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit(n INTEGER PRIMARY KEY, ts REAL, acteur TEXT, role TEXT, action TEXT, details TEXT, precedent TEXT, sceau TEXT);
CREATE TRIGGER IF NOT EXISTS audit_u BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'journal en ajout seul'); END;
CREATE TRIGGER IF NOT EXISTS audit_d BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'journal en ajout seul'); END;
CREATE TABLE IF NOT EXISTS historique(id TEXT PRIMARY KEY, ts REAL, compte TEXT, question TEXT, statut TEXT);
CREATE TABLE IF NOT EXISTS preferences(compte TEXT PRIMARY KEY, conserver INTEGER);
CREATE TABLE IF NOT EXISTS demandes(id TEXT PRIMARY KEY, ts REAL, compte TEXT, type TEXT, texte TEXT, etat TEXT);
"""


class Audit:
    def __init__(self, chemin, coffre, retention_jours=30):
        self.coffre, self.retention = coffre, retention_jours * 86400
        self.v = threading.Lock()
        self.cx = sqlite3.connect(chemin, check_same_thread=False, isolation_level=None)
        self.cx.execute("PRAGMA journal_mode=WAL")
        self.cx.executescript(SCHEMA)

    def acteur(self, compte):
        """Pseudonyme stable : l'auditeur relie les événements sans lire l'identité."""
        return "u_" + self.coffre.sceller("acteur", compte)[:16]

    def ecrire(self, compte, role, action, **details):
        """Lève une exception en cas d'échec : sans trace, pas de réponse (fail closed)."""
        with self.v:
            l = self.cx.execute("SELECT n, sceau FROM audit ORDER BY n DESC LIMIT 1").fetchone() or (0, "origine")
            ligne = (l[0] + 1, time.time(), self.acteur(compte), role, action, json.dumps(details, ensure_ascii=False, sort_keys=True), l[1])
            self.cx.execute("INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)", (*ligne, self.coffre.sceller(*ligne)))

    def verifier(self):
        prec, n = "origine", 0
        for l in self.cx.execute("SELECT * FROM audit ORDER BY n"):
            n += 1
            if l[0] != n or l[6] != prec or not self.coffre.verifier(l[7], *l[:7]):
                return dict(intact=False, lignes=n, rupture=l[0])
            prec = l[7]
        return dict(intact=True, lignes=n, tete=prec)

    def derniers(self, k=50):
        return [dict(n=l[0], ts=l[1], acteur=l[2], role=l[3], action=l[4], details=json.loads(l[5]))
                for l in self.cx.execute("SELECT * FROM audit ORDER BY n DESC LIMIT ?", (k,))]

    # --- historique et droits de la personne (loi 09-08) ---
    def conserve(self, compte):
        l = self.cx.execute("SELECT conserver FROM preferences WHERE compte=?", (compte,)).fetchone()
        return bool(l[0]) if l else False                 # par défaut : rien n'est conservé

    def preference(self, compte, conserver):
        self.cx.execute("INSERT OR REPLACE INTO preferences VALUES(?,?)", (compte, int(conserver)))
        if not conserver:
            self.effacer(compte)

    def historiser(self, ident, compte, question, statut):
        if self.conserve(compte):
            self.cx.execute("INSERT INTO historique VALUES(?,?,?,?,?)", (ident, time.time(), compte, question, statut))

    def historique(self, compte):
        return [dict(id=a, ts=b, question=c, statut=d) for a, b, c, d in
                self.cx.execute("SELECT id, ts, question, statut FROM historique WHERE compte=? ORDER BY ts DESC", (compte,))]

    def effacer(self, compte):
        return self.cx.execute("DELETE FROM historique WHERE compte=?", (compte,)).rowcount

    def purger(self, maintenant=None):
        return self.cx.execute("DELETE FROM historique WHERE ts<?", ((maintenant or time.time()) - self.retention,)).rowcount

    def demander(self, ident, compte, type_, texte):
        self.cx.execute("INSERT INTO demandes VALUES(?,?,?,?,?,?)", (ident, time.time(), compte, type_, texte, "reçue"))
