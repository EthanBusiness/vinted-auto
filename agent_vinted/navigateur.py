"""La fenêtre Brave de l'agent : visible, un seul profil, celui où Ethan se connecte lui-même.

Le navigateur se déclare normalement comme piloté par un logiciel, et rien n'est fait pour le cacher.
Si Vinted montre un captcha ou un blocage, on lève Blocage et tout s'arrête.
"""
import os
import time
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import Error as ErreurPlaywright
from playwright.sync_api import sync_playwright

from . import garde

PAUSE = 2.0             # secondes entre deux gestes : l'agent ne va jamais plus vite


class ErreurPage(Exception):
    """Le geste n'a pas marché."""


class Blocage(Exception):
    """Captcha, vérification ou compte bloqué : on s'arrête et on prévient Ethan."""


def brave_exe():
    for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = Path(base) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
            if p.exists():
                return str(p)
    return ""


# Lit la page : éléments utilisables (gardés pour cliquer exactement dessus), texte visible, fenêtre ouverte par-dessus,
# et « avis » = ce que dit Vinted lui-même (titres, alertes, fenêtres), sans les messages des acheteurs.
LIRE = r"""() => {
  const net = s => (s || "").replace(/\s+/g, " ").trim();
  const visible = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 &&
    (!e.checkVisibility || e.checkVisibility({checkVisibilityCSS: true})); };
  const CHOIX = "a[href], button, input, summary, [role=button], [role=radio], [role=checkbox], [role=tab], [role=menuitem]";
  const genre = e => {
    const t = e.tagName, role = e.getAttribute("role"), type = (e.type || "").toLowerCase();
    if (["radio", "checkbox"].includes(role) || (t === "INPUT" && ["radio", "checkbox"].includes(type))) return "case";
    if (t === "INPUT") return ["submit", "button"].includes(type) ? "bouton" : "";
    return t === "A" ? "lien" : "bouton";
  };
  const decrire = e => {
    const par = (e.getAttribute("aria-labelledby") || "").split(/\s+/).map(i => document.getElementById(i)?.innerText);
    const textes = [...new Set([e.innerText, e.getAttribute("aria-label"), ...par, ...[...(e.labels || [])].map(l => l.innerText),
      e.tagName === "INPUT" && e.type !== "radio" && e.type !== "checkbox" ? e.value : "", e.title].map(net).filter(Boolean))];
    return {genre: genre(e), textes, texte: textes.join(" | ").slice(0, 300), href: e.tagName === "A" ? e.href : "",
      inactif: !!e.disabled || e.getAttribute("aria-disabled") === "true"};
  };
  const fenetres = [...document.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open]")].filter(visible);
  const fenetre = fenetres[fenetres.length - 1];
  // Une fenêtre ouverte cache le reste : on ne regarde plus que ses boutons
  const elements = [...(fenetre || document).querySelectorAll(CHOIX)].filter(e => genre(e) &&
    (visible(e) || (genre(e) === "case" && [...(e.labels || [])].some(visible))));
  const avis = [...document.querySelectorAll("h1, h2, h3, [role=alert], [role=status]")].filter(visible).map(e => e.innerText);
  return {elements, infos: elements.map(decrire), decrire, texte: document.body.innerText,
    fenetre: fenetre ? fenetre.innerText || " " : "", avis: [...avis, ...fenetres.map(f => f.innerText)].join("\n").slice(0, 8000)};
}"""

SIGNES = r"""() => ({
  cadres: [...document.querySelectorAll("iframe, script[src]")].map(f => f.src || "").join(" "),
  titres: [document.title, ...[...document.querySelectorAll("h1, h2, [role=dialog], [role=alert]")].map(e => e.innerText || "")]
    .join("\n").slice(0, 5000),
  court: (document.body?.innerText || "").length < 1500 ? document.body?.innerText || "" : ""})"""
CADRES_CAPTCHA = ("captcha-delivery.com/captcha", "geo.captcha-delivery.com", "challenges.cloudflare.com",
                  "hcaptcha.com/captcha", "recaptcha/api2/bframe")
PHRASES_CAPTCHA = ("verifiez que vous etes humain", "verification que vous etes humain", "vous n'etes pas un robot",
                   "are you a robot", "verify you are human", "just a moment", "access denied", "acces refuse",
                   "activite inhabituelle", "trop de tentatives", "too many requests")
PHRASES_COMPTE = ("compte a ete bloque", "compte est bloque", "compte bloque", "compte a ete suspendu",
                  "compte est suspendu", "compte a ete banni", "verifie ton identite", "verifiez votre identite",
                  "confirme ton identite")


class Navigateur:
    def __init__(self, dossier: Path, depart: str, pause: float = PAUSE, options: dict = None):
        self.dossier, self.depart, self.pause, self.options = dossier, depart, pause, options or {}
        self.pw = self.contexte = self.page = None
        self.nom = "Vinted"      # site ouvert, pour les messages (Shein ou Temu pendant une recherche produits)
        self.statut = 200
        self._vue, self.infos, self.texte, self.fenetre, self.avis = None, [], "", "", ""

    # ------------------------------------------------------------ ouverture

    def ouvrir(self):
        """Ouvre Brave s'il ne l'est pas déjà."""
        if self.page and self.ouvert():
            return
        self.fermer()
        options = dict(self.options)
        if "executable_path" not in options:
            options["executable_path"] = brave_exe()
            if not options["executable_path"]:
                raise ErreurPage("Brave n'est pas installé sur ce PC. Installe-le depuis brave.com, puis réessaie.")
        self.pw = sync_playwright().start()
        try:
            self.contexte = self.pw.chromium.launch_persistent_context(
                str(self.dossier), **{"headless": False, "no_viewport": True, "chromium_sandbox": True, **options})
        except ErreurPlaywright as e:
            self.fermer()
            raise ErreurPage(f"Impossible d'ouvrir Brave : {str(e).splitlines()[0][:200]}")
        self.contexte.on("response", self._noter_statut)
        self.page = self.contexte.pages[0] if self.contexte.pages else self.contexte.new_page()
        try:
            self.page.goto(self.depart, wait_until="domcontentloaded")
        except ErreurPlaywright as e:
            raise ErreurPage(f"Vinted ne s'ouvre pas : {str(e).splitlines()[0][:200]}")

    def ouvert(self) -> bool:
        try:
            pages = [p for p in self.contexte.pages if not p.is_closed()] if self.contexte else []
            if not pages:
                return False
            if self.page not in pages:
                self.page = pages[-1]
            self.page.title()
            return True
        except ErreurPlaywright:
            return False

    def fermer(self):
        for objet, geste in ((self.contexte, "close"), (self.pw, "stop")):
            try:
                if objet:
                    getattr(objet, geste)()
            except Exception:  # noqa : déjà fermé par Ethan
                pass
        self.pw = self.contexte = self.page = None

    def battre(self) -> bool:
        """Laisse vivre le navigateur entre deux ordres. Faux si la fenêtre est fermée."""
        if self.page and self.ouvert():
            self.page.wait_for_timeout(50)
            return True
        return False

    def _noter_statut(self, r):
        try:
            if r.request.is_navigation_request() and self.page and r.frame == self.page.main_frame:
                self.statut = r.status
        except ErreurPlaywright:
            pass

    # ------------------------------------------------------------ lecture

    def verifier_blocage(self):
        if self.statut in (403, 429):
            raise Blocage(f"{self.nom} a refusé la page (code {self.statut}).")
        s = self.page.evaluate(SIGNES)
        if any(c in s["cadres"] for c in CADRES_CAPTCHA):
            raise Blocage(f"{self.nom} affiche une vérification anti-robot (captcha).")
        texte = garde.simple(s["titres"] + "\n" + s["court"])
        if any(p in texte for p in PHRASES_COMPTE):
            raise Blocage(f"{self.nom} affiche un blocage ou une vérification du compte.")
        if any(p in texte for p in PHRASES_CAPTCHA):
            raise Blocage(f"{self.nom} affiche une vérification anti-robot.")

    def lire(self):
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=15000)
            self.verifier_blocage()
            self._vue = self.page.evaluate_handle(LIRE)
            for k in ("infos", "texte", "fenetre", "avis"):
                setattr(self, k, self._vue.get_property(k).json_value())
        except ErreurPlaywright as e:
            raise ErreurPage(f"Page illisible : {str(e).splitlines()[0][:200]}")

    def attendre(self, condition, secondes: float = 10):
        """Relit la page jusqu'à ce que la condition soit vraie, ou que le temps soit passé."""
        fin = time.time() + secondes
        while not condition() and time.time() < fin:
            self.page.wait_for_timeout(400)
            self.lire()

    def element(self, n: int) -> dict:
        return self.infos[n - 1]

    def capture(self, dossier: Path) -> str:
        """Photo de la page, gardée seulement sur ce PC."""
        try:
            dossier.mkdir(parents=True, exist_ok=True)
            f = dossier / time.strftime("%Y-%m-%d_%H-%M-%S.png")
            self.page.screenshot(path=str(f), timeout=10000)
            for vieux in sorted(dossier.glob("*.png"))[:-30]:
                vieux.unlink()
            return str(f)
        except Exception:  # noqa : la capture est un plus, jamais un échec
            return ""

    # ------------------------------------------------------------ gestes

    def _geste(self, action):
        time.sleep(self.pause)
        self.statut = 200
        try:
            action()
            self.page.wait_for_timeout(500)
        except ErreurPlaywright as e:
            raise ErreurPage(f"Le geste n'a pas marché : {str(e).splitlines()[0][:200]}")
        self.lire()
        if not garde.adresse_permise(self.page.url, self.depart):
            raise ErreurPage(f"{self.nom} a ouvert une page où je n'ai pas le droit d'aller ({self.page.url[:100]}).")

    def cliquer(self, n: int):
        """Clique, seulement si l'élément est toujours celui qui a été lu et que garde.py le permet."""
        lu = self.element(n)
        if not garde.clic_permis(lu, self.depart):
            raise ErreurPage(f"Bouton interdit : « {lu['texte'][:80]} ».")
        try:
            actuel = self._vue.evaluate("(v, i) => v.elements[i].isConnected ? v.decrire(v.elements[i]) : null", n - 1)
        except ErreurPlaywright:
            actuel = None
        if actuel != lu:
            raise ErreurPage("La page a changé pendant l'action.")
        if lu["inactif"]:
            raise ErreurPage(f"Le bouton « {lu['texte'][:80]} » est inactif.")
        el = self._vue.get_property("elements").get_property(str(n - 1)).as_element()
        if lu["genre"] == "case" and not el.is_visible():      # vraie case cachée derrière un dessin : on clique sur son étiquette
            el = el.evaluate_handle("e => [...e.labels].find(l => l.getBoundingClientRect().width > 0)").as_element()
        self._geste(lambda: el.click(timeout=8000))

    def aller(self, chemin: str):
        url = urljoin(self.depart, chemin)
        if not garde.adresse_permise(url, self.depart):
            raise ErreurPage("Adresse interdite.")
        self._geste(lambda: self.page.goto(url, wait_until="domcontentloaded", timeout=30000))
