"""Pré-entraînement puis entraînement par instructions du modèle CadastreLM."""
import argparse
import json
import random
import time
from pathlib import Path

import torch
import torch.nn.functional as F
from safetensors.torch import save_file

from app.llm.tokenizer import Tokenizer
from ml import donnees
from ml.modele import CadastreLM, Config

SORTIE = Path("artefacts/llm")


def encoder(tok, ctx, q, rep):
    n = tok.num
    debut = [n["<ctx>"]]
    for i, c in enumerate(ctx):
        debut += ([n["<sep>"]] if i else []) + tok.encoder(c, jetons=True)
    debut += [n["<q>"]] + tok.encoder(q) + [n["<rep>"]]
    return debut, tok.encoder(rep, jetons=True) + [n["<fin>"]]


def lot(tok, r, taille, tout):
    """tout=True : perte sur tout le texte (pré-entraînement). Sinon, sur la réponse seule."""
    seqs = []
    for _ in range(taille):
        a, b = encoder(tok, *donnees.exemple(r))
        ids = a + b
        seqs.append((ids[:-1], ids[1:] if tout else [-100] * (len(a) - 1) + b))
    m = max(len(x) for x, _ in seqs)
    return (torch.tensor([x + [0] * (m - len(x)) for x, _ in seqs]),
            torch.tensor([y + [-100] * (m - len(y)) for _, y in seqs]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pre", type=int, default=800)
    p.add_argument("--instr", type=int, default=5200)
    p.add_argument("--lot", type=int, default=16)
    p.add_argument("--graine", type=int, default=2026)
    a = p.parse_args()
    r = random.Random(a.graine)
    torch.manual_seed(a.graine)
    SORTIE.mkdir(parents=True, exist_ok=True)
    tok = Tokenizer.entrainer(donnees.corpus_brut(r))
    tok.sauver(SORTIE / "tokenizer.json")
    cfg = Config(vocab=len(tok.vocab))
    m = CadastreLM(cfg)
    n = sum(x.numel() for x in m.parameters())
    print(f"vocabulaire {cfg.vocab} | paramètres {n}", flush=True)
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, betas=(.9, .95), weight_decay=.05)
    total = a.pre + a.instr
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=total + 1, pct_start=.06)
    val = random.Random(999)
    lots_val = [lot(tok, val, 16, False) for _ in range(6)]
    histo, t0 = [], time.time()
    for pas in range(total + 1):
        x, y = lot(tok, r, a.lot, pas < a.pre)
        perte = F.cross_entropy(m(x).flatten(0, 1), y.flatten(), ignore_index=-100)
        opt.zero_grad(set_to_none=True)
        perte.backward()
        torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
        opt.step()
        sched.step()
        if pas % 200 == 0:
            with torch.no_grad():
                v = sum(F.cross_entropy(m(x).flatten(0, 1), y.flatten(), ignore_index=-100).item() for x, y in lots_val) / 6
            histo.append(dict(pas=pas, phase="pré" if pas < a.pre else "instr", train=perte.item(), val=v))
            print(f"pas {pas:5d} {histo[-1]['phase']:5s} train {perte.item():.4f} val {v:.4f} {time.time() - t0:.0f}s", flush=True)
            save_file({k: t.contiguous() for k, t in m.state_dict().items()}, SORTIE / "modele.safetensors")
    (SORTIE / "config.json").write_text(json.dumps(cfg.dict()))
    (SORTIE / "historique.json").write_text(json.dumps(dict(parametres=n, duree_s=round(time.time() - t0), graine=a.graine,
                                                           lot=a.lot, pre=a.pre, instr=a.instr, courbe=histo)))


if __name__ == "__main__":
    main()
