"""Recherche produits, trajet complet : onglet -> logiciel du PC -> navigateur -> faux Vinted, faux Shein, faux Temu, faux Claude.

Lancement : python tests/test_recherche.py   (Python avec playwright et anthropic ; CHROMIUM = chemin de Brave ou Chromium ;
CAPTURE = dossier où garder une image de l'onglet)
"""
import json
import os
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "tests")]
import faux_services  # noqa: E402

VUES, MODE = [], {"shein": "", "temu": "", "vinted": ""}


def png(r, v, b, cote=400):
    bloc = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))  # noqa: E731
    lignes = (b"\0" + bytes((r, v, b)) * cote) * cote
    return b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", cote, cote, 8, 2, 0, 0, 0)) + bloc(b"IDAT", zlib.compress(lignes)) + bloc(b"IEND", b"")


def carte_vinted(mot, i):
    marque = "Zara" if i == 3 else ""
    titre = f"{mot} modèle {i}, " + (f"marque: {marque}, " if marque else "") + f"état: Neuf sans étiquette, {10 + i},90 €, {11 + i},95 € Protection acheteurs incluse"
    return f"""<div class="feed-grid__item"><div data-testid="product-item-id-{i}"><div><img src="/img/{i}.png" alt="{titre}" loading="lazy" style="width:200px;height:260px">
      <a href="/items/{1000 + i}-x?referrer=catalog" title="{titre}" style="position:absolute;inset:0 0 40px 0"></a></div>
      <button aria-label="Ajouter aux favoris" onclick="fetch('/clic')"><span>{i * 7 if i else ''}</span></button>
      <p>{marque or 'Sans marque'}</p><p>Neuf sans étiquette</p><p>{10 + i},90 €</p><button>{11 + i},95 € incl.</button></div></div>"""


class Boutique(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, corps, genre="text/html; charset=utf-8", code=200):
        corps = corps if isinstance(corps, bytes) else corps.encode()
        self.send_response(code)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/img/"):
            n = int(u.path[5:-4])
            return self.rendre(png(n * 40 % 255, 90, 160), "image/png")
        VUES.append((self.server.nom, unquote(self.path)))
        contenu = getattr(self, self.server.nom)(u)
        if contenu is not None:
            # la liste arrive après la page, sous un bandeau de cookies que l'agent ne doit pas toucher
            self.rendre(f"""<title>Boutique</title><div role=dialog style="position:fixed;bottom:0;height:120px;background:#ccc;z-index:9">Cookies <button onclick="fetch('/clic')">Tout accepter</button></div>
              <h1>Résultats</h1><style>.g{{display:grid;grid-template-columns:repeat(4,220px);gap:9px}}.g>div{{position:relative}}</style><div class=g id=z></div><p>{'bla ' * 500}</p>
              <script>setTimeout(()=>{{document.querySelector('#z').innerHTML={json.dumps(contenu)}}},400)</script>""")

    def vinted(self, u):
        if u.path != "/catalog":
            return "Accueil"
        mot = parse_qs(u.query)["search_text"][0]
        if MODE["vinted"] == "vide":
            return ""
        return "".join(carte_vinted(mot, i) for i in (0, 1, 2, 3))

    def shein(self, u):
        if MODE["shein"] == "captcha":
            self.rendre("<title>SHEIN</title><p>Vérification de sécurité : glisse pour compléter le puzzle</p>")
            return None
        # le même produit que l'annonce n°2 (la plus aimée sans marque), en 2e position ; deux liens par article
        return "".join(f"""<div><section><a href="/Article-{i}-p-{500 + i}.html?src=x"><img src="/img/{i}.png" style="width:200px;height:200px"></a>
          <a href="/Article-{i}-p-{500 + i}-cat-99.html" title="{t}">{t}</a><span>€{p}</span><del>€9.99</del><small>-20%</small><em>1,2k+ vendus</em></section></div>"""
                       for i, t, p in ((1, "Autre chose", "2.10"), (2, "broche dorée modèle 2", "3.49"), (4, "Encore autre", "1.00"), (5, "Rien", "1.50")))

    def temu(self, u):
        if MODE["temu"] == "connexion" and "login" not in u.path:
            self.send_response(302)
            self.send_header("Location", "/login.html")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        return "".join(f"""<div><div><a href="/fr/objet-{i}-g-{600 + i}.html?top=1"><img src="/img/{i}.png" alt="{t}" style="width:200px;height:200px"></a>
          <div><span>{p}</span><span>,29</span><span>€</span></div><div>350 vendus</div></div></div>""" for i, t, p in ((2, "rideau dentelle modèle 2", 4), (7, "Autre", 5), (8, "Lampe", 6), (9, "Sac", 7)))


def lancer(classe, nom=""):
    s = ThreadingHTTPServer(("127.0.0.1", 0), classe)
    s.daemon_threads, s.nom = True, nom
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


faux_services.COMMANDES += [{"id": "ag-1", "order_date": time.strftime("%Y-%m-%dT10:00:00Z"), "title": "Broche tête de loup", "state": "to_order", "normalized_status": "payment_received",
                             "account": "moncompte", "subtotal": "10.90", "items": [{"title": "Broche tête de loup", "selling_price": "10.90"}]}]
TMP = Path(tempfile.mkdtemp(prefix="va-recherche-"))
PORTS = {b: lancer(Boutique, b) for b in ("vinted", "shein", "temu")}
PS, PA = lancer(faux_services.H), int(os.environ.get("AGENT_PORT", "18011"))
options = {"headless": True, "chromium_sandbox": False, "args": ["--no-proxy-server"]}
if os.environ.get("CHROMIUM"):
    options["executable_path"] = os.environ["CHROMIUM"]
os.environ.update({
    "VINTED_AUTO_DONNEES": str(TMP / "site"), "VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "mdp-ethan", "EMPLOYEE_PASSWORD": "mdp-employee",
    "SCALENCY_API_KEY": "scal_live_test", "SCALENCY_BASE_URL": f"http://127.0.0.1:{PS}/api/pub/public_api/v1",
    "ANTHROPIC_API_KEY": "sk-ant-test", "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PS}",
    "AGENT_DOSSIER": str(TMP / "pc"), "AGENT_ADRESSE": f"http://127.0.0.1:{PORTS['vinted']}/", "AGENT_PORT": str(PA), "AGENT_PAUSE": "0", "AGENT_RYTHME": "0.2",
    "AGENT_BOUTIQUES": json.dumps({b: f"http://127.0.0.1:{p}/" for b, p in PORTS.items()}), "AGENT_SANS_FENETRE": "1", "AGENT_NAVIGATEUR": json.dumps(options),
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*", "no_proxy": "*",
})
from agent_vinted import navigateur, recherche as lecture, serveur as logiciel  # noqa: E402
from vinted_auto import agent, compta, db, recherche, serveur  # noqa: E402

navigateur.Navigateur.attendre.__defaults__ = (3,)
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
        with urllib.request.urlopen(r, timeout=30) as rep:
            return rep.status, json.loads(rep.read() or b"{}"), rep.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), e.headers


def connexion(mdp):
    return requete(f"http://127.0.0.1:{PSITE}/api/connexion", {"mot_de_passe": mdp}, **{"X-Vinted-Auto": "1"})[2]["Set-Cookie"].split(";")[0]


def web(chemin, corps=None, cookie=None):
    return requete(f"http://127.0.0.1:{PSITE}/api{chemin}", corps, **{"X-Vinted-Auto": "1", "Cookie": cookie or ETHAN})[:2]


def pc(chemin, corps=None):
    return requete(f"http://127.0.0.1:{PA}{chemin}", corps, **{"X-Agent": "1"})[:2]


def attendre(condition, quoi, secondes=60):
    fin = time.time() + secondes
    while time.time() < fin:
        r = condition()
        if r:
            return r
        time.sleep(0.05)
    raise AssertionError(f"Rien après {secondes} s : {quoi}\n{json.dumps(web('/recherche')[1], ensure_ascii=False)[:3000]}\n{pc('/etat')[1]}")


def vue():
    return web("/recherche")[1]["vue"]


def pret():
    attendre(lambda: web("/recherche")[1]["pc"]["pret"] and not web("/recherche")[1]["occupe"], "PC prêt")


def finie():
    return attendre(lambda: (lambda v: v if v and v["etat"] in agent.FINS else None)(vue()), "fin de la recherche")


def chercher(niches):
    pret()
    code, r = web("/recherche", {"niches": niches})
    assert code == 200, r
    return finie()


for t, p in (("12,50 €", 12.5), ("€3.49 -20%", 3.49), ("4\n,29\n€", 4.29), ("1 299 €", 1299), ("Taille 38\n125,00 €", 125), ("12 €", 12), ("modèle 2\n€3.49\n€9.99", 3.49), ("rien", None)):
    assert lecture.prix(t) == p, (t, lecture.prix(t))
ok("Prix lus dans toutes les écritures (12,50 €, €3.49, prix coupé en morceaux)")

for _ in range(100):
    try:
        pc("/etat")
        break
    except OSError:
        time.sleep(0.1)
ETHAN, EMPLOYEE = connexion("mdp-ethan"), connexion("mdp-employee")
assert web("/recherche", cookie=EMPLOYEE)[0] == 403 and web("/recherche", {"niches": ["x"]}, cookie=EMPLOYEE)[0] == 403
assert web("/agent/pc/recherche", {"id": 1})[0] == 401
assert web("/recherche", {"niches": ["broche"]})[0] == 400, "PC pas relié"
cle = web("/agent/cle", {})[1]["cle"].replace("https://", "http://")
assert pc("/relier", {"cle": cle})[0] == 200 and pc("/profil", {"compte": "moncompte"})[0] == 200 and pc("/connecte", {})[0] == 200
pret()
agent.PC["version"] = "1.0.0"
vraie, logiciel.VERSION = logiciel.VERSION, "1.0.0"
attendre(lambda: not web("/recherche")[1]["pc"]["a_jour"], "ancienne version")
time.sleep(0.5)
assert "dernière version" in web("/recherche", {"niches": ["broche"]})[1]["erreur"]
logiciel.VERSION = vraie
attendre(lambda: web("/recherche")[1]["pc"]["a_jour"], "bonne version")
ok("Réservé à Ethan ; PC non relié ou logiciel trop ancien : refus clair")

v = chercher(["broche dorée", " Broche dorée ", "rideau dentelle"])
assert v["etat"] == "fait" and v["pages"] == v["pages_total"] == 6, v
assert [n["nom"] for n in v["niches"]] == ["broche dorée", "rideau dentelle"] and v["niches"][0]["vues"] == 4, v["niches"]
assert v["niches"][0]["favoris"] == round((0 + 7 + 14 + 21) / 4) and v["niches"][0]["prix"] == 12.4, v["niches"]
a = next(p for p in v["produits"] if p["niche"] == "broche dorée")
assert a["vinted"]["titre"] == "broche dorée modèle 2" and a["vinted"]["prix"] == 12.9 and a["vinted"]["favoris"] == 14, a      # la n°3 a plus de favoris mais une marque
assert a["vinted"]["lien"].endswith("/items/1002-x") and "photo" not in a["vinted"]
c = a["choix"]["shein"]
assert c["prix"] == 3.49 and c["ressemblance"] == "identique" and c["lien"].endswith("-p-502.html") and c["vendus"] == "1,2k+", c
assert a["choix"]["temu"] is None and a["marge"] == recherche.marge(12.9, 3.49)
b = next(p for p in v["produits"] if p["niche"] == "rideau dentelle")
assert b["choix"]["shein"] is None and b["choix"]["temu"]["prix"] == 4.29, b
ok("Niches lues sur Vinted, article de marque écarté, même produit retrouvé sur Shein ou Temu, marge calculée")

images = [x for m in faux_services.JOURNAL["anthropic"] for x in m["corps"]["messages"][0]["content"] if x["type"] == "image"]
assert len(images) >= 2 * 4 + 4 * 5 - 2 and all(x["source"]["media_type"] == "image/jpeg" for x in images), len(images)
assert not [x for x in VUES if "/clic" in x[1]] and not [x for x in VUES if "/items/" in x[1] or "-p-" in x[1]], VUES
assert len([x for x in VUES if "search" in x[1]]) == 6, VUES
assert 0 < v["cout"] < 0.02
ok("Lecture seule : 6 pages ouvertes, aucun clic (ni cookies, ni favoris), photos comparées, coût compté")

MODE["shein"] = "captcha"
v = chercher(["broche dorée"])
assert v["etat"] == "bloque" and "anti-robot" in v["message"] and v["pages"] == 1 and v["reste"], v
nb = len(VUES)
assert web(f"/recherche/{v['id']}/reprendre", {})[0] == 400, "rien tant que ce n'est pas réglé"
time.sleep(1)
assert len(VUES) == nb
MODE["shein"] = ""
pc("/debloquer", {})
pret()
assert web(f"/recherche/{v['id']}/reprendre", {})[0] == 200
v = finie()
assert v["etat"] == "fait" and v["pages"] == 3 and len([x for x in VUES[nb:] if x[0] == "vinted" and "catalog" in x[1]]) == 0, v
ok("Captcha : tout s'arrête, rien n'est perdu, et la reprise ne relit pas ce qui est déjà lu")

MODE["temu"] = "connexion"
v = chercher(["broche dorée"])
assert v["etat"] == "fait" and "se connecter" in v["fermees"]["temu"] and v["produits"][0]["choix"]["shein"], v
MODE.update(temu="", vinted="vide")
v = chercher(["introuvable"])
assert v["etat"] == "fait" and not v["produits"] and "aucun article" in v["niches"][0]["erreur"], v
MODE["vinted"] = ""
ok("Temu demande une connexion ou page vide : c'est dit, et le reste continue")

plafond, recherche.PLAFOND_USD = recherche.PLAFOND_USD, 0.0
v = chercher(["broche dorée"])
assert v["etat"] == "echec" and "Plafond" in v["message"] and v["cout"] == 0, v
recherche.PLAFOND_USD = plafond
vraie_page = recherche.recevoir


def lente(corps):
    time.sleep(0.7)
    return vraie_page(corps)


recherche.recevoir = lente
pret()
id_ = web("/recherche", {"niches": ["broche dorée", "rideau dentelle"]})[1]["id"]
attendre(lambda: vue()["etat"] == "en_cours", "départ")
assert web(f"/recherche/{id_}/arreter", {})[0] == 200
v = finie()
assert v["etat"] == "abandonne" and v["reste"], v
recherche.recevoir = vraie_page
ok("Plafond de coût respecté avant d'appeler l'IA ; « Arrêter » arrête")

pret()
assert web("/recherche", {"niches": []})[0] == 400, "ventes pas encore lues"
compta.lancer_rafraichir()
attendre(lambda: db.q1("SELECT 1 FROM cache WHERE cle = 'compta_ventes'"), "ventes")
v = chercher([])
assert v["etat"] == "fait" and [n["nom"] for n in v["niches"]] == ["broche dorée", "rideau dentelle"], v
ok("Sans niche écrite : l'IA en propose d'après les ventes, sans doublon")

from playwright.sync_api import sync_playwright  # noqa: E402
with sync_playwright() as pw:
    nav = pw.chromium.launch(**{k: x for k, x in options.items()})
    for largeur in (1280, 390):
        ctx = nav.new_context(viewport={"width": largeur, "height": 1000}, device_scale_factor=2)
        ctx.add_cookies([{"name": ETHAN.split("=", 1)[0], "value": ETHAN.split("=", 1)[1], "url": f"http://127.0.0.1:{PSITE}"}])
        page = ctx.new_page()
        erreurs = []
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(f"http://127.0.0.1:{PSITE}/#recherche")
        page.wait_for_selector(".re-produits tbody tr")
        page.wait_for_timeout(500)
        if os.environ.get("CAPTURE"):
            page.screenshot(path=f"{os.environ['CAPTURE']}/recherche-{largeur}.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "la page déborde"
        page.click("text=Préparer l'annonce >> nth=0")
        page.wait_for_selector("#lien")
        assert "-p-502.html" in page.input_value("#lien") or "-g-602.html" in page.input_value("#lien")
        assert not erreurs, erreurs
    nav.close()
ok("L'onglet s'affiche sur PC et téléphone ; « Préparer l'annonce » met le lien dans Nouvelle annonce")
print("\n  Tout est bon.")
sys.stdout.flush()
logiciel.PILOTE.file.put("quitter")
logiciel.PILOTE.join(10)
os._exit(0)
