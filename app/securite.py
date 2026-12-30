"""Authentification : Argon2id, JWT courts, verrouillage progressif, révocation."""
import secrets
import time
from collections import defaultdict

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

HACHEUR = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)     # paramètres conseillés par l'OWASP
LEURRE = HACHEUR.hash(secrets.token_hex(16))
ESSAIS, VERROU = 5, 900


class Authentification:
    def __init__(self, registre, cle, duree, horloge=time.time):
        self.reg, self.cle, self.duree, self.h = registre, cle, duree, horloge
        self.echecs = defaultdict(list)
        self.revoques = {}

    def verrouille(self, ident):
        self.echecs[ident] = [t for t in self.echecs[ident] if t > self.h() - VERROU]
        n = len(self.echecs[ident])
        if not n:
            del self.echecs[ident]
        return n >= ESSAIS

    def connecter(self, ident, mdp):
        if self.verrouille(ident):
            return None
        compte, h = self.reg.compte(ident)
        try:
            HACHEUR.verify(h or LEURRE, mdp)               # même durée que le compte existe ou non
            if compte is None:
                raise VerificationError
        except VerificationError:
            self.echecs[ident].append(self.h())
            return None
        self.echecs.pop(ident, None)
        t = int(self.h())
        return jwt.encode(dict(sub=compte.id, iat=t, exp=t + self.duree, jti=secrets.token_hex(16), iss="cadastre", aud="cadastre-api"),
                          self.cle, algorithm="HS256")

    def lire(self, jeton):
        try:
            d = jwt.decode(jeton, self.cle, algorithms=["HS256"], issuer="cadastre", audience="cadastre-api",
                           options={"require": ["exp", "iat", "sub", "jti"]})
        except jwt.PyJWTError:
            return None, None
        if d["jti"] in self.revoques:
            return None, None
        return self.reg.compte(d["sub"])[0], d              # le rôle est relu en base, jamais dans le jeton

    def revoquer(self, d):
        t = self.h()
        self.revoques = {k: e for k, e in self.revoques.items() if e > t}
        self.revoques[d["jti"]] = d["exp"]
