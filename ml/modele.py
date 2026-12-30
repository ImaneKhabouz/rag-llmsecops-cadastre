"""Transformer décodeur écrit from scratch : RoPE, RMSNorm, poids partagés, cache KV."""
from dataclasses import asdict, dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass
class Config:
    vocab: int = 1400
    dim: int = 192
    couches: int = 4
    tetes: int = 6
    contexte: int = 640

    def dict(self):
        return asdict(self)


def _rotation(x, cos, sin):
    a, b = x[..., ::2], x[..., 1::2]
    return torch.stack((a * cos - b * sin, a * sin + b * cos), -1).flatten(-2)


class Attention(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.t = c.tetes
        self.qkv = nn.Linear(c.dim, 3 * c.dim, bias=False)
        self.sortie = nn.Linear(c.dim, c.dim, bias=False)

    def forward(self, x, cos, sin, cache=None):
        b, n, d = x.shape
        q, k, v = (y.view(b, n, self.t, d // self.t).transpose(1, 2) for y in self.qkv(x).chunk(3, -1))
        q, k = _rotation(q, cos, sin), _rotation(k, cos, sin)
        if cache is not None:
            if "k" in cache:
                k, v = torch.cat((cache["k"], k), 2), torch.cat((cache["v"], v), 2)
            cache["k"], cache["v"] = k, v
        y = F.scaled_dot_product_attention(q, k, v, is_causal=n > 1)
        return self.sortie(y.transpose(1, 2).reshape(b, n, d))


class Bloc(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.n1, self.n2 = nn.RMSNorm(c.dim), nn.RMSNorm(c.dim)
        self.att = Attention(c)
        self.mlp = nn.Sequential(nn.Linear(c.dim, 4 * c.dim, bias=False), nn.GELU(), nn.Linear(4 * c.dim, c.dim, bias=False))

    def forward(self, x, cos, sin, cache=None):
        x = x + self.att(self.n1(x), cos, sin, cache)
        return x + self.mlp(self.n2(x))


class CadastreLM(nn.Module):
    def __init__(self, c: Config):
        super().__init__()
        self.c = c
        self.emb = nn.Embedding(c.vocab, c.dim)
        self.blocs = nn.ModuleList(Bloc(c) for _ in range(c.couches))
        self.norme = nn.RMSNorm(c.dim)
        d = c.dim // c.tetes
        angles = torch.outer(torch.arange(c.contexte).float(), 10000 ** (-torch.arange(0, d, 2).float() / d))
        self.register_buffer("cos", angles.cos(), persistent=False)
        self.register_buffer("sin", angles.sin(), persistent=False)
        self.apply(self._init)

    @staticmethod
    def _init(m):
        if isinstance(m, (nn.Linear, nn.Embedding)):
            nn.init.normal_(m.weight, std=.02)

    def forward(self, ids, debut=0, caches=None):
        n = ids.shape[1]
        cos, sin = self.cos[debut:debut + n], self.sin[debut:debut + n]
        x = self.emb(ids)
        for i, b in enumerate(self.blocs):
            x = b(x, cos, sin, caches[i] if caches is not None else None)
        return F.linear(self.norme(x), self.emb.weight)       # poids partagés

    @torch.inference_mode()
    def generer(self, ids, fin, max_tokens=220):
        """Décodage glouton (déterministe) avec cache KV et longueur bornée."""
        caches = [{} for _ in self.blocs]
        logits, pos, sortie = self(torch.tensor([ids]), 0, caches), len(ids), []
        for _ in range(min(max_tokens, self.c.contexte - len(ids))):
            t = int(logits[0, -1].argmax())
            if t == fin:
                break
            sortie.append(t)
            logits = self(torch.tensor([[t]]), pos, caches)
            pos += 1
        return sortie
