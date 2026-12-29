"""Articles › Sur Vinted : liste des annonces des comptes actifs, SKU retrouvés, modification = nouvelle annonce puis
suppression de l'ancienne, jamais l'inverse, jamais sans clic ; et choix des photos du site.

Lancement : python tests/test_modifier.py   (avec le Python où « anthropic » est installé)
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
sys.path[:0] = [str(RACINE), str(RACINE / "tests")]

import faux_services as faux  # noqa: E402

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{serveur.server_address[1]}"
os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-modifier-"), "VINTED_AUTO_PAUSE_LECTURE": "0",
    "ANTHROPIC_API_KEY": "sk-ant-test", "ANTHROPIC_BASE_URL": B, "VINTED_AUTO_IMAGES_SHEIN": B + "/images",
    "SCALENCY_API_KEY": "scal_live_test", "SCALENCY_BASE_URL": B + "/api/pub/public_api/v1",
    "SUPABASE_URL": B, "SUPABASE_KEY": "sb_secret_test", "GEMINI_API_KEY": "", "OPENAI_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import atelier, db, equipe, modifier, paquet, scalency  # noqa: E402

atelier.lancer = lambda fn, *a: fn(*a)          # tout se fait tout de suite
atelier.IMAGES.mkdir(parents=True, exist_ok=True)
db.init()
n = 0


def ok(msg):
    global n
    n += 1
    print(f"  ✔ {n}. {msg}")


def refuse(fn, *args, mot=""):
    try:
        fn(*args)
    except ValueError as e:
        assert mot in str(e), e
        return str(e)
    raise AssertionError("aurait dû être refusé")


def lire(i):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (i,))


def item(i, compte, titre, statut="inactive", **plus):
    return dict({"id": i, "account_id": compte, "title": titre, "price": 20.0, "views": 3, "favourites": None, "age_days": 5.0, "status": statut,
                 "sold": False, "sku": None, "supplier_link": None, "photo_url": f"https://images1.vinted.net/{i}.jpeg", "replaced_by": None}, **plus)


for c, statut in (("vt-1", "ok"), ("vt-2", "pause"), ("vt-8", "eteint"), ("vt-9", "bloque")):
    db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, ?)", (c, "compte_" + c[-1], statut))
LIEN = "https://fr.shein.com/Robe-p-24616628.html"
faux.ITEMS_EXISTANTS.clear()
faux.ITEMS_EXISTANTS.update({
    "vt-1": [item("100", "vt-1", "Robe fuchsia", replaced_by=None), item("90", "vt-1", "Robe fuchsia", "deleted", replaced_by="100"),
             item("80", "vt-1", "Robe fuchsia", "deleted", replaced_by="90", sku="SHEIN-sz2310071691901000", supplier_link=LIEN),
             item("101", "vt-1", "Vendue", sold=True), item("102", "vt-1", "Déjà remplacée", replaced_by="103"),
             item("104", "vt-1", "Lampe sans lien", "active"), item("105", "vt-1", "Robe d'ici", "active")],
    "vt-2": [item("200", "vt-2", "En pause")], "vt-8": [item("800", "vt-8", "Agent éteint")], "vt-9": [item("900", "vt-9", "Banni", "active")]})

# ---- la liste
modifier.rafraichir()
d = modifier.liste()
par_id = {l["id"]: l for l in d["lignes"]}
assert set(par_id) == {"100", "104", "105", "200"}, set(par_id)
ok("Liste : en ligne et masquées des comptes actifs ; ni banni, ni agent éteint, ni vendue, ni déjà remplacée")
assert par_id["100"]["sku"] == "SHEIN-sz2310071691901000" and par_id["100"]["lien"] == LIEN and par_id["100"]["etat"] == "masquee"
assert par_id["100"]["anciens_numeros"] == ["90", "80"]
ok("SKU et lien perdus par les republications retrouvés sur les annonces d'avant")
appel, scalency.appel = scalency.appel, lambda *a, **k: (_ for _ in ()).throw(scalency.ErreurScalency("en panne", http=500))
modifier.rafraichir()
assert len(modifier.liste()["lignes"]) == 4 and "en panne" in modifier.ETAT["erreur"]
scalency.appel = appel
ok("Scalency en panne : la dernière liste reste affichée")

# ---- prix seul
modifier.changer_prix("100", 24.9)
assert faux.JOURNAL["prix"][-1]["id"] == "100" and {l["id"]: l for l in modifier.liste()["lignes"]}["100"]["prix"] == 24.9
ok("Prix seul : changé sur l'annonce en ligne, sans republier")

# ---- modification d'une annonce qui ne vient pas de Vinted Auto
assert modifier.preparer("104").get("besoin_lien")
refuse(modifier.preparer, "104", "https://exemple.fr/x", mot="Shein")
refuse(modifier.preparer, "900", mot="pas actif")
refuse(modifier.preparer, "800", mot="pas actif")
r = modifier.preparer("80")                     # un ancien numéro mène à l'annonce actuelle
aid = r["annonce_id"]
assert r["produits"][0]["lien"] == LIEN and lire(aid)["remplace_vinted_id"] == "100" and lire(aid)["statut"] == "lecture"
assert modifier.preparer("100")["annonce_id"] == aid
ok("Modifier : lien demandé s'il est inconnu, comptes bannis refusés, une seule modification par annonce")

U = [f"https://img.ltwebstatic.com/{k}.jpg" for k in range(20)]
fiche = {"titre": "Robe", "lien": LIEN, "goods_id": "24616628", "sku": "sz2310071691901000", "prix": "3.20", "images": U,
         "tailles": [{"taille": "S", "mesures": {}}, {"taille": "M", "mesures": {}}],
         "variantes": [{"nom": "S", "prix": "3.20", "image": U[0], "images": [U[0], "https://img.ltwebstatic.com/s2.jpg"]}, {"nom": "M", "prix": "12.40", "image": U[1]}]}
pid = lire(aid)["produit_id"]
atelier.recevoir_fiche(pid, fiche)
assert lire(aid)["statut"] == "variante", lire(aid)["statut"]
f = json.loads(db.q1("SELECT donnees FROM produits WHERE id = ?", (pid,))["donnees"])
assert len(atelier.photos_du_site(f)) == 21
refuse(atelier.valider_choix, pid, "", [U[5]], mot="variante")
refuse(atelier.valider_choix, pid, "M", U, mot="12 photos")
atelier.valider_choix(pid, "M", [U[5], U[7], "https://ailleurs.com/x.jpg"])
a = lire(aid)
f = json.loads(db.q1("SELECT donnees FROM produits WHERE id = ?", (pid,))["donnees"])
assert a["statut"] == "a_photographier" and a["titre"] and a["prix"] == 24.9, (a["statut"], a["erreur"], a["prix"])
assert atelier.images_article(f, "M") == [U[5], U[7]] and "choisies une par une" in a["prompt_face"]
db.maj("annonces", aid, consigne_photos="")
demandes = [p for p in faux.JOURNAL["images"]]
assert set(demandes) == {"/images/5.jpg", "/images/7.jpg"}, demandes
assert len([x for x in paquet.contenu(aid)[1] if "article" in x[0]]) == 2
ok("Variante et photos choisies d'abord ; l'IA ne regarde que ces photos ; le prix actuel sur Vinted est gardé")
refuse(atelier.retirer_image, pid, "https://img.ltwebstatic.com/inconnue.jpg")
atelier.retirer_image(pid, U[7])
refuse(atelier.retirer_image, pid, U[5], mot="seule photo")
ok("Retirer une photo la sort du choix, sans jamais revenir au tri automatique en silence")

# ---- rien ne part sans le clic « Remplacer »
db.set_reglage("publier_auto", "1")
for vue in ("face", "dos"):
    atelier.enregistrer_photo(aid, vue, b"\xff\xd8\xff\xe0" + b"0" * 2000, "jpg")
assert lire(aid)["statut"] == "prete" and equipe.nb_a_verifier() == 0
atelier.publier_plusieurs([aid], True)
modifier.finir()
assert lire(aid)["statut"] == "prete" and not faux.JOURNAL["scalency_post"] and "supprimees" not in faux.JOURNAL
ok("Publication automatique ou groupée : une modification ne part jamais toute seule")

# ---- remplacement
v100 = faux.ITEMS_EXISTANTS["vt-1"][0]
v100["sold"] = True
refuse(modifier.remplacer, aid, mot="vendue")
v100["sold"] = False
faux.ITEMS_EXISTANTS["vt-1"].append(item("106", "vt-1", "Même article ailleurs", sku="sz2310071691901000"))
modifier.rafraichir()
modifier.remplacer(aid)
assert "Doublon" in lire(aid)["erreur"] and not faux.JOURNAL["scalency_post"], lire(aid)["erreur"]
faux.ITEMS_EXISTANTS["vt-1"].pop()
modifier.rafraichir()
v100.update(status="active", sku="SHEIN-sz2310071691901000")
modifier.remplacer(aid)
a = lire(aid)
assert a["statut"] == "en_file" and len(faux.JOURNAL["scalency_post"]) == 1, (a["statut"], a["erreur"])
ok("Vendue entre-temps ou autre annonce au même SKU : refusé ; l'annonce remplacée, elle, n'est pas un doublon")
modifier.finir()
assert "supprimees" not in faux.JOURNAL
atelier.suivre_une_fois()
neuve = lire(aid)["vinted_id"]
assert lire(aid)["statut"] == "publiee" and neuve
modifier.finir()                                # Scalency ne voit pas encore la nouvelle
assert "supprimees" not in faux.JOURNAL and "attend" in lire(aid)["modif_info"]
assert atelier.attend_suppression(lire(aid)) and atelier.supprimer_produit(pid)["gardes"] == 1
faux.ITEMS_LUS[neuve] = item(neuve, "vt-1", "Nouvelle", "inactive")
db.ex("UPDATE annonces SET maj = 0 WHERE id = ?", (aid,))
modifier.finir()                                # compte en mode vacances : la nouvelle est masquée, l'ancienne reste
assert "supprimees" not in faux.JOURNAL and "masquée" in lire(aid)["modif_info"] and lire(aid)["modif_etat"] == "validee"
faux.ITEMS_LUS[neuve] = item(neuve, "vt-1", "Nouvelle", "active")
modifier.finir()
assert "supprimees" not in faux.JOURNAL         # une vérification toutes les 10 minutes
db.ex("UPDATE annonces SET maj = 0 WHERE id = ?", (aid,))
modifier.finir()
assert faux.JOURNAL["supprimees"] == ["100"] and lire(aid)["modif_etat"] == "suppression"
db.ex("UPDATE annonces SET maj = 0 WHERE id = ?", (aid,))
modifier.finir()
assert lire(aid)["modif_etat"] == "faite" and faux.JOURNAL["supprimees"] == ["100"]
ids = {l["id"] for l in modifier.liste()["lignes"]}
assert neuve in ids and "100" not in ids
ok("L'ancienne est supprimée seulement quand la nouvelle est vue en ligne, une seule fois ; la liste suit")

# ---- envoi bloqué par l'anti-robot : l'ancienne (même titre) n'est pas prise pour la nouvelle
db.maj("annonces", aid, statut="echec", vinted_id="", job_statut="failed", remplace_vinted_id="105", titre="Robe d'ici", modif_etat="validee")
assert atelier.reprendre_demande(lire(aid), {}) == "" and not lire(aid)["vinted_id"]
db.maj("annonces", aid, statut="publiee", vinted_id="105", modif_info="")
modifier.finir()
assert faux.JOURNAL["supprimees"] == ["100"]
ok("Même titre que l'ancienne : jamais confondues, jamais supprimée à l'aveugle")
db.maj("annonces", aid, vinted_id="5550001", remplace_vinted_id="100", modif_etat="faite")

# ---- annonce faite avec Vinted Auto : texte et photos repris
db.maj("annonces", aid, vinted_id="105", titre="Robe d'ici", description="Mon texte.")
modifier._corriger_cache("vt-1", neuve)          # (la nouvelle de tout à l'heure a le même SKU : ce serait un vrai doublon)
r = modifier.preparer("105")
b = lire(r["annonce_id"])
assert b["id"] != aid and b["statut"] == "prete" and b["description"] == "Mon texte." and b["photo_face"] and not r["produits"]
assert b["remplace_annonce_id"] == aid and b["prix"] == 20.0 and atelier.doublon(b, db.q1("SELECT * FROM produits WHERE id = ?", (b["produit_id"],)), {}) == ""
db.ex("UPDATE comptes SET statut = 'ok' WHERE id = 'vt-2'")
refuse(atelier.changer_compte, b["id"], "vt-2", mot="même compte")
db.ex("UPDATE comptes SET statut = 'pause' WHERE id = 'vt-2'")
modifier.remplacer(b["id"])
assert lire(b["id"])["statut"] == "en_file"
atelier.annuler(b["id"])
assert lire(b["id"])["modif_etat"] == "preparation"
ok("Annonce de Vinted Auto : on repart de son texte et de ses photos, sur le même compte")
b2 = modifier.preparer("200")
assert b2.get("besoin_lien")
aid2 = modifier.preparer("200", LIEN)["annonce_id"]
atelier.recevoir_fiche(lire(aid2)["produit_id"], dict(fiche, variantes=[]))
assert lire(aid2)["statut"] == "variante"
atelier.valider_choix(lire(aid2)["produit_id"], "", [])
assert lire(aid2)["statut"] == "a_photographier"
db.maj("annonces", aid2, statut="prete", photo_face="x.jpg", photo_dos="y.jpg")
refuse(modifier.remplacer, aid2, mot="ne peut pas publier")
ok("Compte en pause : la modification se prépare, mais ne part pas")
# ---- copie d'une modification sur un autre compte : la rédaction garde son prix et ses photos choisies
from vinted_auto import ventes  # noqa: E402
cp = ventes._copie_de_modification(pid)
normale, copie = [db.ex("INSERT INTO annonces(produit_id, compte_id, statut, prix, prix_manuel, cree, maj) VALUES (?, 'vt-1', 'generation', ?, ?, 0, 0)",
                        (cp, p, m)) for p, m in ((0, 0), (27.5, 1))]
atelier.generer(cp, [normale, copie])
assert lire(copie)["prix"] == 27.5 and lire(copie)["titre"] and "choisies une par une" in lire(copie)["prompt_face"], lire(copie)
assert lire(normale)["prix"] not in (0, 27.5)
atelier.recalculer_prix()
assert lire(copie)["prix"] == 27.5
ok("Copie d'une modification : prix de la modification gardé après la rédaction et si la règle de prix change")

print("\n  TOUT EST OK\n")
