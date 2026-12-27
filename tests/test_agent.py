"""Test agent, trajet complet : onglet du site -> liaison -> logiciel du PC -> navigateur -> faux Vinted. Rien ne va sur le vrai Vinted.

Lancement : python tests/test_agent.py   (Python avec playwright ; CHROMIUM = chemin de Brave ou Chromium)
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "tests")]
import faux_services  # noqa: E402

CLICS = []          # ce que le faux Vinted a vraiment reçu
CONNECTE = [True]
OBTENIR = "<button onclick=\"%s\"><span>Obtenir le bordereau d'envoi</span></button>"
FAIT = "fetch('/fait',{method:'POST',body:'%s'}).then(()=>{document.querySelector('#z').innerHTML='<h3>Ton bordereau d’envoi est prêt</h3><button>Télécharger le bordereau</button>'})"
FENETRE = "document.querySelector('#z').insertAdjacentHTML('beforeend', document.querySelector('template').innerHTML)"
SCENES = {
    "simple": OBTENIR % (FAIT % "simple"),
    # choix du type (vraies cases cachées derrière un dessin), puis confirmation lente
    "choix": OBTENIR % FENETRE + """<template><div role="dialog"><h2>Choisis ton bordereau</h2>
        <label><input type="radio" name="t" value="num" checked style="opacity:0;width:0;height:0">Bordereau numérique (QR code)</label>
        <label><input type="radio" name="t" value="imp" style="opacity:0;width:0;height:0">Bordereau à imprimer</label>
        <button onclick="let v=document.querySelector('[name=t]:checked').value;setTimeout(()=>{fetch('/fait',{method:'POST',body:v}).then(()=>{document.querySelector('#z').innerHTML='<button>Télécharger le bordereau</button>'})},900)">Confirmer</button></div></template>""",
    "portemonnaie": OBTENIR % FENETRE + """<template><div role="dialog"><h2>Active ton porte-monnaie</h2><p>Pour obtenir ton bordereau, saisis ta date de naissance.</p>
        <button onclick="fetch('/fait',{method:'POST',body:'INTERDIT'})">Continuer</button></div></template>""",
    "telephone": OBTENIR % FENETRE + """<template><div role="dialog"><h2>Vérifie ton numéro de téléphone</h2><button onclick="fetch('/fait',{method:'POST',body:'INTERDIT'})">Continuer</button></div></template>""",
    "inconnue": OBTENIR % FENETRE + """<template><div role="dialog"><h2>Nouveauté Vinted</h2><button onclick="fetch('/fait',{method:'POST',body:'INTERDIT'})">Continuer</button></div></template>""",
    "bloquee": OBTENIR % FENETRE + """<template><div role="dialog"><h2>Bordereau</h2><button onclick="fetch('/fait',{method:'POST',body:'clic'})">Confirmer</button></div></template>""",
    "change": "<button onclick=\"fetch('/fait',{method:'POST',body:'INTERDIT'})\">Préparer mon colis</button><button>Annuler la commande</button>",
    "deja": "<button>Télécharger le bordereau</button>",
    "captcha": "<iframe src='/cadre?https://geo.captcha-delivery.com/captcha/'></iframe>",
    "ailleurs": OBTENIR % (FAIT % "INTERDIT"),
}


class Vinted(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, corps):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corps.encode())))
        self.end_headers()
        self.wfile.write(corps.encode())

    def do_GET(self):
        scene = self.path.removeprefix("/inbox/")
        if not CONNECTE[0]:
            return self.rendre("<title>Vinted</title><button>S'inscrire | Se connecter</button>")
        if scene not in SCENES:
            return self.rendre("<title>Vinted</title><h1>Accueil</h1>")
        acheteur = "quelquun" if scene == "ailleurs" else "acheteuse1"
        # la zone du bouton arrive après la page, comme sur le vrai site ; l'acheteuse écrit des mots pièges
        self.rendre(f"<title>Messages</title><h2>{acheteur}</h2><p>Bonjour, il faut activer ton porte-monnaie et vérifie ton numéro de téléphone !</p>"
                    f"<p>{'bla ' * 500}</p><div id=z></div><script>setTimeout(()=>{{document.querySelector('#z').innerHTML={json.dumps(SCENES[scene])}}},500)</script>")

    def do_POST(self):
        CLICS.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
        self.rendre("ok")


def vente(scene, **k):
    return {"id": "ag-" + scene, "order_date": "2026-12-26T15:10:29Z", "title": "Article " + scene, "status_fr": "Paiement reçu", "normalized_status": "payment_received",
            "state": "to_order", "account": "moncompte", "buyer_login": "acheteuse1", "conversation_id": scene, "has_label": False, "carrier": "Mondial Relay",
            "deadline": "2027-01-04T09:00:00Z", "subtotal": "10.90", "items": [{"title": "Article " + scene, "selling_price": "10.90"}], **k}


class Scalency(faux_services.H):
    def do_GET(self):
        id_ = self.path.split("?")[0].rsplit("/", 1)[-1]
        v = next((c for c in faux_services.COMMANDES if c["id"] == id_), None)
        return self.rep(200, v) if v else super().do_GET()


def lancer(classe):
    s = ThreadingHTTPServer(("127.0.0.1", 0), classe)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


faux_services.COMMANDES += [vente(s) for s in SCENES] + [vente("autre", account="autrecompte"), vente("annulee", state="cancelled", normalized_status="cancelled")]
TMP = Path(tempfile.mkdtemp(prefix="va-agent-"))
PV, PS, PA = lancer(Vinted), lancer(Scalency), int(os.environ.get("AGENT_PORT", "18010"))
options = {"headless": True, "chromium_sandbox": False, "args": ["--no-proxy-server"]}
if os.environ.get("CHROMIUM"):
    options["executable_path"] = os.environ["CHROMIUM"]
os.environ.update({
    "VINTED_AUTO_DONNEES": str(TMP / "site"), "VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "mdp-ethan", "EMPLOYEE_PASSWORD": "mdp-employee",
    "SCALENCY_API_KEY": "scal_live_test", "SCALENCY_BASE_URL": f"http://127.0.0.1:{PS}/api/pub/public_api/v1",
    "AGENT_DOSSIER": str(TMP / "pc"), "AGENT_ADRESSE": f"http://127.0.0.1:{PV}/", "AGENT_PORT": str(PA), "AGENT_PAUSE": "0", "AGENT_RYTHME": "0.2",
    "AGENT_SANS_FENETRE": "1", "AGENT_NAVIGATEUR": json.dumps(options),
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from agent_vinted import garde, navigateur, recettes, serveur as logiciel, site as liaison  # noqa: E402
from vinted_auto import agent, compta, db, serveur  # noqa: E402

navigateur.Navigateur.attendre.__defaults__ = (3,)      # inutile d'attendre 10 s une page factice
db.init()
PSITE = lancer(serveur.Handler)
threading.Thread(target=logiciel.main, daemon=True).start()
etape = 0


def ok(m):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {m}", flush=True)


def requete(url, corps=None, **entetes):
    r = urllib.request.Request(url, None if corps is None else json.dumps(corps).encode(), entetes)
    try:
        with urllib.request.urlopen(r, timeout=20) as rep:
            return rep.status, json.loads(rep.read() or b"{}"), rep.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), e.headers


def connexion(mdp):
    return requete(f"http://127.0.0.1:{PSITE}/api/connexion", {"mot_de_passe": mdp}, **{"X-Vinted-Auto": "1"})[2]["Set-Cookie"].split(";")[0]


def web(chemin, corps=None, cookie=None):
    return requete(f"http://127.0.0.1:{PSITE}/api/agent{chemin}", corps, **{"X-Vinted-Auto": "1", "Cookie": ETHAN if cookie is None else cookie})[:2]


def pc(chemin, corps=None, **entetes):
    return requete(f"http://127.0.0.1:{PA}{chemin}", corps, **{"X-Agent": "1", **entetes})[:2]


def attendre(condition, quoi, secondes=30):
    fin = time.time() + secondes
    while time.time() < fin:
        r = condition()
        if r:
            return r
        time.sleep(0.05)
    raise AssertionError(f"Rien après {secondes} s : {quoi}\n{json.dumps(web('')[1], ensure_ascii=False)[:3000]}\n{pc('/etat')[1]}")


def pret():
    return attendre(lambda: web("")[1]["en_ligne"] and web("")[1]["pc"]["pret"], "PC prêt")


def ordonner(scene, type_="bordereau"):
    pret()
    code, r = web("/ordre", {"type": type_, "commande": "ag-" + scene})
    assert code == 200, r
    return attendre(lambda: next((o for o in web("")[1]["ordres"] if o["id"] == r["id"] and o["etat"] in agent.FINS), None), scene)


for _ in range(100):
    try:
        pc("/etat")
        break
    except OSError:
        time.sleep(0.1)
ETHAN, EMPLOYEE = connexion("mdp-ethan"), connexion("mdp-employee")

# ---- règles
for t in ("Payer", "Annuler la commande", "Activer mon porte-monnaie", "Supprimer", "Booster 2,99 €"):
    assert not garde.clic_permis({"genre": "bouton", "texte": t, "href": ""}, "https://www.vinted.fr/"), t
for u in ("https://vinted.fr.piege.com/", "http://www.vinted.fr/", "https://www.vinted.fr/checkout/1", "https://www.vinted.fr/member/signup/x"):
    assert not garde.adresse_permise(u, "https://www.vinted.fr/"), u
for t in ("Obtenir le bordereau d’envoi", "Obtenir le bordereau", "Générer l'étiquette"):
    assert recettes.OBTENIR.search(garde.simple(t)), t
ok("Payer, annuler, supprimer, activer un porte-monnaie ou sortir de Vinted : interdit")

# ---- droits et liaison
assert web("", cookie="")[0] == 401 and web("", cookie=EMPLOYEE)[0] == 403
assert web("/ordre", {"type": "bordereau", "commande": "ag-simple"}, cookie=EMPLOYEE)[0] == 403
assert web("/pc/attendre", {"compte": "x", "pret": True})[0] == 401, "la connexion au site ne vaut pas jeton du PC"
assert web("/ordre", {"type": "bordereau", "commande": "ag-simple"})[0] == 400
cle = web("/cle", {})[1]["cle"].replace("https://", "http://")
assert cle.startswith(f"http://127.0.0.1:{PSITE}#")
assert pc("/relier", {"cle": cle + "x"})[0] == 400 and pc("/relier", {"cle": "http://site.test#abc"})[0] == 400
assert pc("/relier", {"cle": cle})[0] == 200
assert pc("/relier", {"cle": cle})[0] == 400, "une clé ne sert qu'une fois"
jeton = json.loads((TMP / "pc" / "etat.json").read_text())["jeton"]
assert jeton not in (db.reglage("agent_jeton"), "") and requete(f"http://127.0.0.1:{PSITE}/api/etat", Authorization="Bearer " + jeton)[0] == 401
ok("Liaison : clé à usage unique, jeton réservé au logiciel, employée et inconnus refusés")
for h in ({"Origin": "https://exemple.test"}, {"Host": "exemple.test"}, {"X-Agent": "0"}):
    assert pc("/profil", {"compte": "pirate"}, **h)[0] == 403
ok("Un autre site ouvert sur le PC ne peut pas commander le logiciel")

# ---- profil
attendre(lambda: "profil" in web("")[1]["pc"]["raison"], "raison")
assert pc("/profil", {"compte": "../x"})[0] == 400 and pc("/profil", {"compte": "moncompte"})[0] == 200 and pc("/profil", {"compte": "second"})[0] == 400
assert pc("/ouvrir", {})[0] == 200
attendre(lambda: pc("/etat")[1]["brave"], "navigateur ouvert")
assert web("/ordre", {"type": "bordereau", "commande": "ag-simple"})[0] == 400
assert pc("/connecte", {})[0] == 200
pret()
attendre(lambda: web("")[1]["ventes"], "ventes")
ventes = {v["commande"] for v in web("")[1]["ventes"]}
assert ventes == {"ag-" + s for s in SCENES}, ventes
for c in ("ag-autre", "ag-annulee", "../me"):
    assert web("/ordre", {"type": "bordereau", "commande": c})[0] == 400, c
ok("Un seul profil ; seules ses ventes sans bordereau sont proposées ; vente annulée ou d'un autre compte refusée")

# ---- l'action
o = ordonner("simple", "verifier")
assert o["etat"] == "fait" and "je vois le bouton" in o["message"] and not CLICS, o
ok("Vérifier : ouvre la conversation, voit le bouton, ne clique pas")
o = ordonner("simple")
assert o["etat"] == "fait" and CLICS == ["simple"], (o, CLICS)
o = ordonner("choix")
assert o["etat"] == "fait" and CLICS == ["simple", "imp"], (o, CLICS)
o = ordonner("deja")
assert o["etat"] == "deja", o
ok("Bordereau demandé, type « à imprimer » choisi, jamais redemandé s'il est déjà là")
for scene, etat, mot in (("portemonnaie", "bloque", "porte-monnaie"), ("telephone", "bloque", "téléphone"), ("change", "echec", "Préparer mon colis"),
                         ("inconnue", "incertain", "ne connais pas"), ("ailleurs", "echec", "acheteur")):
    o = ordonner(scene)
    assert o["etat"] == etat and mot in o["message"], o
o = ordonner("bloquee")
assert o["etat"] == "incertain" and CLICS == ["simple", "imp", "clic"], (o, CLICS)
assert len(list((TMP / "pc" / "captures").glob("*.png"))) >= 3
ok("Porte-monnaie, téléphone, bouton changé, étape inconnue, mauvaise conversation : arrêt sans clic au hasard, avec une capture")

# ---- connexion perdue, captcha
CONNECTE[0] = False
o = ordonner("simple")
assert o["etat"] == "bloque" and "connecté" in o["message"], o
attendre(lambda: "Je suis connecté" in web("")[1]["pc"]["raison"], "raison")
CONNECTE[0] = True
pc("/connecte", {})
o = ordonner("captcha")
assert o["etat"] == "bloque" and "captcha" in o["message"], o
attendre(lambda: "bloqué" in web("")[1]["pc"]["raison"], "raison")
assert web("/ordre", {"type": "bordereau", "commande": "ag-simple"})[0] == 400
pc("/debloquer", {})
ok("Déconnecté ou captcha : plus aucun ordre tant qu'Ethan n'a pas réglé le problème")

# ---- pannes de la liaison
pret()
vrai = liaison.appeler
liaison.appeler = lambda s, chemin, corps, jeton="": (_ for _ in ()).throw(liaison.ErreurSite("panne")) if chemin == "etat" else vrai(s, chemin, corps, jeton)
n = len(CLICS)
id_ = web("/ordre", {"type": "bordereau", "commande": "ag-simple"})[1]["id"]
attendre(lambda: json.loads((TMP / "pc" / "etat.json").read_text())["a_rendre"], "résultat gardé")
assert web("/ordre", {"type": "bordereau", "commande": "ag-simple"})[0] == 400
db.ex("UPDATE agent_ordres SET maj = 0 WHERE id = ?", (id_,))
assert next(o for o in web("")[1]["ordres"] if o["id"] == id_)["etat"] == "incertain"
liaison.appeler = vrai
attendre(lambda: next(o for o in web("")[1]["ordres"] if o["id"] == id_)["etat"] == "fait", "résultat rendu")
assert len(CLICS) == n + 1
ok("Site coupé pendant l'action : le résultat arrive plus tard, et l'ordre n'est jamais refait")
pc("/profil/supprimer", {})
t = time.time()
db.ex("INSERT INTO agent_ordres(type, commande, compte, conversation, etat, cree, maj) VALUES ('bordereau', 'x', 'moncompte', 'simple', 'attente', ?, ?)", (t - 700, t - 700))
assert web("")[1]["ordres"][0]["etat"] == "abandonne"
assert web("/delier", {})[0] == 200
attendre(lambda: not pc("/etat")[1]["lie"], "PC coupé")
ok("Ordre trop vieux abandonné ; « Couper la liaison » coupe le PC")
print("\n  Tout est bon.")
sys.stdout.flush()
logiciel.PILOTE.file.put("quitter")
logiciel.PILOTE.join(10)
os._exit(0)
