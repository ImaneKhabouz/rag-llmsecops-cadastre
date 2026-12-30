"""Base vectorielle Qdrant et recherche hybride. Le filtre des droits s'applique DANS la requête."""
import math
import re
from collections import Counter

from qdrant_client import QdrantClient
from qdrant_client import models as q

from app.garde.entree import simplifier
from app.rag.embeddings import DIM, VIDES, Encodeur

COLLECTION = "cadastre"
PIECES = re.compile(r"\b(papiers?|documents?|pieces?|justificatifs?|fournir|apporter|joindre|deposer|dossier (a|complet|pour|de)|constituer|que faut il|quoi pour|besoin pour|que demande t on|comment (mettre|enlever|faire|obtenir|inscrire|diviser|vendre|declarer))\b")
EXPLIQUER = re.compile(r"(c est quoi|qu est ce|signifi|veut dire|a quoi sert|sert a quoi|definition|expliqu|compren|consiste|represente|\bdelai|combien|pourquoi|comment se|qui )")


def client(reglages):
    if reglages.qdrant_url:
        return QdrantClient(url=reglages.qdrant_url, api_key=reglages.qdrant_cle or None, timeout=5)
    return QdrantClient(path=str(reglages.donnees / "qdrant"))


def _termes(t):
    return [m.strip(".,;:?!()«»") for m in simplifier(t).split() if m.strip(".,;:?!()«»") not in VIDES]


class Base:
    def __init__(self, cl, encodeur: Encodeur, coffre, verifier_sceau=True, alerte=lambda *a: None):
        self.cl, self.enc, self.coffre, self.verifier, self.alerte = cl, encodeur, coffre, verifier_sceau, alerte
        self._bm25 = None

    def indexer(self, morceaux):
        if self.cl.collection_exists(COLLECTION):
            self.cl.delete_collection(COLLECTION)
        self.cl.create_collection(COLLECTION, vectors_config=q.VectorParams(size=DIM, distance=q.Distance.COSINE))
        points = [self.point(m) for m in morceaux]
        for i in range(0, len(points), 256):
            self.cl.upsert(COLLECTION, points[i:i + 256])
        self._bm25 = None
        return len(points)

    def point(self, m, sceau=None):
        return q.PointStruct(id=m.id, vector=self.enc.encoder(f"{m.texte} {m.cles}").tolist(),
                             payload=dict(texte=m.texte, type=m.type, ref=m.ref, niveau=m.niveau, titre=m.titre, cles=m.cles,
                                          sceau=sceau or m.scelle(self.coffre)))

    def _valides(self, points):
        for p in points:
            d = p.payload
            if self.verifier and not self.coffre.verifier(d.get("sceau"), p.id, d["texte"], d["type"], d["ref"], d["niveau"], d["cles"]):
                self.alerte("passage_non_signe", str(p.id))
                continue
            yield p

    def parcelle(self, numero, types):
        """Passages d'une parcelle, limités aux types autorisés par la politique."""
        if not types:
            return []
        f = q.Filter(must=[q.FieldCondition(key="ref", match=q.MatchValue(value=numero)),
                           q.FieldCondition(key="type", match=q.MatchAny(any=sorted(types)))])
        pts, _ = self.cl.scroll(COLLECTION, scroll_filter=f, limit=5, with_payload=True)
        return [p.payload for p in self._valides(pts)]

    def _lexical(self):
        if self._bm25 is None:
            f = q.Filter(must=[q.FieldCondition(key="type", match=q.MatchValue(value="fiche"))])
            pts, _ = self.cl.scroll(COLLECTION, scroll_filter=f, limit=1000, with_payload=True)
            docs = [(p, Counter(_termes(p.payload["texte"] + " " + p.payload["cles"]))) for p in self._valides(pts)]
            df = Counter(t for _, c in docs for t in c)
            moy = sum(sum(c.values()) for _, c in docs) / max(len(docs), 1)
            self._bm25 = (docs, df, moy)
        return self._bm25

    @staticmethod
    def rubriques(question):
        """La personne veut-elle une liste de pièces ou une explication ? Le doute laisse les deux possibilités."""
        s = simplifier(question)
        if PIECES.search(s):
            return {"Pièces"}
        return {"Définition", "Information"} if EXPLIQUER.search(s) else {"Pièces", "Définition", "Information"}

    def bm25(self, question, k=10):
        docs, df, moy = self._lexical()
        s = []
        for p, c in docs:
            n = sum(c.values())
            v = sum(math.log(1 + (len(docs) - df[t] + .5) / (df[t] + .5)) * c[t] * 2.2 / (c[t] + 1.2 * (.25 + .75 * n / moy))
                    for t in _termes(question) if t in c)
            if v:
                s.append((v, p))
        return [p for _, p in sorted(s, key=lambda x: -x[0])[:k]]

    def vecteur(self, question, k=10):
        f = q.Filter(must=[q.FieldCondition(key="type", match=q.MatchValue(value="fiche")),
                           q.FieldCondition(key="niveau", match=q.MatchValue(value="public"))])
        r = self.cl.query_points(COLLECTION, query=self.enc.encoder(question).tolist(), query_filter=f, limit=k, with_payload=True)
        return list(self._valides(r.points))

    def fiches(self, question, k=2, hybride=False):
        """Classement vectoriel. La fusion avec BM25 (RRF) reste mesurable, mais elle dégrade le rappel sur notre corpus."""
        rub = self.rubriques(question)

        def garder(liste):
            return [p for p in liste if p.payload["ref"] == "HORS" or p.payload["texte"].split(" : ")[0].rsplit(". ", 1)[-1] in rub]

        v = garder(self.vecteur(question, 40))[:10]
        marge = v[0].score - v[1].score if len(v) > 1 else 1.
        if not hybride:
            return [p.payload for p in v[:k]], (v[0].score if v else 0.), marge
        rang = Counter()
        par_id = {}
        for poids, liste in ((1.0, v), (.35, garder(self.bm25(question, 40))[:10])):
            for i, p in enumerate(liste):
                rang[p.id] += poids / (10 + i)
                par_id[p.id] = p.payload
        return [par_id[i] for i, _ in rang.most_common(k)], (v[0].score if v else 0.), marge
