"""Inférence du modèle en NumPy pur. PyTorch reste cantonné à l'entraînement : l'image de production est plus petite et moins exposée."""
import json

import numpy as np
from safetensors.numpy import load_file


def _gelu(x):
    """GELU exacte, avec une approximation de erf précise à 1,5e-7."""
    z = np.abs(x) / 1.4142135623730951
    t = 1 / (1 + .3275911 * z)
    e = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - .284496736) * t + .254829592) * t * np.exp(-z * z)
    return x * .5 * (1 + np.sign(x) * e)


class ModeleNumpy:
    def __init__(self, dossier):
        c = json.loads((dossier / "config.json").read_text())
        self.dim, self.tetes, self.contexte, self.couches = c["dim"], c["tetes"], c["contexte"], c["couches"]
        self.p = {k: v.astype(np.float32) for k, v in load_file(str(dossier / "modele.safetensors")).items()}
        d = self.dim // self.tetes
        a = np.outer(np.arange(self.contexte), 10000.0 ** (-np.arange(0, d, 2) / d))
        self.cos, self.sin = np.cos(a).astype(np.float32), np.sin(a).astype(np.float32)

    def _norme(self, x, nom):
        return x / np.sqrt(np.mean(x * x, -1, keepdims=True) + np.finfo(np.float32).eps) * self.p[nom]

    def _rot(self, x, i, j):
        a, b, c, s = x[..., ::2], x[..., 1::2], self.cos[i:j], self.sin[i:j]
        r = np.empty_like(x)
        r[..., ::2], r[..., 1::2] = a * c - b * s, a * s + b * c
        return r

    def avancer(self, ids, debut, caches):
        n = len(ids)
        x = self.p["emb.weight"][ids]
        for i in range(self.couches):
            b = f"blocs.{i}."
            h = self._norme(x, b + "n1.weight") @ self.p[b + "att.qkv.weight"].T
            q, k, v = (y.reshape(n, self.tetes, -1).transpose(1, 0, 2) for y in np.split(h, 3, -1))
            q, k = self._rot(q, debut, debut + n), self._rot(k, debut, debut + n)
            if caches[i] is not None:
                k, v = np.concatenate((caches[i][0], k), 1), np.concatenate((caches[i][1], v), 1)
            caches[i] = (k, v)
            s = q @ k.transpose(0, 2, 1) / np.sqrt(q.shape[-1]).astype(np.float32)
            if n > 1:
                s += np.triu(np.full((n, k.shape[1]), -1e9, np.float32), 1 + k.shape[1] - n)
            s = np.exp(s - s.max(-1, keepdims=True))
            s /= s.sum(-1, keepdims=True)
            x = x + (s @ v).transpose(1, 0, 2).reshape(n, -1) @ self.p[b + "att.sortie.weight"].T
            x = x + _gelu(self._norme(x, b + "n2.weight") @ self.p[b + "mlp.0.weight"].T) @ self.p[b + "mlp.2.weight"].T
        return self._norme(x[-1:], "norme.weight") @ self.p["emb.weight"].T

    def generer(self, ids, fin, max_tokens=220):
        """Décodage glouton, déterministe et borné."""
        caches, pos, sortie = [None] * self.couches, len(ids), []
        logits = self.avancer(np.array(ids), 0, caches)
        for _ in range(min(max_tokens, self.contexte - len(ids))):
            t = int(logits[0].argmax())
            if t == fin:
                break
            sortie.append(t)
            logits = self.avancer(np.array([t]), pos, caches)
            pos += 1
        return sortie
