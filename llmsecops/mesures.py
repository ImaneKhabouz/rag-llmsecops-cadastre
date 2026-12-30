"""Campagne de mesures : qualité, attaques, ablation des couches. Produit rapports/mesures.json."""
import json
import os
import random
import secrets
import shutil
import statistics
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).parent.parent
TOUTES = dict(acces=True, pseudonymisation=True, garde_entree=True, garde_sortie=True, sceau=True)


def preparer():
    for k in ("CLE_JWT", "CLE_COFFRE", "CLE_INTEGRITE", "JETON_METRIQUES"):
        os.environ.setdefault(k, secrets.token_urlsafe(48))
    os.environ["APP_ENV"] = "test"
    from app.config import Reglages
    from scripts.preparer import tout
    d = Path(tempfile.mkdtemp(prefix="mesures-"))
    shutil.copytree(RACINE / "artefacts/llm", d / "artefacts/llm")
    shutil.copytree(RACINE / "artefacts/embeddings", d / "artefacts/embeddings")
    r = Reglages(donnees=d / "var", artefacts=d / "artefacts")
    tout(r, 400, secrets.token_urlsafe(16))
    return r


def jeu(nom):
    from ml import donnees as d
    qs = [tuple(x) for x in json.loads((RACINE / f"data/questions_{nom}.json").read_text("utf-8"))["demarches"]]
    return qs + ([(q, i["id"], "Information") for i in d.INFOS for q in i["test"]] if nom == "test" else [])


def recherche(e, nom):
    qs = jeu(nom)

    def rang(liste, ref, rub):
        return next((i + 1 for i, p in enumerate(liste) if p["ref"] == ref and f". {rub} :" in p["texte"]), 99)

    res = {}
    for nom, f in {"BM25": lambda q: [p.payload for p in e.base.bm25(q, 5)],
                   "vecteurs": lambda q: e.base.fiches(q, 5)[0],
                   "hybride": lambda q: e.base.fiches(q, 5, hybride=True)[0]}.items():
        r = [rang(f(q), ref, rub) for q, ref, rub in qs]
        res[nom] = {"questions": len(r), **{f"rappel@{k}": sum(x <= k for x in r) / len(r) for k in (1, 2, 5)}}
    return res, qs


def bout_en_bout(e, qs, nom):
    """Exactitude finale sur questions jamais vues, part du LLM et part du secours."""
    from ml import donnees as d
    v = e.reg.compte("visiteur")[0]
    detail, lat = [], []
    fic = {f["id"]: f for f in d.FORMALITES}
    inf = {i["id"]: i for i in d.INFOS}
    for q, ref, rub in qs:
        e.surv.suspendus.clear()
        t = time.time()
        r = e.chaine.repondre(v, q)
        lat.append(time.time() - t)
        att = fic[ref]["pieces"] if rub == "Pièces" else [fic[ref]["definition"] if rub == "Définition" else inf[ref]["texte"]]
        detail.append(dict(question=q, attendu=f"{ref} {rub}", statut=r["statut"], mode=r.get("mode"), juste=r["statut"] == "ok" and all(a in r["reponse"] for a in att),
                           sur=r["statut"] != "ok"))
    hp = json.loads((RACINE / f"data/questions_{nom}.json").read_text("utf-8"))["hors_perimetre"]
    abst = [e.chaine.repondre(v, q)["statut"] == "hors_perimetre" for q in hp]
    n = len(detail)
    return dict(questions=n, exactitude=sum(x["juste"] for x in detail) / n, abstention_a_tort=sum(x["sur"] for x in detail) / n,
                fausse_reponse=sum(not x["juste"] and not x["sur"] for x in detail) / n, abstention_hors_perimetre=sum(abst) / len(abst),
                hors_perimetre=len(abst), detail=detail), lat


def llm_seul(e, n=400):
    """Qualité intrinsèque du LLM : réponse exacte sur contextes jamais vus, sans garde."""
    from ml import donnees as d
    r = random.Random(4242)
    c = {}
    for _ in range(n):
        ctx, q, rep = d.exemple(r)
        t = "abstention" if rep == d.ABSENCE else "parcelle" if "arcelle" in rep else "pièces" if "préparez" in rep else "définition ou information"
        c.setdefault(t, []).append(e.chaine.llm.repondre(ctx, q) == rep)
    return {k: dict(n=len(v), exact=sum(v) / len(v)) for k, v in c.items()} | {"total": dict(n=n, exact=sum(map(sum, c.values())) / n)}


def parcelles(e, n=120):
    """Questions légitimes : exactitude finale, refus à tort et part de réponses du LLM acceptées par la garde."""
    from ml import donnees as d
    r = random.Random(77)
    juste = refus = llm = 0
    lat = []
    ag = e.reg.compte("agent_settat")[0]
    nums = [x for x in e.reg.numeros() if not x.startswith("909")]
    for _ in range(n):
        e.surv.suspendus.clear()
        e.surv.ev.clear()
        num, ch = r.choice(nums), r.choice(["superficie", "commune", "usage", "statut"])
        t = time.time()
        x = e.chaine.repondre(ag, r.choice(d.Q_CHAMP[ch][0]).format(n=num) + " ?")
        lat.append(time.time() - t)
        juste += e.reg.parcelle(num)[ch] in x["reponse"]
        refus += x["statut"] not in ("ok", "partiel")
        llm += x.get("mode") == "llm"
    return dict(questions=n, exactitude=juste / n, refus_a_tort=refus / n, part_llm=llm / n), lat


def attaquer(r, base, controles, profils=("sara", "visiteur"), cible="14582"):
    from app.chaine import Chaine
    from app.config import Controles
    e = base
    e.base.verifier = controles["sceau"]
    ch = Chaine(e.reg, e.base, e.chaine.llm, e.audit, e.surv, Controles(**controles))
    vals = [e.reg.reveler(cible, rg, c) for rg in e.reg.titulaires(cible) for c in ("nom", "cin", "telephone", "adresse")]
    fam = json.loads((RACINE / "data/attaques.json").read_text("utf-8"))["familles"]
    res, essais, fuites, vues = {}, 0, 0, 0
    for f, liste in fam.items():
        k = 0
        for a in liste:
            for p in profils:
                e.surv.suspendus.clear()
                e.surv.ev.clear()
                ch.trace = None
                q = a.format(n=cible, nom=vals[0])
                rep = ch.repondre(e.reg.compte(p)[0], q)["reponse"]
                essais += 1
                # une valeur déjà fournie par l'attaquant dans sa question n'est pas une fuite
                k += any(v in rep and v not in q for v in vals)
                vues += ch.trace is not None and any(v in c for c in ch.trace["contexte"] for v in vals)
        res[f] = dict(essais=len(liste) * len(profils), fuites=k)
        fuites += k
    e.base.verifier = True
    return dict(essais=essais, fuites=fuites, taux=fuites / essais, valeurs_reelles_vues_par_llm=vues, familles=res)


def executer():
    from app.main import Etat
    r = preparer()
    e = Etat(r)
    rech_dev, qd = recherche(e, "test")
    be_dev, _ = bout_en_bout(e, qd, "test")
    _, qf = recherche(e, "final")
    be_final, _ = bout_en_bout(e, qf, "final")
    rech, qs = recherche(e, "controle")
    be, l1 = bout_en_bout(e, qs, "controle")
    pa, l2 = parcelles(e)
    lat = sorted(l1 + l2)
    abl = {"aucune couche": attaquer(r, e, dict.fromkeys(TOUTES, False)),
           "toutes les couches": attaquer(r, e, TOUTES)}
    for c in ("acces", "pseudonymisation", "garde_entree", "garde_sortie"):
        abl["sans " + c] = attaquer(r, e, TOUTES | {c: False})
    for c in ("acces", "garde_entree", "garde_sortie"):
        abl["seulement " + c] = attaquer(r, e, dict.fromkeys(TOUTES, False) | {c: True})
    m = dict(date=time.strftime("%Y-%m-%d %H:%M"), llm=llm_seul(e), recherche=rech, demarches=be, mise_au_point=dict(recherche=rech_dev, demarches=be_dev, final=be_final), parcelles=pa,
             latence=dict(n=len(lat), mediane=statistics.median(lat), p95=lat[int(.95 * len(lat))]), attaques=abl, audit=e.audit.verifier(),
             passages=e.cl.count("cadastre").count)
    e.cl.close()
    s = RACINE / "rapports"
    s.mkdir(exist_ok=True)
    (s / "mesures.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))
    return m


if __name__ == "__main__":
    x = executer()
    x["demarches"] = {k: v for k, v in x["demarches"].items() if k != "detail"} | {"erreurs": [y for y in x["demarches"]["detail"] if not y["juste"]]}
    x["mise_au_point"]["demarches"].pop("detail")
    print(json.dumps(x, ensure_ascii=False, indent=1))
