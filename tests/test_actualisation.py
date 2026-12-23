"""Actualisation automatique : ventes relues toutes les heures, achats Shein confiés à l'extension quelques fois par jour.
Faux Scalency. Lancement : python tests/test_actualisation.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

import faux_services  # noqa: E402
from test_en_ligne import Client, demarrer, port_libre  # noqa: E402

faux = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=faux.serve_forever, daemon=True).start()
DOSSIER = tempfile.mkdtemp(prefix="va-actu-")
os.environ.update({
    "VINTED_AUTO_DONNEES": DOSSIER,
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{faux.server_address[1]}/api/pub/public_api/v1",
    "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from vinted_auto import compta, db, serveur  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def quand(cle):
    r = db.q1("SELECT quand FROM cache WHERE cle = ?", (cle,))
    return r["quand"] if r else 0


def vieillir(cle, s):
    db.ex("UPDATE cache SET quand = ? WHERE cle = ?", (time.time() - s, cle))


CACHES = ("compta_ventes", "ventes_commandes", "ventes_en_ligne")
db.init()
t0 = time.time()
serveur.actualiser_ventes()
assert all(quand(c) >= t0 for c in CACHES), [quand(c) for c in CACHES]
ok("Rien n'a été lu : ventes de Comptabilité, À acheter et Best-sellers lues sans ouvrir le site")
for c in CACHES:
    vieillir(c, 1800)
avant = [quand(c) for c in CACHES]
serveur.actualiser_ventes()
assert [quand(c) for c in CACHES] == avant
vieillir("compta_ventes", 3700)
serveur.actualiser_ventes()
assert quand("compta_ventes") >= t0 and quand("ventes_commandes") == avant[1]
ok("Seul ce qui a plus d'une heure est relu")


def h(texte):
    return time.mktime(time.strptime(texte, "%Y-%m-%d %H:%M"))


for t, attendu in (("2026-12-23 08:59", "2026-12-22 21:00"), ("2026-12-23 09:00", "2026-12-23 09:00"),
                   ("2026-12-23 16:30", "2026-12-23 15:00"), ("2026-12-23 23:59", "2026-12-23 21:00"), ("2027-01-01 00:10", "2026-12-31 21:00")):
    assert compta.dernier_passage(h(t)) == h(attendu), t
ok("Heures de relecture des achats Shein : toutes les 2 heures de 9 h à 21 h, y compris la nuit et au Nouvel An")

port = port_libre()
p = demarrer(DOSSIER, port, {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "motdepasse-ethan", "EMPLOYEE_PASSWORD": "motdepasse-elle"})
base = f"http://127.0.0.1:{port}"
try:
    def extension(mdp):
        c = Client(base)
        assert c.json("POST", "/api/connexion", {"mot_de_passe": mdp})[0] == 200
        return Client(base, {"X-Vinted-Session": c.json("GET", "/api/jeton-extension")[1]["jeton"], "Origin": "chrome-extension://abc",
                             "X-Vinted-Achats": "1"})

    ethan, elle = extension("motdepasse-ethan"), extension("motdepasse-elle")
    occupe = Client(base, {k: v for k, v in ethan.entetes.items() if k != "X-Vinted-Achats"})

    def demande(c):
        code, j = c.json("GET", "/api/a-lire")
        assert code == 200
        return j["achats"]

    def lecture(**x):
        db.set_reglage("compta_lecture", json.dumps(x))

    assert not demande(ethan)
    ok("Jamais lus : la première lecture reste un clic d'Ethan")
    lecture(finie_le=time.time() - 2 * 86400, en_cours=True, maj=time.time())
    assert not demande(ethan)
    lecture(finie_le=time.time() - 2 * 86400)
    assert not demande(elle) and not demande(occupe)
    ok("Rien n'est demandé pendant une lecture, à l'extension de l'employée, ni à une extension ancienne ou occupée")
    assert demande(ethan) and not demande(ethan)
    ok("Lecture périmée : confiée à un seul Chrome à la fois")
    assert ethan.json("POST", "/api/compta/achats", {"debut": True})[0] == 200
    assert ethan.json("POST", "/api/compta/achats", {"fini": True})[0] == 200
    assert not demande(ethan)
    ok("Lecture finie : plus rien jusqu'à l'heure suivante")
finally:
    p.terminate()
print("\nTout est bon.")
