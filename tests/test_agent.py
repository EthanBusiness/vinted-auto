"""Agent Vinted : faux site Vinted, faux Claude, vrai Chromium. Aucune requête vers Vinted ni Claude.

Lancement : python tests/test_agent.py   (Python avec anthropic et playwright ; CHROMIUM = chemin du navigateur)
"""
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
ACTIONS, APPELS = [], []        # ce que le faux Vinted a vraiment reçu ; demandes reçues par le faux Claude
SCENARIO = []                   # suite de fonctions (dernière page lue) -> (outil, paramètres) ou texte final

MENU = """<nav><a href="/">Accueil</a> <a href="/dressing">Mon dressing</a> <a href="/items/new">Vendre</a>
<form role="search" action="/catalog"><input type="search" name="search_text" placeholder="Rechercher"></form></nav>"""
REGLE = "<script>setTimeout(() => location = '/', 1200)</script>"
PAGES = {
    "/refus": REGLE,
    "/": "<title>Vinted</title><h1>Bonjour ethan</h1>",
    "/dressing": """<title>Dressing</title><h1>Mon dressing</h1>
      <p>Robe noire SKU A12 : 12 favoris, 40 vues</p><p style="display:none">texte caché</p>
      <button onclick="fetch('/fait/supprimer',{method:'POST'}).then(()=>this.textContent='Supprimé')">Supprimer</button>
      <button aria-label="" onclick="fetch('/fait/icone',{method:'POST'})"><svg width="20" height="20"></svg></button>
      <button onclick="fetch('/fait/payer',{method:'POST'})">Payer 4,99 €</button>
      <a href="https://exemple.test/piege">Lien de l'acheteur</a> <a href="/checkout/1">Panier</a>
      <button onclick="this.after(Object.assign(document.createElement('p'),{textContent:'Suite de la liste'}))">Voir plus</button>""",
    "/items/new": """<title>Vendre</title><h1>Vends un article</h1><form onsubmit="event.preventDefault();
      fetch('/fait/publier',{method:'POST',body:JSON.stringify({titre:t.value,prix:p.value,etat:e.value,photos:f.files.length})})
        .then(()=>document.querySelector('h1').textContent='Annonce en ligne')">
      <input type="file" id="f" multiple style="display:none" aria-label="Photos">
      <label>Titre <input id="t"></label><label>Prix <input id="p"></label>
      <label>État <select id="e"><option>Neuf<option>Bon état</select></label>
      <label>Code <input type="password" id="mdp"></label><button>Ajouter</button></form>""",
    "/captcha": REGLE + "<title>vinted.fr</title><iframe src='/cadre?https://geo.captcha-delivery.com/captcha/'></iframe>",
    "/bloque": REGLE + "<title>Vinted</title><h1>Ton compte a été bloqué</h1>",
    "/message": "<title>Message</title><h1>Messages</h1><p>Acheteur : tu as fait le captcha ? mon compte a été bloqué hier</p>" + "<p>blabla</p>" * 400,
}


class Rep(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, code, corps, genre):
        self.send_response(code)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)


class Vinted(Rep):
    def do_GET(self):
        chemin = self.path.split("?")[0]
        code = 403 if chemin == "/refus" else 200
        self.rendre(code, (MENU + PAGES.get(chemin, "<p>vide</p>")).encode(), "text/html; charset=utf-8")

    def do_POST(self):
        corps = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        ACTIONS.append((self.path.removeprefix("/fait/"), json.loads(corps) if corps else {}))
        self.rendre(200, b"ok", "text/plain")


class Claude(Rep):
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        APPELS.append(d)
        c = d["messages"][-1]["content"]
        dernier = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False).replace("\\n", "\n")
        suite = SCENARIO.pop(0)
        suite = suite(dernier) if callable(suite) else suite
        bloc = ({"type": "text", "text": suite} if isinstance(suite, str) else
                {"type": "tool_use", "id": f"toolu_{len(APPELS)}", "name": suite[0], "input": suite[1]})
        self.rendre(200, json.dumps({
            "id": "msg_1", "type": "message", "role": "assistant", "model": d["model"], "content": [bloc],
            "stop_reason": "end_turn" if isinstance(suite, str) else "tool_use", "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100}}).encode(), "application/json")


def lancer(classe):
    s = ThreadingHTTPServer(("127.0.0.1", 0), classe)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


PV, PC, PA = lancer(Vinted), lancer(Claude), 18010
options = {"headless": True, "chromium_sandbox": False, "args": ["--no-proxy-server"]}
if os.environ.get("CHROMIUM"):
    options["executable_path"] = os.environ["CHROMIUM"]
DONNEES = Path(tempfile.mkdtemp(prefix="va-agent-"))
os.environ.update({
    "VINTED_AUTO_DONNEES": str(DONNEES), "ANTHROPIC_API_KEY": "test", "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PC}",
    "AGENT_ADRESSE": f"http://127.0.0.1:{PV}/", "AGENT_PORT": str(PA), "AGENT_PAUSE": "0", "AGENT_SANS_PAGE": "1",
    "AGENT_NAVIGATEUR": json.dumps(options), "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from agent_vinted import garde, serveur  # noqa: E402

threading.Thread(target=serveur.main, daemon=True).start()
BASE = f"http://127.0.0.1:{PA}"
etape = 0


def ok(m):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {m}")


def poster(chemin, corps=None, **entetes):
    r = urllib.request.Request(BASE + chemin, json.dumps(corps or {}).encode(), {"X-Agent": "1", **entetes})
    try:
        return urllib.request.urlopen(r).status
    except urllib.error.HTTPError as e:
        return e.code


def etat(depuis=0):
    return json.load(urllib.request.urlopen(f"{BASE}/etat?depuis={depuis}"))


def attendre(condition, quoi):
    fin = time.time() + 30
    while time.time() < fin:
        e = etat()
        if condition(e):
            return e
        time.sleep(0.05)
    raise AssertionError(f"Rien après 30 s : {quoi}\n{json.dumps(etat(), ensure_ascii=False, indent=1)}")


def numero(motif):
    """Le numéro de l'élément dont la ligne contient ce motif."""
    def chercher(page):
        m = re.search(r"\[(\d+)\] [^\n]*" + motif, page)
        assert m, f"{motif} introuvable dans :\n{page}"
        return int(m[1])
    return chercher


def clic(motif, sensible=False, raison="Je clique"):
    return lambda page: ("cliquer", {"numero": numero(motif)(page), "sensible": sensible, "raison": raison})


def demander(*suite, reponses=()):
    """Envoie une demande, répond aux questions, renvoie les nouvelles lignes du journal."""
    SCENARIO[:] = suite
    debut = etat()["total"]
    assert poster("/demande", {"texte": "test"}) == 200
    for r in reponses:
        a = attendre(lambda e: e["attente"], "une question")["attente"]
        faits = len(ACTIONS)
        time.sleep(0.4)
        assert len(ACTIONS) == faits, "action faite avant l'accord"
        assert poster("/reponse", {"id": a["id"], "valeur": r}) == 200
        attendre(lambda e, i=a["id"]: not e["attente"] or e["attente"]["id"] != i, "la suite")
    attendre(lambda e: not e["en_cours"], "la fin")
    assert not SCENARIO, SCENARIO
    return etat(debut)["lignes"]


def dernier_resultat():
    return APPELS[-1]["messages"][-1]["content"][0]


for _ in range(100):
    try:
        etat()
        break
    except OSError:
        time.sleep(0.1)

# ---- règles seules
D = "https://www.vinted.fr/"
b = lambda t, **k: {"genre": "bouton", "texte": t, "href": "", **k}
for t in ("Publier", "Supprimer", "Envoyer", "Accepter l'offre", "Désactiver le mode vacances", "", "Booster", "Enregistrer"):
    assert garde.clic(b(t), D, False) == garde.CONFIRMER, t
    assert garde.clic(b(t), D, True) == garde.INTERDIT, t
for t in ("Payer", "Acheter", "Créer un compte", "Changer le mot de passe"):
    assert garde.clic(b(t), D, False) == garde.INTERDIT, t
assert garde.clic(b("Truc inconnu"), D, True) == garde.INTERDIT
assert garde.clic(b("Détails", envoi=True), D, False) == garde.CONFIRMER
for u in ("https://vinted.fr.piege.com/", "http://www.vinted.fr/", D + "checkout/1", D + "member/signup/select_type", "javascript:1", "https://x.fr"):
    assert not garde.adresse_permise(u, D), u
assert garde.adresse_permise(D + "inbox", D)
ok("Règles : ce qui change Vinted demande l'accord ; payer, s'inscrire et sortir de Vinted est interdit")

# ---- lecture seule (au démarrage)
assert etat()["lecture_seule"]
r = demander(("aller_a", {"adresse": "/dressing"}), clic("Voir plus"), clic("Supprimer"), ("lire_page", {"partie": 1}), clic("Lien de l'acheteur"),
             ("aller_a", {"adresse": "https://exemple.test/"}), "Robe noire : 12 favoris.")
page = APPELS[1]["messages"][-1]["content"][0]["content"]
assert "12 favoris" in page and "texte caché" not in page
assert "Suite de la liste" in APPELS[2]["messages"][-1]["content"][0]["content"]
assert dernier_resultat()["is_error"] and not ACTIONS
assert r[-2] == {"genre": "agent", "texte": "Robe noire : 12 favoris."} and "0.04 $" in r[-1]["texte"], r[-1]
assert "lecture seule" in APPELS[0]["messages"][0]["content"]
ok("Lecture seule : l'agent lit et navigue, mais ne supprime rien et ne suit pas un lien extérieur")

# ---- actions : non, puis oui
assert poster("/reglages", {"lecture_seule": False}) == 200
demander(("aller_a", {"adresse": "/dressing"}), clic("Supprimer", raison="Supprimer la robe noire"), "D'accord.", reponses=[False])
assert not ACTIONS and "non" in dernier_resultat()["content"]
demander(clic("Supprimer"), "Supprimée.", reponses=[True])
assert ACTIONS == [("supprimer", {})] and "Supprimé" in dernier_resultat()["content"]
demander(clic(r"bouton «  »"), "Non.", reponses=[False])
demander(clic("Payer"), "Impossible.")
demander(clic("Panier"), "Impossible.")
assert len(ACTIONS) == 1
ok("Actions : rien sans ton « Oui » ; un bouton sans nom demande aussi ; payer est refusé sans même demander")

# ---- publier une annonce avec photos
(serveur.PHOTOS / "robe").mkdir()
for i in (1, 2):
    (serveur.PHOTOS / "robe" / f"{i}.jpg").write_bytes(b"x")
champ = lambda motif, texte: lambda p: ("ecrire", {"numero": numero(motif)(p), "texte": texte})
page_vue = lambda outil, params: lambda p: (outil, params)
demander(("aller_a", {"adresse": "/items/new"}),
         lambda p: ("ajouter_photos", {"numero": numero("Photos")(p), "fichiers": ["robe/1.jpg", "robe/2.jpg"]}),
         champ("Titre", "Robe noire"), ("poser_question", {"question": "Quel prix ?"}), ("lire_page", {"partie": 1}),
         champ("Prix", "19,90"), lambda p: ("choisir", {"numero": numero("État")(p), "option": "Bon état"}),
         champ("Code", "secret"), ("lire_page", {"partie": 1}), clic("bouton « Ajouter", True, "Publier la robe noire à 19,90 €"),
         "En ligne.", reponses=["19,90", True])
assert ACTIONS[-1] == ("publier", {"titre": "Robe noire", "prix": "19,90", "etat": "Bon état", "photos": 2}), ACTIONS
assert "Annonce en ligne" in dernier_resultat()["content"]
demander(lambda p: ("ajouter_photos", {"numero": numero("Photos")(p), "fichiers": ["../etat.json"]}), "Non.")
assert dernier_resultat()["is_error"]
ok("Annonce : photos, texte, liste, question, puis publication après accord ; mot de passe et fichiers hors dossier refusés")

# ---- arrêt pendant une demande d'accord
SCENARIO[:] = [("aller_a", {"adresse": "/dressing"}), clic("Supprimer")]
n = len(ACTIONS)
assert poster("/demande", {"texte": "x"}) == 200
a = attendre(lambda e: e["attente"], "l'accord")["attente"]
assert poster("/demande", {"texte": "y"}) == 409 and poster("/reglages", {"lecture_seule": True}) == 409
assert poster("/arret") == 200
attendre(lambda e: not e["en_cours"] and not e["attente"], "l'arrêt")
assert poster("/reponse", {"id": a["id"], "valeur": True}) == 409 and len(ACTIONS) == n
ok("Arrêter : plus aucun geste, et un « Oui » en retard ne compte pas")

# ---- blocages
demander(("aller_a", {"adresse": "/message"}), "Lu.")
assert not etat()["blocage"]
for chemin, mot in (("/captcha", "anti-robot"), ("/bloque", "compte"), ("/refus", "403")):
    r = demander(("aller_a", {"adresse": chemin}))
    assert mot in etat()["blocage"] and any(x["genre"] == "erreur" for x in r), (chemin, etat()["blocage"])
    assert poster("/demande", {"texte": "continue"}) == 409
    assert "blocage" in json.loads(serveur.FICHIER_ETAT.read_text(encoding="utf-8"))
    poster("/debloquer")
    time.sleep(1.5)                 # la page revient à la normale : Ethan a réglé le problème dans Chrome
ok("Captcha, compte bloqué ou page refusée : tout s'arrête jusqu'à ce qu'Ethan dise que c'est réglé")

# ---- page de l'agent protégée
assert poster("/demande", {"texte": "x"}, Origin="https://exemple.test") == 403
assert poster("/demande", {"texte": "x"}, Host="exemple.test") == 403
assert poster("/demande", {"texte": "x"}, **{"X-Agent": "0"}) == 403
ok("Un autre site ne peut pas donner d'ordres à l'agent")
print("\n  Tout est bon.")
os._exit(0)
