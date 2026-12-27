"""La petite page de l'agent (http://127.0.0.1:8010), visible seulement depuis ce PC."""
import json
import os
import queue
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from vinted_auto import config

from .cerveau import MODELE, MODELES, Agent, Arret, Blocage, ErreurClaude
from .navigateur import PAUSE, ErreurPage, Navigateur

PORT = int(os.environ.get("AGENT_PORT", "8010"))
DEPART = os.environ.get("AGENT_ADRESSE", "https://www.vinted.fr/")
DOSSIER = config.DONNEES / "agent"
PHOTOS = DOSSIER / "photos"
FICHIER_ETAT = DOSSIER / "etat.json"
JOURNAL = DOSSIER / "journal.log"
PAGE = Path(__file__).with_name("page.html")


class Liaison:
    """Ce que voit et décide Ethan. Partagé entre la page (serveur) et l'agent (son propre fil)."""

    def __init__(self):
        self.verrou = threading.Lock()
        self.lignes, self.attente, self.reponse = [], None, None
        self.en_cours, self.arret = False, threading.Event()
        self.battre = lambda: None
        self.garde = {"blocage": "", "modele": MODELE}
        try:
            self.garde.update(json.loads(FICHIER_ETAT.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        if self.garde["modele"] not in MODELES:
            self.garde["modele"] = MODELE
        self.lecture_seule = True       # toujours au démarrage : Ethan autorise les actions quand il le veut

    def retenir(self, **valeurs):
        self.garde.update(valeurs)
        FICHIER_ETAT.write_text(json.dumps(self.garde, ensure_ascii=False), encoding="utf-8")

    def dire(self, genre: str, texte: str):
        with self.verrou:
            self.lignes.append({"genre": genre, "texte": texte})
        with JOURNAL.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{genre}] {texte}\n")

    def verifier_arret(self):
        if self.arret.is_set():
            raise Arret()

    def _attendre(self, genre: str, texte: str):
        with self.verrou:
            self.attente, self.reponse = {"id": time.time_ns() // 1000, "genre": genre, "texte": texte}, None
        try:
            while True:
                self.verifier_arret()
                with self.verrou:
                    if self.reponse is not None:
                        return self.reponse
                self.battre()
                time.sleep(0.2)
        finally:
            with self.verrou:
                self.attente = None

    def accord(self, texte: str) -> bool:
        oui = self._attendre("accord", texte) is True
        self.dire("accord", ("Tu as dit oui : " if oui else "Tu as dit non : ") + texte.splitlines()[0])
        return oui

    def question(self, texte: str) -> str:
        self.dire("agent", texte)
        r = str(self._attendre("question", texte))
        self.dire("ethan", r)
        return r

    def repondre(self, ident, valeur) -> bool:
        with self.verrou:
            if not self.attente or self.attente["id"] != ident or self.reponse is not None:
                return False
            self.reponse = valeur
            return True


def client_claude():
    import anthropic
    cle = config.get("ANTHROPIC_API_KEY")
    if not cle:
        raise ErreurClaude("Il manque ta clé Claude (Anthropic) : colle-la en haut de la page.")
    return anthropic.Anthropic(api_key=cle, max_retries=3, timeout=180)


def options_navigateur():
    """Réservé aux tests : navigateur sans fenêtre."""
    return json.loads(os.environ.get("AGENT_NAVIGATEUR") or "{}")


class Travail(threading.Thread):
    """Seul ce fil touche au navigateur. Une demande à la fois."""

    def __init__(self, liaison: Liaison):
        super().__init__(daemon=True)
        self.liaison, self.file = liaison, queue.Queue()
        self.nav = Navigateur(DOSSIER / "navigateur", DEPART, float(os.environ.get("AGENT_PAUSE", PAUSE)), options_navigateur())
        self.historique = []
        liaison.battre = self.nav.battre

    def run(self):
        while True:
            try:
                demande = self.file.get(timeout=0.5)
            except queue.Empty:
                try:
                    self.nav.battre()
                except Exception:  # noqa : fenêtre fermée par Ethan
                    pass
                continue
            try:
                self._traiter(demande)
            finally:
                self.liaison.en_cours = False

    def _traiter(self, demande):
        li, agent = self.liaison, None
        try:
            self.nav.ouvrir()
            if demande is None:
                return li.dire("info", "Chrome est ouvert. Connecte-toi à ton compte Vinted dans cette fenêtre, une seule fois.")
            agent = Agent(client_claude(), self.nav, PHOTOS, li, li.garde["modele"], li.lecture_seule)
            reponse = agent.faire(demande, self.historique[-4:])
            self.historique.append((demande, reponse))
            li.dire("agent", reponse)
        except Arret:
            li.dire("info", "Arrêté. Ce qui était déjà fait sur Vinted reste fait.")
        except Blocage as e:
            li.retenir(blocage=str(e))
            li.dire("erreur", f"{e} J'ai tout arrêté. Regarde la fenêtre Chrome et règle ça toi-même.")
        except (ErreurPage, ErreurClaude) as e:
            li.dire("erreur", str(e))
        except Exception as e:  # noqa
            li.dire("erreur", f"Erreur inattendue : {type(e).__name__} : {str(e)[:300]}")
        if agent:
            li.dire("cout", f"Coût Claude de cette demande : environ {agent.cout:.2f} $")


LIAISON = TRAVAIL = None


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _rendre(self, code, corps, genre="application/json; charset=utf-8"):
        corps = corps if isinstance(corps, bytes) else json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", genre), ("Content-Length", str(len(corps))), ("Cache-Control", "no-store"),
                     ("X-Frame-Options", "DENY")):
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
        chemin, _, params = self.path.partition("?")
        if chemin == "/":
            return self._rendre(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if chemin == "/etat":
            depuis = int(params.removeprefix("depuis=") or 0) if params.removeprefix("depuis=").isdigit() else 0
            li = LIAISON
            with li.verrou:
                return self._rendre(200, {
                    "lignes": li.lignes[depuis:], "total": len(li.lignes), "attente": li.attente if li.reponse is None else None,
                    "en_cours": li.en_cours, "lecture_seule": li.lecture_seule, "blocage": li.garde["blocage"],
                    "modele": li.garde["modele"], "modeles": {k: v[0] for k, v in MODELES.items()},
                    "cle": bool(config.get("ANTHROPIC_API_KEY")), "photos": str(PHOTOS)})
        self._rendre(404, {"erreur": "introuvable"})

    def do_POST(self):
        if not self._local() or self.headers.get("X-Agent") != "1":
            return self._rendre(403, {"erreur": "interdit"})
        try:
            d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 100_000)) or b"{}")
        except ValueError:
            return self._rendre(400, {"erreur": "Demande illisible."})
        li = LIAISON
        if self.path in ("/demande", "/ouvrir"):
            texte = str(d.get("texte") or "").strip() if self.path == "/demande" else None
            if texte == "":
                return self._rendre(400, {"erreur": "Écris ta demande."})
            if texte and li.garde["blocage"]:
                return self._rendre(409, {"erreur": "Règle d'abord le blocage Vinted."})
            with li.verrou:
                if li.en_cours:
                    return self._rendre(409, {"erreur": "L'agent travaille déjà."})
                li.en_cours = True
            li.arret.clear()
            if texte:
                li.dire("ethan", texte)
            TRAVAIL.file.put(texte)
        elif self.path == "/reponse":
            if not li.repondre(d.get("id"), d.get("valeur")):
                return self._rendre(409, {"erreur": "Cette question n'attend plus de réponse."})
        elif self.path == "/arret":
            li.arret.set()
        elif self.path == "/reglages":
            if li.en_cours:
                return self._rendre(409, {"erreur": "Attends la fin de la demande en cours."})
            if isinstance(d.get("lecture_seule"), bool):
                li.lecture_seule = d["lecture_seule"]
            if d.get("modele") in MODELES:
                li.retenir(modele=d["modele"])
            if d.get("cle"):
                config.enregistrer_env({"ANTHROPIC_API_KEY": str(d["cle"])})
        elif self.path == "/debloquer":
            li.retenir(blocage="")
        else:
            return self._rendre(404, {"erreur": "introuvable"})
        self._rendre(200, {"ok": True})


def main():
    global LIAISON, TRAVAIL
    PHOTOS.mkdir(parents=True, exist_ok=True)
    try:
        serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError:
        print("  L'agent est déjà lancé : j'ouvre sa page.")
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
        return
    LIAISON = Liaison()
    TRAVAIL = Travail(LIAISON)
    TRAVAIL.start()
    print(f"\n  Agent Vinted prêt : http://127.0.0.1:{PORT}/\n  Garde cette fenêtre ouverte. Ferme-la pour tout arrêter.\n")
    if not os.environ.get("AGENT_SANS_PAGE"):
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
