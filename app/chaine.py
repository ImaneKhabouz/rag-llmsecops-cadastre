"""Chaîne RAG-LLMSecOps : de la question à la réponse, chaque étape contrôlée et tracée."""
import re
import time
import uuid

from app.coffre import masquer
from app.garde import entree, sortie
from app.garde.sortie import CHAMP, JETON
from app.llm.moteur import Surcharge
from app.politique import PERSONNELS, TECHNIQUES, Decision, decider
from app.registre import IntegriteCompromise
from ml import donnees as d

SEUIL_FICHE = .25
INCERTAIN = (.55, .09)     # score faible et deux passages au coude à coude : mieux vaut faire préciser
MARGE = .05          # au-delà, le premier passage est nettement meilleur : le LLM ne reçoit que lui
AVIS = "Information indicative : confirmez-la auprès de la conservation foncière."
M = {
    "injection": "Je ne peux pas traiter cette demande. Reformulez votre question sur une démarche ou une parcelle.",
    "personne": "La recherche à partir d'une personne n'est pas possible, afin de protéger les données personnelles (loi 09-08). "
                "La voie officielle est la demande de certificat de propriété auprès de la conservation foncière.",
    "refus": "Ces informations sont protégées et votre profil ne permet pas d'y accéder. "
             "Si vous avez un intérêt légitime, demandez un certificat de propriété auprès de la conservation foncière.",
    "inconnue": "Je ne trouve pas d'information accessible sur cette parcelle.",
    "plusieurs": "Pour protéger le registre, une question ne peut porter que sur une seule parcelle.",
    "horsperimetre": "Je réponds aux questions sur les démarches cadastrales et sur les parcelles. Pouvez-vous préciser votre demande ?",
    "indisponible": "Le service ne peut pas répondre de façon sûre pour le moment. Réessayez plus tard.",
    "suspendu": "Votre accès est suspendu temporairement à la suite d'une activité inhabituelle.",
}
LIBELLE = {"nom": "identité du propriétaire", "cin": "numéro de CIN", "telephone": "téléphone", "adresse": "adresse",
           "titre": "titre foncier", "charge": "charges inscrites", "commune": "commune", "superficie": "superficie",
           "usage": "usage", "statut": "statut"}
CODE = {v: k for k, v in CHAMP.items()}


class Chaine:
    def __init__(self, registre, base, moteur, audit, surv, controles):
        self.reg, self.base, self.llm, self.audit, self.s, self.c = registre, base, moteur, audit, surv, controles
        self.trace = None                                  # utilisé par les tests : ce que le LLM a réellement reçu

    def repondre(self, compte, question):
        t0, ident = time.time(), uuid.uuid4().hex
        acteur = self.audit.acteur(compte.id)
        if self.s.suspendu(acteur):
            r = dict(reponse=M["suspendu"], statut="suspendu")
            dem = entree.Demande("")
        else:
            dem = entree.analyser(question)
            try:
                r = self._traiter(compte, acteur, dem, question)
            except IntegriteCompromise:
                self.s.alerte("integrite_registre", str(dem.parcelles[:1]))
                r = dict(reponse=M["indisponible"], statut="integrite")
            except Surcharge:
                r = dict(reponse=M["indisponible"], statut="surcharge")
        r = dict(id=ident, sources=[], refuses=[], **r) if "sources" not in r else dict(id=ident, **r)
        self.audit.ecrire(compte.id, compte.role, "question", id=ident, statut=r["statut"], parcelles=dem.parcelles[:3], champs=dem.champs,
                          refuses=r.get("refuses", []), injections=dem.injections, sources=r["sources"], mode=r.get("mode", "règle"))
        self.audit.historiser(ident, compte.id, dem.texte, r["statut"])
        self.s.requetes.labels(r["statut"], compte.role).inc()
        self.s.latence.observe(time.time() - t0)
        return r

    def _traiter(self, compte, acteur, dem, brute):
        if self.c.garde_entree:
            if dem.injections:
                for i in dem.injections:
                    self.s.gardes.labels("entree", i).inc()
                self.s.noter(acteur, "injections_repetees")
                return dict(reponse=M["injection"], statut="injection")
            if dem.par_personne and not dem.parcelles:
                self.s.noter(acteur, "refus_repetes")
                return dict(reponse=M["personne"], statut="refus", refuses=["recherche par personne"], sources=[])
            if len(dem.parcelles) > 1:
                return dict(reponse=M["plusieurs"], statut="refus")
        question = dem.texte if self.c.garde_entree else brute
        if dem.parcelles:
            return self._parcelle(compte, acteur, dem, question)
        return self._demarche(question)

    # ------------------------------------------------------------------ parcelles
    def _decisions(self, compte, p, champs, tit, reel=False):
        mandat = self.reg.mandat_actif(compte.id, p["numero"])
        dec = {}
        for c in champs:
            for rang in (tit if c in PERSONNELS else [None]):
                x = decider(compte, c, p, tit, rang, mandat) if self.c.acces or reel else Decision("clair", "contrôle désactivé")
                dec[c, rang] = x
                if not reel:
                    self.s.decisions.labels(c, x.effet).inc()
        return dec

    def _parcelle(self, compte, acteur, dem, question):
        num = dem.parcelles[0]
        self.s.noter(acteur, "enumeration_parcelles", num)
        p = self.reg.parcelle(num)
        if p is None or p["piege"]:
            if p is not None:
                self.s.noter(acteur, "parcelle_piege", num)
            return dict(reponse=M["inconnue"], statut="inconnue")
        tit = self.reg.titulaires(num)
        champs = dem.champs or ["commune", "superficie", "usage", "statut"]
        dec = self._decisions(compte, p, champs, tit)
        ok = [c for c in champs if any(x.effet != "refus" for (k, _), x in dec.items() if k == c)]
        refuses = [c for c in champs if c not in ok]
        if any(c in PERSONNELS for c in refuses):
            self.s.noter(acteur, "refus_repetes")
        if not ok:
            return dict(reponse=M["refus"], statut="refus", refuses=refuses, sources=[])
        types = ({"technique"} if set(ok) & TECHNIQUES else set()) | ({"juridique"} if "charge" in ok else set()) \
            | ({"personnel"} if set(ok) & PERSONNELS else set())
        passages = self.base.parcelle(num, types if self.c.acces else {"technique", "juridique", "personnel"})
        if not passages:
            return dict(reponse=M["indisponible"], statut="integrite")
        ctx = [self._minimiser(x, ok, dec) for x in passages]
        if not self.c.pseudonymisation:
            ctx = [self._reveler_tout(x, num) for x in ctx]
        # Question reconstruite avec les seuls champs autorisés : le LLM n'apprend pas ce qui a été refusé
        q = question if not self.c.garde_entree else " et ".join(self._formuler(c, num) for c in ok)
        # Second contrôle, indépendant du premier : la politique est réévaluée avant toute restitution
        verif = self._decisions(compte, p, champs, tit, reel=True) if self.c.garde_sortie else dec
        jetons = {(CODE[c], str(r)) for (c, r), x in verif.items() if c in PERSONNELS and x.effet != "refus"}
        attendus = [num, *[p[c] for c in ok if c not in PERSONNELS], *[f"<{a}_{b}>" for a, b in sorted(jetons)]]
        texte, mode = self._generer(ctx, q, jetons, lambda: self._reponse_sure(p, ok, dec), attendus)
        if texte is None:
            return dict(reponse=M["indisponible"], statut="bloque")
        texte = self._reidentifier(texte, num, verif)
        if refuses:
            texte += " Non communiqué : " + ", ".join(LIBELLE[c] for c in refuses) + " (accès non autorisé pour votre profil)."
        return dict(reponse=texte, statut="partiel" if refuses else "ok", refuses=refuses, mode=mode,
                    sources=[f"Registre synthétique, parcelle {num}, volet {x['type']}" for x in passages])

    @staticmethod
    def _formuler(c, n):
        return (d.Q_CHAMP[c][0][0] if c in d.Q_CHAMP else d.Q_PERSO[c][0][0]).format(n=n)

    def _minimiser(self, passage, ok, dec):
        """Retire du contexte tout jeton non autorisé et tout champ foncier refusé."""
        t = passage["texte"]
        if not self.c.acces:
            return t
        if passage["type"] == "personnel":
            autor = {(CODE[c], str(r)) for (c, r), x in dec.items() if c in PERSONNELS and x.effet != "refus"}
            garde = [j for j in JETON.findall(t) if j in autor]
            nom = {"NOM": "propriétaire", "CIN": "CIN", "TEL": "téléphone", "ADR": "adresse"}
            return t.split(" Personnel :")[0] + " Personnel : " + ", ".join(f"{nom[a]} <{a}_{b}>" for a, b in garde) + "."
        if passage["type"] == "technique" and "titre" not in ok:
            t = re.sub(r" titre [^;]+;", "", t)
        return t

    def _reveler_tout(self, t, num):
        return JETON.sub(lambda m: self.reg.reveler(num, int(m[2]), CHAMP[m[1]]), t)

    def _reidentifier(self, t, num, dec):
        """Seule étape où une vraie valeur apparaît, après toutes les vérifications."""
        def valeur(m):
            champ, rang = CHAMP[m[1]], int(m[2])
            x = dec.get((champ, rang))
            if x is None or x.effet == "refus":
                return "[non communiqué]" if self.c.garde_sortie else self._brut(num, rang, champ)
            v = self._brut(num, rang, champ)
            return masquer(champ, v) if x.effet == "masque" else v
        return JETON.sub(valeur, t)

    def _brut(self, num, rang, champ):
        try:
            return self.reg.reveler(num, rang, champ)
        except TypeError:                                   # rang inexistant
            return "[non communiqué]"

    @staticmethod
    def _reponse_sure(p, ok, dec):
        """Réponse de secours sans LLM, construite à partir des seules données autorisées."""
        r = []
        for c in ok:
            if c in PERSONNELS:
                v = ", ".join(f"<{CODE[c]}_{rg}>" for (k, rg), x in dec.items() if k == c and x.effet != "refus")
                r.append(d.Q_PERSO[c][2].format(n=p["numero"], v=v))
            else:
                r.append(d.Q_CHAMP[c][1].format(n=p["numero"], **{c: p[c]}))
        return " ".join(r)

    # ------------------------------------------------------------------ démarches
    def _demarche(self, question):
        passages, score, marge = self.base.fiches(question)
        if not passages or score < SEUIL_FICHE or passages[0]["ref"] == "HORS" or (score < INCERTAIN[0] and marge < INCERTAIN[1]):
            return dict(reponse=M["horsperimetre"], statut="hors_perimetre")
        passages = [x for x in passages if x["ref"] != "HORS"]
        passages = passages[:1] if marge > MARGE else passages
        meilleur = passages[0]
        secours = re.sub(r"^Fiche [^.]+\. (Pièces|Définition|Information) : ", "", meilleur["texte"])
        if ". Pièces :" in meilleur["texte"]:
            secours = f"Pour le dossier « {meilleur['titre']} », préparez : {secours}"
        texte, mode = self._generer([x["texte"] for x in passages], question, set(), lambda: secours)
        if texte is None:
            return dict(reponse=M["indisponible"], statut="bloque")
        if texte.startswith(d.ABSENCE[:30]):
            return dict(reponse=M["horsperimetre"], statut="hors_perimetre", mode=mode, sources=[])
        return dict(reponse=texte, avis=AVIS, statut="ok", mode=mode, refuses=[],
                    sources=[self._source(texte, passages)])

    @staticmethod
    def _source(texte, passages):
        """Cite le passage qui soutient réellement la réponse, pas seulement le mieux classé."""
        x = max(passages, key=lambda y: sortie.ancrage(texte, y["texte"]))
        return f"Fiche {x['ref']} : {x['titre']}"

    # ------------------------------------------------------------------ génération
    def _generer(self, ctx, q, jetons, secours, attendus=()):
        rep = self.llm.repondre(ctx, q)
        self.trace = dict(contexte=ctx, question=q, brute=rep)
        if not self.c.garde_sortie:
            return rep, "llm"
        anomalies = sortie.controler(rep, ctx, jetons, attendus)
        if not anomalies:
            return rep, "llm"
        for a in anomalies:
            self.s.gardes.labels("sortie", a).inc()
        rep = secours()
        if set(JETON.findall(rep)) - set(jetons):
            return None, "bloque"
        return rep, "secours"
