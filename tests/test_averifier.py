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

print("\n  TOUT EST OK\n")
