"""Mode chauffage : un compte Vinted tout neuf ne reçoit que quelques annonces par jour (5 par défaut).

Les annonces publiées sur un compte en chauffage passent au statut « programmee » : elles attendent ICI, dans la base,
et partent vers Scalency dans l'ordre, jusqu'à la limite du jour ; le reste part les jours suivants.

Ce qui compte dans la limite du jour (table « envois ») : ce qui a été envoyé à Scalency aujourd'hui, ce qui est passé en
ligne aujourd'hui, et ce qui attend encore chez Scalency depuis un autre jour (sinon un navigateur resté fermé deux jours
ferait partir 10 annonces d'un coup à sa réouverture).

Fin du chauffage :
- durée écoulée : les nouvelles annonces partent normalement, celles qui attendaient continuent au même rythme ;
- arrêt à la main : tout ce qui attendait part normalement (écart habituel entre deux annonces).
"""
import time

from . import db, scalency

PAR_JOUR, JOURS = 5, 7            # valeurs proposées
HEURE_DEBUT = 8                   # les départs du jour commencent à 8 h (heure de Paris), pas à minuit pile
ANNULABLES = ("", "queued", "waiting", "planned", "scheduled")   # demandes Scalency pas encore commencées


def debut_jour(t: float) -> float:
    return time.mktime(time.localtime(t)[:3] + (0, 0, 0, 0, 0, -1))


def jour_plus(t: float, n: int) -> float:
    """Minuit, n jours après le jour de t (juste aussi aux changements d'heure)."""
    a, m, j = time.localtime(t)[:3]
    return time.mktime((a, m, j + n, 0, 0, 0, 0, 0, -1))


def _compte(compte_id):
    return db.q1("SELECT * FROM comptes WHERE id = ?", (compte_id,))


# ---------------------------------------------------------------- état d'un compte

def fin(c: dict) -> float:
    """Heure de fin du chauffage (0 = jusqu'à l'arrêt à la main)."""
    return jour_plus(c["chauffage_debut"], c["chauffage_jours"]) if c.get("chauffage_jours") else 0


def actif(c: dict) -> bool:
    return bool(c) and bool(c.get("chauffage")) and (not fin(c) or time.time() < fin(c))


def par_jour(c: dict) -> int:
    return max(1, int(c.get("chauffage_par_jour") or PAR_JOUR))


def nb_attente(compte_id) -> int:
    return db.q1("SELECT COUNT(*) AS n FROM annonces WHERE compte_id = ? AND statut = 'programmee'", (compte_id,))["n"]


def utilises(c: dict) -> int:
    """Places déjà prises aujourd'hui. Durée écoulée : seules les annonces sorties de l'attente comptent."""
    jour = debut_jour(time.time())
    return db.q1("SELECT COUNT(*) AS n FROM envois e WHERE e.compte_id = ? AND (e.quand >= ? OR e.publie_le >= ? "
                 "OR EXISTS (SELECT 1 FROM annonces a WHERE a.id = e.annonce_id AND a.job_id = e.job_id AND a.statut = 'en_file'))"
                 + ("" if actif(c) else " AND e.attente = 1"), (c["id"], jour, jour))["n"]


def places(c: dict) -> int:
    return max(0, par_jour(c) - utilises(c))


def etat(c: dict) -> dict:
    attente = nb_attente(c["id"])
    r = {"actif": actif(c), "attente": attente, "par_jour": par_jour(c), "jours": c.get("chauffage_jours") or 0}
    if c.get("chauffage"):
        jour = 1 + round((debut_jour(time.time()) - debut_jour(c["chauffage_debut"])) / 86400)
        r.update(utilises=utilises(c), jour=jour, fin=fin(c))
    return r


def depart_prevu(a: dict) -> dict:
    """Place dans l'attente et jour de départ prévu (minuit de ce jour), pour l'afficher sur l'annonce."""
    c = _compte(a["compte_id"])
    rang = db.q1("SELECT COUNT(*) AS n FROM annonces WHERE compte_id = ? AND statut = 'programmee' AND "
                 "(programmee_le < ? OR (programmee_le = ? AND id < ?))",
                 (a["compte_id"], a["programmee_le"], a["programmee_le"], a["id"]))["n"]
    r = {"rang": rang + 1, "par_jour": par_jour(c or {}), "jour": 0}
    if c and c.get("chauffage"):
        libres = places(c)
        r["jour"] = jour_plus(time.time(), 0 if rang < libres else 1 + (rang - libres) // par_jour(c))
    return r


# ---------------------------------------------------------------- registre des envois

def noter_envoi(a: dict, attente: bool) -> int:
    """Une ligne AVANT l'appel à Scalency : si le site s'arrête en plein envoi, la place reste comptée."""
    db.ex("DELETE FROM envois WHERE annonce_id = ? AND job_id IS NULL", (a["id"],))
    return db.ex("INSERT INTO envois(annonce_id, compte_id, quand, attente) VALUES (?, ?, ?, ?)",
                 (a["id"], a["compte_id"], time.time(), 1 if attente else 0))


def confirmer_envoi(envoi_id: int, job_id):
    db.ex("UPDATE envois SET job_id = ? WHERE id = ?", (job_id, envoi_id))


def oublier_envoi(envoi_id: int):
    db.ex("DELETE FROM envois WHERE id = ?", (envoi_id,))


def rendre_place(job_id):
    """Demande annulée avant de partir : sa place redevient libre."""
    if job_id:
        db.ex("DELETE FROM envois WHERE job_id = ? AND publie_le = 0", (job_id,))


def noter_publication(job_id):
    db.ex("UPDATE envois SET publie_le = ? WHERE job_id = ? AND publie_le = 0", (time.time(), job_id))


def demande_deja_partie(a: dict, sku: str):
    """Après une coupure en plein envoi : la demande que Scalency avait quand même reçue (sinon None)."""
    for j in scalency.demandes_actives(a["compte_id"]):
        if (j.get("refs") or {}).get("sku") == sku and j.get("type", "publish") == "publish" \
                and not db.q1("SELECT id FROM annonces WHERE job_id = ? AND id != ?", (j.get("id"), a["id"])):
            return j
    return None


# ---------------------------------------------------------------- file d'attente

def mettre_en_attente(a: dict, forcer: bool = False) -> bool:
    """L'annonce attend son tour. Faux si elle a changé d'étape entre-temps (autre clic au même moment)."""
    with db._verrou_ecriture:
        actuel = db.q1("SELECT statut FROM annonces WHERE id = ?", (a["id"],))
        if not actuel or actuel["statut"] != a["statut"]:
            return False
        db.maj("annonces", a["id"], statut="programmee", programmee_le=time.time(), forcer=1 if forcer else 0, erreur="")
        return True


def vider(compte_id=None, a_la_main: bool = False):
    """Fait partir les annonces en attente, dans l'ordre, dans la limite du jour. Appelé toutes les 90 s et après
    chaque « Publier ». À appeler avec atelier._verrou_pub déjà pris."""
    from . import atelier
    if not a_la_main and time.localtime().tm_hour < HEURE_DEBUT:
        return 0
    n = 0
    for (cid,) in [(r["compte_id"],) for r in db.q("SELECT DISTINCT compte_id FROM annonces WHERE statut = 'programmee'")]:
        if compte_id and cid != compte_id:
            continue
        cache = {}
        for r in db.q("SELECT id FROM annonces WHERE compte_id = ? AND statut = 'programmee' ORDER BY programmee_le, id", (cid,)):
            c = _compte(cid)            # relu à chaque fois : le chauffage peut être changé pendant les envois
            if not atelier.compte_publiable(c):
                break                   # compte en pause : les annonces attendent, rien n'est perdu
            if c["chauffage"] and places(c) <= 0:
                break
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (r["id"],))
            if not a or a["statut"] != "programmee":
                continue
            res = atelier.envoyer_annonce(a, cache, bool(a["forcer"]), attente=True)
            if res == "panne":
                break                   # Scalency ne répond pas : on réessaie au prochain passage
            n += res == "ok"
    # Durée écoulée et plus rien en attente : le mode s'éteint tout seul
    for c in db.q("SELECT * FROM comptes WHERE chauffage = 1"):
        if not actif(c) and not nb_attente(c["id"]):
            db.ex("UPDATE comptes SET chauffage = 0 WHERE id = ?", (c["id"],))
    return n


def rappeler_surplus(compte_id):
    """Chauffage activé alors que plus d'annonces que la limite attendent déjà chez Scalency : les dernières reviennent
    en attente ici, pour qu'elles ne partent pas toutes aujourd'hui. À appeler avec atelier._verrou_pub déjà pris."""
    c = _compte(compte_id)
    if not actif(c):
        return 0
    trop = utilises(c) - par_jour(c)
    n = 0
    for a in db.q("SELECT * FROM annonces WHERE compte_id = ? AND statut = 'en_file' AND job_id IS NOT NULL "
                  "ORDER BY envoyee_le DESC, id DESC", (compte_id,)):
        if n >= trop:
            break
        if (a["job_statut"] or "") not in ANNULABLES:
            continue
        try:
            scalency.annuler(a["job_id"])
        except scalency.ErreurScalency:
            continue                    # déjà en train de partir : on la laisse
        rendre_place(a["job_id"])
        db.maj("annonces", a["id"], statut="programmee", programmee_le=a["envoyee_le"] or time.time(), envoyee_le=0,
               job_id=None, job_statut="", job_info="")
        n += 1
    return n


# ---------------------------------------------------------------- réglage

def regler(ids: list, marche: bool, nb=PAR_JOUR, jours=JOURS):
    """Active (ou met à jour) / arrête le chauffage des comptes choisis."""
    from . import atelier
    comptes = [c for c in (_compte(i) for i in ids) if c]
    if not comptes:
        raise ValueError("Coche au moins un compte.")
    if marche:
        try:
            nb, jours = int(nb), int(jours or 0)
        except (TypeError, ValueError):
            raise ValueError("Mets des nombres entiers.")
        if not 1 <= nb <= 100:
            raise ValueError("Le nombre d'annonces par jour doit être entre 1 et 100.")
        if not 0 <= jours <= 365:
            raise ValueError("La durée doit être entre 0 et 365 jours (0 = jusqu'à ce que tu l'arrêtes).")
    for c in comptes:
        if marche:
            debut = c["chauffage_debut"] if actif(c) else time.time()      # déjà en cours : on garde le jour de départ
            db.ex("UPDATE comptes SET chauffage = 1, chauffage_debut = ?, chauffage_par_jour = ?, chauffage_jours = ? "
                  "WHERE id = ?", (debut, nb, jours, c["id"]))
        else:
            db.ex("UPDATE comptes SET chauffage = 0 WHERE id = ?", (c["id"],))
    atelier.lancer(appliquer, [c["id"] for c in comptes])


def chauffer_nouveaux(premiere_lecture: bool = False) -> int:
    """Après chaque lecture des comptes Scalency : un compte jamais vu passe tout seul en chauffage (5 par jour, 7 jours),
    à partir du jour où il est relié. Toute première lecture (logiciel neuf) : ce sont les comptes déjà en service."""
    from . import atelier
    if premiere_lecture:
        db.ex("UPDATE comptes SET chauffage_vu = 1")
        return 0
    n = 0
    for c in db.q("SELECT * FROM comptes WHERE chauffage_vu = 0"):
        if atelier.compte_mort(c):
            continue                    # pas encore relié à Scalency : ses 7 jours commenceront quand il le sera
        if not c["chauffage"]:          # (déjà mis en chauffage à la main : on garde ces réglages)
            db.ex("UPDATE comptes SET chauffage = 1, chauffage_debut = ?, chauffage_par_jour = ?, chauffage_jours = ? "
                  "WHERE id = ?", (time.time(), PAR_JOUR, JOURS, c["id"]))
            db.noter("chauffage", f"nouveau compte {c['login']} : {PAR_JOUR} par jour pendant {JOURS} jours", qui=("auto", 0))
            n += 1
        db.ex("UPDATE comptes SET chauffage_vu = 1 WHERE id = ?", (c["id"],))
    return n


def appliquer(ids: list):
    from . import atelier
    try:
        atelier.suivre_une_fois()       # état frais : ne pas rappeler une annonce déjà en ligne
    except scalency.ErreurScalency:
        pass
    with atelier._verrou_pub:
        for i in ids:
            rappeler_surplus(i)
            vider(i, a_la_main=True)


def r_chauffage(h):
    d = h.corps_json()
    regler([str(i) for i in d.get("comptes") or []], bool(d.get("actif")), d.get("par_jour", PAR_JOUR), d.get("jours", JOURS))
    h.json({"ok": True})
