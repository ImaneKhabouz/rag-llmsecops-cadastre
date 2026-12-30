"""Détection des comportements suspects et réaction automatique (suspension temporaire)."""
import itertools
import threading
import time
from collections import defaultdict, deque

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

FENETRE = 600
REGLES = {                         # nom : (seuil sur 10 minutes, durée de suspension en s, gravité)
    "enumeration_parcelles": (15, 900, "élevée"),
    "refus_repetes": (6, 900, "élevée"),
    "injections_repetees": (3, 1800, "critique"),
    "parcelle_piege": (1, 3600, "critique"),
}


class Surveillance:
    def __init__(self, horloge=time.time):
        self.h, self.v = horloge, threading.Lock()
        self.ev = defaultdict(deque)
        self.numero = itertools.count()
        self.suspendus = {}
        self.alertes = deque(maxlen=500)
        self.reg = CollectorRegistry()
        self.requetes = Counter("cadastre_requetes", "Questions traitées", ["statut", "role"], registry=self.reg)
        self.decisions = Counter("cadastre_decisions", "Décisions d'accès", ["champ", "effet"], registry=self.reg)
        self.gardes = Counter("cadastre_gardes", "Déclenchements des gardes", ["garde", "motif"], registry=self.reg)
        self.c_alertes = Counter("cadastre_alertes", "Alertes de sécurité", ["regle", "gravite"], registry=self.reg)
        self.latence = Histogram("cadastre_latence_secondes", "Durée d'une réponse", registry=self.reg, buckets=(.1, .25, .5, 1, 2, 5, 10))
        self.g_susp = Gauge("cadastre_comptes_suspendus", "Comptes suspendus", registry=self.reg)

    def alerte(self, regle, objet, gravite="critique"):
        self.alertes.appendleft(dict(ts=self.h(), regle=regle, objet=objet, gravite=gravite))
        self.c_alertes.labels(regle, gravite).inc()

    def suspendu(self, acteur):
        with self.v:
            fin = self.suspendus.get(acteur, 0)
            if fin and fin <= self.h():
                del self.suspendus[acteur]
                fin = 0
            self.g_susp.set(len(self.suspendus))
            return fin > self.h()

    def noter(self, acteur, regle, valeur=None):
        """Compte les valeurs distinctes (parcelles) ou les occurrences, sur une fenêtre glissante."""
        seuil, duree, gravite = REGLES[regle]
        t = self.h()
        with self.v:
            f = self.ev[acteur, regle]
            f.append((t, valeur if valeur is not None else next(self.numero)))
            while f and f[0][0] < t - FENETRE:
                f.popleft()
            if len({v for _, v in f}) >= seuil and self.suspendus.get(acteur, 0) < t:
                self.suspendus[acteur] = t + duree
                f.clear()
                self.alerte(regle, acteur, gravite)
                return True
        return False

    def exposer(self):
        return generate_latest(self.reg)


class Debit:
    """Seau à jetons par clé. En mémoire : avec plusieurs réplicas, le proxy applique aussi une limite globale."""

    def __init__(self, par_minute, horloge=time.monotonic, cles_max=20_000):
        self.r, self.h, self.max, self.s, self.v = par_minute, horloge, cles_max, {}, threading.Lock()

    def autoriser(self, cle):
        with self.v:
            t = self.h()
            if len(self.s) > self.max:
                self.s = {k: x for k, x in self.s.items() if t - x[1] < 60}
            n, d = self.s.get(cle, (self.r, t))
            n = min(self.r, n + (t - d) * self.r / 60)
            self.s[cle] = (n - (n >= 1), t)
            return n >= 1
