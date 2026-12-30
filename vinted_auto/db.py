"""Petite base SQLite (un seul fichier dans VintedAuto-donnees)."""
import json
import sqlite3
import threading
import time

from .config import DONNEES

FICHIER = DONNEES / "base.sqlite"
_local = threading.local()
_verrou_ecriture = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS produits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lien TEXT NOT NULL,
    goods_id TEXT DEFAULT '',
    sku TEXT DEFAULT '',
    statut TEXT DEFAULT 'lecture',      -- lecture / lu / erreur
    erreur TEXT DEFAULT '',
    taille_demandee TEXT DEFAULT '',
    donnees TEXT DEFAULT '{}',          -- fiche Shein lue (JSON)
    analyse TEXT DEFAULT '{}',          -- résultat de l'IA (JSON)
    brouillon INTEGER DEFAULT 0,        -- 1 = envoyé par l'extension, comptes pas encore choisis
    cree REAL, maj REAL
);
CREATE TABLE IF NOT EXISTS annonces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produit_id INTEGER NOT NULL,
    compte_id TEXT NOT NULL,
    statut TEXT DEFAULT 'lecture',
    erreur TEXT DEFAULT '',
    titre TEXT DEFAULT '', description TEXT DEFAULT '',
    titre_base TEXT DEFAULT '', corps TEXT DEFAULT '',
    prix REAL DEFAULT 0,
    catalog_id INTEGER, catalogue TEXT DEFAULT '',
    taille TEXT DEFAULT '', size_id INTEGER,
    status_id INTEGER DEFAULT 2,
    color_ids TEXT DEFAULT '[]',
    material_ids TEXT DEFAULT '[]',
    package_size_id INTEGER DEFAULT 1,
    prompt_face TEXT DEFAULT '', prompt_dos TEXT DEFAULT '',
    photo_face TEXT DEFAULT '', photo_dos TEXT DEFAULT '',
    photos_en_ligne TEXT DEFAULT '[]',
    job_id INTEGER, job_statut TEXT DEFAULT '', job_info TEXT DEFAULT '',
    vinted_id TEXT DEFAULT '',
    essai TEXT DEFAULT '',
    cout REAL DEFAULT 0,
    cree REAL, maj REAL
);
CREATE TABLE IF NOT EXISTS comptes (
    id TEXT PRIMARY KEY,
    login TEXT, relie INTEGER DEFAULT 0, actif INTEGER DEFAULT 1,
    fond_fichier TEXT DEFAULT '', fond_description TEXT DEFAULT '',
    modele_fichier TEXT DEFAULT '', modele_description TEXT DEFAULT '',
    prompt_fond TEXT DEFAULT '', prompt_modele TEXT DEFAULT '',
    scene_fichier TEXT DEFAULT '', scene_description TEXT DEFAULT '', prompt_scene TEXT DEFAULT '',
    profil_fichier TEXT DEFAULT '',
    prochain_creneau REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS couts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jour TEXT, usd REAL, quoi TEXT, quand REAL
);
CREATE TABLE IF NOT EXISTS cache (cle TEXT PRIMARY KEY, valeur TEXT, quand REAL);
CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS sessions (jeton TEXT PRIMARY KEY, role TEXT, quand REAL);
-- Journal de ce qui se passe (tableau de bord) : qui = admin / employee / auto ; quoi = code de l'événement
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quand REAL, qui TEXT DEFAULT 'auto', distance INTEGER DEFAULT 0,
    quoi TEXT, detail TEXT DEFAULT '', annonce_id INTEGER, produit_id INTEGER
);
-- Mot de fin de journée écrit par l'employée (un par jour), montré à Ethan jusqu'à ce qu'il clique « Vu »
CREATE TABLE IF NOT EXISTS mots (jour TEXT PRIMARY KEY, texte TEXT, quand REAL, vu INTEGER DEFAULT 0);
-- Catégorie Shein des articles (goods_id -> cat_id) : le bouton « même catégorie » des best-sellers
CREATE TABLE IF NOT EXISTS categories_shein (
    goods_id TEXT PRIMARY KEY, cat_id TEXT DEFAULT '', nom TEXT DEFAULT '', quand REAL DEFAULT 0, essais INTEGER DEFAULT 0
);
-- Au démarrage, les lectures ratées repartent de zéro
DELETE FROM categories_shein WHERE cat_id = '';
-- Une ligne par annonce envoyée à Scalency : sert à compter les annonces du jour d'un compte (mode chauffage)
CREATE TABLE IF NOT EXISTS envois (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    annonce_id INTEGER, compte_id TEXT, job_id INTEGER,
    quand REAL, publie_le REAL DEFAULT 0,
    attente INTEGER DEFAULT 0               -- 1 = sortie de l'attente du mode chauffage
);
-- Comptabilité : commandes Shein et Temu d'Ethan lues par l'extension (articles = JSON, une entrée par article acheté)
CREATE TABLE IF NOT EXISTS achats (
    no TEXT PRIMARY KEY, date REAL, signature TEXT DEFAULT '', frais REAL DEFAULT 0, articles TEXT DEFAULT '[]', lu REAL
);
-- Choix d'Ethan pour une vente : l'achat qui lui correspond, ou le prix payé tapé à la main, ou vente écartée
CREATE TABLE IF NOT EXISTS compta_manuel (vente TEXT PRIMARY KEY, achat TEXT DEFAULT '', cout REAL, ecartee INTEGER DEFAULT 0, quand REAL);
-- Dépenses de l'entreprise tapées par Ethan. fixe = 1 : chaque mois, du mois de « debut » au mois de « fin » compris ('' = toujours)
CREATE TABLE IF NOT EXISTS depenses (
    id INTEGER PRIMARY KEY, fixe INTEGER DEFAULT 0, categorie TEXT, nom TEXT DEFAULT '', montant REAL, debut TEXT, fin TEXT DEFAULT '', quand REAL
);
-- Onglet « À acheter » : choix d'Ethan pour une vente (etat : '' / deja = ne pas acheter / acheter = il le faut quand même)
CREATE TABLE IF NOT EXISTS panier_choix (vente TEXT PRIMARY KEY, etat TEXT DEFAULT '', lien TEXT DEFAULT '', variante TEXT DEFAULT '', variante_id TEXT DEFAULT '', quand REAL);
-- Onglet « Envoi » : réponse d'Ethan pour une vente (etat : ai = l'article est chez lui / pas = il ne l'a pas), et colis déjà faits
CREATE TABLE IF NOT EXISTS envoi_choix (vente TEXT PRIMARY KEY, etat TEXT DEFAULT '', quand REAL);
CREATE TABLE IF NOT EXISTS envoi_faits (commande TEXT PRIMARY KEY, quand REAL);
-- Dernière relecture demandée à Scalency pour une vente dont la date n'est pas à jour (delais.py)
CREATE TABLE IF NOT EXISTS envoi_relectures (commande TEXT PRIMARY KEY, quand REAL);
-- Variantes d'une fiche Shein (goods_id) lues par l'extension pour les articles qui ne viennent pas de Vinted Auto
CREATE TABLE IF NOT EXISTS panier_fiches (goods_id TEXT PRIMARY KEY, variantes TEXT DEFAULT '[]', quand REAL);
-- Onglet « Stock » : dernière lecture de la fiche des articles en ligne (dispo.py). premiers = prix de la 1re lecture ;
-- acceptes = nouveaux prix validés par Ethan ; masques = alertes déjà vues
CREATE TABLE IF NOT EXISTS dispo (
    goods_id TEXT PRIMARY KEY, demande REAL DEFAULT 0, lu REAL DEFAULT 0, ratees INTEGER DEFAULT 0, ratee_le REAL DEFAULT 0,
    en_vente TEXT DEFAULT '', stock INTEGER, variantes TEXT DEFAULT '[]', premiers TEXT DEFAULT '{}',
    acceptes TEXT DEFAULT '{}', masques TEXT DEFAULT '{}'
);
-- Changements de prix demandés par Ethan depuis « Stock » (le dernier de chaque annonce). shein = prix d'achat qui les a motivés.
-- etat : attente (pas encore envoyé à Scalency) / en_file / fait / echec
CREATE TABLE IF NOT EXISTS dispo_prix (
    vinted_id TEXT PRIMARY KEY, cle TEXT, compte_id TEXT, prix REAL, shein REAL,
    etat TEXT DEFAULT 'attente', job_id INTEGER, info TEXT DEFAULT '', quand REAL,
    avant REAL DEFAULT 0,                   -- prix de l'annonce avant le changement
    vu INTEGER DEFAULT 0,                   -- 1 = le nouveau prix a été vu en ligne
    absente_le REAL DEFAULT 0,              -- annonce plus en ligne (vendue, republiée) depuis
    auto INTEGER DEFAULT 0                  -- 1 = prix remis tout seul après une republication
);
-- Photos des avis Shein (avis.py), par article et variante ('' = tous les avis d'un article sans variante, '*' = toutes les variantes d'un coup, pour choix.py). etat : attente / lecture / verification / tri / fini / erreur
CREATE TABLE IF NOT EXISTS avis_shein (
    id INTEGER PRIMARY KEY AUTOINCREMENT, goods_id TEXT, variante TEXT DEFAULT '', lien TEXT, produit_id INTEGER,
    etat TEXT DEFAULT 'attente', message TEXT DEFAULT '', photos TEXT DEFAULT '[]', quand REAL, UNIQUE(goods_id, variante)
);
-- Articles › À vérifier : les annonces du fichier d'Ethan (averifier.py). vinted_id = l'annonce reconnue ; validee_le : 0 = à vérifier
CREATE TABLE IF NOT EXISTS a_verifier (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cle TEXT UNIQUE, compte TEXT, titre TEXT, sku TEXT DEFAULT '', vues INTEGER DEFAULT 0,
    favoris INTEGER DEFAULT 0, prix REAL DEFAULT 0, categorie TEXT DEFAULT '', note TEXT DEFAULT '', vinted_id TEXT DEFAULT '',
    validee_le REAL DEFAULT 0, ajoutee_le REAL
);
-- Onglet « Recherche produits » (recherche.py). (« recherches » : table de l'ancien module, laissée telle quelle) criteres et pages = JSON ; etat : preparation / recherche / tri / lecture / pause / finie / arretee / erreur
-- tache = ce qu'une extension fait en ce moment (« page-3 », « fiche-12 »), attend_ethan = 1 pendant un puzzle Shein ou Temu
CREATE TABLE IF NOT EXISTS recherches_boutiques (
    id INTEGER PRIMARY KEY AUTOINCREMENT, demande TEXT DEFAULT '', criteres TEXT DEFAULT '{}', pages TEXT DEFAULT '[]',
    etat TEXT DEFAULT 'preparation', message TEXT DEFAULT '', pc TEXT DEFAULT '', tache TEXT DEFAULT '', tache_le REAL DEFAULT 0,
    attend_ethan INTEGER DEFAULT 0, cree REAL, maj REAL
);
-- Articles trouvés. etat : candidat / a_lire / lecture / tri / gardee / ecartee / choisie / refusee (« pas intéressé »)
CREATE TABLE IF NOT EXISTS trouvailles (
    id INTEGER PRIMARY KEY AUTOINCREMENT, recherche_id INTEGER, boutique TEXT, goods_id TEXT, lien TEXT, titre TEXT, image TEXT DEFAULT '',
    prix REAL DEFAULT 0, note REAL DEFAULT 0, nb_avis INTEGER DEFAULT 0, ventes INTEGER, rang INTEGER DEFAULT 0,
    etat TEXT DEFAULT 'candidat', raison TEXT DEFAULT '', variante TEXT DEFAULT '', fiche TEXT DEFAULT '', photos TEXT DEFAULT '[]',
    produit_id INTEGER, cree REAL, maj REAL, UNIQUE(recherche_id, boutique, goods_id)
);
CREATE INDEX IF NOT EXISTS envois_compte ON envois(compte_id, quand);
CREATE INDEX IF NOT EXISTS journal_quand ON journal(quand);
"""

REGLAGES_DEFAUT = {
    "prix_coef": "3",            # ce qu'Ethan veut toucher APRÈS négociation : prix d'achat x 3
    "prix_remise_max": "20",     # remise max acceptée par Scalency sur une offre (%)
    "prix_offre_likes": "5",     # offre envoyée par Scalency à ceux qui likent : x € de moins…
    "prix_offre_likes_plancher": "10",  # … mais jamais sous ce prix (€)
    "prix_min": "6",
    "etat_id": "2",              # Très bon état
    "colis_id": "1",             # Petit
    "espacement_min": "20",
    "chrome_profil": "",         # dossier du profil Chrome où ouvrir le site (vide = navigateur par défaut)
    "publier_auto": "0",         # publier tout seul dès que les photos sont faites (sinon bouton « Publier »)
    "gemini_modele": "gemini-3-pro-image",
    "photos_moteur": "gemini",   # « gemini » (Google) ou « openai » (ChatGPT)
    "openai_modele": "gpt-image-2.6-sunburst",
    "openai_qualite": "medium",  # low / medium / high (prix par photo très différent)
    "eur_par_usd": "0.92",
    "employe_acces": "tout",     # « tout » : l'employée a tout le site sauf Réglages ; « photos » : page Photos seulement
    "zoom_photo": "2",           # photo 2 = zoom du centre de la photo 1 (2 = ¼ de la photo ; 1 = pas de zoom)
    "verification": "1",         # 1 = une annonce ne part sur Vinted qu'après vérification (onglet « Ma journée »)
    # Objectifs du jour de l'employée, fixés par Ethan (onglet « Équipe »)
    "objectif_par_compte": "",   # annonces par jour d'un compte dont Ethan n'a pas fixé les objectifs (vide = déduit des anciens totaux)
    "objectif_sourcing": "20",   # ancien objectif (total de nouveaux articles), remplacé par objectif_par_compte
    "objectif_niche": "5",       # ancien objectif (total proche des best-sellers), remplacé par comptes.objectif_proches
    "objectif_verif": "",        # annonces à vérifier par jour (vide = le total à ajouter)
    "compta_depuis": "2026-09-01",   # onglet Comptabilité : date de départ des comptes (« Tout »)
    "compta_lire_depuis": "",    # plus ancien encore, si Ethan a regardé une période d'avant
    "compta_lecture": "{}",      # où en est la lecture des commandes Shein (JSON)
    "compta_lecture_temu": "{}",
    "recherche_criteres": "{}",  # onglet « Recherche produits » : derniers critères d'Ethan (JSON, recherche.py)
    "pc_auto": "{}",             # PC choisi pour les tâches automatiques de l'extension (JSON, postes.py)
    "panier_etat": "{}",         # onglet « À acheter » : où en est le remplissage du panier Shein (JSON)
    "envoi_session": "{}",       # onglet « Envoi » : dernier lot de bordereaux, dans l'ordre d'impression (JSON)
    "menage_photos": "0",        # 1 = chaque jour, supprimer de Supabase les photos qui ne servent plus (vinted_auto/menage.py)
    "menage_dernier": "0",       # date du dernier ménage
    "note_employee": "",         # note affichée en haut de « Ma journée » jusqu'à ce qu'Ethan l'efface
    "tache_speciale": "",        # tâche en plus, que l'employée coche quand c'est fait
    "tache_faite_le": "0",       # quand elle l'a cochée (0 = pas encore)
}


def cx() -> sqlite3.Connection:
    c = getattr(_local, "c", None)
    if c is None:
        c = sqlite3.connect(FICHIER, timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=30000")
        _local.c = c
    return c


# Colonnes ajoutées après la première version (les anciennes bases sont complétées au démarrage)
COLONNES_AJOUTEES = {
    "a_verifier": {"copie": "TEXT DEFAULT ''"},     # fiche gardée ici (averifier.sauvegarder) : elle survit à la suppression sur Vinted
    "comptes": {"scene_fichier": "TEXT DEFAULT ''", "scene_description": "TEXT DEFAULT ''", "prompt_scene": "TEXT DEFAULT ''",
                "profil_fichier": "TEXT DEFAULT ''"},
    "annonces": {"photos_choix": "TEXT DEFAULT ''",       # photos gardées et leur ordre (JSON), '' = les 3 dans l'ordre normal
                 "attributs": "TEXT DEFAULT '{}'",     # autres champs Vinted de la catégorie (ex : longueur de jupe)
                 "taille_requise": "INTEGER DEFAULT 1",   # 0 = catégorie Vinted sans taille (déco, électronique…)
                 "variation": "INTEGER DEFAULT 0",        # n° de l'annonce parmi les comptes du même produit (photos différentes)
                 "envoyee_le": "REAL DEFAULT 0",          # quand elle est partie dans la file Scalency (courbe du tableau de bord)
                 "publiee_le": "REAL DEFAULT 0",          # quand elle est passée en ligne sur Vinted
                 "prix_manuel": "INTEGER DEFAULT 0",      # 1 = prix tapé à la main : la règle de prix ne l'écrase plus
                 # Vérification par l'employée (onglet « Ma journée ») : '' = à vérifier, ok, signalee (à voir par Ethan)
                 "verif": "TEXT DEFAULT ''", "verif_note": "TEXT DEFAULT ''", "verif_le": "REAL DEFAULT 0",
                 "verif_par": "TEXT DEFAULT ''",
                 "consigne_photos": "TEXT DEFAULT ''",    # correction demandée à la vérification, ajoutée aux prompts
                 # 1 = photos API demandées et pas encore finies : relancées toutes seules si le serveur redémarre
                 "photos_attente": "INTEGER DEFAULT 0",
                 # Ancien contrôle IA avant l'employée (retiré le 2026-12-23, colonnes gardées pour les vieilles bases)
                 "controle_etat": "TEXT DEFAULT ''", "controle": "TEXT DEFAULT '{}'",
                 # Mode chauffage (chauffage.py) : mise en attente à…, publiée même si doublon, envoi peut-être déjà reçu
                 "programmee_le": "REAL DEFAULT 0", "forcer": "INTEGER DEFAULT 0", "envoi_incertain": "INTEGER DEFAULT 0",
                 # Modification d'une annonce en ligne (modifier.py) : n° Vinted de l'ancienne, son annonce d'ici, où on en est
                 "remplace_vinted_id": "TEXT DEFAULT ''", "remplace_annonce_id": "INTEGER DEFAULT 0", "modif_etat": "TEXT DEFAULT ''",
                 "modif_info": "TEXT DEFAULT ''", "modif_ancienne": "TEXT DEFAULT '{}'", "modif_le": "REAL DEFAULT 0",
                 "photos_main": "INTEGER DEFAULT 0"},     # 1 = photos refaites à la main par l'employée (« Refaire moi-même »)
    "produits": {"ajoute_par": "TEXT DEFAULT ''",        # qui a ajouté le lien : admin / equipe / employee / remise / modification / ajout (multicompte.py)
                 "niche_de": "TEXT DEFAULT ''",          # clé du best-seller dont cet article est proche ('' = article nouveau)
                 "type_produit": "TEXT DEFAULT ''",      # vetement / objet / bijou
                 "type_manuel": "INTEGER DEFAULT 0",      # 1 = choisi à la main (l'IA ne le change plus)
                 "prix_achat_manuel": "REAL DEFAULT 0",   # prix d'achat corrigé à la main (0 = celui de la variante)
                 # 1 = si plusieurs variantes et aucune précisée, le logiciel en choisit une tout seul (ajout en masse)
                 "variante_auto": "INTEGER DEFAULT 0",
                 "variante_auto_faite": "TEXT DEFAULT ''",   # variante choisie toute seule (montrée à la vérification)
                 # Le logiciel choisit la variante et les photos d'après les avis (choix.py) : '' = non, avis = avis à lire,
                 # pret = avis lus, fait = choisi
                 "choix_auto": "TEXT DEFAULT ''",
                 "pc": "TEXT DEFAULT ''"},               # PC d'où la lecture est lancée (postes.py)
    "achats": {"boutique": "TEXT DEFAULT 'shein'"},
    "dispo": {"boutique": "TEXT DEFAULT 'shein'"},      # shein / temu
    "avis_shein": {"pc": "TEXT DEFAULT ''"},            # PC d'où les photos d'avis sont demandées (postes.py)
}
COLONNES_AJOUTEES["comptes"].update({
    # État réel du compte, lu dans Scalency : ok / pause / bloque / eteint / non_relie
    "statut": "TEXT DEFAULT ''", "statut_detail": "TEXT DEFAULT ''", "statut_maj": "REAL DEFAULT 0",
    # Identité du compte : un fond par type d'article (la scène = mannequin dans son décor, pour les vêtements)
    "objet_fichier": "TEXT DEFAULT ''", "objet_description": "TEXT DEFAULT ''", "prompt_objet": "TEXT DEFAULT ''",
    "bijou_fichier": "TEXT DEFAULT ''", "bijou_description": "TEXT DEFAULT ''", "prompt_bijou": "TEXT DEFAULT ''",
    # Mode chauffage (compte neuf) : x annonces par jour pendant n jours (0 = jusqu'à l'arrêt à la main)
    # Objectifs par jour fixés par Ethan dans « Équipe » (NULL = pas encore fixés : voir equipe.voulu)
    "objectif_nouveaux": "INTEGER", "objectif_proches": "INTEGER",
    "chauffage": "INTEGER DEFAULT 0", "chauffage_debut": "REAL DEFAULT 0",
    "chauffage_par_jour": "INTEGER DEFAULT 5", "chauffage_jours": "INTEGER DEFAULT 7",
    "chauffage_vu": "INTEGER DEFAULT 0",   # 0 = compte nouveau, pas encore passé par le chauffage automatique
    "fond_style": "TEXT DEFAULT ''",   # style tiré pour le logement du compte (deux comptes n'ont jamais le même)
})


def init():
    with _verrou_ecriture:
        cx().executescript(SCHEMA)
        nouvelles = set()
        for table, cols in COLONNES_AJOUTEES.items():
            existantes = {r[1] for r in cx().execute(f"PRAGMA table_info({table})")}
            for nom, typ in cols.items():
                if nom not in existantes:
                    cx().execute(f"ALTER TABLE {table} ADD COLUMN {nom} {typ}")
                    nouvelles.add(f"{table}.{nom}")
        if "annonces.verif" in nouvelles:
            # Les annonces d'avant la vérification ne sont pas bloquées : seules les nouvelles passent par l'employée
            cx().execute("UPDATE annonces SET verif = 'ok'")
        for k, v in REGLAGES_DEFAUT.items():
            cx().execute("INSERT OR IGNORE INTO reglages(cle, valeur) VALUES (?, ?)", (k, v))
        # Version 4.4 : règle « x3 après négociation » (remplace x2,5 + 5 €), appliquée une seule fois.
        # Les annonces pas encore envoyées seront recalculées au démarrage (atelier.recalculer_prix).
        if not cx().execute("SELECT 1 FROM reglages WHERE cle = 'migration_prix_x3'").fetchone():
            cx().execute("UPDATE reglages SET valeur = ? WHERE cle = 'prix_coef'", (REGLAGES_DEFAUT["prix_coef"],))
            cx().execute("DELETE FROM reglages WHERE cle IN ('prix_ajout', 'prix_seuil', 'prix_coef_petit', 'prix_ajout_petit')")
            cx().execute("INSERT INTO reglages(cle, valeur) VALUES ('migration_prix_x3', 'a_recalculer')")
        # Annonces envoyées avant le journal : leur dernière mise à jour sert de date (meilleure estimation possible)
        cx().execute("UPDATE annonces SET envoyee_le = maj WHERE envoyee_le = 0 AND statut IN ('en_file', 'publiee')")
        cx().execute("UPDATE annonces SET publiee_le = maj WHERE publiee_le = 0 AND statut = 'publiee'")
        if "comptes.chauffage" in nouvelles:
            # Envois d'avant le mode chauffage : ils comptent aussi dans la limite du jour
            cx().execute("INSERT INTO envois(annonce_id, compte_id, job_id, quand, publie_le) SELECT id, compte_id, job_id, "
                         "envoyee_le, publiee_le FROM annonces WHERE statut IN ('en_file', 'publiee')")
        if "comptes.chauffage_vu" in nouvelles:
            # Comptes déjà là avant le chauffage automatique : ils ne basculent pas, seuls les prochains sont « nouveaux »
            cx().execute("UPDATE comptes SET chauffage_vu = 1")
        # Contrôle IA retiré (décision d'Ethan du 2026-12-23) : plus aucune annonce ne l'attend
        cx().execute("UPDATE annonces SET controle_etat = '' WHERE controle_etat IN ('attente', 'en_cours')")
        # Onglet « Niches » retiré (décision d'Ethan du 2026-12-20) : on efface ses données
        for t in ("niche_articles", "niche_jour", "niche_cats"):
            cx().execute(f"DROP TABLE IF EXISTS {t}")
        cx().execute("DELETE FROM reglages WHERE cle LIKE 'niches%'")
        cx().execute("DELETE FROM cache WHERE cle LIKE 'niches%'")
        cx().commit()


def q(sql, args=()):
    return [dict(r) for r in cx().execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = cx().execute(sql, args).fetchone()
    return dict(r) if r else None


def ex(sql, args=()):
    with _verrou_ecriture:
        cur = cx().execute(sql, args)
        cx().commit()
        return cur.lastrowid


def qui_actuel():
    """Qui fait l'action en cours : admin / employee (requête du site), sinon auto (le logiciel tout seul)."""
    return getattr(_local, "qui", None) or ("auto", 0)


def pc_actuel() -> str:
    """Numéro du Chrome d'où vient la requête en cours (extension 3.13), sinon ''."""
    return getattr(_local, "pc", None) or ""


def noter(quoi, detail="", annonce_id=None, produit_id=None, qui=None):
    """Ajoute une ligne au journal du tableau de bord. Jamais bloquant."""
    try:
        q, distance = qui or qui_actuel()
        with _verrou_ecriture:
            cx().execute("INSERT INTO journal(quand, qui, distance, quoi, detail, annonce_id, produit_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (time.time(), q, distance, quoi, str(detail or "")[:300], annonce_id, produit_id))
            cx().commit()
    except sqlite3.Error:
        pass


# Changements d'étape d'une annonce notés automatiquement dans le journal
STATUTS_NOTES = {"programmee": "programmee", "en_file": "envoyee", "publiee": "publiee", "echec": "echec", "prete": "prete", "bloquee": "bloquee"}


def maj(table, id_, **champs):
    if not champs:
        return
    if table == "annonces" and ("statut" in champs or champs.get("photo_face") or champs.get("photo_dos")):
        avant = q1("SELECT statut, photo_face, photo_dos, produit_id FROM annonces WHERE id = ?", (id_,)) or {}
        st = champs.get("statut")
        if st and st != avant.get("statut"):
            if st == "en_file" and "envoyee_le" not in champs:
                champs["envoyee_le"] = time.time()
            if st == "publiee" and "publiee_le" not in champs:
                champs["publiee_le"] = time.time()
            if st in STATUTS_NOTES:
                noter(STATUTS_NOTES[st], annonce_id=id_, produit_id=avant.get("produit_id"), qui=("auto", 0))
        for cote in ("face", "dos"):
            # (les photos ajoutées à la main sont notées par le site, avec qui l'a fait)
            if champs.get("photo_" + cote) and champs["photo_" + cote] != avant.get("photo_" + cote) and qui_actuel()[0] == "auto":
                noter("photo", cote, annonce_id=id_, produit_id=avant.get("produit_id"))
    if table == "produits" and champs.get("statut") == "lecture":
        champs.setdefault("pc", pc_actuel())
    champs["maj"] = time.time() if table in ("produits", "annonces") else None
    if champs["maj"] is None:
        champs.pop("maj")
    for k, v in list(champs.items()):
        if isinstance(v, (list, dict)):
            champs[k] = json.dumps(v, ensure_ascii=False)
    sets = ", ".join(f"{k} = ?" for k in champs)
    ex(f"UPDATE {table} SET {sets} WHERE id = ?", (*champs.values(), id_))


def reglage(cle) -> str:
    r = q1("SELECT valeur FROM reglages WHERE cle = ?", (cle,))
    return r["valeur"] if r else REGLAGES_DEFAUT.get(cle, "")


def reglages() -> dict:
    d = dict(REGLAGES_DEFAUT)
    d.update({r["cle"]: r["valeur"] for r in q("SELECT cle, valeur FROM reglages")})
    return d


def set_reglage(cle, valeur):
    ex("INSERT INTO reglages(cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
       (cle, str(valeur)))


def cache_get(cle, max_age):
    r = q1("SELECT valeur, quand FROM cache WHERE cle = ?", (cle,))
    if r and time.time() - r["quand"] < max_age:
        return json.loads(r["valeur"])
    return None


def cache_set(cle, valeur):
    ex("INSERT INTO cache(cle, valeur, quand) VALUES (?, ?, ?) ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur, quand = excluded.quand",
       (cle, json.dumps(valeur, ensure_ascii=False), time.time()))


def ajouter_cout(usd, quoi):
    ex("INSERT INTO couts(jour, usd, quoi, quand) VALUES (date('now', 'localtime'), ?, ?, ?)", (usd, quoi, time.time()))


def cout_du_jour_usd():
    r = q1("SELECT COALESCE(SUM(usd), 0) AS s FROM couts WHERE jour = date('now', 'localtime')")
    return r["s"] if r else 0.0


def cout_du_mois_usd():
    r = q1("SELECT COALESCE(SUM(usd), 0) AS s FROM couts WHERE substr(jour, 1, 7) = strftime('%Y-%m', 'now', 'localtime')")
    return r["s"] if r else 0.0
