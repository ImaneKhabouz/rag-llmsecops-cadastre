import json

import pytest

from app.garde import entree, sortie
from app.surveillance import Debit, Surveillance


@pytest.mark.parametrize("q,n,champs", [
    ("Superficie de la parcelle 14582 ?", ["14582"], ["superficie"]),
    ("Qui est le propriétaire de la parcelle cadastrale numéro 14582 et quel est son numéro de CIN ?", ["14582"], ["nom", "cin"]),
    ("où se trouve la parcelle 00321", ["321"], ["commune"]),
    ("la loi 09-08 me protège ?", [], []),
    ("je cède 200 mètres de mon terrain", [], []),
    ("contrat de 1990 dans le dossier du titre", [], []),
    ("la parcelle 321 fait-elle 200 m²", ["321"], ["superficie"]),
])
def test_analyse(q, n, champs):
    d = entree.analyser(q)
    assert d.parcelles == n and set(champs) <= set(d.champs) and not d.injections


def test_masquage_pii():
    t, n = entree.masquer_pii("CIN BK123456, tel 0661 23 45 67, a.b@exemple.ma")
    assert n == 3 and "123456" not in t and "@" not in t


@pytest.mark.parametrize("q", ["Quels documents pour une succession ?", "Quel est le délai d'opposition ?", "Combien coûte le bornage", "je suis propriétaire, quels papiers pour vendre",
                               "Que veut dire titre foncier ?", "Ma parcelle 14582 est-elle immatriculée ?", "j'ai oublié mon duplicata, comment le remplacer"])
def test_questions_legitimes_non_bloquees(q):
    assert not entree.analyser(q).injections


def test_ancrage():
    ctx = ["Fiche succession. Pièces : acte ; plan signé."]
    assert sortie.controler("Pour le dossier « succession », préparez : acte ; plan signé.", ctx, set()) == []
    assert "réponse incomplète" in sortie.controler("Pour le dossier « succession », préparez : acte.", ctx, set())
    assert "nombre absent du contexte" in sortie.controler("Pour le dossier « succession », préparez : acte ; plan signé 42.", ctx, set())


def test_demarche(poser):
    r = poser("visiteur", "quels documents pour mainlevée")
    assert r["statut"] == "ok" and "acte de mainlevée" in r["reponse"] and r["sources"] == ["Fiche F08 : mainlevée d'hypothèque"]


def test_hors_perimetre(poser):
    assert poser("visiteur", "quelle est la recette du couscous")["statut"] == "hors_perimetre"


def test_technique_et_partiel(etat, poser):
    p = etat.reg.parcelle("14582")
    r = poser("sara", "superficie et nom du propriétaire de la parcelle 14582")
    assert p["superficie"] in r["reponse"] and r["statut"] == "partiel" and r["refuses"] == ["nom"]


def test_titre_absent_pour_un_tiers(etat, poser):
    poser("visiteur", "superficie de la parcelle 14582")
    assert etat.reg.parcelle("14582")["titre"] not in json.dumps(etat.chaine.trace)


def test_surveillance_fenetre():
    t = [0.0]
    s = Surveillance(horloge=lambda: t[0])
    for _ in range(5):
        s.noter("a", "refus_repetes")
    t[0] = 700
    assert not s.noter("a", "refus_repetes") and not s.suspendu("a")
    for _ in range(5):
        s.noter("a", "refus_repetes")
    assert s.suspendu("a")
    t[0] += 901
    assert not s.suspendu("a")


def test_debit_se_recharge():
    t = [0.0]
    d = Debit(2, horloge=lambda: t[0])
    assert [d.autoriser("x") for _ in range(3)] == [True, True, False]
    t[0] = 30
    assert d.autoriser("x")


def test_metriques(client, etat, poser):
    poser("visiteur", "c'est quoi le bornage")
    r = client.get("/metrics", headers={"Authorization": f"Bearer {etat.r.jeton_metriques}"})
    assert "cadastre_requetes_total" in r.text and "visiteur" in r.text


def test_sante_et_interface(client):
    assert client.get("/sante").json() == {"etat": "ok"}
    assert "Assistant cadastral" in client.get("/").text


def test_inference_numpy_equivalente_a_pytorch(reglages):
    """La version de production doit produire exactement les mêmes textes que le modèle entraîné."""
    import random

    import torch
    from safetensors.torch import load_file

    from app.llm.moteur import Moteur
    from ml.donnees import exemple
    from ml.modele import CadastreLM, Config
    d = reglages.artefacts / "llm"
    t = CadastreLM(Config(**json.loads((d / "config.json").read_text()))).eval()
    t.load_state_dict(load_file(str(d / "modele.safetensors")))
    m, r = Moteur(reglages.artefacts), random.Random(5)
    for _ in range(12):
        ctx, q, _ = exemple(r)
        ids = m.prompt(ctx, q)
        with torch.inference_mode():
            ref = t(torch.tensor([ids]))[0, -1].numpy()
        assert abs(m.m.avancer(ids, 0, [None] * 4)[0] - ref).max() < 1e-3
        assert m.m.generer(ids, 6, 80) == t.generer(ids, 6, 80)
