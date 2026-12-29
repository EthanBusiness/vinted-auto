"""La vraie date limite d'une vente à envoyer, et l'ordre de priorité des colis (règles d'Ethan, 2026-12-29).

Le champ « deadline » de Scalency ne suffit pas : 12 h avant cette date, Scalency clique « J'ai expédié », Vinted laisse alors
4 jours de semaine pour déposer le colis, et « deadline » garde parfois l'ancienne date pendant des jours.

- Cas 1 « Dernière étape »  : « J'ai expédié » est fait → 4 jours de semaine après ce clic.
- Cas 2 « Estimée »         : pas encore cliqué → le clic se fera à deadline − 12 h, donc 4 jours de semaine après.
- Cas 3 « À vérifier »      : pas de clic connu et deadline passée → on ne sait pas : en tout premier, jamais écartée.
Scalency annule la vente 60 minutes avant la limite.

Les étapes (flow.steps) ne sont pas dans l'API publique (GET /orders) : elles viennent de la page Commandes du site.
Si Scalency refuse cette lecture, on garde les dernières étapes connues et la page Envoi le dit. Sans étapes (« etapes » = None) :
- une date limite repoussée d'autre chose que 3 ou 5 jours de semaine est la limite de dépôt posée par Vinted après le clic
  (vérifié sur les 4 ventes de ce genre parmi 180 lues le 2026-12-29) ;
- les ventes « à vérifier » sont classées entre elles par limite probable, comme si le clic avait été fait à l'heure."""
import json
import time
from calendar import timegm
from datetime import datetime, timedelta, timezone

from . import db, scalency

A_ENVOYER = ("payment_received", "label_sent", "label_ordering", "label_failed")
JOURS_DEPOT = 4
AVANT_CLIC = 12 * 3600
AVANT_ANNULATION = 3600
URGENT = 48 * 3600
# Vente « à vérifier » dont la limite estimée est passée depuis plus d'une semaine : toujours montrée, mais elle ne prend
# plus un article reçu à une vente qui peut encore être sauvée (Scalency garde des ventes mortes depuis des mois).
MORTE = 7 * 86400
ETAT = {"etapes_erreur": ""}


def ts(iso) -> float:
    try:
        return float(timegm(time.strptime((iso or "")[:19], "%Y-%m-%dT%H:%M:%S")))
    except (ValueError, TypeError):
        return 0.0


def iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def plus_jours_semaine(t: float, n: int = JOURS_DEPOT) -> float:
    """Même heure, n jours plus tard sans compter samedi et dimanche. Les jours fériés comptent (Vinted ne les saute pas)."""
    d = datetime.fromtimestamp(t, timezone.utc)
    while n:
        d += timedelta(days=1)
        n -= d.weekday() < 5
    return d.timestamp()


def date_de_depot(extension: dict | None, deadline: str) -> bool:
    """Vrai si « deadline » est déjà la limite de dépôt après « J'ai expédié », et non une prolongation acceptée par l'acheteur."""
    e = extension or {}
    avant, apres = ts(e.get("initial_deadline")), ts(e.get("new_deadline"))
    return bool(avant and apres) and abs(apres - ts(deadline)) < 600 and \
        all(abs(plus_jours_semaine(avant, n) - apres) >= 600 for n in (3, 5))


def delai(u: dict, maintenant: float | None = None) -> dict:
    """{cas, limite_vraie, annulation, prolongee, urgent, morte} d'après la deadline (« limite ») et les étapes de la vente."""
    now = time.time() if maintenant is None else maintenant
    etapes = u.get("etapes") or []
    clics = [ts(e.get("at")) for e in etapes if e.get("key") == "shipped" and ts(e.get("at"))]
    prevue = ts(u.get("limite"))
    probable = plus_jours_semaine(prevue - AVANT_CLIC) if prevue else 0.0
    if clics:
        cas, vraie = 1, plus_jours_semaine(max(clics))
    elif u.get("etapes") is None and u.get("depot"):
        cas, vraie = 1, prevue
    elif prevue > now:
        cas, vraie = 2, probable
    else:
        cas, vraie = 3, 0.0
    annulation = vraie - AVANT_ANNULATION if vraie else 0.0
    return {
        "cas": cas, "limite_vraie": iso(vraie) if vraie else "", "annulation": iso(annulation) if vraie else "",
        "prolongee": bool(u.get("prolongee")) or any(e.get("key") == "ext_accepted" for e in etapes),
        "urgent": cas == 3 or annulation < now + URGENT,
        "probable": iso(probable) if cas == 3 and probable else "", "sans_etapes": u.get("etapes") is None,
        "morte": cas == 3 and bool(prevue) and probable < now - MORTE}


def priorite(d: dict, date_vente: str) -> tuple:
    """Clé de tri : à vérifier d'abord, puis l'annulation la plus proche, puis la vente la plus ancienne."""
    if d["cas"] == 3:
        return 0, d["probable"] if d["sans_etapes"] else "", date_vente or ""
    return 1, d["annulation"], date_vente or ""


# ---------------------------------------------------------------- lecture dans Scalency

def _pages(etat: str) -> dict:
    res, page = {}, 1
    while page <= 100:
        r = scalency.appel_site("GET", "/api/orders/table", params={"state": etat, "page": page})
        lues = r.get("orders")
        if not isinstance(lues, list):
            raise scalency.ErreurScalency("réponse inattendue de la page Commandes.")
        for o in lues:
            res[str(o.get("id"))] = [{"key": e.get("key"), "at": e.get("at")} for e in (o.get("flow") or {}).get("steps") or []]
        if not lues or page * int(r.get("per_page") or 50) >= int(r.get("total") or 0):
            return res
        page += 1
    raise scalency.ErreurScalency("trop de ventes en cours à lire.")


def lire_etapes() -> dict:
    """{commande: étapes} des ventes en cours. En cas de refus ou de panne : les dernières connues, et ETAT le dit."""
    c = db.q1("SELECT valeur FROM cache WHERE cle = 'envoi_etapes'")
    connues = json.loads(c["valeur"]) if c else {}
    try:
        lues = {**_pages("expired"), **_pages("active")}      # « expired » : deadline dépassée pour Scalency, parfois encore à déposer
    except (scalency.ErreurScalency, ValueError, TypeError, AttributeError) as e:
        ETAT["etapes_erreur"] = str(e) or "lecture impossible."
        return connues
    ETAT["etapes_erreur"] = ""
    db.cache_set("envoi_etapes", lues)
    return lues


RELECTURES = 10              # par passage
ENTRE_RELECTURES = 2 * 3600  # par vente


def relire(unites: list, patience: float = 60, pause: float = 5) -> int:
    """Cas 3 : demande à Scalency de relire ces ventes sur Vinted, puis attend un peu. Renvoie le nombre de demandes acceptées."""
    if ETAT["etapes_erreur"]:
        return 0             # sans les étapes, presque tout serait « à vérifier »
    now = time.time()
    deja = {x["commande"]: x["quand"] for x in db.q("SELECT * FROM envoi_relectures")}
    voulues = {}
    for u in unites:
        d = delai(u, now)
        if u["a_envoyer"] and d["cas"] == 3 and not d["morte"] and now - deja.get(u["commande"], 0) >= ENTRE_RELECTURES:
            voulues[u["commande"]] = u["date"]
    taches, faites = {}, 0
    for commande in sorted(voulues, key=voulues.get)[:RELECTURES]:
        db.ex("INSERT OR REPLACE INTO envoi_relectures(commande, quand) VALUES (?, ?)", (commande, time.time()))
        try:
            r = scalency.relire_commande(commande)
        except scalency.ErreurScalency as e:
            if e.http in (401, 403, 429):
                break
            continue
        faites += 1
        t = r.get("task") or r.get("task_id")
        t = t.get("id") if isinstance(t, dict) else t
        if t:
            taches[commande] = t
    fin = time.time() + patience
    while taches and time.time() < fin:
        time.sleep(pause)
        for commande, t in list(taches.items()):
            try:
                r = scalency.suivi_relecture(commande, t)
            except scalency.ErreurScalency:
                del taches[commande]
                continue
            t = r.get("task")
            if (r.get("status") or (t.get("status") if isinstance(t, dict) else "")) not in ("queued", "pending", "running", "claimed", "in_progress"):
                del taches[commande]
    return faites
