"""Encodeur d'embeddings from scratch : sous-mots hachés + projection apprise (type fastText, contrastif)."""
import zlib

import numpy as np

from app.garde.entree import simplifier

SEAUX, DIM = 8192, 128
VIDES = set("de la le les l d un une des du pour a au aux et en est que qu quoi c ce je il me mon ma mes sur dans avec par on svp bonjour salam merci dire moi".split())


def traits(texte):
    t = []
    for m in simplifier(texte).split():
        m = m.strip(".,;:?!()«»\"")
        if not m or m in VIDES:
            continue
        t.append("w:" + m)
        b = f"<{m}>"
        t += [b[i:i + n] for n in (3, 4, 5) for i in range(len(b) - n + 1)]
    return [zlib.crc32(x.encode()) % SEAUX for x in t] or [0]


class Encodeur:
    def __init__(self, table, poids):
        self.table, self.poids = table, poids

    @classmethod
    def charger(cls, chemin):
        from safetensors.numpy import load_file
        d = load_file(str(chemin))
        return cls(d["table"], d["poids"])

    def encoder(self, texte):
        i = np.array(traits(texte))
        w = np.exp(self.poids[i])
        v = (self.table[i] * w[:, None]).sum(0) / w.sum()
        return v / (np.linalg.norm(v) + 1e-9)
