"""Onglet « Articles », vue « À vérifier » : les annonces qu'Ethan garde après son tri (son fichier Excel), à revoir une par une.

Le fichier s'importe depuis l'onglet et reste dans la base (jamais dans le code : le dépôt GitHub est public). Il ne donne pas
le numéro Vinted : chaque ligne est rapprochée une fois de la liste « Sur Vinted » (modifier.py), puis suivie par son numéro,
même quand l'annonce est remplacée. Valider une annonce ne fait que la cocher ici : rien n'est envoyé à Vinted. Le bouton
« Remettre les validées sur Vinted » refait ensuite d'un coup toutes les annonces validées, modifiées ou non, même si
l'ancienne est déjà supprimée. sauvegarder() garde pour ça la fiche et les photos de chaque annonce de la liste.
"""
import io
import json
import re
import threading
import time
import unicodedata
import urllib.request
import zipfile
from xml.etree import ElementTree

from . import atelier, compta, config, db, modifier, scalency

MAX_LIGNES = 5000
MAX_XML = 30 * 1024 * 1024
COLONNES = {"verifiee": "verifiee", "categorie": "categorie", "compte": "compte", "article": "titre", "titre": "titre", "sku": "sku",
            "vues": "vues", "favoris": "favoris", "prix": "prix", "notes": "note", "note": "note"}


def _net(t) -> str:
    """« Boucles d’oreilles dorées » -> « boucles d oreilles dorees »."""
    t = "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


# ---------------------------------------------------------------- lecture du fichier Excel

def _xml(z: zipfile.ZipFile, nom: str):
    if z.getinfo(nom).file_size > MAX_XML:
        raise ValueError("Fichier trop gros.")
    racine = ElementTree.fromstring(z.read(nom))
    for e in racine.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]
    return racine


def _texte(e) -> str:
    """Texte d'une cellule, sans les annotations phonétiques (rPh)."""
    return "".join(t.text or "" for x in e if x.tag in ("t", "r") for t in ([x] if x.tag == "t" else x.findall("t")))


def _colonne(ref: str) -> int:
    n = 0
    for c in re.match(r"[A-Z]*", ref).group():
        n = n * 26 + ord(c) - 64
    return n - 1


def lire_xlsx(octets: bytes) -> list:
    """Première feuille d'un .xlsx -> [[valeur, …], …]."""
    try:
        with zipfile.ZipFile(io.BytesIO(octets)) as z:
            noms = set(z.namelist())
            textes = [_texte(si) for si in _xml(z, "xl/sharedStrings.xml").findall("si")] if "xl/sharedStrings.xml" in noms else []
            premiere = _xml(z, "xl/workbook.xml").find("sheets")[0]
            rid = next(v for k, v in premiere.attrib.items() if k.endswith("}id"))
            cible = next(r.get("Target") for r in _xml(z, "xl/_rels/workbook.xml.rels") if r.get("Id") == rid)
            lignes = []
            for row in _xml(z, cible.lstrip("/") if cible.startswith("/") else "xl/" + cible).iter("row"):
                valeurs = {}
                for i, c in enumerate(row.findall("c")):
                    v, typ = c.findtext("v"), c.get("t") or "n"
                    if typ == "inlineStr":
                        v = _texte(c.find("is"))
                    elif typ == "s" and v is not None:
                        v = textes[int(v)]
                    elif typ == "b":
                        v = v == "1"
                    valeurs[_colonne(c.get("r")) if c.get("r") else i] = v
                lignes.append([valeurs.get(i) for i in range(min(max(valeurs, default=-1) + 1, 100))])
            return lignes
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError, StopIteration, TypeError) as e:
        raise ValueError("Ce fichier n'est pas un tableau Excel (.xlsx) lisible.") from e


def _nombre(v) -> float:
    try:
        return float(re.sub(r"[^\d.,-]", "", str(v or 0)).replace(",", ".") or 0)
    except ValueError:
        return 0.0


def importer(octets: bytes) -> dict:
    """Ajoute à la liste les annonces du fichier. Celles déjà là ne bougent pas (ce qui est validé le reste)."""
    lignes = lire_xlsx(octets)
    tete = next((i for i, l in enumerate(lignes[:20]) if {"compte", "titre"} <= {COLONNES.get(_net(v)) for v in l}), None)
    if tete is None:
        raise ValueError("Le fichier doit avoir une colonne « Compte » et une colonne « Article ».")
    cols = [COLONNES.get(_net(v)) for v in lignes[tete]]
    ajoutees, deja, vues = 0, 0, {}
    for l in lignes[tete + 1:tete + 1 + MAX_LIGNES]:
        d = {c: v for c, v in zip(cols, l) if c and v is not None}
        titre, compte = str(d.get("titre") or "").strip(), str(d.get("compte") or "").strip()
        if not titre or not compte:
            continue
        sku = str(d.get("sku") or "").strip()
        sku = "" if sku in ("—", "-") else sku
        nb_vues, favoris, prix = int(_nombre(d.get("vues"))), int(_nombre(d.get("favoris"))), _nombre(d.get("prix"))
        cle = "|".join([_net(compte), _net(titre), compta._sn(sku), str(nb_vues), str(favoris), f"{prix:.2f}"])
        vues[cle] = vues.get(cle, 0) + 1          # deux lignes identiques = deux annonces
        cle += f"|{vues[cle]}"
        if db.q1("SELECT 1 FROM a_verifier WHERE cle = ?", (cle,)):
            deja += 1
            continue
        faite = d.get("verifiee") is True or _net(d.get("verifiee")) in ("true", "vrai", "oui", "x", "1")
        db.ex("INSERT INTO a_verifier(cle, compte, titre, sku, vues, favoris, prix, categorie, note, validee_le, ajoutee_le) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (cle, compte, titre, sku, nb_vues, favoris, prix, str(d.get("categorie") or "").strip(), str(d.get("note") or "").strip(),
               time.time() if faite else 0, time.time()))
        ajoutees += 1
    if not ajoutees and not deja:
        raise ValueError("Aucune annonce trouvée dans ce fichier.")
    return {"ajoutees": ajoutees, "deja": deja}


# ---------------------------------------------------------------- rapprochement avec les annonces de Vinted

def _suivre(vid: str, anciennes: dict) -> str:
    """Le numéro actuel d'une annonce : republiée par Scalency, ou remplacée depuis « Modifier »."""
    for _ in range(40):
        m = db.q1("SELECT vinted_id FROM annonces WHERE remplace_vinted_id = ? AND modif_etat IN ('suppression', 'faite') "
                  "AND vinted_id != '' ORDER BY id DESC", (vid,))
        suivant = m["vinted_id"] if m else anciennes.get(vid)
        if not suivant or suivant == vid:
            break
        vid = suivant
    return vid


def _du_compte(nom: str, login: str) -> bool:
    """« Inès » dans le fichier = le compte « ineshabits »."""
    return bool(_net(nom)) and _net(nom).replace(" ", "") in _net(login).replace(" ", "")


def _associer(lignes: list, prises: set):
    """Donne leur numéro Vinted aux lignes du fichier qui n'en ont pas encore, des correspondances les plus sûres aux moins sûres."""
    reste = db.q("SELECT * FROM a_verifier WHERE vinted_id = '' ORDER BY id")
    if not reste:
        return
    titres = {l["id"]: _net(l["titre"]) for l in lignes}

    def pareil(r, l, *champs):
        return all(abs(float(r[c]) - float(l[c])) < 0.005 for c in champs)

    def skus(r, l):
        """1 = même SKU, -1 = SKU différents, 0 = on ne sait pas."""
        a, b = compta._sn(r["sku"]), compta._sn(l["sku"])
        return 0 if not a or not b else 1 if a == b else -1

    regles = (
        lambda r, l: titres[l["id"]] == _net(r["titre"]) and pareil(r, l, "vues", "favoris"),
        # Le titre du fichier est parfois un peu reformulé : même compte, mêmes vues, favoris et prix, et rien qui se contredit
        lambda r, l: r["vues"] >= 20 and r["favoris"] > 0 and pareil(r, l, "vues", "favoris", "prix") and skus(r, l) >= 0
        and len(set(titres[l["id"]].split()) & set(_net(r["titre"]).split())) >= 3,
        # Vues ou prix ont bougé depuis le fichier
        lambda r, l: titres[l["id"]] == _net(r["titre"]) and skus(r, l) >= 0,
    )
    for regle in regles:
        for r in list(reste):
            bonnes = [l for l in lignes if l["id"] not in prises and _du_compte(r["compte"], l["compte"]) and regle(r, l)]
            if not bonnes:
                continue
            l = min(bonnes, key=lambda x: (-skus(r, x), abs(x["prix"] - r["prix"]), abs(x["vues"] - r["vues"])))
            db.ex("UPDATE a_verifier SET vinted_id = ? WHERE id = ?", (l["id"], r["id"]))
            prises.add(l["id"])
            reste.remove(r)


def _supprimee(r: dict, compte: dict) -> dict:
    """La ligne d'une annonce qui n'est plus sur Vinted, refaite avec la copie gardée ici."""
    l = dict(json.loads(r["copie"]), etat="supprimee", compte=compte["login"], compte_id=compte["id"])
    modifier._reconnaitre([l])
    m = db.q1("SELECT id, statut, modif_etat FROM annonces WHERE remplace_vinted_id = ? ORDER BY id DESC", (l["id"],))
    l["modif"] = {"id": m["id"], "etat": m["modif_etat"], "statut": m["statut"]} if m else None
    l["photo"] = next((f"/fichiers/{n}" for n in _fichiers(l) if (config.IMAGES / n).is_file()), "")
    l["anciens_numeros"] = l.pop("avant")
    l.pop("photos")
    return l


def liste() -> dict:
    d = modifier.liste()
    anciennes = {i: x["par"] for c in modifier._cache().values() for i, x in (c.get("anciennes") or {}).items()}
    par_id = {l["id"]: l for l in d["lignes"]}
    for l in d["lignes"]:
        for i in l["anciens_numeros"]:
            par_id.setdefault(i, l)
    prises = set()
    for r in db.q("SELECT id, vinted_id FROM a_verifier WHERE vinted_id != ''"):
        vid = _suivre(r["vinted_id"], anciennes)
        vid = par_id[vid]["id"] if vid in par_id else vid
        if vid != r["vinted_id"]:
            db.ex("UPDATE a_verifier SET vinted_id = ? WHERE id = ?", (vid, r["id"]))
        prises.add(vid)
    _associer(d["lignes"], prises)
    tous = db.q("SELECT login FROM comptes")
    res = []
    for r in db.q("SELECT * FROM a_verifier ORDER BY id"):
        actifs = [c for c in d["comptes"] if _du_compte(r["compte"], c["login"])]
        souci = ""
        if r["vinted_id"] not in par_id:
            souci = ("lecture" if any(not c["lu"] for c in actifs) else "partie" if r["vinted_id"] and actifs else "introuvable" if actifs
                     else "compte_inactif" if any(_du_compte(r["compte"], c["login"]) for c in tous) else "compte_inconnu")
        l = par_id.get(r["vinted_id"])
        if not l and actifs and r["copie"] and json.loads(r["copie"])["id"] == r["vinted_id"]:
            l = _supprimee(r, actifs[0])
        res.append({**{k: r[k] for k in ("id", "compte", "titre", "sku", "vues", "favoris", "prix", "categorie", "note", "validee_le")},
                    "annonce": l, "souci": souci})
    infos = {a["id"]: a["erreur"] or a["modif_info"] for a in db.q("SELECT id, erreur, modif_info FROM annonces WHERE remplace_vinted_id != ''")}
    for r in res:
        r["info"] = infos.get(((r["annonce"] or {}).get("modif") or {}).get("id")) or ""
    return {"lignes": res, "envoi": ENVOI["en_cours"], "copies": _copies(), **{k: d[k] for k in ("quand", "manquants", "en_cours", "progression", "erreur")}}


# ---------------------------------------------------------------- garder une copie avant que l'annonce disparaisse

COPIE = {"essai": 0.0}
_verrou_copie = threading.Lock()


def _fichiers(l: dict) -> list:
    return [f"copie-{l['id']}-{n}.jpg" for n in range(1, len(l["photos"]) + 1)]


def _copies() -> dict:
    """{"fiches", "photos" (annonces dont toutes les photos sont ici), "total"}"""
    lignes = db.q("SELECT copie, validee_le FROM a_verifier")

    def compte(lot):
        fiches = [json.loads(r["copie"]) for r in lot if r["copie"]]
        return {"total": len(lot), "fiches": len(fiches),
                "photos": sum(bool(l["photos"]) and all((config.IMAGES / n).is_file() for n in _fichiers(l)) for l in fiches)}
    return dict(compte(lignes), validees=compte([r for r in lignes if r["validee_le"]]))


def _telecharger(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("lien de photo inattendu")
    req = urllib.request.Request(url, headers={"User-Agent": "VintedAuto/" + config.VERSION, "Accept": "image/jpeg,image/*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        contenu = r.read(15 * 1024 * 1024)
    if contenu[:3] != b"\xff\xd8\xff" and contenu[:4] not in (b"RIFF", b"\x89PNG"):
        raise ValueError("ce n'est pas une photo")
    return contenu


def sauvegarder():
    """Garde ici la fiche (titre, prix, SKU, lien) et les photos des annonces de la liste. Lecture seule. Scalency ne donne pas
    la description : seules les annonces faites avec Vinted Auto l'ont. Ce qui manque est retenté plus tard."""
    if not _verrou_copie.acquire(blocking=False):
        return
    try:
        COPIE["essai"] = time.time()
        config.IMAGES.mkdir(parents=True, exist_ok=True)
        lues = {l["id"]: dict(l, compte_id=cid) for cid, d in modifier._cache().items() for l in d["lignes"]}
        erreurs = {}
        for r in db.q("SELECT id, vinted_id, copie FROM a_verifier WHERE vinted_id != '' ORDER BY validee_le = 0, id"):
            l = json.loads(r["copie"] or "{}")
            if l.get("id") != r["vinted_id"]:
                l = lues.get(r["vinted_id"])
                if not l:
                    try:
                        x = scalency.annonce(r["vinted_id"])
                    except scalency.ErreurScalency as e:
                        erreurs[str(e)] = e
                        continue
                    finally:
                        time.sleep(modifier.PAUSE)
                    l = dict(modifier._ligne(x), avant=[], compte_id=x.get("account_id") or "")
                db.ex("UPDATE a_verifier SET copie = ? WHERE id = ?", (json.dumps(l, ensure_ascii=False), r["id"]))
            for url, nom in zip(l["photos"], _fichiers(l)):
                if not (config.IMAGES / nom).is_file():
                    try:
                        (config.IMAGES / nom).write_bytes(_telecharger(url))
                    except (OSError, ValueError) as e:
                        erreurs[str(e)] = e
        for e in list(erreurs.values())[:3]:
            atelier.log_erreur("copie des annonces à vérifier", e)
    finally:
        _verrou_copie.release()


def sauvegarder_si_besoin():
    c = _copies()
    if min(c["fiches"], c["photos"]) < c["total"] and time.time() - COPIE["essai"] > 600:
        atelier.lancer(sauvegarder)


# ---------------------------------------------------------------- remettre toutes les validées sur Vinted

ENVOI = {"en_cours": False}
_verrou_envoi = threading.Lock()
PAS_ICI = "pas faite avec Vinted Auto, description inconnue : ouvre « Modifier » une fois pour la refaire"


def _en_vacances(compte_id: str) -> bool:
    """Il reste surtout des annonces masquées : une nouvelle serait refusée ou masquée par Vinted. (Scalency laisse parfois
    quelques annonces « actives » pendant les vacances : relevé le 29/12/2026, 8 sur une centaine.) Celles déjà supprimées,
    que Scalency montre encore masquées un moment, ne comptent pas : un dressing vidé n'est pas en vacances."""
    actives = scalency.tout_lire("/items", {"account_id": compte_id, "status": "active"}, max_pages=1)
    visibles = {str(x.get("id")) for x in actives if x.get("status") == "active"}
    parties = {str(j.get("new_item_id") or j.get("item_id")) for j in
               scalency.tout_lire("/jobs", {"account_id": compte_id, "type": "delete", "status": "done"}, max_pages=5)}
    masquees = {l["id"] for l in (modifier._cache().get(compte_id) or {}).get("lignes") or []} - visibles - parties
    return len(visibles) < min(len(masquees), 50)


def _source_complete(l: dict) -> list:
    """Annonce jamais modifiée : peut-elle repartir telle quelle ? -> ce qui manque (vide = oui)."""
    s = db.q1("SELECT * FROM annonces WHERE id = ?", (l["annonce_id"],)) if l["annonce_id"] else None
    p = db.q1("SELECT statut FROM produits WHERE id = ?", (s["produit_id"],)) if s else None
    if not s or not p or p["statut"] != "lu" or not s["titre_base"]:
        return [PAS_ICI]
    if not all(s[k] and (config.IMAGES / s[k]).is_file() for k in ("photo_face", "photo_dos")):
        return ["photos d'origine perdues : ouvre « Modifier » pour les refaire"]
    return atelier.verifier(dict(s, prix=l["prix"]))


def _etat(l: dict) -> tuple:
    """-> (la modification ou None, « partie » / « prete » / « ouvrir » (à finir dans « Modifier ») / « compte », ce qui bloque)."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (l["modif"]["id"],)) if l["modif"] else None
    if a and (a["modif_etat"] not in ("preparation", "validee") or a["statut"] in ("programmee", "envoi", "en_file", "publiee")) \
            or not a and db.q1("SELECT 1 FROM annonces WHERE vinted_id = ? AND remplace_vinted_id != ''", (l["id"],)):
        return a, "partie", []           # partie, en route, ou déjà remplacée : jamais deux fois
    if not a:
        pb = _source_complete(l)
    elif a["statut"] not in ("prete", "echec", "annulee"):
        pb = ["modification pas terminée (variante, texte ou photos)"]
    else:
        pb = atelier.verifier(a)
    compte = [x for x in pb if x.startswith("le compte ")]
    return a, "prete" if not pb else "compte" if len(compte) == len(pb) else "ouvrir", pb


def plan() -> dict:
    """Ce que ferait le bouton : {"remplacer", "bloquees" (avec la raison), "parties" (déjà renvoyées)}.
    « id » : n° de la modification, ou « v » + n° Vinted si l'annonce n'a jamais été ouverte dans « Modifier »."""
    p, vacances = {"remplacer": [], "bloquees": [], "parties": 0}, {}
    for r in liste()["lignes"]:
        if not r["validee_le"]:
            continue
        l = r["annonce"]
        if not l:
            p["bloquees"].append({"id": "", "titre": r["titre"], "compte": r["compte"], "raison": "annonce pas retrouvée ou compte inactif"})
            continue
        a, etat, pb = _etat(l)
        if etat == "partie":
            p["parties"] += 1
            continue
        x = {"id": str(a["id"]) if a else "v" + l["id"], "titre": l["titre"], "compte": l["compte"]}
        if not pb:
            if l["compte_id"] not in vacances:
                vacances[l["compte_id"]] = _en_vacances(l["compte_id"])
            pb = ["compte encore en mode vacances d'après Scalency"] if vacances[l["compte_id"]] else []
        p["bloquees" if pb else "remplacer"].append(dict(x, raison=", ".join(pb)) if pb else x)
    return p


def _envoyer(remplacer: list):
    try:
        ids = []
        for x in remplacer:
            try:
                i = modifier.preparer(x["id"][1:]).get("annonce_id") if x["id"].startswith("v") else int(x["id"])
            except (ValueError, scalency.ErreurScalency) as e:      # une annonce qui coince n'arrête pas les autres
                atelier.log_erreur(f"remise en ligne de {x['titre']}", e)
                continue
            if not i:
                continue
            db.maj("annonces", i, modif_etat="validee", modif_info="", modif_le=time.time())
            db.noter("modif_lancee", x["titre"], annonce_id=i)
            ids.append(i)
        # Étalées par compte, limite du chauffage, vendues entre-temps et doublons : comme « Remplacer sur Vinted »
        atelier.publier_plusieurs(ids)
    finally:
        ENVOI["en_cours"] = False


def tout_envoyer(ids: list) -> dict:
    """Le clic d'Ethan. ids : les modifications montrées dans la confirmation ; rien d'autre ne part."""
    if not _verrou_envoi.acquire(blocking=False):
        raise ValueError("Un envoi est déjà en cours.")
    try:
        if ENVOI["en_cours"]:
            raise ValueError("Un envoi est déjà en cours.")
        p = plan()
        remplacer = [x for x in p["remplacer"] if x["id"] in ids]
        if not remplacer:
            raise ValueError("Rien à envoyer pour l'instant.")
        ENVOI["en_cours"] = True
        atelier.lancer(_envoyer, remplacer)
        return {"remplacer": len(remplacer)}
    finally:
        _verrou_envoi.release()


# ---------------------------------------------------------------- routes

def r_liste(h):
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"sans_cle": True, "lignes": []})
    modifier.relire_si_vieux()
    d = liste()
    for r in d["lignes"]:                # dans « Validées » : lesquelles sont prêtes, lesquelles restent à ouvrir
        if r["validee_le"]:
            _, r["depart"], pb = _etat(r["annonce"]) if r["annonce"] else (None, "ouvrir", ["annonce pas retrouvée ou compte inactif"])
            r["manque"] = ", ".join(pb)
    sauvegarder_si_besoin()
    h.json(d)


def r_importer(h):
    h.json(importer(h.corps()))


def r_valider(h, id_):
    if not db.q1("SELECT 1 FROM a_verifier WHERE id = ?", (int(id_),)):
        raise ValueError("Annonce introuvable dans la liste.")
    db.ex("UPDATE a_verifier SET validee_le = ? WHERE id = ?", (time.time() if h.corps_json().get("validee") else 0, int(id_)))
    h.json({"ok": True})


def r_plan(h):
    h.json(modifier._refus(plan))


def r_envoyer(h):
    ids = h.corps_json().get("ids")
    h.json(modifier._refus(tout_envoyer, [str(i) for i in ids] if isinstance(ids, list) else []))


ROUTES = [
    ("GET", r"/api/a-verifier/envoi", r_plan, modifier.ADMIN),
    ("POST", r"/api/a-verifier/envoi", r_envoyer, modifier.ADMIN),
    ("GET", r"/api/a-verifier", r_liste, modifier.ADMIN),
    ("POST", r"/api/a-verifier/importer", r_importer, modifier.ADMIN),
    ("POST", r"/api/a-verifier/(\d+)/valider", r_valider, modifier.ADMIN),
]
