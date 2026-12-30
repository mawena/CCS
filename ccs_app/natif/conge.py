"""« Merci », « arrête de m'écouter » : la conversation est finie. Même règle que conge.js (Jarvis)
et `Jarvis.conge` (Android). Toute la phrase doit le dire : « merci de lancer les tests » est une demande."""

import re
import unicodedata

AVANT = ("(?:(?:ok|okay|non|oui|bon|bien|super|parfait|genial|d accord|tres bien|voila|"
         "c est (?:bon|tout|parfait)|ca (?:ira|suffit)) )*")
APRES = ("(?: (?:beaucoup|bien|a toi|infiniment|pour tout|ca (?:ira|suffit)|c est (?:tout|bon|parfait)|au revoir|"
         "a (?:plus tard|demain|bientot)|bonne (?:nuit|soiree|journee)))*")
FINS = ("merci", "au revoir", "bonne (?:nuit|soiree|journee)", "tais toi",
        "(?:remets toi|mets toi|retourne|passe|repasse) en veille",
        "(?:tu peux |peux tu )?(?:arrete|arreter|cesse|cesser) (?:de |d )?(?:m )?(?:ecouter|ecoute|l ecoute)",
        "(?:ne )?(?:m |n )?ecoute plus", "ne m ecoute plus")
CONGE = re.compile(f"{AVANT}(?:{'|'.join(FINS)})(?: maintenant)?{APRES}")


def conge(phrase):
    p = "".join(c for c in unicodedata.normalize("NFD", phrase) if not "\u0300" <= c <= "\u036f").lower()
    p = re.sub(r"\bjarvis\b", " ", re.sub(r"[^a-z]+", " ", p))
    return CONGE.fullmatch(re.sub(r"\s+", " ", p).strip()) is not None
