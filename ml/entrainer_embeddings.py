"""Apprentissage contrastif de l'encodeur : rapprocher une question du passage qui y répond."""
import json
import random
from pathlib import Path

import torch
import torch.nn.functional as F
from safetensors.torch import save_file

from app.rag.decoupage import fiches
from app.rag.embeddings import DIM, SEAUX, traits
from ml import donnees as d

HORS = json.loads((Path(__file__).parent.parent / "data/hors_sujet.json").read_text("utf-8"))["questions"]
SUITES = ["quels documents", "quelles pièces", "que faut-il fournir", "que dois-je apporter", "quels papiers", "comment constituer le dossier",
          "quels justificatifs", "de quoi ai-je besoin", "que déposer"]


def question(r, m):
    """Question d'entraînement pour un passage. Les formulations de test n'apparaissent jamais ici."""
    if m.ref == "HORS":
        q = r.choice(HORS)
    elif m.ref.startswith("I"):
        q = r.choice(next(i for i in d.INFOS if i["id"] == m.ref)["questions"])
    else:
        f = next(f for f in d.FORMALITES if f["id"] == m.ref)
        pieces = ". Pièces" in m.texte
        if pieces and r.random() < .5:
            sit, suite = r.choice(f["situations"]), r.choice(SUITES)
            q = f"{sit}, {suite}" if r.random() < .7 else f"{suite} : {sit}"
        else:
            q = r.choice(d.Q_PIECES if pieces else d.Q_DEFINITION).format(x=r.choice([*f["noms"], f["titre"], *f["situations"][:2]]))
    return d._bruit(r, q)


def main(pas=700, graine=7):
    torch.set_num_threads(1)
    r = random.Random(graine)
    torch.manual_seed(graine)
    table = torch.nn.Parameter(torch.randn(SEAUX, DIM) * .1)
    poids = torch.nn.Parameter(torch.zeros(SEAUX))
    ms = list(fiches())
    opt = torch.optim.AdamW([table, poids], lr=5e-3, weight_decay=.05)

    def enc(textes, bruit=0.):
        out = []
        for t in textes:
            i = traits(t)
            if bruit:
                i = [x for x in i if r.random() > bruit] or i
            i = torch.tensor(i)
            w = poids[i].softmax(0)
            out.append((table[i] * w[:, None]).sum(0))
        return F.normalize(torch.stack(out), dim=-1)

    for p in range(pas + 1):
        lot = [*ms, *[m for m in ms if m.ref == "HORS"] * 6]      # le hors sujet est très varié : on le voit plus souvent
        qs = [question(r, m) for m in lot]
        s = enc(qs, .1) @ enc([f"{m.texte} {m.cles}" for m in ms]).T / .07
        cible = torch.tensor([ms.index(m) for m in lot])
        perte = (F.cross_entropy(s, cible) + F.cross_entropy(s[:len(ms)].T, torch.arange(len(ms)))) / 2
        opt.zero_grad()
        perte.backward()
        opt.step()
        if p % 350 == 0:
            print(f"pas {p} perte {perte.item():.4f}", flush=True)
    s = Path("artefacts/embeddings")
    s.mkdir(parents=True, exist_ok=True)
    save_file({"table": table.data, "poids": poids.data}, s / "encodeur.safetensors")
    (s / "infos.json").write_text(json.dumps(dict(pas=pas, dim=DIM, seaux=SEAUX, passages=len(ms), perte=perte.item())))


if __name__ == "__main__":
    main()
