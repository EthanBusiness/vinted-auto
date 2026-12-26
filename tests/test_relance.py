"""« Relancer les échecs » : chaque annonce en échec repart de l'étape où elle s'est arrêtée, jamais les doublons ni les
annonces incomplètes, et rien ne bouge tant que Claude refuse la clé.

Lancement : python tests/test_relance.py   (avec le Python où « anthropic » est installé)
"""
import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

import faux_services  # noqa: E402

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
PORT = serveur.server_address[1]

os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-relance-"),
    "ANTHROPIC_API_KEY": "sk-ant-refusee", "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
    "SCALENCY_API_KEY": "scal_live_test", "SCALENCY_BASE_URL": f"http://127.0.0.1:{PORT}/api/pub/public_api/v1",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import atelier, db, serveur as _serveur  # noqa: E402,F401

LANCES = []


def lancer(fn, *args):
    LANCES.append((fn.__name__, args))
    if fn is atelier.generer:
        fn(*args)


atelier.lancer = lancer
db.init()
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'lea', 1, 1, 'ok')")
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('banni', 'banni', 1, 1, 'bloque')")


def annonce(erreur, redigee=True, photos=True, lu=True, compte="c1", **champs):
    fiche = {"titre": "Miroir", "lien": "https://fr.shein.com/x-p-1.html", "images": [],
             "variantes": [{"nom": "Noir", "prix": 4.2}], "variante_choisie": "Noir"}
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, cree, maj) VALUES (?, ?, ?, 0, 0)",
                (fiche["lien"], "lu" if lu else "erreur", json.dumps(fiche)))
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, erreur, taille_requise, cree, maj) "
                "VALUES (?, ?, 'echec', ?, 0, 0, 0)", (pid, compte, erreur))
    if redigee:
        champs = dict(dict(titre="Miroir doré", titre_base="Miroir doré", corps="Joli.", description="Joli miroir.",
                           prix=14.9, catalog_id=1934), **champs)
    if photos:
        champs.update(photo_face="f.png", photo_dos="d.png")
    if champs:
        db.maj("annonces", aid, **champs)
    return aid


def lire(aid):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))


def iso(il_y_a_h):
    return datetime.fromtimestamp(time.time() - il_y_a_h * 3600, timezone.utc).isoformat().replace("+00:00", "Z")


def captcha():
    """Demandes restées « à vérifier » chez Scalency (captcha Vinted) : statuts et champs copiés de vraies demandes."""
    atelier.photos.envoyer = lambda contenu, ext, nom: "https://x.supabase.co/" + nom
    jobs, posts = faux_services.JOBS, faux_services.JOURNAL["scalency_post"]
    n0 = [700]

    def bloquee(titre, etat="verify", fin=30, **champs):
        n0[0] += 1
        jid = n0[0]
        jobs[jid] = {"id": jid, "account_id": "c1", "type": "publish", "status": etat, "status_label": "À vérifier",
                     "reason": "À vérifier : envoi bloqué par l'anti-robot", "title": titre, "new_item_id": None,
                     "updated_at": iso(fin), "done_at": iso(fin) if etat == "verify" else None}
        aid = annonce("", verif="ok", titre=titre, titre_base=titre, photos_en_ligne=["u1", "u2"], **champs)
        db.maj("annonces", aid, statut="en_file", job_id=jid, job_statut="queued")
        return aid, jid

    def item(num, titre, age_jours, lue_h, **k):
        return dict({"id": str(num), "account_id": "c1", "title": titre, "sku": None, "status": "active",
                     "age_days": age_jours, "updated_at": iso(lue_h)}, **k)

    def relancer(aid, forcer=False):
        atelier.publier_plusieurs([aid], forcer)
        return lire(aid)

    a, ja = bloquee("Miroir étoile")
    b, jb = bloquee("Écharpe marron")
    normal, jn = bloquee("Envoi normal", fin=0.1)
    jobs[jn]["done_at"] = None
    atelier.suivre_une_fois()
    assert lire(a)["statut"] == "echec" and "captcha" in lire(a)["erreur"], lire(a)
    assert lire(normal)["statut"] == "en_file"
    assert {x["id"] for x in atelier.annonces_en_echec() if x["relance"] == "publication"} >= {a, b}
    print("  ✔ 5. Demande bloquée par le captcha : l'annonce passe en échec et peut être relancée ; un envoi normal n'y touche pas")

    # Dressing jamais relu depuis (vide, ou seulement une annonce tout juste publiée) : on ne renvoie pas à l'aveugle
    n = len(posts)
    for items in ([], [item(1, "Neuve", 0.1, 2.4)], [item(1, "Vieille", 9, 40)]):
        faux_services.ITEMS_EXISTANTS["c1"] = items
        x = relancer(a)
        assert x["statut"] == "echec" and x["erreur"] == atelier.PAS_RELU and jobs[ja]["status"] == "verify", (items, x)
    assert len(posts) == n
    x = relancer(a, forcer=True)
    assert x["statut"] == "en_file" and x["job_id"] != ja and jobs[ja]["status"] == "cancelled" and len(posts) == n + 1, x
    print("  ✔ 6. Compte pas relu par Scalency : rien ne part ; « Elle n'est pas sur Vinted » la renvoie")

    # Dressing relu : passée quand même (sans SKU, comme en vrai) -> en ligne ; sinon ancienne annulée + demande neuve
    faux_services.ITEMS_EXISTANTS["c1"] = [item(1, "Vieille", 9, 2), item(2, "écharpe  marron", 1, 2)]
    x = relancer(b)
    assert x["statut"] == "publiee" and x["vinted_id"] == "2" and len(posts) == n + 1, x
    c, jc = bloquee("Tapis ovale")
    atelier.suivre_une_fois()
    x = relancer(c)
    assert x["statut"] == "en_file" and x["job_id"] != jc and jobs[jc]["status"] == "cancelled" and len(posts) == n + 2, x
    print("  ✔ 7. Compte relu : déjà en ligne → rien n'est renvoyé ; absente → ancienne demande annulée, une seule neuve")

    # Annulation refusée (409 : déjà close) -> on renvoie ; Scalency injoignable -> on ne renvoie pas
    vraie = atelier.scalency.annuler
    for http, code, attendu in ((409, "conflit", "en_file"), (0, "reseau", "echec")):
        d, jd = bloquee(f"Sac {http}")
        atelier.suivre_une_fois()
        n = len(posts)

        def refus(job, http=http, code=code):
            raise atelier.scalency.ErreurScalency("non", code, http)
        atelier.scalency.annuler = refus
        x = relancer(d)
        assert x["statut"] == attendu and len(posts) == n + (attendu == "en_file"), x
    atelier.scalency.annuler = vraie
    print("  ✔ 8. Demande déjà close : renvoyée ; Scalency injoignable : rien ne part")

    # Relancée depuis Scalency pendant ce temps : on suit cette demande, sans en créer une autre
    e, je = bloquee("Foulard")
    atelier.suivre_une_fois()
    n = len(posts)
    jobs[je].update(status="running", done_at=None)
    assert relancer(e)["statut"] == "en_file" and lire(e)["job_id"] == je and len(posts) == n
    f, jf = bloquee("Carillon")
    atelier.suivre_une_fois()
    jobs[jf].update(status="running", done_at=None)
    atelier.suivre_une_fois()
    assert lire(f)["statut"] == "en_file" and not lire(f)["erreur"]
    jobs[jf].update(status="done", new_item_id=99)
    atelier.suivre_une_fois()
    assert lire(f)["statut"] == "publiee" and lire(f)["vinted_id"] == "99"
    print("  ✔ 9. Relancée depuis Scalency : suivie jusqu'à la mise en ligne, jamais envoyée deux fois")


def main():
    refus = "Rédaction : Claude refuse la clé Anthropic : vérifie-la dans Réglages."
    texte = [annonce(refus, redigee=False, photos=False) for _ in range(3)]
    lecture = annonce("Lecture de la fiche : délai", redigee=False, photos=False, lu=False)
    photo = annonce("À compléter : photos manquantes", photos=False)
    verif = annonce("Scalency : refus")
    publi = annonce("Scalency : refus", verif="ok")
    doublon = annonce("Doublon bloqué : déjà en ligne", verif="ok")
    incomplete = annonce("À compléter : catégorie à choisir", catalog_id=None)
    banni = annonce(refus, redigee=False, photos=False, compte="banni")

    etapes = {a["id"]: a["relance"] for a in atelier.annonces_en_echec()}
    attendu = {**{i: "redaction" for i in texte}, lecture: "lecture", photo: "photos", verif: "verification",
               publi: "publication", doublon: "doublon", incomplete: "completer"}
    assert etapes == attendu, etapes
    assert banni not in etapes
    print("  ✔ 1. Chaque échec est rangé à la bonne étape ; compte banni jamais relancé")

    r = atelier.relancer_echecs([a for a in atelier.annonces_en_echec() if a["relance"] == "redaction"])
    assert not r["faits"] and "refuse la clé" in r["erreurs"][0], r
    assert all(lire(i)["statut"] == "echec" and lire(i)["erreur"] == refus for i in texte) and not LANCES
    print("  ✔ 2. Clé toujours refusée : on le dit tout de suite et rien n'est touché")

    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test"
    r = atelier.relancer_echecs(atelier.annonces_en_echec())
    assert r["faits"] == {"lecture": 1, "redaction": 3, "photos": 1, "verification": 1, "publication": 1}, r
    assert not r["erreurs"]
    for i in texte:
        assert lire(i)["statut"] == "a_photographier" and lire(i)["titre_base"] and not lire(i)["erreur"], lire(i)
    assert lire(lecture)["statut"] == "lecture"
    assert lire(photo)["statut"] == "a_photographier"
    assert lire(verif)["statut"] == "prete" and lire(verif)["erreur"] == atelier.ATTENTE_VERIF
    assert [x for x in LANCES if x[0] == "publier_plusieurs"] == [("publier_plusieurs", ([publi],))]
    print("  ✔ 3. Bonne clé : textes rédigés, fiche à relire, photos, vérification ; seule l'annonce vérifiée repart sur Vinted")

    assert lire(doublon)["statut"] == "echec" and lire(incomplete)["statut"] == "echec"
    print("  ✔ 4. Doublon et annonce incomplète : laissés en échec, à corriger à la main")
    captcha()
    print("\nTout est bon ✔")


if __name__ == "__main__":
    main()
