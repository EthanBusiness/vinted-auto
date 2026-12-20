"""Test du site en ligne (comme chez Railway) : mots de passe, accès de l'employée, extension, transfert des données.

Lancement : python tests/test_en_ligne.py   (avec le Python où « anthropic » est installé)
"""
import http.cookiejar
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def port_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Client:
    def __init__(self, base, entetes=None):
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.entetes = entetes or {}

    def req(self, methode, chemin, corps=None, brut=None, entetes=None):
        h = {"X-Vinted-Auto": "1", "Host": "vinted-auto-test.up.railway.app", **self.entetes, **(entetes or {})}
        session = [c for c in self.jar if c.name == "va_session"]
        if session:      # cookie « Secure » : le navigateur l'envoie en https ; ici le test est en http
            h["Cookie"] = "va_session=" + session[0].value
        data = brut if brut is not None else (json.dumps(corps).encode() if corps is not None else None)
        if corps is not None:
            h["Content-Type"] = "application/json"
        r = urllib.request.Request(self.base + chemin, data=data, method=methode, headers=h)
        try:
            with self.op.open(r, timeout=60) as rep:
                return rep.status, rep.read(), dict(rep.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def json(self, methode, chemin, corps=None, **kw):
        code, data, _ = self.req(methode, chemin, corps, **kw)
        return code, (json.loads(data) if data[:1] in (b"{", b"[") else {})


def demarrer(donnees, port, env_en_plus):
    env = dict(os.environ, VINTED_AUTO_DONNEES=str(donnees), PORT=str(port), VINTED_AUTO_SANS_NAVIGATEUR="1",
               PYTHONUTF8="1", **env_en_plus)
    for k in ("ANTHROPIC_API_KEY", "SCALENCY_API_KEY", "ADMIN_PASSWORD", "EMPLOYEE_PASSWORD"):
        if k not in env_en_plus:
            env.pop(k, None)
    p = subprocess.Popen([sys.executable, "-m", "vinted_auto.serveur"], cwd=str(RACINE), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(100):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1):
                return p
        except OSError:
            if p.poll() is not None:
                raise SystemExit("Le site n'a pas démarré :\n" + p.stderr.read().decode())
            time.sleep(0.2)
    raise SystemExit("Le site ne répond pas.")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="va-en-ligne-"))
    pc, enligne = tmp / "pc", tmp / "en-ligne"
    procs = []
    try:
        # ---- 1. Le PC actuel (MONEYMAKER) : quelques données, puis export
        port_pc = port_libre()
        procs.append(demarrer(pc, port_pc, {}))
        local = Client(f"http://127.0.0.1:{port_pc}", {"Host": f"localhost:{port_pc}"})
        code, _ = local.json("POST", "/api/reglages", {"cles": {"SCALENCY_API_KEY": "scal_live_test123456"}, "reglages": {"prix_coef": "2.7"}})
        assert code == 200, code
        (pc / "images" / "scene-compte1.jpg").write_bytes(b"\xff\xd8 image du compte")
        (pc / "images" / "shein").mkdir(exist_ok=True)
        (pc / "images" / "shein" / "cache.jpg").write_bytes(b"cache")
        code, export, h = local.req("GET", "/api/donnees.zip")
        assert code == 200 and "attachment" in h.get("Content-Disposition", ""), code
        noms = zipfile.ZipFile(io.BytesIO(export)).namelist()
        assert "base.sqlite" in noms and ".env" in noms and "images/scene-compte1.jpg" in noms, noms
        assert not any(n.startswith("images/shein/") for n in noms), noms
        ok("Export sur le PC : base, clés et photos des comptes dans un ZIP (sans le cache Shein)")
        procs.pop().terminate()

        # ---- 2. Le site en ligne
        port = port_libre()
        env = {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "mdp-ethan-long", "EMPLOYEE_PASSWORD": "mdp-employee-long"}
        procs.append(demarrer(enligne, port, env))
        base = f"http://127.0.0.1:{port}"
        anonyme = Client(base)
        code, _ = anonyme.json("GET", "/api/etat")
        assert code == 401, code
        ok("En ligne, même depuis le serveur lui-même, rien n'est visible sans mot de passe")

        code, z, _ = anonyme.req("GET", "/extension.zip")
        zz = zipfile.ZipFile(io.BytesIO(z))
        assert code == 200 and "manifest.json" in zz.namelist(), code
        assert json.loads(zz.read("site.json"))["site"] == "https://vinted-auto-test.up.railway.app"
        manifeste = json.loads(zz.read("manifest.json"))
        assert "https://*.up.railway.app/*" in manifeste["host_permissions"]
        ok("Extension téléchargeable depuis le site, déjà réglée sur son adresse https")

        ethan = Client(base)
        code, r = ethan.json("POST", "/api/connexion", {"mot_de_passe": "mdp-ethan-long"})
        assert code == 200 and r["role"] == "admin", (code, r)
        cookie = next(c for c in ethan.jar)
        assert cookie.secure, "cookie sans Secure"
        code, e = ethan.json("GET", "/api/etat")
        assert e["en_ligne"] is True and e["local"] is False, e
        code, m = ethan.json("POST", "/api/maj")
        assert code == 400 and "tout seul" in m["erreur"], m
        ok("Connexion d'Ethan (cookie sécurisé) ; la mise à jour se fait toute seule (bouton désactivé)")

        # ---- 3. Import des données du PC
        moitie = len(export) // 2
        total = len(export)
        code, r = ethan.json("POST", f"/api/donnees?debut=0&total={total}", brut=export[:moitie])
        assert code == 200 and r["recu"] == moitie and not r.get("fini"), (code, r)
        code, r = ethan.json("POST", f"/api/donnees?debut={moitie + 5}&total={total}", brut=export[moitie:])
        assert code == 400, (code, r)      # morceau qui ne suit pas : refusé
        code, r = ethan.json("POST", f"/api/donnees?debut=0&total={total}", brut=export[:moitie])
        code, r = ethan.json("POST", f"/api/donnees?debut={moitie}&total={total}", brut=export[moitie:])
        assert code == 200 and r.get("fini"), (code, r)
        p = procs.pop()
        p.wait(timeout=30)
        assert p.returncode == 42, p.returncode
        procs.append(demarrer(enligne, port, env))
        code, g = ethan.json("GET", "/api/reglages")
        assert code == 200, code
        assert g["reglages"]["prix_coef"] == "2.7", g["reglages"]["prix_coef"]
        assert g["cles"]["SCALENCY_API_KEY"]["rempli"], g["cles"]["SCALENCY_API_KEY"]
        assert (enligne / "images" / "scene-compte1.jpg").exists()
        assert list(enligne.glob("base-avant-import-*.sqlite")), "pas de copie de l'ancienne base"
        ok("Import par morceaux : réglages, clés et photos du PC arrivent sur le site (l'ancienne base est gardée en copie)")

        # ---- 4. L'employée
        elle = Client(base)
        code, r = elle.json("POST", "/api/connexion", {"mot_de_passe": "mdp-employee-long"})
        assert code == 200
        code, e = elle.json("GET", "/api/etat")
        assert e["role"] == "equipe", e["role"]
        assert elle.json("GET", "/api/annonces")[0] == 200
        assert elle.json("GET", "/api/comptes")[0] == 200
        assert elle.json("GET", "/api/a-lire")[0] == 200
        for chemin in ("/api/reglages", "/api/donnees.zip", "/api/maj"):
            assert elle.json("GET", chemin)[0] == 403, chemin
        assert elle.json("POST", "/api/reglages", {"cles": {"SCALENCY_API_KEY": "volee"}})[0] == 403
        ok("L'employée a tout le site (annonces, comptes, lecture Shein), mais ni les Réglages, ni les clés, ni l'export")

        code, j = elle.json("GET", "/api/jeton-extension")
        assert code == 200 and j["jeton"]
        ext = Client(base, {"X-Vinted-Session": j["jeton"], "Origin": "chrome-extension://abcdef"})
        assert ext.json("GET", "/api/a-lire")[0] == 200
        assert ext.json("POST", "/api/shein/brouillon", {"lien": "x"})[0] in (200, 400)
        assert Client(base, {"X-Vinted-Session": "faux"}).json("GET", "/api/a-lire")[0] == 401
        ok("L'extension de son Chrome envoie les fiches avec son jeton (un faux jeton est refusé)")

        assert ethan.json("POST", "/api/reglages", {"reglages": {"employe_acces": "photos"}})[0] == 200
        assert elle.json("GET", "/api/etat")[1]["role"] == "employee"
        assert elle.json("GET", "/api/comptes")[0] == 403
        assert ethan.json("POST", "/api/reglages", {"reglages": {"employe_acces": "tout"}})[0] == 200
        ok("Ethan peut la limiter à la page Photos depuis Réglages (et revenir en arrière)")

        # ---- 5. Essais de mot de passe au hasard
        pirate = Client(base, {"X-Real-IP": "203.0.113.9"})
        codes = [pirate.json("POST", "/api/connexion", {"mot_de_passe": f"essai{i}"})[0] for i in range(11)]
        assert codes[:10] == [401] * 10 and codes[10] == 429, codes
        assert pirate.json("POST", "/api/connexion", {"mot_de_passe": "mdp-ethan-long"})[0] == 429
        assert Client(base).json("POST", "/api/connexion", {"mot_de_passe": "mdp-ethan-long"})[0] == 200
        ok("Après 10 mots de passe faux, cette adresse est bloquée 15 minutes (les autres non)")

        # ---- 6. Chez Railway sans volume : on prévient au lieu de remplir le disque du conteneur
        for p in procs:
            p.terminate()
        procs.clear()
        port2 = port_libre()
        procs.append(demarrer(tmp / "sans-volume", port2, {"RAILWAY_ENVIRONMENT": "production", "ADMIN_PASSWORD": "mdp-ethan-long"}))
        c = Client(f"http://127.0.0.1:{port2}")
        assert c.json("POST", "/api/connexion", {"mot_de_passe": "mdp-ethan-long"})[0] == 200
        assert c.json("GET", "/api/etat")[1]["volume_manquant"] is True
        code, r = c.json("POST", f"/api/donnees?debut=0&total={len(export)}", brut=export)
        assert code == 400 and "volume" in r["erreur"], (code, r)
        ok("Chez Railway sans volume : bandeau rouge et import refusé avec la marche à suivre")

        print("\n  TOUT EST OK")
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
