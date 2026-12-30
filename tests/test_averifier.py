"""Articles › À vérifier : lecture du fichier Excel, rapprochement avec les annonces de Vinted, suivi et validation.

Lancement : python tests/test_averifier.py   (avec le Python où « anthropic » est installé)
"""
import io
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
os.environ.update({"VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-averifier-"), "SCALENCY_API_KEY": "scal_live_test",
                   "SCALENCY_BASE_URL": "http://127.0.0.1:9/rien"})

from vinted_auto import averifier, db, modifier  # noqa: E402

db.init()
n = 0


def ok(msg):
    global n
    n += 1
    print(f"  ✔ {n}. {msg}")


def xlsx(lignes) -> bytes:
    """Comme Google Sheets et Excel : textes partagés, nombres, cases à cocher ; les cellules vides manquent."""
    textes, rows = [], []
    for i, l in enumerate(lignes, 1):
        cs = []
        for j, v in enumerate(l):
            ref = f"{chr(65 + j)}{i}"
            if isinstance(v, bool):
                cs.append(f'<c r="{ref}" t="b"><v>{int(v)}</v></c>')
            elif isinstance(v, (int, float)):
                cs.append(f'<c r="{ref}"><v>{v}</v></c>')
            elif v is not None:
                textes.append(v)
                cs.append(f'<c r="{ref}" t="s"><v>{len(textes) - 1}</v></c>')
        rows.append(f'<row r="{i}">{"".join(cs)}</row>')
    m = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {m} xmlns:r="{r}"><sheets><sheet name="A" sheetId="1" r:id="rId3"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId3" Target="worksheets/sheet7.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst {m}>' + "".join(f"<si><t>{escape(t)}</t></si>" for t in textes) + "</sst>")
        z.writestr("xl/worksheets/sheet7.xml", f'<worksheet {m}><sheetData>{"".join(rows)}</sheetData></worksheet>')
    return b.getvalue()


def ann(i, titre, vues=0, favoris=0, prix=20.0, sku=""):
    return {"id": i, "titre": titre, "prix": prix, "vues": vues, "favoris": favoris, "publiee_le": 0, "etat": "masquee", "sku": sku,
            "lien": "", "photos": []}


def poser(compte, *lignes, anciennes=None):
    modifier._enregistrer(compte, lignes=list(lignes), quand=time.time(), anciennes=anciennes or {})


def par_titre():
    return {(l["titre"], l["vues"]): l for l in averifier.liste()["lignes"]}


for c, login, statut in (("c1", "ineshabits", "ok"), ("c2", "malia3dre", "pause"), ("c3", "zoethandressing", "bloque")):
    db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, ?)", (c, login, statut))

TETE = ["Vérifiée", "Catégorie", "Compte", "Article", "SKU", "Vues", "Favoris", "Prix", "Notes"]
FICHIER = [TETE,
           [False, "Déjà vendu", "Inès", "Boucles d’oreilles dorées", "TEMU-1", 76, 15, 16.9],
           [False, "Déjà vendu", "Inès", "Boucles d’oreilles dorées", "—", 20, 2, 16.9],
           [False, "Déjà vendu", "Malia", "Lot de 2 bougeoirs dorés martelés, look ancien", "SHEIN-sh26", 39, 21, 24.9],
           [False, "Prometteur", "Malia", "Broche & perles", "SHEIN-sj1", 10, 1, 15.9, "refaire la photo 1"],
           [True, "Prometteur", "Malia", "Cendrier rond", "SHEIN-sh9", 0, 0, 19.9],
           [False, "Prometteur", "Zoé", "Vase", None, 5, 0, 9.9],
           [False, "Prometteur", "Truc", "Vase", None, 5, 0, 9.9]]
for mauvais in (b"pas un excel", xlsx([["A", "B"], ["x", "y"]]), xlsx([TETE])):
    try:
        averifier.importer(mauvais)
        raise AssertionError("aurait dû être refusé")
    except ValueError:
        pass
assert averifier.importer(xlsx(FICHIER)) == {"ajoutees": 7, "deja": 0}
assert averifier.importer(xlsx(FICHIER)) == {"ajoutees": 0, "deja": 7}
ok("Fichier Excel lu, réimporté sans doublon ; un autre fichier est refusé")

l = par_titre()
assert l["Broche & perles", 10]["souci"] == "lecture" and l["Broche & perles", 10]["note"] == "refaire la photo 1"
assert l["Cendrier rond", 0]["validee_le"] and not l["Broche & perles", 10]["validee_le"]
assert l["Vase", 5]["souci"] == "compte_inconnu" and [x["souci"] for x in averifier.liste()["lignes"]][5] == "compte_inactif"
ok("Cases cochées et notes reprises ; compte pas encore lu, banni ou inconnu : dit clairement")

poser("c1", ann("11", "Boucles d'oreilles dorees", 20, 2, 16.9), ann("12", "Boucles d'oreilles dorées", 76, 15, 16.9, "TEMU-1"))
poser("c2", ann("21", "Lot de 2 bougeoirs dorés martelés, style ancien", 39, 21, 24.9, "sh26"), ann("22", "Broche & perles", 14, 3, 12.9, "SHEIN-sj1"),
      ann("23", "Cendrier rond", 0, 0, 19.9, "SHEIN-autre"), ann("24", "Autre chose", 39, 21, 24.9))
l = par_titre()
assert l["Boucles d’oreilles dorées", 76]["annonce"]["id"] == "12" and l["Boucles d’oreilles dorées", 20]["annonce"]["id"] == "11"
assert l["Lot de 2 bougeoirs dorés martelés, look ancien", 39]["annonce"]["id"] == "21"
assert l["Broche & perles", 10]["annonce"]["id"] == "22"
ok("Même titre deux fois, titre reformulé, vues et prix qui ont bougé : la bonne annonce à chaque fois")

poser("c2", ann("31", "Titre tout neuf"), ann("99", "Lot de 2 bougeoirs dorés martelés, look ancien", 39, 21, 24.9, "sh26"),
      anciennes={"22": {"par": "30", "sku": "", "lien": ""}, "30": {"par": "31", "sku": "", "lien": ""}})
l = par_titre()
assert l["Broche & perles", 10]["annonce"]["id"] == "31"
assert l["Lot de 2 bougeoirs dorés martelés, look ancien", 39]["souci"] == "partie"
ok("Republiée par Scalency : suivie ; disparue : signalée, jamais confondue avec une autre")

aid = db.ex("INSERT INTO annonces(produit_id, compte_id, vinted_id, cree, maj) VALUES (1, 'c2', '41', 0, 0)")
db.maj("annonces", aid, remplace_vinted_id="31", modif_etat="validee")
assert par_titre()["Broche & perles", 10]["annonce"]["id"] == "31"
db.maj("annonces", aid, modif_etat="faite")
poser("c2", ann("41", "Broche corrigée"))
assert par_titre()["Broche & perles", 10]["annonce"]["titre"] == "Broche corrigée"
ok("Remplacée depuis « Modifier » : la liste suit la nouvelle annonce")


class H:
    def __init__(self, corps):
        self.corps_json = lambda: corps

    def json(self, d):
        self.rendu = d


i = par_titre()["Broche & perles", 10]["id"]
averifier.r_valider(H({"validee": True}), str(i))
assert par_titre()["Broche & perles", 10]["validee_le"]
averifier.importer(xlsx(FICHIER))
assert par_titre()["Broche & perles", 10]["validee_le"]
averifier.r_valider(H({"validee": False}), str(i))
assert not par_titre()["Broche & perles", 10]["validee_le"]
ok("Valider, puis réimporter : la validation reste ; on peut la remettre à vérifier")


# ---- remettre toutes les validées sur Vinted
from vinted_auto import atelier, config, scalency  # noqa: E402

atelier.lancer = lambda fn, *x: fn(*x)
atelier.verifier = lambda x: [] if atelier.compte_publiable(db.q1("SELECT * FROM comptes WHERE id = ?", (x["compte_id"],))) else ["le compte ne peut pas publier (en pause)"]
publiees, actives = [], {"c1"}
atelier.publier_plusieurs = lambda ids, *x: publiees.append(list(ids))
supprimees = set()
scalency.appel = lambda m, c, **k: {"data": [{"new_item_id": i} for i in supprimees] if c == "/jobs" else
                                    [{"id": f"x{j}", "status": "active"} for j in range(20 if k["params"]["account_id"] in actives else 2)]}
db.ex("DELETE FROM a_verifier")
db.ex("DELETE FROM annonces")
NOMS = ["Contenu", "Prix", "Rien", "Pas finie", "Pas validée", "Prix sans photo", "Partie", "Jamais ouverte"]
poser("c1", *[ann(str(500 + k), "Lampe " + t, 30 + k, 1) for k, t in enumerate(NOMS)])
poser("c2", ann("600", "Lampe en pause", 9, 1))
averifier.importer(xlsx([TETE] + [[t != "Pas validée", "", "Inès", "Lampe " + t, None, 30 + k, 1, 20.0] for k, t in enumerate(NOMS)]
                        + [[True, "", "Malia", "Lampe en pause", None, 9, 1, 20.0]]))
src = db.ex("INSERT INTO annonces(produit_id, compte_id, cree, maj) VALUES (1, 'c1', 0, 0)")
CONTENU = {"titre": "Lampe", "description": "Texte", "photo_face": "f.jpg", "photo_dos": "d.jpg"}
db.maj("annonces", src, statut="annulee", **CONTENU)


def modif(vid, compte="c1", statut="prete", prix=20.0, etat="preparation", **plus):
    i = db.ex("INSERT INTO annonces(produit_id, compte_id, cree, maj) VALUES (1, ?, 0, 0)", (compte,))
    db.maj("annonces", i, **{**CONTENU, **plus}, statut=statut, prix=prix, remplace_vinted_id=vid, remplace_annonce_id=src,
           modif_etat=etat, modif_ancienne={"prix": 20.0})
    return i


contenu, prix = modif("500", photo_face="neuve.jpg", prix=25.0), modif("501", prix=22.0)
rien = modif("502")
modif("503", statut="variante", photo_face="x.jpg")
modif("504", photo_face="neuve.jpg")
modif("505", statut="a_photographier", prix=18.0, photo_face="", photo_dos="", titre="Texte de l'IA")
modif("506", statut="en_file", etat="validee", photo_face="neuve.jpg")
modif("600", "c2", photo_face="neuve.jpg")


def raisons(p):
    return {x["titre"]: x["raison"] for x in p["bloquees"]}


p = averifier.plan()
assert [x["id"] for x in p["remplacer"]] == [str(contenu), str(prix), str(rien)] and p["parties"] == 1, p
assert raisons(p) == {"Lampe Pas finie": "modification pas terminée (variante, texte ou photos)", "Lampe Prix sans photo":
                      "modification pas terminée (variante, texte ou photos)", "Lampe Jamais ouverte": averifier.PAS_ICI,
                      "Lampe en pause": "le compte ne peut pas publier (en pause)"}, p
ok("Plan : toutes les validées repartent, même sans changement ; raison claire sinon ; jamais une déjà partie ni une non validée")

# Jamais ouverte, mais faite avec Vinted Auto : elle repart de sa fiche, son texte et ses photos
config.IMAGES.mkdir(parents=True, exist_ok=True)
for f in ("f.jpg", "d.jpg"):
    (config.IMAGES / f).write_bytes(b"photo")
pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, cree, maj) VALUES ('https://fr.shein.com/x-p-1.html', '1', 's1', 'lu', '{}', 0, 0)")
ici = db.ex("INSERT INTO annonces(produit_id, compte_id, cree, maj) VALUES (?, 'c1', 0, 0)", (pid,))
db.maj("annonces", ici, **CONTENU, titre_base="Lampe", vinted_id="507", statut="publiee", prix=20.0)
assert averifier.plan()["remplacer"][-1]["id"] == "v507"

# Copie gardée, puis suppression sur Vinted
lues = []
averifier._telecharger = lambda url: lues.append(url) or b"\xff\xd8\xffphoto"
scalency.annonce = lambda i: {"id": i, "account_id": "c1", "title": "?", "status": "deleted", "photos": []}
lignes = [dict(l, photos=[f"https://images/{l['id']}"]) for l in modifier._cache()["c1"]["lignes"]]
poser("c1", *lignes)
averifier.sauvegarder()
assert len(lues) == len(NOMS) and lues[-1] == "https://images/504", "les validées d'abord"
c = averifier._copies()
assert (c["total"], c["fiches"], c["photos"], c["validees"]) == (9, 9, 8, {"total": 8, "fiches": 8, "photos": 7}), c
modifier.relire_si_vieux = averifier.sauvegarder_si_besoin = lambda: None
h = H({})
averifier.r_liste(h)
assert {x["titre"][6:]: x.get("depart") for x in h.rendu["lignes"]} == {
    "Contenu": "prete", "Prix": "prete", "Rien": "prete", "Pas finie": "ouvrir", "Pas validée": None, "Prix sans photo": "ouvrir",
    "Partie": "partie", "Jamais ouverte": "prete", "en pause": "compte"}, h.rendu["lignes"]
averifier.sauvegarder()
assert len(lues) == len(NOMS)
ok("Copie : fiche et photos gardées ici, téléchargées une seule fois")

assert averifier.plan()["vacances"] == []
actives.clear()
p = averifier.plan()
assert len(p["remplacer"]) == 4 and p["vacances"] == ["ineshabits"], p
ok("Encore masquées à la dernière lecture de Scalency : un rappel à vérifier, pas un blocage")
supprimees.update(l["id"] for l in lignes)
assert averifier.plan()["vacances"] == []
ok("Annonces supprimées encore montrées masquées par Scalency : pas confondu avec le mode vacances")

poser("c1")
modifier._corriger_cache("c1", "507")
l = {x["titre"]: x for x in averifier.liste()["lignes"]}["Lampe Jamais ouverte"]
assert l["souci"] == "partie" and l["annonce"]["etat"] == "supprimee" and l["annonce"]["photo"] == "/fichiers/copie-507-1.jpg"
assert [x["id"] for x in averifier.plan()["remplacer"]] == [str(contenu), str(prix), str(rien), "v507"]
atelier.refaire_prompts = lambda i: None
assert averifier.tout_envoyer([str(prix), "v507"]) == {"remplacer": 2}
neuve = db.q1("SELECT * FROM annonces WHERE remplace_vinted_id = '507'")
assert publiees == [[prix, neuve["id"]]] and not averifier.ENVOI["en_cours"]
assert (neuve["titre"], neuve["prix"], neuve["photo_face"], neuve["modif_etat"], neuve["remplace_annonce_id"]) == ("Lampe", 20.0, "f.jpg", "validee", ici)
assert db.q1("SELECT modif_etat FROM annonces WHERE id = ?", (contenu,))["modif_etat"] == "preparation"
ok("Déjà supprimées de Vinted : elles repartent quand même, et seulement ce qui a été confirmé")

db.maj("annonces", neuve["id"], statut="publiee", vinted_id="907", modif_etat="faite")
poser("c1", ann("907", "Lampe"))
p = averifier.plan()
assert "v907" not in [x["id"] for x in p["remplacer"]] and p["parties"] == 2, p
ok("Une annonce déjà repartie ne repart pas une deuxième fois")

scalency.annonces_du_compte = lambda c: []
scalency.demandes_actives = lambda c: [{"type": "delete", "refs": {"sku": "SHEIN-s9"}}]
a9, p9 = {"compte_id": "c1", "id": 0, "remplace_vinted_id": "1"}, {"id": 9, "sku": "s9", "goods_id": "", "lien": ""}
assert atelier.doublon(a9, p9, {}) == ""
scalency.demandes_actives = lambda c: [{"type": "publish", "refs": {"sku": "SHEIN-s9"}}]
assert atelier.doublon(a9, p9, {})
scalency.demandes_actives = lambda c: []
scalency.annonces_du_compte = lambda c: [{"id": "77", "sku": "SHEIN-s9"}]
poser("c1", ann("78", "Autre", sku="SHEIN-s9"))
supprimees.clear()
assert atelier.doublon(a9, p9, {})
supprimees.add("77")
assert "même SKU" in atelier.doublon(a9, p9, {})
supprimees.add("78")
assert atelier.doublon(a9, p9, {}) == ""
ok("Suppression en attente au même SKU : pas un doublon ; publication en attente : doublon")

print("\n  TOUT EST OK\n")
