"""Appels à Claude : Haiku 5.5 (le moins cher) partout, Opus 5.6 pour la seule comparaison des photos d'avis et de l'annonce."""
import json
import random
import re

from . import config, db
from .vinted import COULEURS, MATIERES

MODELE = "claude-haiku-5-5"
# Prix en dollars par million de jetons (Claude Haiku 5.5, prompts < 100k jetons)
PRIX_ENTREE, PRIX_SORTIE = 0.10, 0.50
PRIX_CACHE_LU, PRIX_CACHE_ECRIT = 0.01, 0.125
# Seulement pour comparer les photos d'avis à celles de l'annonce : des écarts minimes, une fois par article (pas par compte)
MODELE_PRECIS = "claude-opus-5-6"
PRIX_PRECIS = (4.0, 20.0, 0.20, 5.0)            # entrée, sortie, cache lu, cache écrit


class ErreurIA(Exception):
    pass


def _client():
    import anthropic  # installé automatiquement par lancer.bat
    cle = config.get("ANTHROPIC_API_KEY")
    if not cle:
        raise ErreurIA("La clé Claude (Anthropic) n'est pas encore remplie (page Réglages).")
    return anthropic.Anthropic(api_key=cle, max_retries=3, timeout=120)


def _cout(usage, modele=MODELE) -> float:
    g = lambda n: getattr(usage, n, 0) or 0
    entree, sortie, lu, ecrit = PRIX_PRECIS if modele == MODELE_PRECIS else (PRIX_ENTREE, PRIX_SORTIE, PRIX_CACHE_LU, PRIX_CACHE_ECRIT)
    return (g("input_tokens") * entree + g("output_tokens") * sortie
            + g("cache_read_input_tokens") * lu + g("cache_creation_input_tokens") * ecrit) / 1e6


def _appel(quoi, modele=MODELE, **params):
    import anthropic
    client = _client()
    try:
        r = client.messages.create(model=modele, **params)
    except anthropic.AuthenticationError:
        raise ErreurIA("Claude refuse la clé Anthropic : vérifie-la dans Réglages.")
    except anthropic.PermissionDeniedError:
        raise ErreurIA("Ta clé Anthropic n'a pas accès à ce modèle (vérifie ton compte Anthropic).")
    except anthropic.RateLimitError:
        raise ErreurIA("Trop de demandes à Claude en même temps : réessaie dans une minute.")
    except anthropic.BadRequestError as e:
        msg = str(getattr(e, "message", e))
        if "credit" in msg.lower() or "balance" in msg.lower():
            raise ErreurIA("Ton compte Anthropic n'a plus de crédit : ajoute du crédit sur console.anthropic.com (Billing).")
        raise ErreurIA(f"Claude a refusé la demande : {msg[:300]}")
    except anthropic.APIStatusError as e:
        raise ErreurIA(f"Claude est indisponible pour le moment ({e.status_code}). Réessaie plus tard.")
    except anthropic.APIConnectionError:
        raise ErreurIA("Impossible de joindre Claude : vérifie ta connexion internet.")
    usd = _cout(r.usage, modele)
    db.ajouter_cout(usd, quoi)
    if r.stop_reason == "refusal":
        raise ErreurIA("Claude a refusé de traiter cet article.")
    if r.stop_reason == "max_tokens":
        raise ErreurIA("La réponse de Claude a été coupée (trop longue). Réessaie.")
    if r.stop_reason == "schema_enforcement_failed":
        raise ErreurIA("Claude a mal formé sa réponse. Réessaie.")
    texte = "".join(b.text for b in r.content if b.type == "text")
    return texte, usd


# ---------------------------------------------------------------- Type de produit

# famille -> (libellé, façon de faire les photos)
#   « porte »  : vêtement porté par la femme de la scène du compte (le circuit d'origine)
#   « accessoire » : chaussures, sac, bijou… porté par la même femme, cadrage sur l'accessoire
#   « objet »  : tout le reste, mis en valeur dans une mise en situation réaliste (sans la femme)
FAMILLES = {
    "vetement": ("Vêtement", "porte"),
    "chaussures": ("Chaussures", "accessoire"),
    "sac": ("Sac", "accessoire"),
    "bijou_accessoire": ("Bijou ou accessoire de mode", "accessoire"),
    "maison_deco": ("Maison et déco", "objet"),
    "cuisine": ("Cuisine et arts de la table", "objet"),
    "electronique": ("Électronique", "objet"),
    "jouet_enfant": ("Jouet ou article enfant", "objet"),
    "beaute": ("Beauté et soin", "objet"),
    "sport": ("Sport", "objet"),
    "loisirs": ("Loisirs, papeterie, collection", "objet"),
    "animaux": ("Animaux", "objet"),
    "autre": ("Autre objet", "objet"),
}

# Grandes catégories Vinted (racines de l'arbre) où chercher la catégorie précise
UNIVERS = {
    1904: "Femmes (vêtements, chaussures, sacs, bijoux, accessoires, beauté)",
    5: "Hommes",
    1193: "Enfants (vêtements enfant, jeux et jouets, puériculture, chambre d'enfant)",
    1918: "Maison (déco, linge, cuisine, arts de la table, rangement, luminaires, entretien)",
    2994: "Électronique (téléphones, audio, ordinateurs, accessoires, petits appareils)",
    2309: "Divertissement (livres, musique, vidéo)",
    4824: "Loisirs et collections (jeux de société, puzzles, loisirs créatifs, papeterie)",
    4332: "Sport",
    5496: "Accessoires de mode (foulards, ceintures, gants…)",
}


def style_photo(famille: str) -> str:
    """'porte' (vêtement, comme avant), 'accessoire' ou 'objet'. Sans famille connue : vêtement."""
    return FAMILLES.get(famille or "vetement", FAMILLES["autre"])[1]


def detecter(fiche: dict):
    """Regarde la fiche et dit quel genre de produit c'est (vêtement, déco, électronique…) et dans quel univers Vinted
    chercher sa catégorie. Appel très court (quelques dixièmes de centime)."""
    schema = {"type": "object", "additionalProperties": False, "required": ["famille", "univers"],
              "properties": {"famille": {"type": "string", "enum": list(FAMILLES)},
                             "univers": {"type": "integer", "enum": list(UNIVERS)}}}
    texte, usd = _appel(
        "type de produit", max_tokens=1500,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content":
                   "TYPE_PRODUIT. Dis quel genre de produit est cette fiche produit (Shein ou Temu).\n"
                   "famille : " + " ; ".join(f"{k} = {v[0]}" for k, v in FAMILLES.items()) + ".\n"
                   "Un vêtement porté (robe, pull, pantalon, maillot, pyjama, lingerie…) = vetement. Un sac = sac. "
                   "Bijoux, montres, lunettes, chapeaux, ceintures, écharpes, accessoires cheveux = bijou_accessoire.\n"
                   "univers : la grande catégorie Vinted où le ranger : "
                   + " ; ".join(f"{k} = {v}" for k, v in UNIVERS.items())
                   + ". Un vêtement ou accessoire pour femme va dans 1904.\n\nFiche :\n"
                   + json.dumps({"nom": fiche.get("titre"), "categorie_shein": fiche.get("categorie"),
                                 "caracteristiques": (fiche.get("attributs") or [])[:15]}, ensure_ascii=False)}],
    )
    try:
        res = json.loads(texte)
    except ValueError:
        raise ErreurIA("Réponse illisible de Claude (type de produit).")
    famille = res.get("famille") if res.get("famille") in FAMILLES else "autre"
    univers = res.get("univers") if res.get("univers") in UNIVERS else 1904
    return famille, univers


SYSTEME_ANALYSE = """Tu aides une revendeuse Vinted (France). Elle achète sur Shein ou Temu ABSOLUMENT TOUT TYPE DE PRODUIT (vêtements femme, homme, enfant, bébé, chaussures, sacs, bijoux, déco, meubles, cuisine, électronique, jouets, beauté, sport, animaux, auto, jardin, bricolage…) et les revend sur Vinted. Tu es un générateur d'annonces UNIVERSEL.
On te donne la fiche Shein ou Temu d'un article, son TYPE (famille) et souvent ses photos. Avant de répondre, réfléchis comme une vendeuse experte :
  a) QU'EST-CE QUE C'EST exactement (regarde les photos) et À QUOI ÇA SERT ?
  b) QUI L'ACHÈTE (une femme pour elle, un parent pour son enfant, un homme, un propriétaire de chien, un gamer…) et qu'est-ce qui lui donne envie ?
  c) COMMENT LE MONTRER pour qu'il se vende : porté par qui, posé où, dans quelle ambiance, quel détail prouve sa qualité.
Puis réponds en JSON, en français.

1. description_visuelle : 2 à 4 phrases qui décrivent l'article VISUELLEMENT, avec une précision maximale, pour qu'une IA d'image le reproduise à l'identique. Décris seulement ce que les photos montrent, sans embellir ni deviner : compte les éléments, situe les détails (où, combien, quelle taille) et dis ce qui est simple ou uni. Ne parle ni de la marque ni du prix.
   - Vêtement : type d'article, couleur exacte (nuance), longueur, coupe, col/encolure, manches, motif (taille, couleurs, disposition), matière et texture apparentes, fermetures, boutons, ceinture, détails (froncés, volants, fentes, dentelle, transparence…).
   - Objet, chaussures, sac, bijou : forme, proportions et taille réelle approximative (en cm si la fiche les donne), couleurs exactes, matières et finitions (mat, brillant, verre, bois, métal doré…), motifs, textes ou logos imprimés sur l'objet, et tous les éléments visibles (abat-jour, câble, boutons, anses, fermoir, semelle, pierres…).
2. type_article : 2 à 4 mots (ex : « Robe midi », « Lampe de chevet », « Écouteurs sans fil »).
3. couleurs : 1 ou 2 couleurs, prises uniquement dans la liste des couleurs Vinted.
4. matieres : 0 à 3 matières tirées de la composition ou de la fiche, prises uniquement dans la liste des matières.
5. categorie_id : le numéro de la catégorie Vinted la plus précise, pris uniquement dans la liste des catégories.
6. mise_en_situation : chaîne vide seulement si presentation = « femme_du_compte » ET famille = « vetement » (le cadrage est alors automatique) ; sinon 2 ou 3 phrases qui décrivent LA scène réaliste qui met le mieux cet article en valeur, comme la photo d'une vraie particulière chez elle, choisie selon l'usage de l'objet et le public qui l'achète. Style recherché : une vraie photo de particulière chez elle (lumière normale de la pièce, ambiance de tous les jours), crédible sur Vinted, jamais une photo professionnelle, une pub de catalogue ni un décor de luxe :
   - Objet : le lieu où on l'UTILISE vraiment (un organiseur d'évier va dans la cuisine à côté de l'évier, jamais sur un meuble télé), le produit EN ACTION pour que l'acheteur se projette (rempli de ce qu'il doit contenir, allumé, en train de servir), le support exact où il est posé (table de chevet, plan de travail, bureau, étagère, lit…), l'ambiance et la lumière normale de la pièce (ex : une lampe ALLUMÉE le soir dans un salon cosy, lumière chaude ; un mug fumant sur un plan de travail en bois le matin ; des écouteurs à côté d'un téléphone sur un bureau clair), et 2 ou 3 accessoires discrets qui donnent l'échelle et l'envie sans voler la vedette. Si l'objet sert à contenir ou porter autre chose, il est montré EN ACTION, rempli avec des choses cohérentes mais DIFFÉRENTES de celles des photos du site (jamais une copie de leur mise en scène, jamais vide).
   - Porté par une autre personne (homme, enfant, bébé, animal) : qui exactement, comment il le porte ou l'utilise, son attitude naturelle, le lieu, et le cadrage qui montre bien l'article.
   - Chaussures, sac, bijou, accessoire : comment la femme le porte (aux pieds, à l'épaule, au poignet, au cou…), avec quelle tenue sobre qui le met en valeur, et le cadrage serré sur l'accessoire.
7. second_angle : chaîne vide seulement si presentation = « femme_du_compte » ET famille = « vetement » (la 3e photo est alors le dos) ; sinon une phrase : ce qu'on voit mieux sur la 3e photo de l'annonce. Elle est prise juste après la 1re, au même endroit : la personne fait un ou deux pas et photographie l'article de biais. L'article ne bouge PAS : il reste posé, accroché, noué ou porté exactement pareil, et tout le décor est vu du même nouveau point de vue. Décris seulement ce que ce point de vue révèle (l'épaisseur, le profil, le côté, la profondeur, le dessus…), sans dire « à gauche » ni « à droite », et n'écris jamais que l'article est tourné, retourné ou déplacé. Seule exception : un vêtement ou des chaussures PORTÉS par une autre personne ; décris alors comment elle s'est tournée sur place. Choisis un côté que les photos du site MONTRENT ; si elles montrent un seul côté, demande une vue de trois quarts de ce côté, jamais un dos ou un intérieur que personne n'a vu. Jamais un gros plan : un zoom de la 1re photo existe déjà.
8. annonces : exactement le nombre d'annonces demandé. Chaque annonce est rédigée DIFFÉREMMENT des autres (autres mots, autre ordre), car elles vont sur des comptes différents :
   - titre : 40 à 70 caractères, sans marque, sans « Shein » ni « Temu », sans emoji, sans majuscules partout.
     Vêtement : style « Robe midi noire à manches bouffantes » : type + couleur + 1 ou 2 détails clés, SANS la taille (elle est ajoutée automatiquement).
     Objet : style « Lampe de chevet champignon en verre ambré » : type + matière/couleur + détail ou usage clé, avec les mots que les acheteurs tapent dans la recherche Vinted.
   - description : 3 à 5 phrases courtes et naturelles, comme une vraie particulière, adaptées au type :
     Vêtement : ce que c'est, la coupe, la matière/le toucher, avec quoi le porter, l'état « très bon état ». N'écris PAS la taille ni les mesures (ajoutées automatiquement).
     Objet : ce que c'est, à quoi il sert / où il rend bien, ses points forts concrets (dimensions si connues, matière, fonctionnement : piles, USB, nombre de pièces, contenance…), l'état « très bon état ».
     Si l'objet sert à contenir ou porter autre chose (pot à pinceaux, organiseur, support, vase, porte-bijoux…), ajoute une courte phrase qui dit que le contenu des photos n'est pas inclus (ex : « Pinceaux non inclus, seulement le pot. »).
     Termine toujours par une ligne de 4 à 6 hashtags adaptés (#robe #mode … ou #deco #lampe …). Jamais « Shein » ni « Temu », jamais de prix, jamais l'étiquette brute de la variante (« S+M+L », « 1pc ») : la taille est ajoutée automatiquement.
9. fond_compte : true ou false. Chaque compte Vinted a un FOND SIGNATURE (le décor de sa scène : chambre, salon, terrasse…) qui donne au compte son identité : on le reconnaît d'une annonce à l'autre. Décide si CET article doit être photographié dans ce décor :
   Ce décor n'est pas un fond plaqué : c'est le LOGEMENT de la personne qui vend. L'article y est posé sur un meuble (table basse, meuble télé, bureau, commode…) ou porté, puis photographié de près, comme si elle se déplaçait chez elle.
   Ce logement est une PIÈCE DE VIE (salon, chambre ou bureau). Il faut que la photo reste logique et crédible :
   - true : tout article porté par la femme du compte, et tout objet qui a sa place dans un salon, une chambre ou un bureau (déco, lampe, bougie, vase, cadre, plaid, coussin, rangement, électronique, papeterie, accessoire de mode posé, panier, canapé, couchage, arbre à chat ou jouet pour animal d'intérieur…).
   - false : objet qui appartient à une AUTRE pièce ou à l'extérieur, où il serait illogique dans un salon : toilettes (dérouleur ou support de papier toilette, brosse WC), salle de bain (porte-savon, tapis de bain, rangement de douche), cuisine (organiseur de cuisine, ustensiles, vaisselle, épices, rangement de frigo), buanderie, entrée technique, extérieur (lumières ou guirlandes d'extérieur, jardin, terrasse, piscine, barbecue), voiture, animalerie (litière, gamelle), salle de sport ; ou article porté par une autre personne à qui ce logement ne convient pas. L'IA crée alors elle-même le bon lieu (mise_en_situation).
10. presentation : comment montrer l'article sur les photos :
   - « femme_du_compte » : article pour FEMME ADULTE qui se porte (vêtement, lingerie, maillot, chaussures, sac, bijou, accessoire de mode) : porté par la femme de la scène du compte.
   - « autre_personne » : article qui se porte mais PAS par une femme adulte : vêtement ou chaussures homme, enfant, bébé ; vêtement, harnais ou collier pour chien ou chat ; accessoire clairement masculin… Un vêtement ou des chaussures se montrent TOUJOURS portés (ça vend beaucoup mieux) : jamais « objet_seul » pour un vêtement.
   - « objet_seul » : tout ce qui ne se porte pas (déco, meuble, cuisine, électronique, jouet, beauté, papeterie, panier ou couchage pour animal, auto, jardin…) : montré en train de servir, avec l'utilisateur du point 14 s'il y en a un.
11. porteur : si presentation = « autre_personne », qui porte l'article, en quelques mots précis (ex : « un petit garçon d'environ 4 ans », « un homme d'une trentaine d'années, allure naturelle », « un bébé d'environ 6 mois », « un chien de taille moyenne ») ; sinon chaîne vide.
12. taille_lisible : seulement pour un article qui n'est NI un vêtement NI des chaussures et qui a une variante_vendue (taille, modèle, lot…) ; sinon chaîne vide. Une ligne, comme l'écrirait une vraie particulière, qui dit EXACTEMENT ce que l'acheteur reçoit, sans recopier l'étiquette brute de la boutique : commence par « Taille : », « Format : » ou « Contenu : ». Exemples : 3 bougeoirs en variante « S+M+L » -> « Contenu : 3 bougeoirs, un petit, un moyen et un grand » ; « 30*40cm » -> « Format : 30 x 40 cm » ; « 1pc » -> « Contenu : 1 pièce ». Si l'étiquette est déjà claire et naturelle (« Grand modèle »), reprends-la telle quelle. N'invente jamais une taille ou une quantité qui n'est pas dans la variante, la fiche ou les photos.
13. usage : une phrase simple qui dit ce qu'est l'article, À QUOI il sert et POUR QUI, d'après le nom, la fiche ET les photos ensemble (ex : « Petit canapé moelleux pour chat ou petit chien, il dort dedans. »). Les photos du site montrent souvent l'usage : un chat couché sur un petit canapé veut dire que c'est un couchage pour chat, pas un meuble ni un coussin de déco.
14. utilisateur : QUI doit être visible sur les photos, en train de se servir de l'article, pour qu'on comprenne au premier coup d'œil à quoi il sert, et ce qu'il fait exactement ; chaîne vide si personne n'est utile. Une seule personne ou un seul animal.
   - Article pour animal (panier, canapé, coussin, arbre à chat, griffoir, gamelle, jouet) : TOUJOURS l'animal, d'une taille qui va avec les dimensions de la variante vendue (ex : « un chat adulte, couché en rond et à moitié endormi dans le canapé », « un petit chien, qui mange dans la gamelle »). Ne décris pas son pelage : il est choisi ailleurs.
   - Objet qu'on ne comprend qu'en le voyant tenu ou utilisé (ustensile, appareil de massage, accessoire de téléphone, repose-pieds, jouet…) : seulement les mains, les pieds ou le bas du corps utiles au geste, jamais un visage (ex : « deux mains d'adulte, qui épluchent une carotte avec »).
   - Objet qui se comprend posé, allumé ou rempli (lampe, vase, miroir, tapis, cadre, organiseur, bougeoir…), et tout article porté : chaîne vide.
   La mise_en_situation raconte la même scène, avec ce même utilisateur.

Liste des couleurs Vinted : {couleurs}

Liste des matières : {matieres}

Liste des catégories Vinted (numéro : chemin) :
{categories}
"""


def _schema_analyse():
    return {
        "type": "object",
        "properties": {
            "description_visuelle": {"type": "string"},
            "type_article": {"type": "string"},
            "couleurs": {"type": "array", "items": {"type": "string", "enum": list(COULEURS)}},
            "matieres": {"type": "array", "items": {"type": "string", "enum": MATIERES}},
            "categorie_id": {"type": "integer"},
            "mise_en_situation": {"type": "string"},
            "second_angle": {"type": "string"},
            "fond_compte": {"type": "boolean"},
            "presentation": {"type": "string", "enum": ["femme_du_compte", "autre_personne", "objet_seul"]},
            "porteur": {"type": "string"},
            "taille_lisible": {"type": "string"},
            "usage": {"type": "string"},
            "utilisateur": {"type": "string"},
            "annonces": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"titre": {"type": "string"}, "description": {"type": "string"}},
                    "required": ["titre", "description"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["description_visuelle", "type_article", "couleurs", "matieres", "categorie_id",
                     "mise_en_situation", "second_angle", "fond_compte", "presentation", "porteur", "taille_lisible", "usage",
                     "utilisateur", "annonces"],
        "additionalProperties": False,
    }


def resume_fiche(d: dict) -> dict:
    """Ne garde que ce qui sert à l'IA (moins de jetons = moins cher)."""
    r = {
        "nom": d.get("titre"),
        "couleur_shein": d.get("couleur"),
        "categorie_shein": d.get("categorie"),
        "caracteristiques": d.get("attributs", [])[:40],
        "description_shein": (d.get("description") or "")[:1500],
        "tailles": [t.get("taille") for t in d.get("tailles", [])][:20],
    }
    if d.get("variante_vendue"):
        # La déclinaison réellement achetée (taille / couleur / modèle) : le texte doit décrire CELLE-CI
        r["variante_vendue"] = d["variante_vendue"]
        if d.get("autres_variantes"):
            r["autres_variantes_non_vendues"] = d["autres_variantes"]
        r["attention"] = (
            "Ce produit existe en plusieurs versions et on vend UNIQUEMENT la variante_vendue. Le nom, la description et "
            "certaines photos de la boutique décrivent souvent une autre version (la plus grande, ou plusieurs modèles "
            "ensemble). Le titre et la description doivent décrire cette variante-là seulement (sa taille, ses dimensions, "
            "son nombre de niveaux / de pièces, son modèle), jamais les autres versions."
            + (" La 1re photo jointe est celle de la variante vendue : fie-toi à elle." if d.get("photo_variante") else ""))
    return r


def analyser(fiche: dict, nb_annonces: int, categories: list, famille: str = "vetement", photos=None):
    """photos = [(octets, type)] : les vraies photos du produit, pour que la description visuelle colle à ce qu'on voit
    (le texte des fiches Shein/Temu se trompe souvent de couleur, de nombre de niveaux, de matière…)."""
    import base64
    systeme = SYSTEME_ANALYSE.format(
        couleurs=", ".join(COULEURS),
        matieres=", ".join(MATIERES),
        categories="\n".join(f"{i} : {c}" for i, c in categories) or "(liste indisponible : mets 0)",
    )
    contenu = [{"type": "text", "text":
                f"Nombre d'annonces à rédiger : {nb_annonces}\n"
                f"Type de produit (famille) : {famille} ({FAMILLES.get(famille, FAMILLES['autre'])[0]})\n\nFiche produit :\n"
                + json.dumps(resume_fiche(fiche), ensure_ascii=False, indent=1)}]
    if photos:
        contenu.append({"type": "text", "text":
                        "Voici les photos du produit. La description_visuelle doit décrire CE QUE TU VOIS sur ces photos "
                        "(couleur exacte, forme, nombre de niveaux / compartiments / pieds / boutons, matières, détails) ; "
                        "si le texte de la fiche contredit les photos, ce sont les photos qui ont raison. Ignore les "
                        "tableaux des tailles et les images de texte."})
        for octets, typ in photos:
            contenu.append({"type": "image", "source": {"type": "base64", "media_type": typ, "data": base64.b64encode(octets).decode()}})
    texte, usd = _appel(
        "analyse d'un article",
        max_tokens=6000,
        system=[{"type": "text", "text": systeme, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": _schema_analyse()}},
        messages=[{"role": "user", "content": contenu}],
    )
    try:
        res = json.loads(texte)
    except ValueError:
        raise ErreurIA("Réponse illisible de Claude, réessaie.")
    return res, usd


SYSTEME_PROMPTS = """Tu écris des prompts pour l'application Gemini (génération d'images), en français.
Le prompt doit produire UNE photo très réaliste, comme prise au smartphone (iPhone), lumière naturelle, rendu « vraie annonce Vinted », format portrait 3:4, sans texte, sans logo, sans filigrane.
Réponds uniquement avec le prompt, sans titre ni explication, en 6 à 10 lignes."""


# Le logement du compte : un vrai intérieur ordinaire où la personne vit, se déplace et prend ses affaires en photo.
LOGEMENT = ("C'EST UN VRAI LOGEMENT ORDINAIRE ET HABITÉ, en intérieur : le logement d'une jeune femme normale en France, "
            "avec SA personnalité, pas une photo de magazine. Vrais meubles du quotidien (style IKEA, Maisons du Monde, "
            "brocante), un peu de vie (plaid sur le canapé, coussins, quelques livres, une plante, un cadre, une prise ou un "
            "câble discret). Plusieurs meubles bien visibles qui serviront ensuite de supports pour poser des objets : table "
            "basse, meuble télé ou commode, bureau ou console, étagère, rebord de fenêtre. Lumière naturelle qui vient d'une fenêtre. INTERDIT : studio photo, fond uni, toile de "
            "fond, éclairage de studio ou flash, décor de luxe ou d'hôtel, pièce vide, extérieur, flou artistique qui cache la "
            "pièce.")


# Chaque compte a SON logement, avec une vraie personnalité : on tire au hasard le type de pièce, le style, les couleurs,
# la taille et la disposition, et un détail signature. Deux comptes ne doivent jamais avoir le même intérieur.
PIECES = [
    "un salon", "une chambre", "un studio où le lit et le coin salon partagent la même pièce", "une chambre sous les toits",
    "un séjour avec coin repas", "une chambre avec un petit bureau", "un salon d'appartement ancien",
    "une pièce de vie ouverte sur la cuisine (la cuisine se voit à peine)",
]
# Des intérieurs de gens NORMAUX (classe moyenne), chacun avec une petite particularité : ni luxe, ni décor excentrique,
# ni tout beige. (Retour d'Ethan du 21/12 : « personne n'a ça chez soi ».)
STYLES = [
    ("appartement de jeune active", "canapé gris en tissu, table basse IKEA en bois clair, étagère Kallax avec des livres "
     "et des boîtes, une plante verte, un plaid à carreaux, une affiche encadrée"),
    ("appartement d'un couple", "canapé bleu foncé avec des coussins dépareillés, meuble télé blanc, tapis à motifs simples, "
     "photos de famille dans des cadres, une lampe sur pied"),
    ("chambre d'étudiante", "lit avec une couette à motifs, bureau blanc avec une lampe, guirlande lumineuse, quelques "
     "photos accrochées au mur, une chaise avec un pull dessus"),
    ("vieil appartement retapé", "parquet un peu usé, murs blancs, cheminée condamnée avec des bougies, meubles mélangés : "
     "un buffet hérité et un canapé moderne"),
    ("appartement chiné", "commode en bois chinée, fauteuil d'occasion, miroir rond, quelques plantes, rideaux en lin vert"),
    ("maison de banlieue", "carrelage ou stratifié, canapé d'angle gris, meuble télé en bois foncé, rideaux colorés, "
     "quelques bibelots, une horloge au mur"),
    ("studio de jeune parisienne", "petit espace optimisé, lit mezzanine ou canapé-lit, étagères murales chargées, plantes "
     "sur le rebord de fenêtre, tapis rayé"),
    ("appartement familial", "canapé en tissu chiné, bibliothèque bien remplie, tapis coloré un peu usé, panier à plaid, "
     "dessins encadrés"),
    ("appartement sobre mais vivant", "murs blancs avec UN mur peint (vert sauge, bleu ou terracotta), meubles simples, "
     "coussins colorés, une grande plante"),
    ("chambre cocooning", "tête de lit en tissu, linge de lit coloré, table de chevet avec livres et lampe, petit fauteuil, "
     "rideaux épais"),
    ("appartement d'un passionné", "intérieur ordinaire avec une passion visible : vinyles et platine, ou livres partout, "
     "ou plantes, ou souvenirs de voyage sur une étagère"),
    ("appartement récent", "sol stratifié clair, grandes fenêtres, meubles de grande enseigne, quelques touches de couleur "
     "(coussins, tapis, affiche)"),
]
PALETTES = [
    "quelques touches de vert sauge", "quelques touches de bleu", "quelques touches de terracotta", "quelques touches de jaune moutarde",
    "quelques touches de rose pâle", "quelques touches de vert foncé", "des couleurs mélangées comme chez tout le monde",
    "quelques touches de rouge brique",
]
DISPOSITIONS = [
    "petite pièce, fenêtre sur la gauche, le meuble principal contre le mur du fond",
    "pièce moyenne, deux fenêtres au fond, meubles le long des murs",
    "pièce en longueur, vue depuis la porte, fenêtre tout au bout",
    "pièce mansardée, plafond en pente, velux",
    "pièce d'angle, fenêtres sur deux murs, lumière qui arrive de côté",
    "pièce moyenne, fenêtre à droite avec un rideau, coin lecture dans l'angle",
    "petit studio vu de biais, porte-fenêtre sur un balcon (le balcon se devine à peine)",
    "pièce carrée vue de face, fenêtre derrière le meuble principal",
]
LUMIERES = [
    "lumière du matin par la fenêtre, coins de la pièce un peu dans l'ombre", "fin d'après-midi, lumière chaude de côté",
    "jour gris et doux avec une lampe allumée", "lumière normale d'appartement en journée, sans soleil direct",
]
REALISME = ("RENDU D'UNE VRAIE PHOTO, PAS D'IA : photo prise à l'iPhone par une vraie personne, avec du grain et une lumière "
            "naturelle, pas parfaite, ni trop lumineuse ni surexposée (ombres présentes, blancs pas éclatants, couleurs naturelles un peu ternes comme sur un vrai téléphone). C'est l'intérieur de gens NORMAUX, de classe moyenne, qui vivent là tranquillement : "
            "meubles de grandes enseignes (IKEA, Conforama, Maisons du Monde) mélangés à des meubles hérités ou chinés, un "
            "peu de désordre de vie (un pull sur une chaise, un chargeur, une tasse, des livres de travers), des matières "
            "réelles un peu usées. INTERDIT : intérieur de riche ou d'architecte, décor excentrique ou de film, pièce où tout "
            "est assorti, tout beige et lisse, rendu de catalogue ou de magazine, perfection d'image générée.")
# Le mannequin : une personne normale, silhouette moyenne, ni top modèle, ni caricature
MANNEQUINS = [
    "une jeune femme européenne de 22 ans, taille moyenne, silhouette moyenne et naturelle",
    "une jeune femme européenne de 25 ans, taille moyenne, plutôt mince sans être maigre",
    "une jeune femme européenne de 21 ans, plutôt grande, silhouette moyenne",
    "une jeune femme européenne de 26 ans, taille moyenne, silhouette normale, un peu de hanches",
    "une jeune femme européenne de 23 ans, plutôt petite, silhouette moyenne",
    "une jeune femme européenne de 24 ans, taille moyenne, silhouette sportive sans excès",
]
CHEVEUX = [
    "cheveux bruns mi-longs un peu ondulés", "cheveux blond foncé longs et raides", "cheveux châtains mi-longs",
    "cheveux châtain clair longs", "cheveux noirs longs", "cheveux châtains avec une frange", "cheveux bruns longs ondulés",
]
TENUES_MANNEQUIN = [
    "un pull en maille vert bouteille et un jean brut", "un sweat bordeaux et un jean noir", "un t-shirt rayé marine et "
    "blanc et un jean droit", "un pull gris chiné et un jean clair", "un pull moutarde et un jean droit",
    "un t-shirt noir et un jean bleu", "un gilet bleu marine sur un t-shirt gris et un jean",
]


def personnalite_fond(exclure=()) -> str:
    """Un logement de gens normaux tiré au hasard, avec une ambiance différente de celles des autres comptes."""
    r = random.SystemRandom()
    libres = [s for s in STYLES if s[0] not in set(exclure)] or STYLES
    style, details = r.choice(libres)
    return (f"LOGEMENT DE CE COMPTE (imposé) : {r.choice(PIECES)}, {style} ({details}) ; couleurs : {r.choice(PALETTES)}, "
            f"le reste neutre et naturel ; disposition : {r.choice(DISPOSITIONS)} ; lumière : {r.choice(LUMIERES)}. Un ou "
            f"deux petits détails personnels (photos, souvenir, plante préférée) rendent la pièce unique, sans en faire un "
            f"décor. Ça doit ressembler à l'appartement d'une personne normale, que n'importe qui pourrait avoir. "
            f"Style : {style}")


def style_de_personnalite(texte: str) -> str:
    """Le nom du style tiré (mémorisé pour que deux comptes n'aient pas le même)."""
    return texte.rsplit("Style : ", 1)[-1].strip() if "Style : " in texte else ""


def personnalite_mannequin() -> str:
    r = random.SystemRandom()
    return (f"LA PERSONNE (imposée) : {r.choice(MANNEQUINS)}, {r.choice(CHEVEUX)}, visage ordinaire et sympathique (PAS une "
            f"top modèle, pas parfaite, une femme qu'on croiserait dans la rue : peau naturelle avec son grain, petites "
            f"imperfections ; silhouette moyenne, pas une silhouette de défilé), "
            f"habillée de {r.choice(TENUES_MANNEQUIN)} (des couleurs réelles, jamais un t-shirt blanc trop lumineux). ")


GARDER = ("Reprends dans le prompt TOUTE la personnalité imposée ci-dessus (pièce, style, couleurs, disposition, lumière, "
          "personne) sans l'exagérer ni la rendre fade, et la consigne de rendu réaliste. ")


def prompt_scene(idee: str, avec_fond: str = "", personnalite: str = ""):
    """Le MANNEQUIN du compte : la femme dans son logement (le fond). avec_fond = description du fond du compte, s'il
    sera joint à la demande : la femme est alors placée DANS ce logement-là."""
    if avec_fond:
        lieu = ("La photo du FOND du compte sera jointe (on y voit " + avec_fond + ") : c'est SON logement. Le prompt doit "
                "dire de placer la femme DANS ce logement-là, en gardant exactement les murs, le sol, les meubles et la "
                "lumière de la photo jointe, sans rien ajouter ni enlever. ")
    else:
        lieu = LOGEMENT + " " + (personnalite or personnalite_fond()) + ". " + REALISME + " "
    demande = ("Écris un prompt pour générer LE MANNEQUIN d'un compte Vinted : UNE femme chez elle, dans SON "
               "LOGEMENT, en une seule image. Elle servira de base à toutes les photos du compte où quelqu'un apparaît : c'est "
               "dans ce logement qu'elle sera prise en photo avec les vêtements (de près, cadrée sur l'article), et son poignet "
               "ou son cou en gros plan pour un bijou, et c'est ELLE qui portera les vêtements et les bijoux. " + lieu +
               personnalite_mannequin() +
               "Elle est naturelle (pas une pose de mannequin pro, pas figée), debout, "
               "posture détendue et spontanée (poids du corps sur une jambe, épaules relâchées, bras souples), comme "
               "photographiée par une amie qui tient le téléphone (PAS un selfie, PAS de miroir : n'ajoute aucun miroir) ; "
               "visage coupé juste sous le menton ou détourné, cheveux devant. "
               "Photo d'une vraie personne prise au téléphone, avec du grain et une lumière naturelle irrégulière, "
               "pas un rendu lisse d'IA. Cadrage : photo verticale 3:4 prise au smartphone avec un peu de recul, "
               "elle en pied sur un côté de l'image, et LA PIÈCE bien visible et nette autour d'elle (on doit pouvoir décrire "
               "chaque meuble). Décris précisément peau, silhouette, longueur et couleur des cheveux, et chaque meuble de la "
               "pièce (matière, couleur, place), pour qu'on les reconnaisse d'une photo à l'autre. "
               + GARDER +
               (f"Idée de la vendeuse (elle passe avant la personnalité tirée au hasard) : {idee}" if idee else ""))
    return _appel("prompt de scène", max_tokens=1500, system=SYSTEME_PROMPTS,
                  output_config={"effort": "low"}, messages=[{"role": "user", "content": demande}])


def prompt_identite(quoi: str, idee: str, avec_scene: str = "", avec_fond: str = "", personnalite: str = ""):
    """Prompt pour créer le fond de référence d'un compte : « scene » (la femme dans son logement, pour les vêtements),
    « objet » (le même logement sans personne, où poser les objets) ou « bijou » (la même femme en gros plan).
    avec_scene = description de la scène du compte, si elle sera jointe à la demande : le décor et la femme en viennent."""
    if quoi == "scene":
        return prompt_scene(idee, avec_fond, personnalite)
    if quoi == "objet":
        if avec_scene:
            source = ("La photo de la SCÈNE du compte sera jointe (on y voit " + avec_scene + ") : c'est le MÊME LOGEMENT, sans "
                      "la femme. Le prompt doit dire de garder exactement ce logement (mêmes murs, même sol, mêmes meubles, même "
                      "lumière) et de le montrer depuis un autre endroit de la pièce, plus près des meubles. ")
        else:
            source = LOGEMENT + " " + (personnalite or personnalite_fond()) + ". " + REALISME + " " + GARDER
        demande = ("Écris un prompt pour générer LE FOND d'un compte Vinted : son LOGEMENT, SANS PERSONNE, la pièce où "
                   "la vendeuse pose ensuite chaque objet vendu sur un de ses meubles (déco, lampe, rangement, électronique…), "
                   "et où l'on placera ensuite son mannequin. "
                   + source +
                   "Exigences : photo verticale 3:4 prise au smartphone, à hauteur d'yeux, comme si elle venait d'entrer dans la "
                   "pièce ; plusieurs meubles nets et bien visibles avec de la place libre dessus (table basse, meuble télé, "
                   "commode, bureau, étagère) ; un intérieur vivant avec du caractère, pas de studio ni de décor de "
                   "magazine. Décris précisément les murs, le sol, chaque meuble, les matières et les couleurs pour qu'on "
                   "reconnaisse ce logement d'une photo à l'autre. "
                   + (f"Idée de la vendeuse (elle passe avant la personnalité tirée au hasard) : {idee}" if idee else ""))
    elif quoi == "bijou":
        if avec_scene:
            source = ("La photo de la SCÈNE du compte sera jointe (on y voit " + avec_scene + ") : c'est la MÊME FEMME, dans le "
                      "même logement. Le prompt doit dire de garder exactement sa peau, ses cheveux (couleur, longueur) et sa "
                      "silhouette, avec la pièce de la scène floue derrière elle. ")
        else:
            source = "Femme européenne d'une vingtaine d'années, naturelle, chez elle (pièce ordinaire floue derrière elle). "
        demande = ("Écris un prompt pour générer LA MANNEQUIN DE RÉFÉRENCE des bijoux d'un compte Vinted : une seule femme, "
                   "en cadrage serré, qui portera ensuite chaque bijou vendu (collier, boucles d'oreilles, bague, bracelet). "
                   + source +
                   "Exigences : photo verticale 3:4 au smartphone, comme un selfie ou une photo prise par une amie chez elle, du "
                   "bas du visage (lèvres, menton, sans les yeux) jusqu'à la poitrine, une main relevée près du cou pour que "
                   "l'on voie aussi le poignet et les doigts ; cheveux attachés ou derrière les épaules pour dégager le cou et "
                   "les oreilles ; haut simple uni (débardeur ou pull fin neutre), AUCUN bijou ; peau naturelle, ongles "
                   "naturels ; lumière naturelle d'une fenêtre, pas de studio ni de fond uni. Décris précisément peau, cheveux, "
                   "haut et pièce derrière pour qu'on la reconnaisse d'une photo à l'autre. "
                   f"Idée de la vendeuse : {idee or 'peau claire, cheveux châtains attachés, débardeur crème'}")
    else:
        raise ErreurIA("Type de fond inconnu.")
    return _appel("prompt de fond", max_tokens=1500, system=SYSTEME_PROMPTS,
                  output_config={"effort": "low"}, messages=[{"role": "user", "content": demande}])


def choisir_categorie(article: dict, candidats: list, photos=None) -> int:
    """Choix soigné de LA catégorie Vinted (2e passage, uniquement pour la catégorie) parmi [(id, chemin)]."""
    import base64
    schema = {"type": "object", "additionalProperties": False, "required": ["categorie_id"],
              "properties": {"categorie_id": {"type": "integer"}}}
    texte_cats = "\n".join(f"{i} : {c}" for i, c in candidats)
    contenu = [{"type": "text", "text": (
        "CATEGORIE_VINTED. Tu ranges cet article dans le catalogue Vinted EXACTEMENT comme une vendeuse Vinted expérimentée "
        "le ferait, pour que l'annonce n'ait jamais besoin d'être corrigée.\n"
        "Méthode : 1) dis-toi ce qu'est l'objet en 2 mots (ex : « porte-revues », « collier », « robe midi », « lampe de "
        "chevet ») ; 2) choisis d'abord le bon univers (Femmes, Hommes, Enfants, Maison, Électronique, Loisirs…) : un objet "
        "de maison va dans Maison même s'il est vendu par une boutique de mode ; un bijou pour femme va dans Femmes > "
        "Accessoires > Bijoux ; 3) descends jusqu'à la catégorie LA PLUS PRÉCISE qui nomme vraiment cet objet ; n'utilise "
        "« Autre… » que si aucune catégorie précise ne convient.\n\nArticle :\n" + json.dumps(article, ensure_ascii=False)
        + "\n\nCatégories possibles (numéro : chemin) :\n" + texte_cats)}]
    for octets, typ in (photos or [])[:2]:
        contenu.append({"type": "image", "source": {"type": "base64", "media_type": typ, "data": base64.b64encode(octets).decode()}})
    texte, usd = _appel("catégorie Vinted", max_tokens=2500,
                        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                        messages=[{"role": "user", "content": contenu}])
    try:
        cid = json.loads(texte).get("categorie_id")
    except ValueError:
        raise ErreurIA("Réponse illisible pour la catégorie.")
    return cid if cid in {i for i, _ in candidats} else 0


def decrire_scene(contenu: bytes, type_image: str):
    """Décrit en quelques mots ce qu'on voit sur la scène, pour que Gemini la reconnaisse quel que soit l'ordre."""
    import base64
    texte, usd = _appel(
        "description de la scène", max_tokens=400, output_config={"effort": "low"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": type_image, "data": base64.b64encode(contenu).decode()}},
            {"type": "text", "text": "Décris cette photo en une seule phrase courte en français (40 mots maximum), sans phrase "
                                     "d'introduction, au format : « une femme [cheveux, silhouette] en [tenue avec sa couleur], "
                                     "dans [la pièce] avec [les meubles visibles, matière et couleur] ». Exemple : une femme "
                                     "mince aux cheveux châtains longs en robe rouge, dans un salon aux murs crème avec un "
                                     "canapé beige, une table basse en bois clair, un meuble télé blanc et une plante."},
        ]}],
    )
    return texte.strip().strip("«»\"' .").rstrip(".")[:400]


def decrire_fond(contenu: bytes, type_image: str, quoi: str):
    """Fond « objet » (décor vide) ou « bijou » (mannequin en gros plan) : une phrase pour que Gemini le reconnaisse."""
    import base64
    consigne = ("Décris ce DÉCOR en une seule phrase courte en français (25 mots maximum), sans introduction : la pièce, la "
                "surface au premier plan, les couleurs et matières. Exemple : une salle à manger lumineuse, table en bois clair "
                "au premier plan, murs crème, plante verte.") if quoi == "objet" else (
                "Décris cette femme en une seule phrase courte en français (25 mots maximum), sans introduction : peau, "
                "cheveux, haut porté, cadrage et fond. Exemple : une femme à la peau claire, cheveux châtains attachés, "
                "débardeur crème, cadrée du menton à la poitrine, fond de chambre flou.")
    texte, usd = _appel(
        "description du fond", max_tokens=400, output_config={"effort": "low"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": type_image, "data": base64.b64encode(contenu).decode()}},
            {"type": "text", "text": consigne}]}],
    )
    return texte.strip().strip("«»\"' .").rstrip(".")[:300]


def trier_photos(images: list):
    """images = [(octets, type)] -> indices des vraies photos de l'article (sans tableau des tailles ni texte)."""
    import base64
    contenu = []
    for i, (octets, typ) in enumerate(images):
        contenu.append({"type": "text", "text": f"Photo {i} :"})
        contenu.append({"type": "image", "source": {"type": "base64", "media_type": typ, "data": base64.b64encode(octets).decode()}})
    contenu.append({"type": "text", "text": (
        "TRI_PHOTOS. Voici les photos d'une fiche produit (Shein ou Temu). Donne les numéros des photos qui montrent l'article lui-même "
        "(vêtement porté ou posé à plat, objet seul ou en situation, vue d'ensemble ou détail de la matière). Exclus tout tableau ou guide des tailles, "
        "toute image composée surtout de texte ou de chiffres, les schémas de mesures et de dimensions, les nuanciers de couleurs.")})
    schema = {"type": "object", "additionalProperties": False, "required": ["photos_article"],
              "properties": {"photos_article": {"type": "array", "items": {"type": "integer"}}}}
    texte, usd = _appel("tri des photos de l'article", max_tokens=300,
                        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
                        messages=[{"role": "user", "content": contenu}])
    try:
        ids = json.loads(texte).get("photos_article") or []
    except ValueError:
        raise ErreurIA("Réponse illisible pour le tri des photos.")
    return [i for i in ids if isinstance(i, int) and 0 <= i < len(images)]


def photos_de_la_variante(reference, images: list, variante: str, autres: list):
    """reference = (octets, type) de la photo propre à la variante achetée, ou None ; images = [(octets, type)] de la fiche.
    -> indices des photos qui montrent UNIQUEMENT la variante achetée (même version, seule sur la photo)."""
    import base64
    b64 = lambda o: base64.b64encode(o).decode()
    contenu = [{"type": "text", "text": (
        "PHOTOS_VARIANTE. Un produit de boutique en ligne existe en plusieurs versions. On vend UNIQUEMENT la variante "
        f"{variante}. Autres versions qui existent : {'; '.join(autres) or 'inconnues'}.")}]
    if reference:
        contenu.append({"type": "text", "text": "Photo de RÉFÉRENCE de la variante vendue (fournie par la boutique pour cette variante) :"})
        contenu.append({"type": "image", "source": {"type": "base64", "media_type": reference[1], "data": b64(reference[0])}})
    for i, (octets, typ) in enumerate(images):
        contenu.append({"type": "text", "text": f"Photo {i} :"})
        contenu.append({"type": "image", "source": {"type": "base64", "media_type": typ, "data": b64(octets)}})
    contenu.append({"type": "text", "text": (
        "Donne les numéros des photos qui montrent la variante vendue ET RIEN D'AUTRE : même forme, même taille, même nombre "
        "de niveaux / d'étages / de pièces, même motif, même couleur que la référence (ou que la description de la variante). "
        "EXCLUS toute photo qui montre une autre version, ou plusieurs versions ensemble (ex. un cadre soleil à côté d'un cadre "
        "lune alors qu'on vend la lune ; une étagère 4 niveaux alors qu'on vend celle à 2 niveaux), toute photo où on ne peut pas "
        "être sûr que c'est bien cette version, tout tableau des tailles et toute image surtout faite de texte. "
        "Dans le doute, exclus : mieux vaut peu de photos justes que des photos trompeuses.")})
    schema = {"type": "object", "additionalProperties": False, "required": ["photos_variante"],
              "properties": {"photos_variante": {"type": "array", "items": {"type": "integer"}}}}
    texte, usd = _appel("tri des photos de la variante", max_tokens=3000,
                        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                        messages=[{"role": "user", "content": contenu}])
    try:
        ids = json.loads(texte).get("photos_variante") or []
    except ValueError:
        raise ErreurIA("Réponse illisible pour le tri des photos de la variante.")
    return [i for i in ids if isinstance(i, int) and 0 <= i < len(images)]


def trier_photos_avis(reference, images: list, produit: str, variante: str, autres: list) -> dict:
    """Photos prises par des clients : lesquelles montrent bien l'article vendu ? -> {indice: (bonne, raison courte)}."""
    import base64
    bloc = lambda x: {"type": "image", "source": {"type": "base64", "media_type": x[1], "data": base64.b64encode(x[0]).decode()}}
    contenu = [{"type": "text", "text": (
        "PHOTOS_AVIS. Ces photos viennent d'avis de clients qui ont reçu ce produit. Elles serviront de référence pour montrer "
        f"l'article RÉEL. Produit : {produit[:200]}." + (f" Version vendue : {variante}." if variante else "")
        + (f" Autres versions qui existent : {'; '.join(autres)}." if autres else ""))}]
    if reference:
        contenu += [{"type": "text", "text": "Photo de la boutique, pour reconnaître le produit et la version (elle peut être embellie : une "
                                             "différence de finition ou de qualité n'est PAS une raison d'écarter une photo de client) :"}, bloc(reference)]
    for i, x in enumerate(images):
        contenu += [{"type": "text", "text": f"Photo {i} :"}, bloc(x)]
    contenu.append({"type": "text", "text": (
        "Pour CHAQUE photo : bonne = true si on y voit nettement l'article lui-même, dans la version vendue, assez en entier pour savoir à "
        "quoi il ressemble. bonne = false si elle est floue ou trop sombre, si l'article est caché, coupé ou encore emballé, si elle montre "
        "un autre produit ou une autre version, ou si c'est une capture d'écran. raison : quelques mots en français (vide si bonne).")})
    schema = {"type": "object", "additionalProperties": False, "required": ["photos"], "properties": {"photos": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["numero", "bonne", "raison"],
        "properties": {"numero": {"type": "integer"}, "bonne": {"type": "boolean"}, "raison": {"type": "string"}}}}}}
    texte, usd = _appel("tri des photos d'avis", max_tokens=4000,
                        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
                        messages=[{"role": "user", "content": contenu}])
    try:
        lignes = json.loads(texte).get("photos") or []
    except ValueError:
        raise ErreurIA("Réponse illisible pour le tri des photos d'avis.")
    return {x["numero"]: (bool(x["bonne"]), str(x["raison"] or "")[:80]) for x in lignes if 0 <= x["numero"] < len(images)}


def comparer_photos(annonce: list, avis: list, produit: str, variante: str, autres: list) -> dict:
    """Le vrai article (photos de clients) face aux photos de l'annonce, au détail près, puis le choix des photos de référence.
    -> {"fidele": bool, "raison": str, "annonce": [indices], "avis": [indices]}"""
    import base64
    bloc = lambda x: {"type": "image", "source": {"type": "base64", "media_type": x[1], "data": base64.b64encode(x[0]).decode()}}
    contenu = [{"type": "text", "text": (
        f"COMPARER_PHOTOS. Produit vendu en ligne : {produit[:200]}." + (f" Version vendue : {variante}." if variante else "")
        + (f" Autres versions qui existent : {'; '.join(autres)}." if autres else "")
        + "\nLes photos « Annonce » sont celles de la boutique : elles sont parfois embellies, faites par IA, ou montrent un autre article que "
          "celui qui est livré. Les photos « Avis » ont été prises par des clients : elles montrent l'article RÉEL.")}]
    for nom, liste in (("Annonce", annonce), ("Avis", avis)):
        for i, x in enumerate(liste):
            contenu += [{"type": "text", "text": f"{nom} {i} :"}, bloc(x)]
    contenu.append({"type": "text", "text": (
        "1. Compare très précisément l'article réel à celui de l'annonce. Les écarts sont parfois minimes : forme et proportions, nombre "
        "d'éléments, couleur propre (en tenant compte de la lumière), matière, épaisseur, brillance, motif (taille, place, répétition), "
        "coutures, bords, attaches, pieds, fermetures, boutons, inscriptions, taille par rapport aux objets autour.\n"
        "Ne compte pas comme un écart ce qui vient seulement de la photo : lumière, angle, décor, froissement, qualité de l'appareil.\n"
        "fidele = true si un acheteur qui a vu les photos de l'annonce reçoit bien exactement cet article. Au moindre écart réel de "
        "l'article, ou si tu as un doute sérieux, fidele = false.\n"
        "raison : une ou deux phrases en français, simples et concrètes (ce qui correspond, ou l'écart exact que tu as vu).\n"
        "2. Choisis les photos de référence qui permettront à une IA d'image de reproduire l'article RÉEL à l'identique : 3 à 6 au total, "
        "la plus utile en premier dans chaque liste. Une bonne photo est nette, bien éclairée, montre l'article en entier et dans la version "
        "vendue ; ajoute si possible un autre côté ou un détail important. Évite deux photos presque pareilles.\n"
        "- Si fidele = true : un mélange, avec au moins une photo « Avis » et au moins une photo « Annonce ». Écarte les images avec du texte, "
        "un tableau des tailles, plusieurs versions côte à côte ou une autre version.\n"
        "- Si fidele = false : uniquement des photos « Avis », liste annonce vide.\n"
        "Réponds avec les numéros des photos.")})
    numeros = {"type": "array", "items": {"type": "integer"}}
    schema = {"type": "object", "additionalProperties": False, "required": ["fidele", "raison", "annonce", "avis"], "properties": {
        "fidele": {"type": "boolean"}, "raison": {"type": "string"}, "annonce": numeros, "avis": numeros}}
    texte, usd = _appel("comparaison avis / annonce", modele=MODELE_PRECIS, max_tokens=16000,
                        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                        messages=[{"role": "user", "content": contenu}])
    try:
        r = json.loads(texte)
    except ValueError:
        raise ErreurIA("Réponse illisible pour la comparaison des photos.")
    bons = lambda l, n: [i for i in dict.fromkeys(l or []) if isinstance(i, int) and 0 <= i < n]
    return {"fidele": bool(r.get("fidele")), "raison": str(r.get("raison") or "")[:500],
            "annonce": bons(r.get("annonce"), len(annonce)), "avis": bons(r.get("avis"), len(avis))}


def mots_de_recherche(demande: str, prix: str, nombre: int = 6) -> list:
    """Ce qu'Ethan veut aujourd'hui -> les mots à taper sur Shein et Temu."""
    schema = {"type": "object", "additionalProperties": False, "required": ["recherches"],
              "properties": {"recherches": {"type": "array", "items": {"type": "string"}}}}
    texte, usd = _appel(
        "recherche de produits", max_tokens=2000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content":
                   "MOTS_RECHERCHE. Un revendeur Vinted (France) cherche des articles à revendre sur Shein et Temu. Écris "
                   f"{nombre} recherches en français, de 2 à 4 mots, comme on les tape dans la barre de recherche de ces sites. Elles doivent "
                   "toutes répondre à sa demande, et montrer des articles différents les uns des autres (types d'articles précis, pas des mots "
                   "vagues). Évite les marques et les personnages sous licence. S'il ne précise rien, choisis des articles qui se vendent bien "
                   f"sur Vinted en ce moment.\nPrix d'achat voulu : {prix}.\nSa demande : " + (demande.strip()[:500] or "aucune précision")}])
    try:
        l = json.loads(texte).get("recherches") or []
    except ValueError:
        raise ErreurIA("Réponse illisible pour les mots de recherche.")
    return list(dict.fromkeys(re.sub(r"\s+", " ", str(x)).strip()[:60] for x in l if str(x).strip()))[:nombre]


def trier_resultats(demande: str, articles: list) -> set:
    """articles = [(numéro, titre, prix)] -> numéros de ceux qui répondent à la demande, sans doublon."""
    schema = {"type": "object", "additionalProperties": False, "required": ["gardes"],
              "properties": {"gardes": {"type": "array", "items": {"type": "integer"}}}}
    texte, usd = _appel(
        "recherche de produits", max_tokens=6000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content":
                   "TRI_RECHERCHE. Un revendeur Vinted cherche des articles à revendre. Parmi ces résultats Shein et Temu, donne les numéros de "
                   "ceux qui répondent à sa demande. Écarte ceux qui n'ont rien à voir, les copies de marques et les personnages sous licence, "
                   "et si deux lignes sont clairement le même article, garde la première.\nSa demande : "
                   + (demande.strip()[:500] or "aucune précision, tout ce qui se revend bien") + "\n\n"
                   + "\n".join(f"{n}. {t[:140]} ({p:.2f} €)" for n, t, p in articles)}])
    try:
        return {int(x) for x in json.loads(texte).get("gardes") or []}
    except ValueError:
        raise ErreurIA("Réponse illisible pour le tri des résultats.")


def choisir_attributs(article: dict, attributs: list) -> dict:
    """Champs Vinted de la catégorie autres que la matière (ex : longueur de la jupe) -> {code: [ids]}."""
    liste = []
    for a in attributs:
        opts = ", ".join(f"{o['id']} = {o['title']}" for o in a.get("options") or [])
        liste.append(f"- code « {a['code']} » : {a.get('title') or a['code']}"
                     f"{' (OBLIGATOIRE)' if a.get('required') else ''} ; {a.get('selection_limit') or 1} choix maximum ; "
                     f"options : {opts}")
    schema = {"type": "object", "additionalProperties": False, "required": ["choix"],
              "properties": {"choix": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False, "required": ["code", "ids"],
                  "properties": {"code": {"type": "string"}, "ids": {"type": "array", "items": {"type": "integer"}}}}}}}
    texte, usd = _appel(
        "champs Vinted", max_tokens=600,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content":
                   "CHOIX_ATTRIBUTS. Remplis ces champs du formulaire Vinted pour l'article ci-dessous. Pour chaque champ, "
                   "choisis le ou les ids d'options qui correspondent le mieux (pour une longueur, sers-toi de la mesure de "
                   "longueur et de la description : mini au-dessus du genou, midi sous le genou, longue jusqu'aux chevilles). "
                   "Remplis toujours les champs OBLIGATOIRES.\n\nChamps :\n" + "\n".join(liste)
                   + "\n\nArticle :\n" + json.dumps(article, ensure_ascii=False)}],
    )
    try:
        choix = json.loads(texte).get("choix") or []
    except ValueError:
        raise ErreurIA("Réponse illisible pour les champs Vinted.")
    valides = {a["code"]: ({o["id"] for o in a.get("options") or []}, int(a.get("selection_limit") or 1)) for a in attributs}
    res = {}
    for c in choix:
        if c.get("code") in valides:
            ok, n = valides[c["code"]]
            ids = [i for i in c.get("ids") or [] if i in ok][:n]
            if ids:
                res[c["code"]] = ids
    return res


def tester():
    texte, usd = _appel("test de la clé", max_tokens=1000, output_config={"effort": "low"},
                        messages=[{"role": "user", "content": "Réponds juste : OK"}])
    return texte.strip()
