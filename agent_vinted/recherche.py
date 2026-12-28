"""Recherche produits : l'agent ouvre des pages de résultats (Vinted, Shein, Temu) et relève les annonces affichées.

Lecture seule : il va à une adresse de recherche, descend dans la page et lit. Il ne clique sur rien, ne met rien au panier et
n'écrit à personne. C'est le site Vinted Auto qui décide de la page suivante et qui choisit les produits.
Captcha ou vérification, sur n'importe lequel des trois sites : tout s'arrête (Blocage), rien n'est contourné.
"""
import base64
import json
import os
import re
from urllib.parse import quote

from . import garde
from .navigateur import Blocage, ErreurPage
from .recettes import CONNEXION, Fin, _trouver

# depart = seule adresse permise pendant la lecture ; article = lien d'une annonce, avec son numéro
BOUTIQUES = {
    "vinted": {"nom": "Vinted", "depart": "https://www.vinted.fr/", "chemin": "/catalog?search_text={}&order=relevance",
               "article": r"/items/(\d+)", "descentes": 5},
    "shein": {"nom": "Shein", "depart": "https://fr.shein.com/", "chemin": "/pdsearch/{}/", "article": r"-p-(\d+)(?:-cat-\d+)?\.html", "descentes": 2},
    "temu": {"nom": "Temu", "depart": "https://www.temu.com/fr", "chemin": "/fr/search_result.html?search_key={}",
             "article": r"-g-(\d+)\.html", "descentes": 2},
}
for _b, _adresse in json.loads(os.environ.get("AGENT_BOUTIQUES") or "{}").items():      # réservé aux tests : fausses boutiques
    BOUTIQUES[_b]["depart"] = _adresse
MAX_ANNONCES = 100
LENTEUR = 3          # une page de recherche attend 3 fois la pause normale de l'agent

# Une annonce = le plus grand bloc autour d'un lien d'article qui ne contient le lien d'aucun autre article.
# Aucune classe ni position n'est supposée : les trois sites les changent souvent.
CARTES = r"""(motif) => {
  const re = new RegExp(motif), net = s => (s || "").replace(/\s+/g, " ").trim();
  const num = a => (re.exec(a.href) || [])[1], liens = [...document.querySelectorAll("a[href]")].filter(num);
  const seul = (e, id) => [...e.querySelectorAll("a[href]")].every(a => !num(a) || num(a) === id);
  const vus = new Set(), cartes = [];
  for (const a of liens) {
    const id = num(a);
    if (vus.has(id)) continue;
    let e = a;
    for (let i = 0; i < 9 && e.parentElement && !["BODY", "MAIN"].includes(e.parentElement.tagName) && seul(e.parentElement, id); i++) e = e.parentElement;
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    vus.add(id);
    const siens = [...e.querySelectorAll("a[href]")].filter(x => num(x) === id).concat(a);
    const img = [...e.querySelectorAll("img")].find(i => (i.currentSrc || i.src).startsWith("http") && i.getBoundingClientRect().width >= 60);
    const coeur = [...e.querySelectorAll("button, [data-testid]")].find(b =>
      /favou?ri/i.test((b.getAttribute("aria-label") || "") + " " + (b.getAttribute("data-testid") || "")));
    cartes.push({id, lien: a.href, texte: (e.innerText || "").slice(0, 600), image: img ? img.currentSrc || img.src : "",
      titres: [...siens.map(x => x.title), ...siens.map(x => x.getAttribute("aria-label")), img ? img.alt : ""].map(net).filter(Boolean),
      coeur: coeur ? net(coeur.innerText) + " " + net(coeur.getAttribute("aria-label")) : null});
  }
  return cartes;
}"""

# Réduit une image déjà reçue par la page, pour la comparaison des photos sur le site
REDUIRE = """async (url) => { const i = new Image(); i.src = url; await i.decode(); const k = Math.min(1, 320 / Math.max(i.width, i.height));
  const c = document.createElement("canvas"); c.width = Math.max(1, i.width * k); c.height = Math.max(1, i.height * k);
  const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(i, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.7).split(",")[1]; }"""

VERIFICATION = r"""() => { const t = (document.body?.innerText || "").slice(0, 5000), e = window.rawData?.store?.error;
  return /captcha|\/challenge|bgn_verification/i.test(location.href) || !!(e && e.verifyAuthToken) ||
    /v[ée]rification de (la )?s[ée]curit[ée]|security verification|compl[ée]te[rz]? le puzzle|glisse[rz]? (pour|le curseur)|slide to verify/i.test(t); }"""


_ENTIER = r"(\d{1,3}(?:[ .]\d{3})+|\d+)"
# Avec centimes d'abord : dans « modèle 2 €3.49 », le 2 n'est pas un prix
PRIX = [re.compile(rf"€\s*{_ENTIER}{c}(?!\d)|(?<![\d,.]){_ENTIER}{c}\s*€") for c in (r"\s*[,.]\s*(\d{2})", "()")]


def prix(texte: str):
    """Premier prix en euros d'un texte : « 12,50 € », « €12.50 », « 1 299 € »."""
    m = next((m for m in (r.search(texte or "") for r in PRIX) if m), None)
    return float(re.sub(r"\D", "", m[1] or m[3]) + "." + (m[2] or m[4] or "0")) if m else None


def annonce(c: dict) -> dict:
    """Une carte lue dans la page -> titre, prix, favoris, nombre vendu, lien, image."""
    texte = c["texte"].replace("\u00a0", " ").replace("\u202f", " ")
    long = max(c["titres"], key=len, default="")
    # Vinted range tout dans le titre du lien : « Bague large, marque: X, état: Neuf, 12,00 €, … »
    titre = re.split(r",?\s*(?:marque|brand|état|taille|condition|size)\s*:", long, maxsplit=1, flags=re.I)[0].strip(" ,")
    if not titre:
        titre = max((x.strip() for x in texte.split("\n") if "€" not in x), key=len, default="")
    marque = re.search(r"\b(?:marque|brand)\s*:\s*([^,]+)", long, re.I)
    vendus = re.search(r"([\d.,\s]*\d\s*[kKmM]?\+?)\s*(?:articles? )?(?:vendus?|ventes?)\b", texte)
    coeur = c["coeur"]
    favoris = None if coeur is None else int(re.sub(r"\D", "", (re.search(r"\d[\d\s.]*", coeur) or ["0"])[0]) or 0)
    p = prix(texte)
    return {"id": c["id"], "titre": titre[:200], "prix": p if p is not None else prix(long), "favoris": favoris,
            "marque": marque[1].strip()[:60] if marque else "", "vendus": vendus[1].strip()[:20] if vendus else "",
            "lien": c["lien"].split("?")[0].split("#")[0], "image": c["image"]}


def _controler(nav):
    """Vérification anti-robot de n'importe quel site, ou connexion demandée."""
    nav.verifier_blocage()
    if nav.page.evaluate(VERIFICATION):
        raise Blocage(f"{nav.nom} affiche une vérification anti-robot.")
    if "/login" in nav.page.url or "/user/auth" in nav.page.url:
        raise ErreurPage(f"{nav.nom} demande de se connecter. Connecte-toi toi-même dans la fenêtre Brave, puis relance.")


def lire_page(nav, boutique: str, texte: str, photos: int) -> list:
    """Ouvre la recherche et renvoie les annonces affichées ; les « photos » premières ont leur image réduite (les plus aimées
    d'abord sur Vinted, l'ordre de la boutique ailleurs)."""
    b = BOUTIQUES[boutique]
    images = {}

    def noter(r):
        if r.request.resource_type == "image":
            images[r.url] = r
    ancien = nav.depart, nav.nom, nav.pause
    nav.depart, nav.nom, nav.pause = b["depart"], b["nom"], nav.pause * LENTEUR
    nav.contexte.on("response", noter)
    try:
        nav.aller(b["chemin"].format(quote(texte, safe="")))
        _controler(nav)
        if boutique == "vinted" and _trouver(nav, CONNEXION):
            raise Fin("bloque", "Le compte n'est pas connecté dans Brave. Connecte-toi dans la fenêtre Brave, puis relance la recherche.")

        def cartes():
            return nav.page.evaluate(CARTES, b["article"])
        nav.attendre(lambda: len(cartes()) >= 4)
        for _ in range(b["descentes"]):      # les images arrivent quand on descend
            nav.page.mouse.move(400, 400)
            nav.page.mouse.wheel(0, 900)
            nav.page.wait_for_timeout(700)
        _controler(nav)
        lues = [annonce(c) for c in cartes()[:MAX_ANNONCES]]
        lues = [a for a in lues if a["titre"] and a["prix"]]
        if not lues:
            raise ErreurPage(f"Je ne vois aucun article sur la page de {b['nom']} pour « {texte} ».")
        choisies = sorted(lues, key=lambda a: -(a["favoris"] or 0)) if boutique == "vinted" else lues
        _photos(nav, choisies[:photos], images)
        return lues
    finally:
        nav.contexte.remove_listener("response", noter)
        nav.depart, nav.nom, nav.pause = ancien


def _photos(nav, annonces: list, images: dict):
    """Images déjà téléchargées par la page, réduites dans un onglet vide. Une image qui manque n'arrête rien."""
    onglet = None
    try:
        onglet = nav.contexte.new_page()
        for a in annonces:
            try:
                r = images[a["image"]]
                genre = (r.headers.get("content-type") or "image/jpeg").split(";")[0]
                a["photo"] = onglet.evaluate(REDUIRE, f"data:{genre};base64," + base64.b64encode(r.body()).decode())
            except Exception:  # noqa
                pass
    finally:
        if onglet:
            onglet.close()
        nav.page.bring_to_front()


def chercher(nav, ordre: dict, dire, demander):
    """Demande au site la page suivante, la lit, renvoie ce qu'elle contient, jusqu'à ce que le site dise que c'est fini."""
    suite = demander({"id": ordre["commande"]})
    while suite.get("faire"):
        f = suite["faire"]
        if f.get("boutique") not in BOUTIQUES or not garde.simple(f.get("texte")):
            raise Fin("echec", "Ce logiciel ne connaît pas cette étape : installe la dernière version.")
        dire(f"Je cherche « {f['texte']} » sur {BOUTIQUES[f['boutique']]['nom']}")
        resultat = {"id": ordre["commande"], "etape": f["etape"]}
        try:
            resultat["annonces"] = lire_page(nav, f["boutique"], f["texte"], int(f.get("photos") or 0))
        except ErreurPage as e:       # page vide, connexion demandée : le site passe à la suite
            resultat["erreur"] = str(e)
        suite = demander(resultat)
    raise Fin(suite.get("etat") or "fait", suite.get("message") or "Recherche terminée.")
