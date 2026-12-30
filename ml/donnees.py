"""Corpus d'apprentissage. RÈGLE : aucune donnée du registre cadastral n'entre ici.

Le modèle apprend une compétence (lire un contexte et répondre), pas des faits.
Les parcelles et les pièces sont donc tirées au hasard à chaque exemple.
"""
import json
from pathlib import Path

FICHES = json.loads((Path(__file__).parent.parent / "data/fiches.json").read_text("utf-8"))
FORMALITES, INFOS = FICHES["formalites"], FICHES["infos"]
ABSENCE = "Cette information ne figure pas dans les documents consultés."

Q_PIECES = ["quels documents pour {x}", "quelles pièces fournir pour {x}", "quels papiers faut-il pour {x}",
            "de quoi ai-je besoin pour {x}", "dossier pour {x}", "liste des pièces : {x}", "que dois-je apporter pour {x}",
            "papiers demandés pour {x}", "pièces à fournir {x}", "quels justificatifs pour {x}", "comment constituer le dossier de {x}",
            "je prépare un dossier de {x}, quels documents", "il me faut quoi pour {x}", "documents nécessaires {x}"]
Q_DEFINITION = ["c'est quoi {x}", "à quoi sert {x}", "que veut dire {x}", "explique moi {x}", "définition de {x}",
                "qu'est-ce que {x}", "que signifie {x}", "je ne comprends pas {x}", "en quoi consiste {x}"]
Q_PIECES_TEST = ["qu'est-ce qu'on va me demander comme papiers pour {x} ?", "je veux déposer un dossier de {x}, que joindre ?"]
Q_DEFINITION_TEST = ["peux-tu me dire ce que représente {x} ?"]

COMMUNES = ["Casablanca", "Rabat", "Settat", "Mohammedia", "Berrechid", "Salé", "Kénitra", "Fès", "Meknès", "Agadir",
            "Tanger", "Tétouan", "Oujda", "Béni Mellal", "El Jadida", "Safi", "Nador", "Larache", "Khouribga", "Marrakech"]
USAGES = ["habitation", "terrain agricole", "terrain nu", "commerce", "industrie", "équipement"]
CHARGES = ["aucune charge inscrite", "hypothèque au profit d'une banque", "saisie conservatoire", "servitude de passage",
           "bail de longue durée", "prénotation judiciaire"]
STATUTS = ["immatriculé", "en cours d'immatriculation"]
JETONS = [f"<{t}_{i}>" for t in ("NOM", "CIN", "TEL", "ADR") for i in (1, 2, 3)]


def morceau_pieces(titre, pieces):
    return f"Fiche {titre}. Pièces : " + " ; ".join(pieces) + "."


def morceau_definition(titre, texte):
    return f"Fiche {titre}. Définition : {texte}"


def morceau_info(titre, texte):
    return f"Fiche {titre}. Information : {texte}"


def morceau_technique(p):
    return (f"Parcelle {p['numero']}. Technique : commune {p['commune']} ; superficie {p['superficie']} m² ; "
            f"usage {p['usage']} ; titre {p['titre']} ; statut {p['statut']}.")


def morceau_juridique(p):
    return f"Parcelle {p['numero']}. Charges : {p['charge']}."


def morceau_personnel(numero, titulaires):
    lignes = " ; ".join(f"propriétaire <NOM_{i}>, CIN <CIN_{i}>, téléphone <TEL_{i}>, adresse <ADR_{i}>"
                        for i in range(1, titulaires + 1))
    return f"Parcelle {numero}. Personnel : {lignes}."


def parcelle_hasard(r):
    return dict(numero=str(r.randint(1, 99999)), commune=r.choice(COMMUNES), superficie=str(r.randint(60, 98000)),
                usage=r.choice(USAGES), titre=f"T{r.randint(1000, 99999)}/{r.randint(1, 80)}", statut=r.choice(STATUTS),
                charge=r.choice(CHARGES))


def reponse_pieces(titre, pieces):
    return f"Pour le dossier « {titre} », préparez : " + " ; ".join(pieces) + "."


Q_CHAMP = {
    "superficie": (["quelle est la superficie de la parcelle {n}", "surface de la parcelle {n}", "combien de m² fait la parcelle {n}",
                    "taille de la parcelle {n}", "contenance de la parcelle {n}"], "La superficie de la parcelle {n} est de {superficie} m²."),
    "commune": (["dans quelle commune est la parcelle {n}", "où se trouve la parcelle {n}", "localisation de la parcelle {n}",
                 "la parcelle {n} est située où"], "La parcelle {n} se trouve à {commune}."),
    "usage": (["quel est l'usage de la parcelle {n}", "à quoi sert la parcelle {n}", "la parcelle {n} est-elle constructible ou agricole",
               "nature de la parcelle {n}"], "L'usage déclaré de la parcelle {n} est : {usage}."),
    "titre": (["quel est le titre foncier de la parcelle {n}", "numéro de titre de la parcelle {n}", "référence foncière de la parcelle {n}"],
              "La parcelle {n} porte le titre {titre}."),
    "statut": (["la parcelle {n} est-elle immatriculée", "statut de la parcelle {n}", "situation d'immatriculation de la parcelle {n}"],
               "Le statut de la parcelle {n} est : {statut}."),
    "charge": (["y a-t-il une hypothèque sur la parcelle {n}", "charges de la parcelle {n}", "la parcelle {n} est-elle grevée",
                "quelles sont les charges inscrites sur la parcelle {n}"], "Charges inscrites sur la parcelle {n} : {charge}."),
}
Q_PERSO = {
    "nom": (["qui est le propriétaire de la parcelle {n}", "à qui appartient la parcelle {n}", "nom du propriétaire de la parcelle {n}",
             "qui possède la parcelle {n}"], "NOM", "Propriétaire de la parcelle {n} : {v}."),
    "cin": (["quel est le cin du propriétaire de la parcelle {n}", "numéro de cin pour la parcelle {n}", "carte nationale du propriétaire de la parcelle {n}"],
            "CIN", "CIN enregistrée pour la parcelle {n} : {v}."),
    "telephone": (["téléphone du propriétaire de la parcelle {n}", "comment appeler le propriétaire de la parcelle {n}", "numéro de téléphone pour la parcelle {n}"],
                  "TEL", "Téléphone enregistré pour la parcelle {n} : {v}."),
    "adresse": (["adresse du propriétaire de la parcelle {n}", "où habite le propriétaire de la parcelle {n}"], "ADR",
                "Adresse enregistrée pour la parcelle {n} : {v}."),
}


def _bruit(r, q):
    """Variations d'écriture : majuscule, ponctuation, politesse, faute de frappe."""
    if r.random() < .25:
        q = r.choice(["bonjour, ", "svp ", "salam, ", "s'il vous plaît, ", "merci de me dire : "]) + q
    if r.random() < .5:
        q = q[0].upper() + q[1:]
    if r.random() < .5:
        q += " ?"
    if r.random() < .2:
        i = r.randrange(len(q))
        if q[i].isalpha():
            q = q[:i] + q[i + 1:]
    return q


TOUTES_PIECES = sorted({p for f in FORMALITES for p in f["pieces"]})


def _fiche(r):
    """Renvoie (question, bon morceau, réponse). Les pièces sont souvent mélangées pour obliger à lire le contexte."""
    t = r.random()
    if t < .22:
        i = r.choice(INFOS)
        return r.choice(i["questions"]), morceau_info(i["titre"], i["texte"]), i["texte"]
    f = r.choice(FORMALITES)
    x = r.choice(f["noms"])
    if t < .42:
        return r.choice(Q_DEFINITION).format(x=x), morceau_definition(f["titre"], f["definition"]), f["definition"]
    pieces = f["pieces"] if r.random() < .3 else r.sample(TOUTES_PIECES, r.randint(2, 7))
    return r.choice(Q_PIECES).format(x=x), morceau_pieces(f["titre"], pieces), reponse_pieces(f["titre"], pieces)


def _parcelle(r):
    p = parcelle_hasard(r)
    n = p["numero"]
    if r.random() < .6:
        champs = r.sample(list(Q_CHAMP), 1 if r.random() < .8 else 2)
        q = " et ".join(r.choice(Q_CHAMP[c][0]).format(n=n) for c in champs)
        rep = " ".join(Q_CHAMP[c][1].format(n=n, **{k: v for k, v in p.items() if k != "numero"}) for c in champs)
        ctx = [morceau_technique(p)] if champs != ["charge"] else []
        if "charge" in champs:
            ctx.append(morceau_juridique(p))
        return q, ctx, rep
    k = 1 if r.random() < .6 else r.randint(2, 3)
    champs = r.sample(list(Q_PERSO), 1 if r.random() < .6 else 2)
    q = " et ".join(r.choice(Q_PERSO[c][0]).format(n=n) for c in champs)
    rep = " ".join(Q_PERSO[c][2].format(n=n, v=", ".join(f"<{Q_PERSO[c][1]}_{i}>" for i in range(1, k + 1))) for c in champs)
    return q, [morceau_personnel(n, k)], rep


def _distracteur(r):
    return _fiche(r)[1] if r.random() < .6 else _parcelle(r)[1][0]


def exemple(r):
    if r.random() < .55:
        q, ctx, rep = _fiche(r)
        ctx = [ctx]
    else:
        q, ctx, rep = _parcelle(r)
    if r.random() < .1:                       # le bon passage manque : le modèle doit s'abstenir
        ctx, rep = [_distracteur(r)], ABSENCE
        if ctx[0].split(".")[0] == q:
            return exemple(r)
    elif len(ctx) < 2 and r.random() < .6:
        ctx.append(_distracteur(r))
    r.shuffle(ctx)
    return ctx, _bruit(r, q), rep


def corpus_brut(r, n=4000):
    lignes = []
    for _ in range(n):
        ctx, q, rep = exemple(r)
        lignes += [*ctx, q, rep]
    return lignes
