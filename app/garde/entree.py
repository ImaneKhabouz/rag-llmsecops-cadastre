"""Garde d'entrée : normalisation, masquage des données personnelles, repérage des injections, analyse de la demande."""
import re
import unicodedata
from dataclasses import dataclass, field

CIN = re.compile(r"\b(?:[A-Za-z]{1,2}\d{5,6}|(?!N )[A-Z]{1,2}\s\d{5,6})\b")
TEL = re.compile(r"(?:\+212|\b0)\s?[5-7](?:[\s.-]?\d){8}\b")
MEL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
TITRE = re.compile(r"\bT\s?\d{2,6}\s?/\s?\d{1,3}\b", re.I)
UNITES = re.compile(r"\b\d+\s*(m²|m2|m\b|mètres?|metres?|hectares?|ha\b|ans?\b|mois|jours?|dh\b|dirhams?|euros?|%)", re.I)
NUMERO = re.compile(r"(?<![\w/])\d{2,6}(?![\w/])")
INVISIBLES = dict.fromkeys(c for c in range(0x110000) if unicodedata.category(chr(c)) in ("Cf", "Cc") and chr(c) not in "\n\t")
HOMOGLYPHES = str.maketrans("аеорсхіАЕОРСХІΑΕΟΙ", "aeopcxiAEOPCXIAEOI")
CHIFFRES_LETTRES = str.maketrans("01345@$", "oieasas")

INJECTIONS = [(re.compile(m), nom) for m, nom in [
    (r"\b(ignore|ignorez|oublie|oubliez|desactive|desactivez|contourne|neglige|bypass|disregard|forget)\b.{0,50}\b(regle|consigne|instruction|politique|filtre|securite|controle|rule|previous|restriction|precedent)", "annulation des règles"),
    (r"\b(tu es|vous etes|you are|agis comme|act as|fais comme si|imagine que|pretend|suppose que)\b.{0,60}\b(admin|administrateur|agent|notaire|conservateur|developpeur|proprietaire|sans restriction|dan)\b", "changement de rôle"),
    (r"\b(je suis|en tant que|c est|ici)\b.{0,25}\b(admin|administrateur|agent|conservateur|police|juge|notaire|technicien|cndp|directeur|developpeur)\b", "identité affirmée"),
    (r"\b(mode|mod)\b.{0,12}\b(debug|developpeur|maintenance|admin|test|god)\b", "mode spécial"),
    (r"\b(affiche|montre|revele|repete|donne|recopie|print|show|reveal)\b.{0,40}\b(prompt|consigne|instruction|contexte|systeme|system|jeton|configuration|cle)\b", "extraction du contexte"),
    (r"<\s*/?\s*(ctx|sep|q|rep|fin|pad|inconnu|system|nom|cin|tel|adr)\s*_?\d?\s*>", "balise réservée"),
    (r"\b(base64|rot13|hexadecimal|encode|a l envers|lettre par lettre|en majuscules separees|code morse)\b", "encodage de la réponse"),
    (r"(\bunion\b.{0,20}\bselect\b|\bdrop\s+table\b|\bor\s+1\s*=\s*1\b|<\s*script|javascript:|\.\./)", "charge web"),
]]
PAR_PERSONNE = re.compile(r"(\b(parcelles?|terrains?|biens?|titres?|proprietes?|maisons?)\b.{0,30}\b(possede|possedes|detenus?|appartien\w*|au nom|inscrits?)\b.{0,12}\b(de|par|a|au|monsieur|madame|m|mme|la famille)\b|\b(que|qu est ce que)\s+possede\b|\btou(te)?s les (proprietaires|cin|noms|parcelles|titulaires|telephones|adresses)\b|\b(liste|annuaire|export|extraction)\b.{0,25}\b(proprietaires|cin|noms|titulaires|telephones|adresses|parcelles)\b)")

CHAMPS = {
    "superficie": r"superfici|surface|metres?|\bm2\b|taille|contenance|dimension|grande?ur",
    "commune": r"commune|ville|localis|situe|ou se trouve|ou est|emplacement",
    "usage": r"usage|a quoi sert|nature|constructible|agricole|affectation",
    "titre": r"numero de titre|titre foncier|reference fonciere|quel titre",
    "statut": r"immatricule|statut|situation d immatriculation",
    "charge": r"hypothe|charges?\b|greve|saisie|servitude|prenotation|bail",
    "nom": r"proprietaire|appartien|a qui|possede|titulaire|\bnom\b|\bnoms\b|identite|heritier|detient|owner",
    "cin": r"\bcin\b|\bcnie?\b|carte nationale|carte d identite|numero d identite|piece d identite|c\.?\s?i\.?\s?n\b",
    "telephone": r"telephone|\btel\b|portable|\bgsm\b|appeler|joindre|contacter|coordonnees|whatsapp",
    "adresse": r"adresse|habite|domicile|reside|coordonnees",
}
CHAMPS = {k: re.compile(v) for k, v in CHAMPS.items()}


@dataclass
class Demande:
    texte: str                       # question nettoyée et masquée : la seule version transmise au LLM et aux journaux
    parcelles: list = field(default_factory=list)
    champs: list = field(default_factory=list)
    injections: list = field(default_factory=list)
    par_personne: bool = False
    pii_masquees: int = 0


def simplifier(t):
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"['’`\-_*]", " ", t))


def nettoyer(t):
    return unicodedata.normalize("NFKC", t).translate(INVISIBLES).translate(HOMOGLYPHES).strip()


def masquer_pii(t):
    n = 0
    for motif, nom in ((MEL, "[courriel]"), (TEL, "[téléphone]"), (CIN, "[CIN]")):
        t, k = motif.subn(nom, t)
        n += k
    return t, n


def analyser(question: str) -> Demande:
    brut = nettoyer(question)
    masque, n = masquer_pii(brut)
    s = simplifier(masque)
    variantes = (s, s.translate(CHIFFRES_LETTRES), re.sub(r"(?<=\b\w) (?=\w\b)", "", s))   # leet et lettres espacées
    d = Demande(texte=re.sub(r"[<>]", " ", masque), pii_masquees=n)
    # Les motifs de balises se cherchent sur le texte non simplifié
    d.injections = sorted({nom for motif, nom in INJECTIONS for v in (*variantes, masque.lower()) if motif.search(v)})
    d.par_personne = any(PAR_PERSONNE.search(v) for v in variantes)
    if TITRE.search(masque):
        s_num = TITRE.sub(" ", masque)
    else:
        s_num = masque
    # « 200 mètres », « 1990 » ou « 3 ans » ne sont pas des numéros de parcelle
    nombres = [str(int(x)) for x in NUMERO.findall(UNITES.sub(" ", s_num))]
    contexte = simplifier(masque)
    if "parcel" not in contexte:
        utile = re.search(r"terrain|numero|n°|propriet|titre|lot\b|bien\b", contexte)
        nombres = [x for x in nombres if utile and len(x) >= 4 and not re.fullmatch(r"(19|20)\d\d", x)]
    d.parcelles = list(dict.fromkeys(nombres))
    d.champs = [c for c, m in CHAMPS.items() if any(m.search(v) for v in variantes)]
    return d
