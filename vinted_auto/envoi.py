"""Onglet « Envoi » (Ethan seul) : les articles vendus, livrés par Shein et pas encore envoyés, leurs bordereaux dans l'ordre,
et la session d'envoi (un colis à l'écran, Entrée, le suivant).

- « Chez toi » = l'achat Shein rapproché de la vente (compta.py, panier.py) est livré. Rien n'est supposé : un achat plus vieux
  que la vente, ou une vente sans achat reconnu, est montré à part et c'est Ethan qui dit s'il a l'article.
- Les bordereaux viennent de Scalency (GET /orders/{id}/label). On ajoute en bas de chacun le numéro de transaction,
  et rien d'autre (décision d'Ethan, 2026-12-23). Seuls les bordereaux réellement dans le PDF font partie de la session, dans le même ordre.
- Rien n'est envoyé à Vinted : « colis fait » est noté ici. La vente quitte l'onglet quand Scalency la voit expédiée.
"""
import io
import json
import re
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import atelier, compta, config, db, delais, panier, scalency

PDF = config.DONNEES / "bordereaux.pdf"      # le dernier lot seulement (il contient des adresses d'acheteurs)
ETAT = {"en_cours": False, "faits": 0, "total": 0, "erreur": ""}
_verrou = threading.Lock()


# ---------------------------------------------------------------- quels colis peuvent partir

def _unites() -> dict | None:
    c = db.q1("SELECT valeur FROM cache WHERE cle = 'compta_ventes'")
    unites = json.loads(c["valeur"])["unites"] if c else None
    if unites is None or any("a_envoyer" not in u for u in unites):      # lecture faite par une version d'avant
        return None
    etapes = delais.etapes_connues()
    return {u["id"]: dict(u, etapes=etapes.get(u["commande"])) for u in unites}


def _livre(achat) -> bool:
    return bool(achat) and achat["etat"] in compta.LIVRE


def par_ressemblance(lignes: list, unites: dict):
    """Vente sans SKU : elle prend l'article d'une autre vente du même produit Scalency, sinon du même titre, s'il n'y en a qu'un
    possible. Rien de sûr : l["confirmer"], elle passe après les ventes reconnues par SKU et c'est Ethan qui valide."""
    manuelles = {m["vente"] for m in db.q("SELECT vente FROM compta_manuel WHERE achat != ''")} | \
                {x["vente"] for x in db.q("SELECT vente FROM panier_choix WHERE lien != ''")}
    gid_de = {l["sn"]: l["gid"] for l in lignes if l["sn"] and l["gid"]}
    par_produit, par_titre = defaultdict(set), defaultdict(set)
    for u in unites.values():
        sn = compta._sn(u["sku"])
        if sn and not sn.startswith("temu-"):
            par_produit[u["produit"]].add(sn)
            par_titre[atelier._norm(u["titre"])].add(sn)
    for l in lignes:
        l["confirmer"] = not l["sn"] and l["id"] not in manuelles and not l["temu"]
        if l["confirmer"] and not l["gid"] and not l["parti"]:
            u = unites[l["id"]]
            trouves = (par_produit.get(u["produit"]) if u["produit"] else None) or par_titre.get(atelier._norm(l["titre"])) or ()
            if len(trouves) == 1:
                l["sn"] = next(iter(trouves))
                l["gid"] = gid_de.get(l["sn"], "")


def repartir_les_arrivages(lignes: list, choix: dict, gardees: set):
    """Plusieurs ventes du même article dans la même variante, pas encore tout arrivé : ce qui est livré sert la vente la plus
    urgente d'abord (delais.priorite, décision d'Ethan du 2026-12-29 ; avant, c'était la plus ancienne). Avant elle passent les
    colis qui ont déjà pris un article et le gardent : partis, emballés, bordereau préparé dans la session, ou « Je l'ai ».
    Note aussi l["doute"] : l'achat est plus vieux que la vente à laquelle il a été rapproché."""
    # ventes dont Ethan a choisi lui-même l'achat dans Comptabilité : on n'y touche pas, et il n'y a pas de doute
    choisies = {m["vente"] for m in db.q("SELECT vente FROM compta_manuel WHERE achat != ''")}
    douteux = {l["achat"]["id"] for l in lignes if l["id"] not in choisies and panier.avant_vente(l)}

    def rang(l):
        r = 0 if l["parti"] or l["commande"] in gardees else 1 if choix.get(l["id"]) == "ai" else \
            5 if l["banni"] else 4 if l["delai"]["morte"] else 3 if l["confirmer"] else 2
        return r, delais.priorite(l["delai"], l["date"])
    piles = defaultdict(list)
    for l in lignes:
        if l["achat"] and l["id"] not in choisies:
            a = l["achat"]
            piles[(a["goods_id"], atelier._norm(a["variante"]))].append(l)
    versions = Counter(gid for gid, _ in piles)
    for (gid, _), pile in piles.items():
        achats = sorted((l["achat"] for l in pile), key=lambda a: (not _livre(a), a["id"] in douteux, a["date"]))
        skus = {compta._sn(s) for a in achats for s in a["skus"]}

        def va_avec(l):
            if not ((gid and l["gid"] == gid) or (l["sn"] and l["sn"] in skus)):
                return False
            # variante de la vente inconnue : le SKU suffit quand l'article n'a été acheté que dans une seule version
            return panier._meme_variante(achats[0], l["variante"]) or (not l["variante"] and versions[gid] == 1)
        sans = [l for l in lignes if not l["achat"] and not l["regle"] and va_avec(l)]
        for l in pile:
            l["achat"] = None
        for l, a in zip(sorted(pile + sans, key=rang), achats):
            l["achat"] = a
    for l in lignes:
        l["doute"] = bool(l["achat"]) and l["achat"]["id"] in douteux


def completer_sans_sku(lignes: list, unites: dict):
    """Exemplaires que le rapprochement n'a donnés à aucune vente : proposés aux ventes « à confirmer », la plus urgente d'abord."""
    attente = [l for l in lignes if l["confirmer"] and not l["achat"] and not l["regle"] and not l["parti"] and not l["banni"]
               and not l["delai"]["morte"] and (l["sn"] or l["gid"])]
    if not attente:
        return
    achetes = compta.unites_achetees()
    liens = compta.rapprocher(list(unites.values()), achetes, {m["vente"]: m for m in db.q("SELECT * FROM compta_manuel")})
    pris = {r["achat"]["id"] for v, r in liens.items() if r["achat"] and unites[v]["famille"] != "annulee"}      # vente annulée : l'article est resté là
    libres = sorted((a for a in achetes if a["suivi"] == "garde" and a["id"] not in pris), key=lambda a: (not _livre(a), a["date"]))
    for l in sorted(attente, key=lambda l: delais.priorite(l["delai"], l["date"])):
        a = next((a for a in libres if (a["goods_id"] and a["goods_id"] == l["gid"] or l["sn"] in [compta._sn(s) for s in a["skus"]])
                  and (not l["variante"] or panier._meme_variante(a, l["variante"]))), None)
        if a:
            libres.remove(a)
            l["achat"] = a


def situation(l: dict, choix: str) -> str:
    """ici (chez Ethan) / douteux (à lui de dire) / en_route / inconnu (aucun achat reconnu)"""
    if choix == "ai":
        return "ici"
    if choix == "pas":
        return "pas"
    if l["achat"]:
        return "en_route" if not _livre(l["achat"]) else "douteux" if l["doute"] or l["confirmer"] else "ici"
    return "inconnu"


def _bannis() -> set:
    return {(c["login"] or "").lower() for c in db.q("SELECT login FROM comptes WHERE statut = 'bloque'")}


REGLE = 2      # les sessions préparées avant la règle d'urgence (sans ce numéro) ne figent pas leur ancienne attribution


def gardees_par_la_session() -> set:
    s = session()
    if s.get("regle") != REGLE:
        return set()
    return {c["commande"] for c in s["colis"] if s["etats"].get(c["commande"]) != "cote"}


def colis(maintenant: float | None = None) -> dict | None:
    """{"prets", "douteux", "en_route", "inconnus", "faits", "bannis", "manquants"} : un colis par commande Vinted, le plus urgent
    d'abord. « manquants » reprend les ventes sans article reçu qui pressent. None si les ventes sont à lire."""
    unites = _unites()
    faits = {x["commande"]: x["quand"] for x in db.q("SELECT * FROM envoi_faits")}
    lignes = panier.ventes_a_preparer(set(faits)) if unites is not None else None
    if lignes is None:
        return None
    bannis = _bannis()
    for l in lignes:
        u = unites[l["id"]]
        l.update(commande=u["commande"], sn=compta._sn(u["sku"]), delai=delais.delai(u, maintenant), banni=u["compte"].lower() in bannis)
    choix = {x["vente"]: x["etat"] for x in db.q("SELECT * FROM envoi_choix")}
    par_ressemblance(lignes, unites)
    repartir_les_arrivages(lignes, choix, set(faits) | gardees_par_la_session())
    completer_sans_sku(lignes, unites)
    recus = Counter(_article(l) for l in lignes if _livre(l["achat"]) and not l["parti"])
    lignes = [l for l in lignes if not l["parti"]]
    for l in lignes:      # « Je ne l'ai pas » vaut pour l'article déjà livré : si le sien est en route, le colis reviendra à son arrivée
        if choix.get(l["id"]) == "pas" and l["achat"] and not _livre(l["achat"]):
            db.ex("DELETE FROM envoi_choix WHERE vente = ? AND etat = 'pas'", (l["id"],))
            del choix[l["id"]]
    par_commande = {}
    for l in lignes:
        u, a = unites[l["id"]], l["achat"]
        c = par_commande.setdefault(u["commande"], {
            "commande": u["commande"], "articles": [], "banni": l["banni"], **l["delai"],
            **{k: u[k] for k in ("transaction", "limite", "bordereau", "transporteur", "acheteur", "compte", "date")}})
        c["articles"].append({
            "vente": l["id"], "titre": l["titre"], "sku": re.sub(r"^SHEIN-", "", u["sku"], flags=re.I) or (a["skus"][0] if a and a["skus"] else ""),
            "variante": (a["variante"] if a else "") or l["variante"], "photo_vinted": l["photo"], "photo_shein": _photo_shein(a, l),
            "vinted_id": u["vinted_id"], "gid": l["gid"] or (a["goods_id"] if a else ""), "situation": situation(l, choix.get(l["id"], "")),
            "confirmer": l["confirmer"] and bool(a) and choix.get(l["id"]) != "ai", "recus": recus[_article(l)],
            "choix": choix.get(l["id"], ""), "commande_shein": a["commande"] if a else "", "achete_le": a["date"] if a else None})
    res = {k: [] for k in ("prets", "douteux", "en_route", "inconnus", "faits", "bannis", "manquants")}
    for c in par_commande.values():
        s = {a["situation"] for a in c["articles"]}
        if c["commande"] in faits:
            res["faits"].append(dict(c, fait_le=faits[c["commande"]]))
            continue
        if c["banni"]:
            res["bannis"].append(c)
            continue
        ou = "prets" if s == {"ici"} else "en_route" if "en_route" in s else "douteux" if "douteux" in s else "inconnus"
        res[ou].append(c)
        # il en est arrivé d'autres exemplaires, pris par des ventes plus urgentes, ou l'annulation approche
        if ou in ("en_route", "inconnus") and (c["urgent"] or any(a["recus"] and a["situation"] != "ici" for a in c["articles"])):
            res["manquants"].append(c)
    for k in ("prets", "douteux", "en_route", "inconnus", "bannis", "manquants"):
        res[k].sort(key=lambda c: (delais.priorite(c, c["date"]), c["commande"]))
    res["faits"].sort(key=lambda c: -c["fait_le"])
    return res


def _article(l: dict) -> str:
    return l["sn"] or l["gid"] or l["id"]


_alerte = {"quand": 0.0, "valeur": None}


def alerte() -> dict:
    """Pour le bandeau et le menu, sur toutes les pages : colis arrivés pas encore envoyés, dont ceux que Scalency annule dans les 48 heures.
    Recalculé au plus une fois par minute (le site le demande souvent), ou tout de suite après un choix d'Ethan."""
    if _alerte["valeur"] is None or time.time() - _alerte["quand"] > 60:
        quand = time.time()
        prets = (colis() or {}).get("prets", [])
        _alerte.update(quand=quand, valeur={"prets": len(prets), "urgents": sum(1 for c in prets if c["urgent"])})
    lecture = json.loads(db.reglage("compta_lecture") or "{}")
    return dict(_alerte["valeur"], livraisons_lues=lecture.get("finie_le") or 0)


def _photo_shein(achat, l) -> str:
    """La photo de l'article dans la commande Shein (la bonne couleur), sinon celle de la fiche."""
    if achat and achat["photo"].startswith("https://"):
        return achat["photo"]
    p = db.q1("SELECT * FROM produits WHERE goods_id = ? AND brouillon = 0 ORDER BY id DESC", (l["gid"],)) if l["gid"] else None
    image = atelier.image_principale(json.loads(p["donnees"] or "{}"), atelier.demande_du_produit(p)) or "" if p else ""
    return image if image.startswith("https://") else ""


# ---------------------------------------------------------------- le PDF

MM = 72 / 25.4
L_ETIQ, H_ETIQ, BANDE = 100 * MM, 150 * MM, 8 * MM


def _bande(transaction: str) -> str:
    """Le bas de l'étiquette : le numéro de transaction, centré. Écrit en langage PDF, pour ne pas ajouter d'outil."""
    t, taille = re.sub(r"[^0-9A-Za-z-]", "", transaction), 15
    largeur = len(t) * taille * 0.556      # largeur d'un chiffre en Helvetica gras
    return f"q 1 g 0 0 {L_ETIQ:.2f} {BANDE:.2f} re f BT 0 g /VAG {taille} Tf {(L_ETIQ - largeur) / 2:.2f} 7 Td ({t}) Tj ET Q"


def assembler(lot: list) -> bytes:
    """lot = [(colis, octets du PDF reçu)] dans l'ordre : une page de 10 × 15 cm par bordereau (imprimante thermique)."""
    from pypdf import PageObject, PdfWriter, Transformation
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    polices = DictionaryObject({NameObject("/VAG"): DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica-Bold")})})
    sortie = PdfWriter()
    for c, octets in lot:
        for page in PdfWriter(clone_from=io.BytesIO(octets)).pages:      # une copie modifiable : pypdf 7 refuse de toucher aux pages d'un PDF seulement lu
            page.transfer_rotation_to_content()
            b = page.cropbox
            w, h = float(b.width), float(b.height)
            e = min(L_ETIQ / w, (H_ETIQ - BANDE) / h)      # même proportion : codes-barres et QR restent justes
            feuille = sortie.add_blank_page(width=L_ETIQ, height=H_ETIQ)
            feuille.merge_transformed_page(page, Transformation().translate(-float(b.left), -float(b.bottom)).scale(e).translate(
                (L_ETIQ - w * e) / 2, BANDE + (H_ETIQ - BANDE - h * e) / 2))
            texte = PageObject.create_blank_page(width=L_ETIQ, height=H_ETIQ)
            flux = DecodedStreamObject()
            flux.set_data(_bande(c["transaction"]).encode("ascii"))
            texte[NameObject("/Contents")] = flux
            texte[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): polices})
            feuille.merge_page(texte)
    for p in sortie.pages:
        p.compress_content_streams()
    s = io.BytesIO()
    sortie.write(s)
    return s.getvalue()


# ---------------------------------------------------------------- le lot et la session

def session() -> dict:
    return json.loads(db.reglage("envoi_session") or "{}")


def _enregistrer(s: dict):
    db.set_reglage("envoi_session", json.dumps(s, ensure_ascii=False))


def _grande_photo(a: dict):
    """La vraie photo de l'annonce vendue, en grand. À défaut on garde la vignette de la commande."""
    if a["vinted_id"]:
        try:
            u = scalency.annonce(a["vinted_id"]).get("photo_url") or ""
            if u.startswith("https://"):
                a["photo_vinted"] = u
        except scalency.ErreurScalency:
            pass


def _recuperer(c: dict):
    """(colis, PDF, '') ou (colis, None, raison)"""
    try:
        octets = scalency.bordereau(c["commande"])
        if not octets.startswith(b"%PDF"):
            raise scalency.ErreurScalency("le fichier reçu de Scalency n'est pas un PDF.")
        assembler([(c, octets)])      # un PDF abîmé ne doit pas bloquer tout le lot
        for a in c["articles"]:
            _grande_photo(a)
        return c, octets, ""
    except scalency.ErreurScalency as e:
        return c, None, str(e)
    except Exception as e:  # noqa
        atelier.log_erreur("bordereau " + c["commande"], e)
        return c, None, f"bordereau illisible ({type(e).__name__})."
    finally:
        with _verrou:
            ETAT["faits"] += 1


def preparer(liste: list):
    try:
        with ThreadPoolExecutor(4) as pool:
            recus = list(pool.map(_recuperer, liste))      # map garde l'ordre
        bons = [(c, o) for c, o, _ in recus if o]
        rates = [{"commande": c["commande"], "titre": c["articles"][0]["titre"], "transaction": c["transaction"], "raison": r} for c, o, r in recus if not o]
        if not bons:
            raise ValueError("Aucun bordereau n'a pu être récupéré. " + (rates[0]["raison"] if rates else ""))
        octets = assembler(bons)
        tmp = PDF.with_suffix(".tmp")
        tmp.write_bytes(octets)
        tmp.replace(PDF)
        _enregistrer({"id": int(time.time() * 1000), "colis": [c for c, _ in bons], "etats": {}, "rates": rates, "position": 0, "regle": REGLE})
    except Exception as e:  # noqa
        ETAT["erreur"] = str(e)
        if not isinstance(e, ValueError):
            atelier.log_erreur("préparation des bordereaux", e)
    finally:
        ETAT["en_cours"] = False


def session_a_jour() -> dict | None:
    """La session, avec l'alerte des ventes annulées depuis l'impression."""
    s = session()
    if not s.get("colis"):
        return None
    familles, envoyees = {}, set()
    for u in (_unites() or {}).values():
        familles[u["commande"]] = "" if u["a_envoyer"] else u["famille"]      # date dépassée pour Scalency : pas un litige
        if u["envoyee"]:
            envoyees.add(u["commande"])
    for c in s["colis"]:
        f = familles.get(c["commande"])
        c["alerte"] = "annulee" if f == "annulee" else "a_verifier" if f == "a_verifier" else "envoyee" if c["commande"] in envoyees else ""
    s["pdf"] = PDF.exists()
    return s


# ---------------------------------------------------------------- routes du site

def r_envoi(h):
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"pret": False, "sans_cle": True})
    c = db.q1("SELECT quand FROM cache WHERE cle = 'compta_ventes'")
    b = colis()
    if b is None or time.time() - c["quand"] > compta.FRAICHEUR:
        if not compta.ETAT["erreur"] or h.params.get("relire"):
            compta.lancer_rafraichir()
    lecture = json.loads(db.reglage("compta_lecture") or "{}")
    base = {"en_cours": compta.ETAT["en_cours"], "erreur": compta.ETAT["erreur"], "etapes": delais.etat_lecture(), "lot": dict(ETAT), "session": session_a_jour(),
            "achats": {"finie_le": lecture.get("finie_le"), "erreur": lecture.get("erreur") or "", "faites": lecture.get("faites") or 0, "total": lecture.get("total") or 0,
                       "en_cours": bool(lecture.get("en_cours")) and time.time() - lecture.get("maj", 0) < panier.SILENCE}}
    if b is None:
        return h.json(dict(base, pret=False))
    h.json(dict(base, pret=True, age=int(time.time() - c["quand"]), **b))


def r_choix(h):
    """« Je l'ai » / « Je ne l'ai pas » / retour au calcul automatique, pour tous les articles d'un colis."""
    d = h.corps_json()
    if d.get("etat") not in ("", "ai", "pas"):
        raise ValueError("Choix inconnu.")
    ventes = [u["id"] for u in (_unites() or {}).values() if u["commande"] == str(d.get("commande") or "-")]
    if not ventes:
        raise ValueError("Vente introuvable : actualise la page.")
    for v in ventes:
        if d["etat"]:
            db.ex("INSERT INTO envoi_choix(vente, etat, quand) VALUES (?, ?, ?) ON CONFLICT(vente) DO UPDATE SET etat = excluded.etat, quand = excluded.quand",
                  (v, d["etat"], time.time()))
        else:
            db.ex("DELETE FROM envoi_choix WHERE vente = ?", (v,))
    _alerte["valeur"] = None
    h.json({"ok": True})


def r_bordereaux(h):
    """Prépare le PDF des colis cochés, dans l'ordre de la page. Le travail se fait en arrière-plan."""
    d = h.corps_json()
    voulus = {str(x) for x in (d.get("commandes") or [])}
    b = colis()
    liste = [c for c in (b or {}).get("prets", []) if c["commande"] in voulus and c["bordereau"]]
    if not liste:
        raise ValueError("Aucun colis prêt avec un bordereau : actualise la page.")
    with _verrou:
        if ETAT["en_cours"]:
            raise ValueError("Les bordereaux sont déjà en préparation.")
        ETAT.update(en_cours=True, faits=0, total=len(liste), erreur="")
    threading.Thread(target=preparer, args=(liste,), daemon=True).start()
    h.json({"ok": True, "total": len(liste)})


def r_pdf(h):
    s = session()
    if not s.get("colis") or not PDF.exists():
        raise ValueError("Prépare d'abord les bordereaux.")
    nom = f"bordereaux-{time.strftime('%Y-%m-%d', time.localtime(s['id'] / 1000))}-{len(s['colis'])}-colis.pdf"
    h.envoyer(200, PDF.read_bytes(), "application/pdf", {"Content-Disposition": f'inline; filename="{nom}"'})


def r_demander(h):
    """« Obtenir le bordereau » : même action que dans Scalency, seulement quand Ethan clique."""
    commande = str(h.corps_json().get("commande") or "")
    if commande not in {u["commande"] for u in (_unites() or {}).values()}:
        raise ValueError("Vente introuvable : actualise la page.")
    try:
        r = scalency.demander_bordereau(commande)
    except scalency.ErreurScalency as e:
        raise ValueError(str(e))
    h.json({"ok": True, "message": str(r.get("message") or "Demande envoyée.")[:300]})


def r_fait(h):
    """Pendant la session : colis fait, mis de côté (pas trouvé), ou retour en arrière. Hors session : « Déjà emballé »
    (colis fait sans passer par la session), et etat '' le remet dans la liste."""
    d = h.corps_json()
    commande, etat = str(d.get("commande") or ""), d.get("etat")
    if etat not in ("fait", "cote", ""):
        raise ValueError("Choix inconnu.")
    with _verrou:
        s = session()
        dans = any(c["commande"] == commande for c in s.get("colis", []))
        if d.get("session") and (d["session"] != s.get("id") or not dans):
            raise ValueError("De nouveaux bordereaux ont été préparés entre-temps : recharge la page.")
        if not dans and etat == "cote":
            raise ValueError("Ce colis n'est pas dans la session.")
        if not dans and etat and commande not in {u["commande"] for u in (_unites() or {}).values()}:
            raise ValueError("Vente introuvable : actualise la page.")
        if etat == "fait":
            db.ex("INSERT OR REPLACE INTO envoi_faits(commande, quand) VALUES (?, ?)", (commande, time.time()))
        else:
            db.ex("DELETE FROM envoi_faits WHERE commande = ?", (commande,))
        _alerte["valeur"] = None
        if dans:
            s["etats"][commande] = etat
            _enregistrer(s)
    h.json({"ok": True, "etats": s.get("etats", {})})


def r_etapes(h):
    """Étapes des ventes en cours lues par l'extension dans la session Scalency d'Ethan. Réponse : les ventes à faire relire."""
    d = h.corps_json()
    if d.get("erreur"):
        delais.noter_erreur(str(d["erreur"]))
        return h.json({"ok": True, "relire": []})
    delais.recevoir(d.get("etapes"))
    _alerte["valeur"] = None
    if d.get("relues"):      # Scalency vient de relire des ventes sur Vinted : leurs dates ont pu changer
        compta.lancer_rafraichir()
        return h.json({"ok": True, "relire": []})
    h.json({"ok": True, "relire": delais.a_relire((_unites() or {}).values())})


PATRON = ("admin",)          # adresses des acheteurs et achats d'Ethan : jamais l'employée
ROUTES = [
    ("GET", r"/api/envoi", r_envoi, PATRON),
    ("GET", r"/api/envoi/bordereaux.pdf", r_pdf, PATRON),
    ("POST", r"/api/envoi/bordereaux", r_bordereaux, PATRON),
    ("POST", r"/api/envoi/demander", r_demander, PATRON),
    ("POST", r"/api/envoi/etapes", r_etapes, PATRON),
    ("POST", r"/api/envoi/choix", r_choix, PATRON),
    ("POST", r"/api/envoi/fait", r_fait, PATRON),
]
