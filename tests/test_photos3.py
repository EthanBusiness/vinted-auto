"""Les 3 photos d'une annonce : 1 (API, de face), 2 (zoom de la 1, sans API), 3 (API, autre angle).
La scène du compte est un logement où l'on se déplace ; même personne, mais look qui change d'une annonce à l'autre.

Lancement : python tests/test_photos3.py   (aucune requête vers l'IA, Scalency ou Shein)
"""
import io
import os
import sys
import tempfile
from pathlib import Path

os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp(prefix="va-photos3-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from vinted_auto import atelier, db  # noqa: E402
from vinted_auto.config import IMAGES  # noqa: E402

db.init()
IMAGES.mkdir(parents=True, exist_ok=True)

SCENE = {"id": "c1", "login": "julie", "scene_fichier": "scene.jpg",
         "scene_description": "une femme brune dans un salon avec un canapé beige et un meuble télé blanc"}
FICHE = {"titre": "Lampe champignon"}


def photo_test(l=600, h=800) -> bytes:
    """Fond blanc avec un carré rouge au centre (le produit)."""
    im = Image.new("RGB", (l, h), "white")
    for x in range(l // 2 - 60, l // 2 + 60):
        for y in range(h // 2 - 60, h // 2 + 60):
            im.putpixel((x, y), (200, 0, 0))
    b = io.BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()


def test_zoom_centre_meme_taille():
    z = Image.open(io.BytesIO(atelier.zoomer(photo_test(), 2)))
    assert z.size == (600, 800), z.size
    # Le carré rouge (120 px) occupe maintenant 240 px : le centre est rouge, le bord gauche aussi à 200 px du centre
    assert z.getpixel((300, 400))[0] > 150 and z.getpixel((300, 400))[1] < 80
    assert z.getpixel((300 - 100, 400))[0] > 150 and z.getpixel((300 - 100, 400))[1] < 80
    assert z.getpixel((10, 10)) == (255, 255, 255) or min(z.getpixel((10, 10))) > 240


def test_trois_photos_dans_l_ordre():
    (IMAGES / "a1-face.jpg").write_bytes(photo_test())
    (IMAGES / "a1-dos.jpg").write_bytes(photo_test())
    a = {"photo_face": "a1-face.jpg", "photo_dos": "a1-dos.jpg"}
    noms = atelier.noms_photos(a)
    assert noms == ["a1-face.jpg", "a1-face-zoom2.jpg", "a1-dos.jpg"], noms
    assert (IMAGES / "a1-face-zoom2.jpg").is_file()
    db.set_reglage("zoom_photo", "1")           # pas de zoom : 2 photos
    assert atelier.noms_photos(a) == ["a1-face.jpg", "a1-dos.jpg"]
    db.set_reglage("zoom_photo", "1,5")
    assert atelier.noms_photos(a)[1] == "a1-face-zoom1.5.jpg"
    db.set_reglage("zoom_photo", "2")
    assert atelier.photo_zoom("absente.jpg") == ""
    (IMAGES / "casse.jpg").write_bytes(b"pas une image")
    assert atelier.photo_zoom("casse.jpg") == ""   # jamais bloquant : l'annonce part avec 2 photos


def test_photos_retirees_et_ordre():
    """Choix fait dans « Vérification » : c'est lui qui part vers Scalency, et il tombe si une photo est refaite."""
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, cree, maj) VALUES ('https://fr.shein.com/x-p-1.html', 'lu', '{}', 0, 0)")
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, photo_face, photo_dos, cree, maj) "
                "VALUES (?, 'c1', 'prete', 'a1-face.jpg', 'a1-dos.jpg', 0, 0)", (pid,))
    envoyees, avant = [], atelier.photos.envoyer
    atelier.photos.envoyer = lambda contenu, ext, nom: envoyees.append(nom) or f"https://x/{len(envoyees)}.jpg"
    lire = lambda: db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))  # noqa: E731
    try:
        assert len(atelier.urls_photos(lire())) == 3
        atelier.garder_photos(aid, ["face", "zoom"])
        assert atelier.noms_photos(lire()) == ["a1-face.jpg", "a1-face-zoom2.jpg"]
        p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
        assert len(atelier.corps_scalency(lire(), p, atelier.urls_photos(lire()))["photos"]) == 2
        deja = atelier.urls_photos(lire())
        atelier.garder_photos(aid, ["zoom", "face"])          # même nombre, autre ordre : à renvoyer
        assert atelier.urls_photos(lire()) != deja and atelier.noms_photos(lire())[0] == "a1-face-zoom2.jpg"
    finally:
        atelier.photos.envoyer = avant
    for mauvais in ([], ["face", "face"], ["autre"], None):
        try:
            atelier.garder_photos(aid, mauvais)
        except ValueError:
            continue
        raise AssertionError(mauvais)
    db.maj("annonces", aid, photo_dos="a1-face.jpg")           # photo refaite : on revoit les 3
    assert len(atelier.noms_photos(lire())) == 3
    db.maj("annonces", aid, statut="en_file")
    try:
        atelier.garder_photos(aid, ["face"])
    except ValueError:
        return
    raise AssertionError("déjà envoyée")


def test_vetement_cadre_de_pres_et_dos_sans_miroir():
    analyse = {"type": "vetement", "famille": "vetement", "presentation": "femme_du_compte", "type_article": "Trench long",
               "description_visuelle": "trench long beige"}
    face, dos = atelier.construire_prompts(analyse, FICHE, SCENE, 5)
    assert "REMPLIT 70 à 80 %" in face and "BEAUCOUP PLUS PRÈS" in face and "CENTRE EXACT" in face
    assert "MÊME CADRAGE" not in face and "MÊME POINT DE VUE" not in face     # la femme en pied, l'article tout petit
    assert "jamais dans un miroir" in face and "n'est ni agrandi ni collé" in face
    assert "ne change JAMAIS" in face and "N'invente aucun" in face
    assert "même femme que sur la scène" in face and "LOOK DU JOUR" in face
    # Photo 3 : retouche de la photo 1, de dos sur place, pas d'image inversée, sans renvoyer le fond
    assert "RETOUCHE de la 1re photo" in dos and "PAS de miroir" in dos and "pas d'image inversée" in dos
    assert "SCÈNE du compte" not in dos and "MANNEQUIN du compte" not in dos
    assert "SELFIE DANS LE MIROIR" not in face and "n'ajoute AUCUN miroir" in face   # jamais de miroir ajouté


def test_zoom_sur_la_partie_du_corps_ou_se_porte_l_article():
    for article, attendu in (("Guêtres en laine", "JAMBES"), ("Jambières tricotées", "JAMBES"), ("Bottines à talon", "PIEDS"),
                             ("Robe pull", "du haut jusqu'en bas"), ("Pull col roulé", "BUSTE"), ("T-shirt court", "BUSTE"),
                             ("Jean large", "BAS du corps"), ("Mini jupe", "TAILLE jusqu'au bas"), ("Bonnet côtelé", "TÊTE"),
                             ("Pyjama short", "du haut jusqu'en bas"), ("Chemise de nuit", "du haut jusqu'en bas"), ("Truc inconnu", "où se porte l'article")):
        assert attendu in atelier.zone_vetement({"type_article": article}), article
    base = {"type": "vetement", "presentation": "femme_du_compte", "description_visuelle": "x"}
    cas = [dict(base, famille="vetement", type_article="Guêtres en laine"),
           dict(base, famille="chaussures", type_article="Bottines"),
           dict(base, famille="vetement", type_article="Pull", presentation="autre_personne", porteur="un homme")]
    for analyse in cas:
        face, dos = atelier.construire_prompts(analyse, FICHE, SCENE, 1)
        assert "CADRAGE SERRÉ" in face and "RAPPEL DU CADRAGE" in face and "MÊME POINT DE VUE" not in face, analyse
        assert "même cadrage" in dos or "même distance que la 1re" in dos      # la 3e photo garde le zoom de la 1re
    # Les objets ne changent pas : leur cadrage convient à Ethan
    objet = {"type": "objet", "famille": "maison_deco", "presentation": "objet_seul", "fond_compte": True, "type_article": "Lampe"}
    assert "CADRAGE SERRÉ" not in atelier.construire_prompts(objet, FICHE, SCENE, 1)[0]


def test_look_change_mais_meme_personne():
    looks = {atelier.look_du_jour(g, "porte") for g in range(1, 21)}
    assert len(looks) >= 15, len(looks)           # 20 annonces : presque jamais le même look
    for g in (1, 2, 3):
        assert "même personne" in atelier.look_du_jour(g, "accessoire")
    assert atelier.look_du_jour(7) == atelier.look_du_jour(7)   # toujours le même pour une annonce donnée


def test_objet_pose_sur_un_meuble_du_logement():
    analyse = {"type": "objet", "famille": "maison_deco", "presentation": "objet_seul", "fond_compte": True,
               "type_article": "Lampe", "description_visuelle": "lampe champignon en verre ambré",
               "second_angle": "la lampe tournée pour montrer son câble"}
    c = atelier.compte_photos(analyse, SCENE)
    face, dos = atelier.construire_prompts(analyse, FICHE, c, 3)
    assert "QU'ON VOIT SUR LA PHOTO DU FOND" in face and "s'était approchée" in face and "LOGEMENT" in face
    assert "REMPLIT 50 à 70 %" in face and "N'invente AUCUN meuble" in face and "jamais seul au milieu" in face
    assert "Ignore leur décor" in face and "PRODUIT EN ACTION, quel qu'il soit" in face and "à côté de l'évier" in face and "DIFFÉRENTES de celles du site" in face and "ni trop lumineuse" in face          # pas la mise en scène Shein, pas surexposé
    assert "n'apparaît pas" in face                 # la femme de la scène n'est pas sur la photo de l'objet
    assert "CHANGEMENT DE POINT DE VUE" in dos and "câble" in dos and "même tasse" in dos
    assert "taille réelle" in face.lower() or "TAILLE RÉELLE" in face


def test_accessoire_et_autre():
    sac = {"type": "vetement", "famille": "sac", "presentation": "femme_du_compte", "type_article": "Sac", "fond_compte": True}
    assert atelier.style_de(sac) == "objet"              # sac : posé sur un meuble, sans mannequin
    face, dos = atelier.construire_prompts(sac, FICHE, atelier.compte_photos(sac, SCENE), 2)
    assert "LOOK DU JOUR" not in face and "n'apparaît pas" in face and "CHANGEMENT DE POINT DE VUE" in dos
    enfant = {"type": "vetement", "famille": "vetement", "presentation": "autre_personne", "fond_compte": True,
              "porteur": "un petit garçon de 4 ans", "type_article": "Pull"}
    face, dos = atelier.construire_prompts(enfant, FICHE, atelier.compte_photos(enfant, SCENE), 2)
    assert "petit garçon" in face and "LOGEMENT" in face and "AUTRE ANGLE" in dos


def test_photo3_objet_change_de_point_de_vue_pas_l_article():
    """Rideau de four du 30/12 : le four restait de face et seul le rideau pivotait. Aucune consigne ne doit plus dire de
    garder le décor figé en tournant l'article, même avec une ancienne analyse qui parle d'un objet « tourné »."""
    objets = [{"type": "objet", "famille": "maison_deco", "presentation": "objet_seul", "fond_compte": f, "type_article": "Rideau",
               "second_angle": "le rideau tourné vers la gauche"} for f in (True, False)]
    objets += [{"type": "objet", "famille": "animaux", "presentation": "autre_personne", "porteur": "un chat", "type_article": "Panier"},
               {"type": "vetement", "famille": "chaussures", "presentation": "femme_du_compte", "type_article": "Bottines"},
               {"type": "vetement", "famille": "sac", "presentation": "femme_du_compte", "type_article": "Sac"}]
    for analyse in objets:
        textes = set()
        for graine in range(1, 9):
            _, dos = atelier.construire_prompts(analyse, FICHE, atelier.compte_photos(analyse, SCENE), graine)
            envoi = atelier.prompt_api(dos, ["photo1", "article"], atelier.SUITE_DOS if atelier.est_retouche(dos) else atelier.SUITE_VUE)
            assert "CHANGEMENT DE POINT DE VUE" in envoi and "UNE SEULE PERSPECTIVE" in envoi and "LA PIÈCE où se passe la photo" in envoi
            assert "ET AUCUNE AUTRE" in envoi and "jointe en dernier" not in envoi and "DERNIÈRE IMAGE" not in envoi
            for interdit in ("RETOUCHE de la 1re", "BASE À RETOUCHER", "même point de vue,", "fais-le pivoter", "Tout y reste",
                             "exactement celui de la 1re", "reste de la photo est inchangé", "base à retoucher"):
                assert interdit not in envoi, (analyse, interdit)
            textes.add(dos)
        assert len(textes) >= 4                          # gauche, droite, plus haut : pas toujours la même vue
    # Article porté : la personne se retourne sur place, le décor reste donc le même (inchangé)
    robe = {"type": "vetement", "famille": "vetement", "presentation": "femme_du_compte", "type_article": "Robe"}
    _, dos = atelier.construire_prompts(robe, FICHE, SCENE, 1)
    assert atelier.est_retouche(dos) and "BASE À RETOUCHER" in atelier.prompt_api(dos, ["article", "photo1"])


def test_refaire_les_photos_prend_les_consignes_du_moment():
    db.ex("INSERT OR REPLACE INTO comptes(id, login) VALUES ('r1', 'refaire')")
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, analyse, cree, maj) VALUES ('l', 'lu', '{}', "
                "'{\"type\": \"objet\", \"famille\": \"maison_deco\", \"presentation\": \"objet_seul\"}', 0, 0)")
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre_base, prompt_face, prompt_dos, photo_face, photo_dos, cree, maj) "
                "VALUES (?, 'r1', 'prete', 'Rideau', 'ancien', 'ancien', 'a.jpg', 'b.jpg', 0, 0)", (pid,))
    atelier.refaire_photos(aid)
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))
    assert a["statut"] == "a_photographier" and not a["photo_dos"] and "CHANGEMENT DE POINT DE VUE" in a["prompt_dos"]


def test_fonds_du_compte_a_partir_de_la_scene():
    """Décor « objets », mannequin « bijoux » et profil : faits à partir de la scène (même logement, même personne)."""
    from vinted_auto import ia, serveur
    vus = []
    ia._appel = lambda quoi, **kw: (vus.append(kw["messages"][0]["content"]) or "PROMPT", 0.0)
    (IMAGES / "scene.jpg").write_bytes(photo_test())
    db.ex("INSERT OR REPLACE INTO comptes(id, login, scene_fichier, scene_description) VALUES ('c1', 'julie', 'scene.jpg', "
          "'une femme brune dans un salon')")
    c = db.q1("SELECT * FROM comptes WHERE id = 'c1'")
    assert serveur._scene_jointe(c, "objet") and serveur._scene_jointe(c, "profil") and not serveur._scene_jointe(c, "scene")
    t = serveur._prompt_fond(c, "objet", "")
    assert "sans la femme" in t and "MÊME LOGEMENT" in vus[-1]
    # Fond déposé : le mannequin est créé DANS ce fond, et le profil part du mannequin
    (IMAGES / "fond.jpg").write_bytes(photo_test())
    db.ex("UPDATE comptes SET objet_fichier = 'fond.jpg', objet_description = 'un salon beige' WHERE id = 'c1'")
    c = db.q1("SELECT * FROM comptes WHERE id = 'c1'")
    assert serveur._reference(c, "scene")[2] == "objet" and serveur._reference(c, "profil")[2] == "scene"
    t = serveur._prompt_fond(c, "scene", "")
    assert "place la femme dans CE logement" in t and "La photo du FOND du compte sera jointe" in vus[-1]
    db.ex("UPDATE comptes SET objet_fichier = '' WHERE id = 'c1'")
    c = db.q1("SELECT * FROM comptes WHERE id = 'c1'")
    t = serveur._prompt_fond(c, "bijou", "")
    assert "la même femme" in t and "MÊME FEMME" in vus[-1]
    serveur._prompt_fond(c, "scene", "")
    assert "VRAI LOGEMENT ORDINAIRE" in vus[-1] and "studio" in vus[-1] and "miroir" in vus[-1]
    assert "terrasse" not in vus[-1]
    assert "jamais un studio" in serveur.prompt_profil(c)



def test_bijou_gros_plan_puis_pose_sur_un_meuble():
    analyse = {"type": "bijou", "famille": "bijou", "presentation": "femme_du_compte", "type_article": "Bracelet jonc",
               "description_visuelle": "bracelet jonc doré"}
    c = atelier.compte_photos(analyse, SCENE)
    assert c.get("scene_fichier") == "scene.jpg"          # le mannequin dans le fond, plus la mannequin « bijoux »
    face, dos = atelier.construire_prompts(analyse, FICHE, c, 4)
    assert "POIGNET" in face and "on ne voit PAS la femme en entier" in face and "logement" in face
    assert "posé à plat sur un meuble" in dos and "Personne sur la photo" in dos
    collier = dict(analyse, type_article="Collier fin")
    assert "COU" in atelier.construire_prompts(collier, FICHE, c, 4)[0]


def test_objet_hors_piece_de_vie_sans_fond():
    """Dérouleur de papier toilette, organiseur de cuisine, guirlande d'extérieur : l'IA dit fond_compte = false,
    et la photo se fait sans le fond du compte."""
    analyse = {"type": "objet", "famille": "maison_deco", "presentation": "objet_seul", "fond_compte": False,
               "type_article": "Support papier toilette", "mise_en_situation": "dans des toilettes lumineuses"}
    assert atelier.compte_photos(analyse, dict(SCENE, objet_fichier="fond.jpg")) == {}
    face, _ = atelier.construire_prompts(analyse, FICHE, {}, 1)
    assert "toilettes" in face and "LOGEMENT" not in face
    regle = (Path(__file__).resolve().parent.parent / "vinted_auto" / "ia.py").read_text(encoding="utf-8")
    assert "papier toilette" in regle and "guirlandes d'extérieur" in regle   # la règle donnée à l'IA



def test_article_montre_en_train_de_servir():
    """Canapé pour chat du 30/12, photographié vide : le chat doit être dessus, le même sur les photos 1 et 3."""
    canape = {"type": "objet", "famille": "animaux", "presentation": "objet_seul", "type_article": "Canapé pour chat",
              "usage": "Petit canapé moelleux où dort un chat.", "utilisateur": "un chat adulte, couché en rond dans le canapé."}
    for fond in (True, False):
        a = dict(canape, fond_compte=fond)
        face, dos = atelier.construire_prompts(a, FICHE, SCENE, 1)
        assert "où dort un chat" in face and "couché en rond" in face and "OBLIGATOIRE" in face and "PAS IA" in face
        assert "couché en rond" in dos and "jamais deux" in dos
        robe = atelier.pelage("un chat", SCENE)
        assert robe in face and robe == atelier.pelage("chat", SCENE)       # le chat de la maison, toujours le même
        assert len(atelier.prompt_api(face, ["logement"] + ["article"] * 6)) < 32000
    assert len({atelier.pelage("un chat", {"id": f"c{i}"}) for i in range(30)}) >= 4
    # Article analysé avant la 4.53 : le titre ou la famille suffisent
    ancien = {"type": "objet", "famille": "maison_deco", "presentation": "objet_seul", "type_article": "Fauteuil"}
    assert "OBLIGATOIRE" in atelier.construire_prompts(dict(ancien, titre_annonce="Petit fauteuil pour chat blanc"), FICHE, SCENE, 1)[0]
    # Motif de chat, ou objet qui se comprend tout seul : personne sur la photo
    for a in (dict(ancien, titre_annonce="Tapis motif chat noir"), dict(ancien, usage="Éclaire la chambre", utilisateur="")):
        face, dos = atelier.construire_prompts(a, FICHE, SCENE, 1)
        assert "OBLIGATOIRE" not in face and "EN TRAIN DE SERVIR" in face and "jamais deux" not in dos
    mains = atelier.construire_prompts(dict(ancien, utilisateur="deux mains d'adulte, qui épluchent une carotte"), FICHE, SCENE, 1)[0]
    assert "cinq doigts" in mains and "moustaches" not in mains
    lapin = atelier.construire_prompts(dict(canape, utilisateur="un lapin nain, assis dedans"), FICHE, SCENE, 1)[0]
    assert "PAS IA" in lapin and "cinq doigts" not in lapin
    harnais = {"type": "objet", "famille": "animaux", "presentation": "autre_personne", "porteur": "un chien de taille moyenne", "type_article": "Harnais"}
    assert atelier.pelage("chien", SCENE) in atelier.construire_prompts(harnais, FICHE, SCENE, 1)[0]


def test_titre_de_l_annonce_dans_le_prompt():
    db.ex("INSERT OR REPLACE INTO comptes(id, login) VALUES ('t1', 'titre')")
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, analyse, cree, maj) VALUES ('l2', 'lu', '{}', "
                "'{\"type\": \"objet\", \"famille\": \"maison_deco\", \"presentation\": \"objet_seul\"}', 0, 0)")
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre_base, cree, maj) VALUES (?, 't1', 'a_photographier', "
                "'Fauteuil pour chat blanc', 0, 0)", (pid,))
    atelier.refaire_prompts(aid)
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))
    assert "un chat, qui se sert" in a["prompt_face"] and "un chat, qui se sert" in a["prompt_dos"]


def test_fonds_avec_personnalite_differente():
    """Chaque nouveau logement a sa personnalité (pièce, style, couleurs, disposition), jamais le style d'un autre compte."""
    from vinted_auto import ia, serveur
    vus = []
    ia._appel = lambda quoi, **kw: (vus.append(kw["messages"][0]["content"]) or "PROMPT", 0.0)
    styles = set()
    for i in range(6):
        db.ex("INSERT OR REPLACE INTO comptes(id, login) VALUES (?, ?)", (f"p{i}", f"compte{i}"))
        c = db.q1("SELECT * FROM comptes WHERE id = ?", (f"p{i}",))
        serveur._prompt_fond(c, "objet", "")
        assert "LOGEMENT DE CE COMPTE" in vus[-1] and "PAS D'IA" in vus[-1] and "tout beige" in vus[-1]
        assert "classe moyenne" in vus[-1] and "riche" in vus[-1]
        styles.add(db.q1("SELECT fond_style FROM comptes WHERE id = ?", (f"p{i}",))["fond_style"])
    assert len(styles) == 6, styles                      # 6 comptes, 6 styles différents
    serveur._prompt_fond(db.q1("SELECT * FROM comptes WHERE id = 'p0'"), "scene", "")
    assert "PAS de miroir" in vus[-1] and "n'ajoute aucun miroir" in vus[-1]
    assert "selfie dans le miroir" not in serveur.prompt_profil(db.q1("SELECT * FROM comptes WHERE id = 'p0'") | {"scene_fichier": "x.jpg"})
    assert "européenne" in vus[-1] and all(int(m.split(" de ")[1][:2]) <= 27 for m in ia.MANNEQUINS)
    assert "PAS une top modèle" in vus[-1] and "silhouette moyenne" in vus[-1] and "t-shirt blanc uni et jean clair" not in vus[-1]
    assert "beige, crème" not in atelier.AESTHETIC


if __name__ == "__main__":
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            f()
            print("ok", nom)
    print("\nTout est bon ✔")
