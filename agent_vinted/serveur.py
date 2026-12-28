"""Le logiciel : sa fenêtre (http://127.0.0.1:8010, ce PC seulement), le fil qui pilote Brave, et celui qui écoute le site."""
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import VERSION, recettes, recherche, site
from .navigateur import PAUSE, Blocage, ErreurPage, Navigateur, brave_exe

PORT = int(os.environ.get("AGENT_PORT", "8010"))
DEPART = os.environ.get("AGENT_ADRESSE", "https://www.vinted.fr/")
DOSSIER = Path(os.environ.get("AGENT_DOSSIER") or Path.home() / "VintedAuto-donnees" / "agent")
OPTIONS = json.loads(os.environ.get("AGENT_NAVIGATEUR") or "{}")      # réservé aux tests : navigateur sans fenêtre
RYTHME = float(os.environ.get("AGENT_RYTHME", "3"))                    # secondes entre deux demandes au site
PAGE = Path(__file__).with_name("page.html")
NOMS = {"verifier": "Vérification", "bordereau": "Bordereau d'envoi", "recherche": "Recherche produits"}


class Etat:
    """Ce que la fenêtre montre, partagé entre les fils. « garde » est écrit sur le disque."""

    def __init__(self):
        self.verrou = threading.RLock()
        self.lignes, self.numero = [], 0
        self.occupe, self.travaille, self.arret = False, False, threading.Event()     # occupe : réservé ; travaille : ordre en cours
        self.brave, self.site_ok, self.site_erreur = False, False, ""
        self.garde = {"compte": "", "connecte": False, "site": "", "jeton": "", "blocage": "", "a_rendre": []}
        try:
            self.garde.update(json.loads((DOSSIER / "etat.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def retenir(self, **valeurs):
        with self.verrou:
            self.garde.update(valeurs)
            tmp = DOSSIER / "etat.tmp"
            tmp.write_text(json.dumps(self.garde, ensure_ascii=False), encoding="utf-8")
            tmp.replace(DOSSIER / "etat.json")

    def dire(self, texte: str, genre: str = "info"):
        with self.verrou:
            self.numero += 1
            self.lignes = (self.lignes + [{"n": self.numero, "quand": time.strftime("%H:%M:%S"), "genre": genre, "texte": texte}])[-200:]
            with (DOSSIER / "journal.log").open("a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{genre}] {texte}\n")

    def empechement(self) -> str:
        """Pourquoi ce PC ne peut pas prendre d'ordre maintenant ('' = prêt)."""
        g = self.garde
        if not g["compte"]:
            return "Crée d'abord le profil dans le logiciel Agent Vinted."
        if g["blocage"]:
            return "L'agent est bloqué. " + g["blocage"] + " Règle-le dans Brave, puis clique sur « C'est réglé » dans le logiciel."
        if not g["connecte"]:
            return "Connecte-toi à Vinted dans Brave, puis clique sur « Je suis connecté » dans le logiciel."
        return "Le logiciel est occupé." if self.occupe else ""


class Pilote(threading.Thread):
    """Seul ce fil touche à Brave. Un ordre à la fois."""

    def __init__(self, etat: Etat):
        super().__init__(daemon=True)
        self.etat, self.file = etat, queue.Queue()
        self.nav = Navigateur(DOSSIER / "brave", DEPART, float(os.environ.get("AGENT_PAUSE", PAUSE)), OPTIONS)

    def run(self):
        while True:
            try:
                ordre = self.file.get(timeout=0.3)
            except queue.Empty:
                try:
                    self.etat.brave = self.nav.battre()
                except Exception:  # noqa : fenêtre fermée par Ethan
                    self.etat.brave = False
                continue
            if ordre == "quitter":
                self.nav.fermer()
                return
            try:
                self.etat.travaille = ordre != "ouvrir"
                self._ouvrir() if ordre == "ouvrir" else self._executer(ordre)
            finally:
                self.etat.occupe = self.etat.travaille = False

    def _ouvrir(self):
        try:
            self.nav.ouvrir()
            self.nav.page.bring_to_front()
        except Exception as e:  # noqa
            self.etat.dire(str(e)[:300], "erreur")

    def _executer(self, ordre: dict):
        etat, nav = self.etat, self.nav

        def dire(texte):
            if etat.arret.is_set():
                raise ErreurPage("Arrêté par toi.")
            etat.dire(texte)
            rendre(etat, ordre["id"], "en_cours", texte)
        etat.dire(f"Ordre reçu : {NOMS.get(ordre['type'], ordre['type'])} · {ordre['titre']}{' (' + ordre['acheteur'] + ')' if ordre['acheteur'] else ''}", "ordre")
        try:
            action = recettes.ACTIONS.get(ordre["type"])
            if ordre["type"] == "recherche":
                def action(nav, ordre, dire):
                    recherche.chercher(nav, ordre, dire, lambda corps: demander(etat, corps))
            if not action:
                raise recettes.Fin("echec", "Ce logiciel ne connaît pas cette action : installe la dernière version.")
            if ordre["compte"].lower() != etat.garde["compte"].lower():
                raise recettes.Fin("echec", "Cet ordre est pour un autre compte.")
            nav.ouvrir()
            action(nav, ordre, dire)
            fin = ("incertain", "L'action s'est arrêtée sans résultat.")
        except recettes.Fin as e:
            fin = (e.etat, e.message)
            if "pas connecté" in e.message:
                etat.retenir(connecte=False)
        except Blocage as e:
            etat.retenir(blocage=str(e))
            fin = ("bloque", f"{e} J'ai tout arrêté : règle ça toi-même dans Brave.")
        except ErreurPage as e:
            fin = ("echec", str(e))
        except Exception as e:  # noqa
            fin = ("incertain", f"Erreur inattendue ({type(e).__name__}) : {str(e)[:200]}. Regarde la conversation dans Brave.")
            if ordre["type"] == "recherche":      # rien n'a été cliqué : aucun doute sur Vinted
                fin = ("echec", f"Erreur inattendue ({type(e).__name__}) : {str(e)[:200]}.")
        if fin[0] not in ("fait", "deja"):
            f = nav.capture(DOSSIER / "captures")
            if f:
                etat.dire(f"Capture gardée sur ce PC : {f}")
        etat.dire(fin[1], "ok" if fin[0] in ("fait", "deja") else "erreur")
        rendre(etat, ordre["id"], *fin)


def rendre(etat: Etat, id_: int, statut: str, message: str):
    """Dit au site où en est l'ordre. Un résultat final non reçu est gardé et renvoyé plus tard, même après un redémarrage."""
    g = etat.garde
    try:
        site.appeler(g["site"], "etat", {"id": id_, "etat": statut, "message": message}, g["jeton"])
    except site.ErreurSite:
        if statut != "en_cours":
            with etat.verrou:
                etat.retenir(a_rendre=g["a_rendre"] + [[id_, statut, message]])


def demander(etat: Etat, corps: dict) -> dict:
    """Recherche produits : envoie une page lue au site, qui la fait trier par l'IA (jusqu'à 2 minutes) et donne la page suivante."""
    g = etat.garde
    for essai in range(3):
        try:
            return site.appeler(g["site"], "recherche", corps, g["jeton"], 200)
        except site.ErreurSite as e:
            if e.http not in (0, 502, 503, 504) or essai == 2:      # le site redémarre parfois quelques secondes
                raise ErreurPage(str(e))
            time.sleep(RYTHME * 4)


class Ecoute(threading.Thread):
    """Demande au site s'il y a un ordre, toutes les quelques secondes."""

    def __init__(self, etat: Etat, pilote: Pilote):
        super().__init__(daemon=True)
        self.etat, self.pilote = etat, pilote

    def run(self):
        while True:
            try:
                self.tour()
            except site.ErreurSite as e:
                self.etat.site_ok, self.etat.site_erreur = False, str(e)
                if e.http == 401:
                    self.etat.retenir(jeton="", a_rendre=[])
            except Exception as e:  # noqa : l'écoute ne doit jamais mourir
                self.etat.site_ok, self.etat.site_erreur = False, f"Erreur : {str(e)[:200]}"
            time.sleep(RYTHME)

    def tour(self):
        etat = self.etat
        g = etat.garde
        if not g["jeton"]:
            etat.site_ok = False
            return
        while g["a_rendre"]:
            id_, statut, message = g["a_rendre"][0]
            site.appeler(g["site"], "etat", {"id": id_, "etat": statut, "message": message}, g["jeton"])
            with etat.verrou:
                etat.retenir(a_rendre=g["a_rendre"][1:])
        # Le PC est réservé avant de demander : Ethan ne peut pas changer de profil entre la demande et l'ordre
        with etat.verrou:
            raison = etat.empechement()
            if not raison:
                etat.occupe = True
        ordre = None
        try:
            r = site.appeler(g["site"], "attendre", {"compte": g["compte"], "pret": not raison, "raison": raison, "version": VERSION}, g["jeton"])
            etat.site_ok, etat.site_erreur = True, ""
            ordre = r.get("ordre")
        finally:
            if not raison and not ordre:
                etat.occupe = False
        if ordre:
            etat.arret.clear()
            self.pilote.file.put(ordre)


ETAT = PILOTE = None
VU = {"fenetre": time.time()}


class Fenetre(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _rendre(self, code, corps, genre="application/json; charset=utf-8"):
        corps = corps if isinstance(corps, bytes) else json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", genre), ("Content-Length", str(len(corps))), ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corps)

    def _local(self) -> bool:
        """Refuse un autre site qui essaierait de donner des ordres à l'agent."""
        permis = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        origine = self.headers.get("Origin")
        return self.headers.get("Host") in permis and (not origine or origine.removeprefix("http://") in permis)

    def do_GET(self):
        if not self._local():
            return self._rendre(403, {"erreur": "interdit"})
        if self.path == "/":
            return self._rendre(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/etat":
            VU["fenetre"] = time.time()
            e, g = ETAT, ETAT.garde
            return self._rendre(200, {
                "version": VERSION, "compte": g["compte"], "connecte": g["connecte"], "blocage": g["blocage"], "travaille": e.travaille,
                "brave": e.brave, "brave_installe": bool(OPTIONS or brave_exe()), "lie": bool(g["jeton"]), "site": g["site"],
                "site_ok": e.site_ok, "site_erreur": e.site_erreur, "lignes": e.lignes, "dossier": str(DOSSIER)})
        self._rendre(404, {"erreur": "introuvable"})

    def do_POST(self):
        if not self._local() or self.headers.get("X-Agent") != "1":
            return self._rendre(403, {"erreur": "interdit"})
        try:
            d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 20_000)) or b"{}")
            message = self._agir(self.path, d)
        except site.ErreurSite as e:
            message = str(e)
        except ValueError:
            message = "Demande illisible."
        self._rendre(400 if message else 200, {"erreur": message} if message else {"ok": True})

    def _agir(self, chemin: str, d: dict) -> str:
        """Renvoie la raison du refus, ou '' si c'est fait."""
        e = ETAT
        if chemin == "/arret":
            e.arret.set()
            return ""
        if chemin == "/debloquer":
            e.retenir(blocage="")
            return ""
        if chemin == "/connecte":
            e.retenir(connecte=True)
            e.dire("Profil prêt.", "ok")
            return ""
        if chemin == "/relier":
            adresse, jeton = site.relier(str(d.get("cle") or ""))
            e.retenir(site=adresse, jeton=jeton, a_rendre=[])
            e.dire(f"Relié à {adresse}", "ok")
            return ""
        for _ in range(20):      # l'écoute réserve le PC une fraction de seconde à chaque demande : on patiente un peu
            with e.verrou:
                if not e.occupe:
                    e.occupe = True
                    break
            time.sleep(0.1)
        else:
            return "L'agent travaille : attends la fin ou clique sur Arrêter."
        if chemin == "/ouvrir":
            if e.garde["compte"]:
                PILOTE.file.put("ouvrir")
                return ""
            e.occupe = False
            return "Crée d'abord le profil."
        try:
            if chemin == "/profil":
                compte = str(d.get("compte") or "").strip().lstrip("@")
                if not re.fullmatch(r"[A-Za-z0-9._-]{2,40}", compte):
                    return "Écris le nom du compte Vinted, comme sur ton profil."
                if e.garde["compte"]:
                    return "Un profil existe déjà."
                e.retenir(compte=compte, connecte=False, blocage="")
                e.dire(f"Profil {compte} créé.", "ok")
                return ""
            if chemin == "/profil/supprimer":
                if e.brave:
                    return "Ferme d'abord la fenêtre Brave de l'agent."
                shutil.rmtree(DOSSIER / "brave", ignore_errors=True)
                e.retenir(compte="", connecte=False, blocage="")
                e.dire("Profil supprimé de ce PC. Le compte Vinted n'a pas changé.")
                return ""
            return "Adresse inconnue."
        finally:
            e.occupe = False


def ouvrir_fenetre():
    """La fenêtre du logiciel : Edge (présent sur tous les Windows) sans barre d'adresse. Renvoie son processus, ou None."""
    adresse = f"http://127.0.0.1:{PORT}/"
    for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES")):
        edge = Path(base or "-") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if edge.exists():
            return subprocess.Popen([str(edge), f"--app={adresse}", f"--user-data-dir={DOSSIER / 'fenetre'}", "--no-first-run",
                                     "--no-default-browser-check", "--window-size=760,860"])
    webbrowser.open(adresse)
    return None


def main():
    global ETAT, PILOTE
    DOSSIER.mkdir(parents=True, exist_ok=True)
    sans_fenetre = bool(os.environ.get("AGENT_SANS_FENETRE"))
    ThreadingHTTPServer.allow_reuse_address = os.name != "nt"      # sous Windows, deux logiciels pourraient sinon prendre le même port
    try:
        serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Fenetre)
    except OSError:             # déjà lancé : on montre sa fenêtre
        ouvrir_fenetre()
        return
    ETAT = Etat()
    PILOTE = Pilote(ETAT)
    PILOTE.start()
    Ecoute(ETAT, PILOTE).start()
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        if sans_fenetre:
            threading.Event().wait()
        debut, fenetre = time.time(), ouvrir_fenetre()
        if fenetre:
            fenetre.wait()
        # Edge a rendu la main tout de suite (fenêtre confiée à un Edge déjà ouvert) : on s'arrête quand elle ne donne plus signe de vie
        if not fenetre or time.time() - debut < 10:
            VU["fenetre"] = time.time()
            while time.time() - VU["fenetre"] < 150:
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    ETAT.arret.set()
    PILOTE.file.put("quitter")
    PILOTE.join(20)


if __name__ == "__main__":
    main()
