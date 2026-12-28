"""Onglet « Test agent » (Ethan seul) : le site donne un ordre, le logiciel Agent Vinted du PC l'exécute dans Brave.

- Liaison : Ethan crée une clé (valable 10 minutes, une seule fois) et la colle dans le logiciel, qui reçoit alors son propre
  jeton. Ce jeton n'ouvre que /api/agent/pc/ : ni le site, ni les clés. Seule son empreinte est gardée ici.
- Un ordre est donné une seule fois au PC. S'il n'est pas pris en 10 minutes, il est abandonné : rien ne part des heures après.
  Si le PC se tait pendant l'exécution, l'ordre devient « incertain » et n'est jamais relancé tout seul.
- Le site ne parle pas à Vinted : il lit la vente dans Scalency (numéro de la conversation) et l'envoie au PC.
"""
import hashlib
import hmac
import json
import re
import secrets
import threading
import time

from . import compta, config, db, recherche, scalency

DUREE_CLE, DUREE_ATTENTE, SILENCE_MAX, PC_VU = 600, 600, 300, 20
TYPES = {"verifier": "Vérification sans rien demander", "bordereau": "Demande du bordereau d'envoi"}
FINS = ("fait", "deja", "echec", "bloque", "incertain", "abandonne")
_verrou = threading.Lock()
_essais = []        # heures des mauvaises clés, tous appareils confondus
PC = {"vu": 0.0, "compte": "", "pret": False, "raison": "", "version": ""}


def _empreinte(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _menage():
    t = time.time()
    db.ex("UPDATE agent_ordres SET etat = 'abandonne', message = ?, maj = ? WHERE etat = 'attente' AND cree < ?",
          ("Le PC n'a pas répondu en 10 minutes : rien n'a été fait.", t, t - DUREE_ATTENTE))
    db.ex("UPDATE agent_ordres SET etat = 'incertain', message = ?, maj = ? WHERE etat = 'en_cours' AND maj < ?",
          ("Le PC s'est tu pendant l'action. Regarde la conversation sur Vinted avant de recommencer.", t, t - SILENCE_MAX))


# ---------------------------------------------------------------- côté Ethan

def ventes_sans_bordereau(compte: str) -> list | None:
    """Ventes de ce compte dont Scalency n'a pas encore le bordereau. None si les ventes sont à lire."""
    c = db.q1("SELECT valeur FROM cache WHERE cle = 'compta_ventes'")
    if not c:
        return None
    vues = {}
    for u in json.loads(c["valeur"])["unites"]:
        if u.get("commande") and u["compte"].lower() == compte.lower() and u.get("a_preparer") and not u.get("bordereau") \
                and u["famille"] == "en_cours":
            v = vues.setdefault(u["commande"], {k: u.get(k) or "" for k in ("commande", "titre", "photo", "acheteur", "limite", "transporteur")})
            v["articles"] = v.get("articles", 0) + 1
    return sorted(vues.values(), key=lambda v: v["limite"] or "9")


def r_agent(h):
    _menage()
    c = db.q1("SELECT quand FROM cache WHERE cle = 'compta_ventes'")
    if config.get("SCALENCY_API_KEY") and (not c or time.time() - c["quand"] > compta.FRAICHEUR) and not compta.ETAT["erreur"]:
        compta.lancer_rafraichir()
    compte = PC["compte"] or db.reglage("agent_compte")
    h.json({"lie": bool(db.reglage("agent_jeton")), "en_ligne": time.time() - PC["vu"] < PC_VU, "pc": dict(PC), "compte": compte,
            "ventes": ventes_sans_bordereau(compte) if compte else [], "lecture": compta.ETAT["en_cours"], "erreur": compta.ETAT["erreur"],
            "ordres": db.q("SELECT * FROM agent_ordres ORDER BY id DESC LIMIT 15")})


def r_cle(h):
    """Nouvelle clé de liaison. L'ancien PC est coupé seulement quand la clé est utilisée."""
    code = secrets.token_urlsafe(18)
    db.set_reglage("agent_cle", json.dumps({"empreinte": _empreinte(code), "fin": time.time() + DUREE_CLE}))
    h.json({"cle": f"{h.adresse_site()}#{code}"})


def r_delier(h):
    for k in ("agent_jeton", "agent_cle"):
        db.set_reglage(k, "")
    PC.update(vu=0.0, compte="", pret=False, raison="", version="")
    h.json({"ok": True})


def verifier_pc():
    if time.time() - PC["vu"] > PC_VU:
        raise ValueError("Ton PC n'est pas connecté : ouvre le logiciel Agent Vinted.")
    if not PC["pret"]:
        raise ValueError(PC["raison"] or "Le logiciel du PC n'est pas prêt.")


def donner(type_: str, commande: str, titre: str = "", acheteur: str = "", conversation: str = "") -> int:
    """Met un ordre en attente pour le PC. Un seul à la fois."""
    _menage()
    with _verrou:
        if db.q1("SELECT 1 FROM agent_ordres WHERE etat IN ('attente', 'en_cours')"):
            raise ValueError("Un ordre est déjà en cours : attends qu'il finisse.")
        t = time.time()
        return db.ex("INSERT INTO agent_ordres(type, commande, compte, titre, acheteur, conversation, etat, message, cree, maj) "
                     "VALUES (?, ?, ?, ?, ?, ?, 'attente', 'Envoyé au PC…', ?, ?)",
                     (type_, commande, PC["compte"], titre, acheteur, conversation, t, t))


def r_ordre(h):
    d = h.corps_json()
    type_, commande = d.get("type"), str(d.get("commande") or "")
    if type_ not in TYPES:
        raise ValueError("Commande inconnue.")
    verifier_pc()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", commande):
        raise ValueError("Vente introuvable : actualise la page.")
    o = scalency.appel("GET", f"/orders/{commande}")       # relue maintenant : elle a pu être annulée entre-temps
    if (o.get("account") or "").lower() != PC["compte"].lower():
        raise ValueError(f"Cette vente n'est pas sur le compte {PC['compte']}.")
    if compta.famille(o) != "en_cours":
        raise ValueError("Cette vente n'est plus en cours (annulée, suspendue ou terminée).")
    if type_ == "bordereau" and o.get("has_label"):
        raise ValueError("Le bordereau est déjà là : il est dans l'onglet Envoi.")
    conversation = str(o.get("conversation_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,60}", conversation):
        raise ValueError("Scalency ne donne pas la conversation de cette vente.")
    id_ = donner(type_, commande, o.get("title") or "", o.get("buyer_login") or "", conversation)
    h.json({"ok": True, "id": id_})


def r_annuler(h, id_):
    """Possible seulement tant que le PC n'a pas commencé."""
    with _verrou:
        o = db.q1("SELECT etat FROM agent_ordres WHERE id = ?", (id_,))
        if not o or o["etat"] != "attente":
            raise ValueError("Trop tard : le PC a déjà commencé. Clique sur Arrêter dans le logiciel.")
        db.ex("UPDATE agent_ordres SET etat = 'abandonne', message = 'Annulé avant le départ.', maj = ? WHERE id = ?", (time.time(), id_))
    h.json({"ok": True})


# ---------------------------------------------------------------- côté PC

def pc(h, chemin: str):
    """Routes du logiciel (/api/agent/pc/…), protégées par son jeton et non par la connexion au site."""
    d = h.corps_json()
    if chemin == "/api/agent/pc/lier":
        return _lier(h, str(d.get("cle") or ""))
    recu = (h.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    attendu = db.reglage("agent_jeton")
    if not attendu or not recu or not hmac.compare_digest(_empreinte(recu), attendu):
        return h.json({"erreur": "Ce logiciel n'est plus relié au site : crée une nouvelle clé."}, 401)
    if chemin == "/api/agent/pc/attendre":
        return _attendre(h, d)
    if chemin == "/api/agent/pc/etat":
        return _etat(h, d)
    if chemin == "/api/agent/pc/recherche":
        return h.json(recherche.recevoir(d))
    h.json({"erreur": "Adresse inconnue."}, 404)


def _lier(h, code: str):
    with _verrou:
        t = time.time()
        _essais[:] = [x for x in _essais if t - x < 900]
        if len(_essais) >= 10:
            return h.json({"erreur": "Trop d'essais : attends 15 minutes."}, 429)
        c = json.loads(db.reglage("agent_cle") or "{}")
        if not c or t > c["fin"] or not hmac.compare_digest(_empreinte(code), c["empreinte"]):
            _essais.append(t)
            return h.json({"erreur": "Clé incorrecte ou expirée : crée-en une nouvelle sur le site."}, 403)
        jeton = secrets.token_urlsafe(32)
        db.set_reglage("agent_cle", "")
        db.set_reglage("agent_jeton", _empreinte(jeton))
    h.json({"jeton": jeton})


def _attendre(h, d):
    PC.update(vu=time.time(), compte=str(d.get("compte") or "")[:60], pret=d.get("pret") is True,
              raison=str(d.get("raison") or "")[:300], version=str(d.get("version") or "")[:20])
    if PC["compte"] and PC["compte"] != db.reglage("agent_compte"):
        db.set_reglage("agent_compte", PC["compte"])
    _menage()
    ordre = None
    if PC["pret"]:
        with _verrou:
            ordre = db.q1("SELECT id, type, commande, compte, titre, acheteur, conversation FROM agent_ordres WHERE etat = 'attente' ORDER BY id")
            if ordre and ordre["compte"].lower() != PC["compte"].lower():
                db.ex("UPDATE agent_ordres SET etat = 'abandonne', message = 'Le compte du logiciel a changé.', maj = ? WHERE id = ?", (time.time(), ordre["id"]))
                ordre = None
            if ordre:
                db.ex("UPDATE agent_ordres SET etat = 'en_cours', message = 'Reçu par le PC', maj = ? WHERE id = ?", (time.time(), ordre["id"]))
    h.json({"ordre": ordre})


def _etat(h, d):
    etat = d.get("etat")
    if etat not in FINS + ("en_cours",):
        raise ValueError("État inconnu.")
    PC["vu"] = time.time()
    # Un ordre fini ne change plus, sauf « incertain » si le PC finit par donner le vrai résultat.
    db.ex("UPDATE agent_ordres SET etat = ?, message = ?, maj = ? WHERE id = ? AND (etat = 'en_cours' OR (etat = 'incertain' AND ? != 'en_cours'))",
          (etat, str(d.get("message") or "")[:600], time.time(), int(d.get("id") or 0), etat))
    h.json({"ok": True})


PATRON = ("admin",)
ROUTES = [
    ("GET", r"/api/agent", r_agent, PATRON),
    ("POST", r"/api/agent/cle", r_cle, PATRON),
    ("POST", r"/api/agent/delier", r_delier, PATRON),
    ("POST", r"/api/agent/ordre", r_ordre, PATRON),
    ("POST", r"/api/agent/ordre/(\d+)/annuler", r_annuler, PATRON),
]
