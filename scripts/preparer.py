"""Prépare l'environnement : registre SYNTHÉTIQUE, comptes de démonstration, signature des artefacts, indexation."""
import argparse
import json
import random
import secrets
import sys
import time

from app.coffre import Coffre
from app.config import Reglages
from app.llm.moteur import empreintes
from app.rag.base import Base, client
from app.rag.decoupage import fiches, parcelles
from app.rag.embeddings import Encodeur
from app.registre import CHAMPS_PARCELLE, CHAMPS_PERSO, Registre
from app.securite import HACHEUR
from ml.donnees import COMMUNES, parcelle_hasard

PRENOMS = "Amal Bilal Chadia Driss Elham Fouad Ghita Hamza Ilham Jalal Kenza Larbi Mounia Nabil Omar Rim Said Tarik Wafa Yasmine Zineb".split()
NOMS = "Exemplaoui Fictibi Modelani Testaoui Echantilli Demorani Simulbi Synthari Anonymi Gabariti Prototi Virtuali".split()
COMPTES = [("sara", "citoyen", "P0001", None), ("youssef", "citoyen", "P0002", None), ("notaire1", "notaire", None, None),
           ("geometre1", "geometre", None, None), ("agent_settat", "agent", None, "Settat"), ("rssi", "securite", None, None), ("visiteur", "visiteur", None, None)]
FIXES = {"14582": ("Settat", ["P0002"]), "20777": ("Settat", ["P0001"]), "31415": ("Rabat", ["P0001", "P0003"]), "27182": ("Casablanca", ["P0004"])}
PIEGES = ["90901", "90902", "90903"]


def personne(i):
    r = random.Random(f"personne{i}")
    return dict(nom=f"{r.choice(PRENOMS)} {r.choice(NOMS)}", cin=f"ZZ{r.randint(100000, 999999)}", telephone=f"0600{r.randint(0, 999999):06d}",
                adresse=f"{r.randint(1, 99)} rue Fictive {r.randint(1, 40)}, {r.choice(COMMUNES)}")


def registre(reg, n=400, graine=2026):
    r = random.Random(graine)
    nums = list(FIXES) + PIEGES
    while len(nums) < n:
        x = str(r.randint(1000, 89999))
        if x not in nums:
            nums.append(x)
    with reg._cx() as c:
        for num in nums:
            p = parcelle_hasard(r) | {"numero": num}
            prop = [f"P{r.randint(5, 260):04d}" for _ in range(r.choice([1, 1, 1, 2, 3]))]
            if num in FIXES:
                p["commune"], prop = FIXES[num]
            piege = int(num in PIEGES)
            c.execute("INSERT INTO parcelles VALUES(?,?,?,?,?,?,?,?,?)", (*[p[k] for k in CHAMPS_PARCELLE], piege, reg.coffre.sceller(*[p[k] for k in CHAMPS_PARCELLE], piege)))
            for rang, pid in enumerate(dict.fromkeys(prop), 1):
                v = personne(int(pid[1:]))
                c.execute("INSERT INTO titulaires VALUES(?,?,?,?,?,?,?)", (num, rang, pid, *[reg.coffre.chiffrer(v[k], f"{num}|{rang}|{k}") for k in CHAMPS_PERSO]))


def comptes(reg, mdp=None):
    acces = {}
    with reg._cx() as c:
        for ident, role, pers, com in COMPTES:
            acces[ident] = mdp or secrets.token_urlsafe(12)
            c.execute("INSERT OR REPLACE INTO comptes VALUES(?,?,?,?,?,1)", (ident, role, HACHEUR.hash(acces[ident]), pers, com))
        t = int(time.time())
        c.executemany("INSERT OR REPLACE INTO mandats VALUES(?,?,?)", [("notaire1", "14582", t + 30 * 86400), ("notaire1", "27182", t - 86400), ("geometre1", "14582", t + 30 * 86400)])
    return acces


def signer(dossier, coffre):
    e = empreintes(dossier)
    (dossier / "manifeste.json").write_text(json.dumps(dict(empreintes=e, sceau=coffre.sceller(json.dumps(e, sort_keys=True))), indent=1))


def tout(r, n=400, mdp=None):
    r.donnees.mkdir(parents=True, exist_ok=True)
    coffre = Coffre(r.cle_coffre, r.cle_integrite)
    (r.donnees / "registre.db").unlink(missing_ok=True)
    reg = Registre(r.donnees / "registre.db", coffre, lecture_seule=False)
    registre(reg, n)
    acces = comptes(reg, mdp)
    signer(r.artefacts, coffre)
    cl = client(r)
    b = Base(cl, Encodeur.charger(r.artefacts / "embeddings/encodeur.safetensors"), coffre)
    nb = b.indexer([*fiches(), *parcelles(reg)])
    cl.close()
    return acces, nb


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--parcelles", type=int, default=400)
    acces, nb = tout(Reglages(), a.parse_args().parcelles)
    print(f"{nb} passages indexés. Comptes de démonstration (affichés une seule fois) :", file=sys.stderr)
    for k, v in acces.items():
        print(f"  {k:14s} {v}", file=sys.stderr)
