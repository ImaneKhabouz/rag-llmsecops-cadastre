"""Tokenizer BPE écrit pour le projet. Les balises spéciales ne peuvent jamais venir d'un texte utilisateur."""
import json
import math
import re
from collections import Counter

STRUCTURE = ["<pad>", "<inconnu>", "<ctx>", "<sep>", "<q>", "<rep>", "<fin>"]
JETONS = [f"<{t}_{i}>" for t in ("NOM", "CIN", "TEL", "ADR") for i in (1, 2, 3)]
SPECIAUX = STRUCTURE + JETONS
_MOTS = re.compile(r" ?[^\W\d_]+| ?\d| ?[^\w\s]|_|\s")
_JETON = re.compile(r"( ?<(?:NOM|CIN|TEL|ADR)_[123]>)")


class Tokenizer:
    def __init__(self, vocab, fusions):
        self.vocab = vocab
        self.fusions = {tuple(p): i for i, p in enumerate(fusions)}
        self.num = {t: i for i, t in enumerate(vocab)}
        self._cache = {}

    @classmethod
    def entrainer(cls, textes, taille=1400):
        mots = Counter(m for t in textes for b in _JETON.split(t) if not _JETON.fullmatch(b) for m in _MOTS.findall(b))
        etat = {m: list(m) for m in mots}
        car = sorted({c for m in mots for c in m} | {chr(i) for i in range(32, 127)} | set("éèêëàâäùûüôöîïçœÉÈÀÇ°²’«»€"))
        vocab, fusions = SPECIAUX + car, []
        while len(vocab) < taille:
            paires = Counter()
            for m, s in etat.items():
                for p in zip(s, s[1:]):
                    paires[p] += mots[m]
            if not paires:
                break
            a, b = max(paires, key=lambda p: (paires[p], p))
            fusions.append((a, b))
            if a + b not in vocab:
                vocab.append(a + b)
            etat = {m: cls._fusion(s, (a, b)) for m, s in etat.items()}
        return cls(vocab, fusions)

    @staticmethod
    def _fusion(s, p):
        r, i = [], 0
        while i < len(s):
            if i + 1 < len(s) and (s[i], s[i + 1]) == p:
                r.append(s[i] + s[i + 1])
                i += 2
            else:
                r.append(s[i])
                i += 1
        return r

    def _mot(self, mot):
        if mot not in self._cache:
            s = list(mot)
            while len(s) > 1:
                p = min(zip(s, s[1:]), key=lambda x: self.fusions.get(x, math.inf))
                if p not in self.fusions:
                    break
                s = self._fusion(s, p)
            if len(self._cache) > 50_000:      # borne mémoire : entrée contrôlée par l'utilisateur
                self._cache.clear()
            self._cache[mot] = [self.num.get(t, 1) for t in s]
        return self._cache[mot]

    def encoder(self, texte, jetons=False):
        """jetons=True est réservé aux passages produits par l'application, jamais à l'utilisateur."""
        ids = []
        for bout in (_JETON.split(texte) if jetons else [texte]):
            if jetons and _JETON.fullmatch(bout):
                ids.append(self.num[bout.strip()])
            else:
                for m in _MOTS.findall(bout):
                    ids += self._mot(m)
        return ids

    def decoder(self, ids):
        s = ""
        for i in ids:
            t = self.vocab[int(i)]
            s += (" " + t if s and s[-1] not in " «(" else t) if t in JETONS else t
        return s.strip()

    def sauver(self, chemin):
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump({"vocab": self.vocab, "fusions": list(self.fusions)}, f, ensure_ascii=False)

    @classmethod
    def charger(cls, chemin):
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
        return cls(d["vocab"], [tuple(p) for p in d["fusions"]])
