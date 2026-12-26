"""Comptabilité, suite : les dépenses de l'entreprise (tapées par Ethan), les cotisations et l'impôt, et le vrai bénéfice.

Demande d'Ethan (2026-12-26) : « toutes mes dépenses et mon vrai bénéfice qui vient dans ma poche ».

- Dépense ponctuelle : compte à sa date. Dépense fixe (abonnement) : compte en entier le 1er de chaque mois, du mois de début
  au mois de fin compris. Les périodes s'additionnent donc sans rien compter deux fois.
- Cotisations et impôt : micro-entreprise, achat-revente, versement libératoire, sans ACRE (réponse d'Ethan). Ils se calculent
  sur le prix de vente, jamais sur le bénéfice. Pour le vrai bénéfice, ils portent sur les mêmes ventes que le bénéfice (prix
  d'achat connu) : ventes − achats − cotisations et impôt − dépenses.
"""
import re
import time

from . import db

# Taux en % des ventes, relevés le 2026-12-26 (service-public, economie.gouv.fr, Urssaf ; inchangés au 1er janvier 2027)
COTISATIONS = {"sociales": 12.3, "formation": 0.1, "chambre": 0.015}
IMPOT = 1.0                  # versement libératoire de l'impôt sur le revenu
TAUX = round(sum(COTISATIONS.values()) + IMPOT, 3)

CATEGORIES = {
    1: {"scalency": "Abonnement Scalency", "claude": "Abonnement Claude", "site": "Site en ligne (Railway)", "autre": "Autre"},
    0: {"emails": "Emails", "telephone": "Numéros de téléphone", "api": "API", "emballages": "Emballages", "boost": "Boosts Vinted", "autre": "Autre"},
}


def _jours(de: float, a: float | None) -> tuple:
    """Premier et dernier jour (« AAAA-MM-JJ ») d'une période dont les bornes sont à minuit chez Ethan : viser midi donne le
    bon jour quel que soit son fuseau. Sans fin : jusqu'à aujourd'hui."""
    def jour(t):
        return time.strftime("%Y-%m-%d", time.gmtime(t))
    return jour(de + 43200), jour(a - 43200) if a is not None else jour(time.time() + 7200)


def _mois(du: str, au: str) -> list:
    """Les mois dont le 1er tombe entre deux jours compris."""
    an, m = int(du[:4]), int(du[5:7])
    res = []
    while f"{an}-{m:02d}-01" <= au:
        if f"{an}-{m:02d}-01" >= du:
            res.append(f"{an}-{m:02d}")
        an, m = (an + 1, 1) if m == 12 else (an, m + 1)
    return res


def total(de: float, a: float | None) -> dict:
    du, au = _jours(de, a)
    mois = _mois(du, au)
    liste, somme = [], {0: 0.0, 1: 0.0}
    for d in db.q("SELECT * FROM depenses ORDER BY debut DESC, id DESC"):
        if d["fixe"]:
            fois = len([m for m in mois if d["debut"][:7] <= m and (not d["fin"] or m <= d["fin"][:7])])
        else:
            fois = 1 if du <= d["debut"] <= au else 0
        compte = round(d["montant"] * fois, 2)
        somme[d["fixe"]] += compte
        liste.append({k: d[k] for k in ("id", "fixe", "categorie", "nom", "montant", "debut", "fin")} |
                     {"titre": d["nom"] or CATEGORIES[d["fixe"]].get(d["categorie"], "Autre"), "fois": fois, "compte": compte})
    return {"du": du, "au": au, "liste": liste, "fixes": round(somme[1], 2), "ponctuelles": round(somme[0], 2),
            "total": round(somme[0] + somme[1], 2), "mois": len(mois), "api_mesuree": _api_mesuree(du, au)}


def _api_mesuree(du: str, au: str) -> float:
    """Ce que Vinted Auto a lui-même dépensé en API (textes et photos) : montré pour aider Ethan, jamais compté tout seul."""
    usd = db.q1("SELECT COALESCE(SUM(usd), 0) AS s FROM couts WHERE jour >= ? AND jour <= ?", (du, au))["s"]
    return round(usd * float(db.reglage("eur_par_usd") or 0.92), 2)


def vrai_benefice(ventes: float, achats: float, encaisse: float, depenses: float) -> dict:
    """ventes / achats : seulement les ventes dont le prix d'achat est connu. encaisse : ce que Vinted a déjà versé."""
    cotisations = round(ventes * sum(COTISATIONS.values()) / 100, 2)
    impot = round(ventes * IMPOT / 100, 2)
    return {"ventes": round(ventes, 2), "achats": round(achats, 2), "taux": TAUX, "taux_cotisations": round(TAUX - IMPOT, 3), "taux_impot": IMPOT,
            "cotisations": cotisations, "impot": impot, "prelevements": round(cotisations + impot, 2), "depenses": depenses,
            "net": round(ventes - achats - cotisations - impot - depenses, 2),
            "encaisse": round(encaisse, 2), "a_payer": round(encaisse * TAUX / 100, 2)}


# ---------------------------------------------------------------- routes (réservées à Ethan, voir compta.ROUTES)

def r_enregistrer(h):
    """Ajoute une dépense, ou modifie celle dont l'id est donné."""
    d = h.corps_json()
    fixe = 1 if d.get("fixe") else 0
    categorie = str(d.get("categorie") or "")
    nom = " ".join(str(d.get("nom") or "").split())[:80]
    debut = str(d.get("debut") or "")
    if categorie not in CATEGORIES[fixe]:
        raise ValueError("Choisis le type de dépense.")
    if categorie == "autre" and not nom:
        raise ValueError("Écris ce que c'est, par exemple « Imprimante ».")
    try:
        montant = round(float(str(d.get("montant") or "").replace("€", "").replace(" ", "").replace("\u00a0", "").replace("\u202f", "").replace(",", ".")), 2)
    except ValueError:
        montant = 0
    if not 0 < montant < 100000:
        raise ValueError("Tape le montant, par exemple 19,90.")
    if fixe and re.fullmatch(r"\d{4}-\d{2}", debut):
        debut += "-01"
    try:
        time.strptime(debut, "%Y-%m-%d")
        if not re.fullmatch(r"20[2-9]\d-\d{2}-\d{2}", debut):
            raise ValueError
    except ValueError:
        raise ValueError("Choisis le mois." if fixe else "Choisis la date.")
    if fixe:
        debut = debut[:7] + "-01"
    if d.get("id"):
        ancienne = db.q1("SELECT * FROM depenses WHERE id = ? AND fixe = ?", (d["id"], fixe))
        if not ancienne:
            raise ValueError("Dépense introuvable : actualise la page.")
        if ancienne["fin"] and ancienne["fin"][:7] < debut[:7]:
            raise ValueError("Cette dépense s'est arrêtée avant ce mois-là.")
        db.ex("UPDATE depenses SET categorie = ?, nom = ?, montant = ?, debut = ? WHERE id = ?", (categorie, nom, montant, debut, d["id"]))
    else:
        db.ex("INSERT INTO depenses(fixe, categorie, nom, montant, debut, quand) VALUES (?, ?, ?, ?, ?, ?)",
              (fixe, categorie, nom, montant, debut, time.time()))
    h.json({"ok": True})


def r_action(h):
    """supprimer, arreter (abonnement résilié : « mois » est le dernier compté) ou reprendre."""
    d = h.corps_json()
    x = db.q1("SELECT * FROM depenses WHERE id = ?", (d.get("id"),))
    if not x:
        raise ValueError("Dépense introuvable : actualise la page.")
    if d.get("quoi") == "supprimer":
        db.ex("DELETE FROM depenses WHERE id = ?", (x["id"],))
    elif d.get("quoi") == "arreter" and x["fixe"]:
        mois = str(d.get("mois") or "")
        if not re.fullmatch(r"20[2-9]\d-(0[1-9]|1[0-2])", mois):
            raise ValueError("Mois illisible.")
        db.ex("UPDATE depenses SET fin = ? WHERE id = ?", (max(mois, x["debut"][:7]) + "-01", x["id"]))
    elif d.get("quoi") == "reprendre" and x["fixe"]:
        db.ex("UPDATE depenses SET fin = '' WHERE id = ?", (x["id"],))
    else:
        raise ValueError("Action inconnue.")
    h.json({"ok": True})
