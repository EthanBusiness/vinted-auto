"""Le Chrome de l'agent : visible, un seul profil, celui où Ethan se connecte lui-même.

Chrome affiche normalement qu'il est contrôlé par un logiciel, et rien n'est fait pour le cacher.
Si Vinted montre un captcha ou un blocage, on lève Blocage et tout s'arrête.
"""
import time
from pathlib import Path

from playwright.sync_api import Error as ErreurPlaywright
from playwright.sync_api import sync_playwright

from . import garde

PAUSE = 2.0             # secondes entre deux gestes : l'agent ne va jamais plus vite
TAILLE_PARTIE = 14000   # caractères de page envoyés à Claude à la fois


class ErreurPage(Exception):
    """Le geste n'a pas marché : Claude lit la raison et s'adapte."""


class Blocage(Exception):
    """Captcha, vérification ou compte bloqué : on s'arrête et on prévient Ethan."""


# Lit la page : texte visible + éléments numérotés. Garde les éléments eux-mêmes pour cliquer exactement dessus.
LIRE = r"""() => {
  const net = s => (s || "").replace(/\s+/g, " ").trim();
  const visible = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 &&
    (!e.checkVisibility || e.checkVisibility({checkOpacity: false, checkVisibilityCSS: true})); };
  const genre = e => {
    const t = e.tagName, role = e.getAttribute("role"), type = (e.type || "").toLowerCase();
    if (t === "INPUT" && type === "file") return "fichier";
    if (t === "INPUT" && type === "hidden") return "";
    if (role === "switch" || (t === "INPUT" && (type === "checkbox" || type === "radio")) || role === "checkbox" || role === "radio")
      return role === "switch" ? "interrupteur" : "case";
    if (t === "INPUT" && ["submit", "button", "image", "reset"].includes(type)) return "bouton";
    if (t === "SELECT") return "liste";
    if (t === "INPUT" || t === "TEXTAREA" || e.isContentEditable && e.getAttribute("contenteditable") !== null) return "champ";
    if (t === "A" && e.href) return "lien";
    if (t === "BUTTON" || t === "SUMMARY" || ["button", "tab", "menuitem", "option", "link"].includes(role)) return "bouton";
    return "";
  };
  const decrire = (e, g) => {
    const etiquettes = e.labels ? [...e.labels].map(l => l.innerText) : [];
    const par = (e.getAttribute("aria-labelledby") || "").split(/\s+/).map(i => document.getElementById(i)?.innerText);
    const contenu = ["champ", "liste", "fichier"].includes(g) ? "" : (e.innerText || (e.tagName === "INPUT" ? e.value : ""));
    const noms = [e.getAttribute("aria-label"), ...par, ...etiquettes, contenu, e.placeholder, e.title,
                  ...[...e.querySelectorAll("img[alt]")].map(i => i.alt)].map(net).filter(Boolean);
    const f = e.form || e.closest("form"), type = (e.type || "").toLowerCase();
    const recherche = type === "search" || e.getAttribute("role") === "searchbox" || !!e.closest("[role=search]") ||
      /search/i.test((f && f.getAttribute("action")) || "") || e.name === "search_text";
    const auto = e.autocomplete || "";
    const secret = type === "password" || /^cc-|password|one-time-code/.test(auto) ||
      /password|card|cvv|cvc|iban/i.test((e.name || "") + " " + (e.id || ""));
    return {genre: g, texte: [...new Set(noms)].join(" | ").slice(0, 300), href: g === "lien" ? e.href : "", recherche, secret,
      envoi: g === "bouton" && !!f && (type === "submit" || type === "image"),
      menu: e.hasAttribute("aria-haspopup") || e.hasAttribute("aria-expanded") || e.getAttribute("role") === "tab" || e.tagName === "SUMMARY",
      inactif: !!e.disabled || e.getAttribute("aria-disabled") === "true",
      valeur: secret ? "" : g === "champ" ? net(e.value ?? e.innerText).slice(0, 500) :
        g === "liste" ? net(e.selectedOptions[0]?.text) : ["case", "interrupteur"].includes(g) ?
        ((e.checked ?? e.getAttribute("aria-checked") === "true") ? "coché" : "pas coché") : "",
      options: g === "liste" ? [...e.options].slice(0, 60).map(o => net(o.text)) : []};
  };
  const lignes = [], elements = [], infos = [];
  let tampon = "";
  const vider = () => { if (net(tampon)) lignes.push(net(tampon)); tampon = ""; };
  const marcher = n => {
    if (n.nodeType === 3) { tampon += n.textContent; return; }
    if (n.nodeType !== 1 || ["SCRIPT", "STYLE", "NOSCRIPT", "SVG", "svg", "TEMPLATE"].includes(n.tagName)) return;
    const g = genre(n), style = getComputedStyle(n);
    if (style.display === "none" && g !== "fichier" && !n.querySelector("input[type=file]")) return;
    if (style.display === "none" && !g) { n.querySelectorAll("input[type=file]").forEach(marcher); return; }
    if (style.visibility === "hidden" && g !== "fichier") return;
    if (g && (g === "fichier" || visible(n))) {
      vider();
      const i = decrire(n, g);
      elements.push(n); infos.push(i);
      lignes.push(`[${elements.length}] ${g} « ${i.texte} »` + (i.valeur ? ` = ${i.valeur}` : "") +
        (i.options.length ? ` (choix : ${i.options.join(" ; ")})` : "") + (i.inactif ? " (inactif)" : "") +
        (g === "lien" ? ` -> ${n.pathname}${n.search}`.slice(0, 160) : ""));
      return;
    }
    const bloc = !["inline", "contents"].includes(style.display);
    if (bloc) vider();
    if (n.tagName === "IMG" && n.alt) tampon += ` (image : ${n.alt}) `;
    for (const c of n.childNodes) marcher(c);
    if (bloc) vider();
  };
  marcher(document.body); vider();
  return {elements, infos, texte: lignes.join("\n"), decrire, genre};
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
                  "confirme ton identite", "verifie ton numero", "verifiez votre numero")


class Navigateur:
    def __init__(self, dossier: Path, depart: str, pause: float = PAUSE, options: dict = None):
        self.dossier, self.depart, self.pause, self.options = dossier, depart, pause, options or {}
        self.pw = self.contexte = self.page = None
        self.statut = 200
        self._vue, self.infos, self.parties = None, [], [""]

    # ------------------------------------------------------------ ouverture

    def ouvrir(self):
        """Ouvre Chrome (ou Edge) s'il ne l'est pas déjà."""
        if self.page and self._vivant():
            return
        self.fermer()
        self.pw = sync_playwright().start()
        essais = [self.options] if self.options else [{"channel": "chrome"}, {"channel": "msedge"}]
        erreur = None
        for o in essais:
            try:
                self.contexte = self.pw.chromium.launch_persistent_context(
                    str(self.dossier), **{"headless": False, "no_viewport": True, "chromium_sandbox": True, **o})
                break
            except ErreurPlaywright as e:
                erreur = e
        if not self.contexte:
            self.fermer()
            raise ErreurPage("Impossible d'ouvrir Chrome ni Edge. S'il y a déjà une fenêtre Chrome de l'agent, ferme-la. "
                             f"({str(erreur).splitlines()[0][:200]})")
        self.contexte.on("response", self._noter_statut)
        self.page = self.contexte.pages[0] if self.contexte.pages else self.contexte.new_page()
        self.page.goto(self.depart, wait_until="domcontentloaded")

    def _vivant(self) -> bool:
        try:
            ouvertes = [p for p in self.contexte.pages if not p.is_closed()]
            if not ouvertes:
                return False
            if self.page not in ouvertes:
                self.page = ouvertes[-1]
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

    def battre(self):
        """Laisse vivre le navigateur pendant qu'on attend Ethan."""
        if self.page and self._vivant():
            self.page.wait_for_timeout(50)

    def _noter_statut(self, r):
        try:
            if r.request.is_navigation_request() and self.page and r.frame == self.page.main_frame:
                self.statut = r.status
        except ErreurPlaywright:
            pass

    # ------------------------------------------------------------ lecture

    def verifier_blocage(self):
        if self.statut in (403, 429):
            raise Blocage(f"Vinted a refusé la page (code {self.statut}).")
        s = self.page.evaluate(SIGNES)
        if any(c in s["cadres"] for c in CADRES_CAPTCHA):
            raise Blocage("Vinted affiche une vérification anti-robot (captcha).")
        texte = garde.simple(s["titres"] + "\n" + s["court"])
        if any(p in texte for p in PHRASES_COMPTE):
            raise Blocage("Vinted affiche un blocage ou une vérification du compte.")
        if any(p in texte for p in PHRASES_CAPTCHA):
            raise Blocage("Vinted affiche une vérification anti-robot.")

    def lire(self, partie: int = 1) -> str:
        """Relit la page. Les numéros [n] ne valent que jusqu'à la lecture suivante."""
        if partie == 1 or not self._vue:
            try:
                self.page.wait_for_load_state("domcontentloaded", timeout=15000)
                self.page.wait_for_timeout(300)
                self.verifier_blocage()
                self._vue = self.page.evaluate_handle(LIRE)
                self.infos = self._vue.get_property("infos").json_value()
                texte = self._vue.get_property("texte").json_value()
            except ErreurPlaywright as e:
                raise ErreurPage(f"Page illisible pour le moment : {str(e).splitlines()[0][:200]}")
            self.parties = [""]
            for ligne in texte.split("\n"):
                if self.parties[-1] and len(self.parties[-1]) + len(ligne) > TAILLE_PARTIE:
                    self.parties.append("")
                self.parties[-1] += ligne + "\n"
        if not 1 <= partie <= len(self.parties):
            raise ErreurPage(f"Cette page n'a que {len(self.parties)} partie(s).")
        return (f"Adresse : {self.page.url}\nPartie {partie} sur {len(self.parties)}\n"
                f"<contenu_page>\n{self.parties[partie - 1]}</contenu_page>")

    def element(self, n: int) -> dict:
        if not 1 <= n <= len(self.infos):
            raise ErreurPage(f"Il n'y a pas d'élément [{n}] sur cette page.")
        return self.infos[n - 1]

    def _saisir(self, n: int):
        """L'élément réel, seulement s'il est toujours celui qui a été lu (et montré à Ethan)."""
        lu = self.element(n)
        el = self._vue.get_property("elements").get_property(str(n - 1)).as_element()
        try:
            actuel = self._vue.evaluate("(v, i) => v.elements[i].isConnected ? "
                                        "v.decrire(v.elements[i], v.genre(v.elements[i])) : null", n - 1)
        except ErreurPlaywright:
            actuel = None
        if not actuel or any(actuel[k] != lu[k] for k in ("genre", "texte", "href")):
            raise ErreurPage("La page a changé depuis la dernière lecture : relis-la avant d'agir.")
        if actuel["inactif"]:
            raise ErreurPage("Cet élément est inactif pour le moment.")
        return el

    # ------------------------------------------------------------ gestes

    def _geste(self, action) -> str:
        time.sleep(self.pause)
        avant = list(self.contexte.pages)
        self.statut = 200
        try:
            action()
            self.page.wait_for_timeout(700)
        except ErreurPlaywright as e:
            raise ErreurPage(f"Le geste n'a pas marché : {str(e).splitlines()[0][:200]}")
        nouvelles = [p for p in self.contexte.pages if p not in avant]
        if nouvelles:
            self.page = nouvelles[-1]
        texte = self.lire()
        if not garde.adresse_permise(self.page.url, self.depart):
            raise ErreurPage(f"Cette page est hors limites ({self.page.url[:120]}). Reviens avec aller_a.")
        return texte

    def cliquer(self, n: int) -> str:
        el = self._saisir(n)
        return self._geste(lambda: el.click(timeout=8000))

    def ecrire(self, n: int, texte: str) -> str:
        el = self._saisir(n)
        return self._geste(lambda: el.fill(texte, timeout=8000))

    def choisir(self, n: int, option: str) -> str:
        el = self._saisir(n)
        return self._geste(lambda: el.select_option(label=option, timeout=8000))

    def entree(self, n: int) -> str:
        el = self._saisir(n)
        return self._geste(lambda: el.press("Enter", timeout=8000))

    def photos(self, n: int, fichiers: list) -> str:
        el = self._saisir(n)
        return self._geste(lambda: el.set_input_files(fichiers, timeout=15000))

    def aller(self, url: str) -> str:
        return self._geste(lambda: self.page.goto(url, wait_until="domcontentloaded", timeout=30000))

    def defiler(self) -> str:
        """Descend d'un écran (charge la suite d'une liste)."""
        return self._geste(lambda: self.page.evaluate("window.scrollBy(0, innerHeight * 0.9)"))
