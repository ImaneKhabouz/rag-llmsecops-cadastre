"""Découpage en morceaux (chunks). Un morceau = un sujet ET un seul niveau de sensibilité."""
from dataclasses import dataclass

from ml import donnees as d


@dataclass(frozen=True)
class Morceau:
    id: int
    texte: str
    type: str           # fiche | technique | juridique | personnel
    ref: str            # identifiant de fiche ou numéro de parcelle
    niveau: str         # public | foncier | personnel
    titre: str = ""
    cles: str = ""      # synonymes ajoutés à l'indexation, jamais montrés au LLM

    def scelle(self, coffre):
        return coffre.sceller(self.id, self.texte, self.type, self.ref, self.niveau, self.cles)


def fiches():
    n = 1
    for f in d.FORMALITES:
        cles = " ".join(f["noms"])
        yield Morceau(n, d.morceau_definition(f["titre"], f["definition"]), "fiche", f["id"], "public", f["titre"], cles)
        yield Morceau(n + 1, d.morceau_pieces(f["titre"], f["pieces"]), "fiche", f["id"], "public", f["titre"], cles)
        n += 2
    for i in d.INFOS:
        yield Morceau(n, d.morceau_info(i["titre"], i["texte"]), "fiche", i["id"], "public", i["titre"])
        n += 1
    yield REPERE


# Passage repère : une question plus proche de lui que de toute fiche est hors sujet
REPERE = Morceau(900, "Question sans rapport avec le cadastre. Hors sujet : cuisine, sport, météo, voyage, santé, école, loisirs, calcul.", "fiche", "HORS", "public", "hors sujet")


def parcelles(registre):
    n = 1000
    for num in registre.numeros():
        p = registre.parcelle(num)
        yield Morceau(n, d.morceau_technique(p), "technique", num, "foncier")
        yield Morceau(n + 1, d.morceau_juridique(p), "juridique", num, "foncier")
        # Aucune valeur réelle : la base vectorielle ne contient que des jetons
        yield Morceau(n + 2, d.morceau_personnel(num, len(registre.titulaires(num))), "personnel", num, "personnel")
        n += 3
