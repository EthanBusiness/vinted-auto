"""Quel PC fait quoi quand l'extension est sur plusieurs Chrome (le portable d'Ethan et son mini PC).

- Chaque Chrome a un numéro, créé par la page du site et donné à l'extension (3.13), envoyé dans l'en-tête X-Vinted-Pc.
- Un PC peut être choisi pour les tâches automatiques (page Extension). Les autres ne les font que s'il ne répond plus.
- Une fiche lancée depuis un PC s'ouvre sur ce PC. S'il s'éteint, le PC des tâches automatiques prend la suite.
- Les photos d'avis restent toujours sur le PC où elles sont demandées : l'onglet s'ouvre devant, et un puzzle est possible.
Sans PC choisi, ou avec une extension plus ancienne : comme avant, le premier Chrome qui passe prend le travail."""

import json
import re
import threading
import time

from . import db

ABSENT = 120             # une extension passe toutes les 30 s : 2 minutes sans nouvelles, son Chrome est fermé
RELAIS = 600             # PC des tâches automatiques muet depuis 10 minutes : un autre Chrome prend le relais
DEMARRAGE = time.time()  # le site vient de redémarrer : on laisse à chacun le temps de repasser
VUS = {}                 # numéro du PC -> dernier passage de son extension
_verrou = threading.Lock()


def propre(pc) -> str:
    return re.sub(r"[^a-z0-9]", "", str(pc or "").lower())[:40]


def _choisi() -> dict:
    return json.loads(db.reglage("pc_auto") or "{}")


def passage(pc: str):
    """L'extension de ce PC vient de demander du travail."""
    if not pc:
        return
    now = time.time()
    with _verrou:
        VUS[pc] = now
        c = _choisi()
        if c.get("pc") == pc and now - (c.get("vu") or 0) > 300:       # gardé pour l'affichage, même après un redémarrage
            db.set_reglage("pc_auto", json.dumps(dict(c, vu=now)))


def present(pc: str, delai: float = ABSENT) -> bool:
    return bool(pc) and time.time() - VUS.get(pc, DEMARRAGE) < delai


def auto(pc: str) -> bool:
    """Vrai si ce PC peut prendre une tâche automatique (ou une tâche lancée d'un appareil sans extension)."""
    c = _choisi().get("pc")
    return not c or c == pc or not present(c, RELAIS)


def fiche_pour(lance_par: str, pc: str) -> bool:
    if lance_par and (lance_par == pc or present(lance_par)):
        return lance_par == pc
    return auto(pc)


def avis_pour(lance_par: str, pc: str) -> bool:
    return lance_par == pc if lance_par else auto(pc)


def choisir(pc: str, oui: bool):
    if not pc:
        raise ValueError("Installe d'abord l'extension 3.13 dans ce Chrome, puis recharge la page.")
    with _verrou:
        if oui:
            db.set_reglage("pc_auto", json.dumps({"pc": pc, "vu": VUS.get(pc, 0)}))
        elif _choisi().get("pc") == pc:
            db.set_reglage("pc_auto", "{}")


def etat(pc: str) -> dict:
    c = _choisi()
    vu = max(c.get("vu") or 0, VUS.get(c.get("pc"), 0))
    return {"choisi": bool(c.get("pc")), "ici": bool(c.get("pc")) and c["pc"] == pc,
            "vu_il_y_a": int(time.time() - vu) if vu else None}
