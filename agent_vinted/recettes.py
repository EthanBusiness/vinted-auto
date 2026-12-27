"""Les actions fixes, sans IA. Une action = une suite d'étapes écrite ici.

Les boutons sont reconnus à leur texte, jamais à leur position : Vinted peut les déplacer. S'il change leur texte, l'action
s'arrête sans rien cliquer d'autre, garde une capture et dit ce qu'elle a vu. Il suffit alors de corriger les motifs ci-dessous.
"""
import re

from . import garde
from .navigateur import ErreurPage

# Textes comparés après garde.simple() : minuscules, sans accents.
OBTENIR = re.compile(r"^(obtenir|generer|creer|demander|recevoir) (le |l'|ton |mon |un )?(bordereau|etiquette)( d'(envoi|expedition))?$")
TELECHARGER = re.compile(r"^(telecharger|imprimer|voir|afficher|consulter) (le |l'|ton |mon )?(bordereau|etiquette)\b")
PRET = re.compile(r"(bordereau|etiquette)[^.\n]{0,40} (est pret|est disponible|a ete (envoye|genere|cree))|"
                  r"(preparons|generons|creons) (le |ton |votre )?(bordereau|etiquette)")
SUITE = re.compile(r"^(confirmer|continuer|suivant|valider)$")
A_IMPRIMER = re.compile(r"\b(a imprimer|imprimable|imprimer)\b")
NUMERIQUE = re.compile(r"\b(numerique|sans imprimante|qr code)\b")
ANNULEE = re.compile(r"\b(commande|vente|transaction) (a ete )?annulee\b")
CONNEXION = re.compile(r"^(se connecter|s'inscrire \| se connecter|connexion)$")
MANQUES = (
    (re.compile(r"(activ\w+|configur\w+|creer|cree|ouvrir|ouvre) (d'abord )?(ton |votre |le |un |mon )?porte-monnaie"),
     "Vinted demande d'activer le porte-monnaie de ce compte. Fais-le toi-même dans Brave, puis redonne l'ordre."),
    (re.compile(r"(verifi\w+|confirm\w+|ajout\w+|renseign\w+|saisi\w*) (d'abord )?(ton |votre |le |un |mon )?numero de (telephone|portable|mobile)"),
     "Vinted demande le numéro de téléphone de ce compte. Fais-le toi-même dans Brave, puis redonne l'ordre."),
    (re.compile(r"(ajout\w+|renseign\w+|complet\w+|saisi\w*|indiqu\w+) (d'abord )?(ton |votre |une |mon )?adresse"),
     "Vinted demande l'adresse d'expédition de ce compte. Remplis-la toi-même dans Brave, puis redonne l'ordre."),
)
ETAPES_MAX = 5


class Fin(Exception):
    """Fin normale d'une action : état pour le site (fait / deja / echec / bloque / incertain) et phrase pour Ethan."""

    def __init__(self, etat: str, message: str):
        super().__init__(message)
        self.etat, self.message = etat, message


def _trouver(nav, motif, genres=("bouton", "lien")) -> list:
    return [n for n, el in enumerate(nav.infos, 1)
            if el["genre"] in genres and any(motif.search(garde.simple(t)) for t in el["textes"])]


def _vus(nav) -> str:
    """Les boutons présents sur la page, pour corriger l'action si Vinted a changé ses textes."""
    noms = list(dict.fromkeys(el["texte"][:50] for el in nav.infos if el["genre"] == "bouton" and el["texte"]))
    return "Boutons vus : " + (", ".join(noms[:15]) or "aucun") + "."


def _manque(nav) -> str:
    """Le porte-monnaie, le téléphone ou l'adresse à compléter. Seulement dans une fenêtre, un titre ou un bouton : un acheteur
    peut écrire ces mots dans ses messages."""
    texte = garde.simple(nav.avis + "\n" + "\n".join(el["texte"] for el in nav.infos if el["genre"] in ("bouton", "lien")))
    return next((message for motif, message in MANQUES if motif.search(texte)), "")


def _manques(nav):
    if _manque(nav):
        raise Fin("bloque", _manque(nav))


def _deja(nav) -> bool:
    if NUMERIQUE.search(garde.simple(nav.fenetre)) or _trouver(nav, OBTENIR):      # le choix du type n'est pas encore fait
        return False
    return bool(_trouver(nav, TELECHARGER)) or bool(PRET.search(garde.simple(nav.avis)))


def _types(nav) -> list:
    """Les choix « bordereau à imprimer », quand Vinted propose aussi le numérique."""
    contexte = garde.simple(nav.fenetre or nav.avis)
    if not (NUMERIQUE.search(contexte) and A_IMPRIMER.search(contexte)):
        return []
    return [n for n in _trouver(nav, A_IMPRIMER, ("case", "bouton")) if not NUMERIQUE.search(garde.simple(nav.element(n)["texte"]))]


def _photo(nav) -> tuple:
    return nav.fenetre, [el["texte"] for el in nav.infos], nav.page.url


def ouvrir_vente(nav, ordre: dict, dire) -> int:
    """Ouvre la conversation de la vente et renvoie le numéro du bouton « Obtenir le bordereau »."""
    dire("J'ouvre la conversation de la vente")
    nav.aller(f"/inbox/{ordre['conversation']}")
    if "/inbox/" not in nav.page.url or _trouver(nav, CONNEXION):
        raise Fin("bloque", "Le compte n'est pas connecté dans Brave. Connecte-toi dans la fenêtre Brave, puis redonne l'ordre.")
    nav.attendre(lambda: _trouver(nav, OBTENIR) or _trouver(nav, TELECHARGER))
    page = garde.simple(nav.texte)
    if garde.simple(ordre["acheteur"]) not in page or not ordre["acheteur"]:
        raise Fin("echec", f"Je ne retrouve pas l'acheteur {ordre['acheteur']} dans cette conversation : je n'ai rien fait. {_vus(nav)}")
    if ANNULEE.search(garde.simple(nav.avis)):
        raise Fin("echec", "Cette vente est annulée : il n'y a pas de bordereau à demander.")
    boutons = _trouver(nav, OBTENIR)
    if len(boutons) == 1:
        return boutons[0]
    if _deja(nav):
        raise Fin("deja", "Le bordereau est déjà disponible dans la conversation.")
    _manques(nav)
    if boutons:
        raise Fin("echec", f"Je vois {len(boutons)} boutons « Obtenir le bordereau » : je n'ai pas cliqué au hasard.")
    raise Fin("echec", f"Je ne trouve pas le bouton « Obtenir le bordereau » : je n'ai rien fait. {_vus(nav)}")


def verifier(nav, ordre, dire):
    """Regarde sans rien demander."""
    n = ouvrir_vente(nav, ordre, dire)
    raise Fin("fait", f"La bonne conversation est ouverte et je vois le bouton « {nav.element(n)['texte'][:80]} ». Je n'ai rien demandé.")


def bordereau(nav, ordre, dire):
    """Conversation → « Obtenir le bordereau d'envoi » → type à imprimer si Vinted le propose → confirmer."""
    n = ouvrir_vente(nav, ordre, dire)
    dire("Je clique sur « Obtenir le bordereau »")
    nav.cliquer(n)
    choisi = False
    try:
        for _ in range(ETAPES_MAX):
            # On laisse à Vinted le temps d'afficher la suite, reconnue ou non
            nav.attendre(lambda: _deja(nav) or _manque(nav) or (_types(nav) and not choisi) or _trouver(nav, SUITE))
            if _deja(nav):
                raise Fin("fait", "Le bordereau est demandé : Vinted l'affiche dans la conversation.")
            _manques(nav)
            contexte = garde.simple(nav.fenetre or nav.avis)
            types = _types(nav)
            if types and not choisi:
                if len(types) != 1:
                    raise Fin("incertain", f"Je ne reconnais pas le choix « à imprimer » : termine dans Brave. {_vus(nav)}")
                dire("Je choisis le bordereau à imprimer")
                nav.cliquer(types[0])
                choisi = True
                continue
            suite = _trouver(nav, SUITE) or (_trouver(nav, OBTENIR) if nav.fenetre else [])
            if len(suite) != 1 or not re.search(r"bordereau|etiquette", contexte):
                raise Fin("incertain", f"Vinted affiche une étape que je ne connais pas : je me suis arrêté. Termine dans Brave. {_vus(nav)}")
            dire(f"Je clique sur « {nav.element(suite[0])['texte'][:60]} »")
            avant = _photo(nav)
            nav.cliquer(suite[0])
            nav.attendre(lambda: _photo(nav) != avant)       # jamais deux clics sur la même étape
            if _photo(nav) == avant:
                raise Fin("incertain", f"Vinted ne passe pas à la suite après mon clic. Regarde dans Brave. {_vus(nav)}")
        raise Fin("incertain", f"Trop d'étapes : je me suis arrêté. Regarde la conversation dans Brave. {_vus(nav)}")
    except ErreurPage as e:       # le premier clic est parti : on ne sait plus si Vinted l'a pris
        raise Fin("incertain", f"{e} Regarde la conversation dans Brave avant de recommencer.")


ACTIONS = {"verifier": verifier, "bordereau": bordereau}
