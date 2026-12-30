"""Le serveur web du site (aucun outil à installer : uniquement Python)."""
import hmac
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import threading
import time
import traceback
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import atelier, chatgpt, chauffage, compta, config, db, delais, dispo, extension_zip, gemini, ia, maj, menage, navigateur, paquet, photos, raccourcis, reseau, scalency, transfert, ventes, equipe, panier, envoi, modifier, averifier, avis, postes, multicompte, choix, recherche
from .config import CODE, DONNEES, EN_LIGNE, IMAGES, VERSION

WEB = CODE / "web"
EXTENSION_SOURCE = CODE / "extension"
EXTENSION_DOSSIER = DONNEES / "extension-chrome"
TYPES_IMAGES = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_UPLOAD = 20 * 1024 * 1024
MORCEAU_MAX = 64 * 1024 * 1024     # import des données : morceaux de 32 Mo envoyés par la page
CODE_SORTIE = {"code": 0}


ESSAIS_RATES = {}          # ip -> heures des mots de passe ratés (contre les essais au hasard)
_verrou_essais = threading.Lock()


class Refus(Exception):
    def __init__(self, message, http=400):
        super().__init__(message)
        self.http = http


# ------------------------------------------------------------------ outils

def json_annonce(a: dict, detail=False) -> dict:
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],)) or {}
    c = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],)) or {}
    fiche = json.loads(p.get("donnees") or "{}")
    d = {
        "id": a["id"], "produit_id": a["produit_id"], "statut": a["statut"], "etape": atelier.ETAPES.get(a["statut"], a["statut"]),
        "erreur": a["erreur"], "titre": a["titre"] or fiche.get("titre") or p.get("lien", ""), "prix": a["prix"],
        "taille": a["taille"], "compte_id": a["compte_id"], "compte": c.get("login") or a["compte_id"],
        "image": atelier.image_principale(fiche, atelier.demande_du_produit(p)) if p else "", "photo_face": a["photo_face"], "photo_dos": a["photo_dos"],
        "photo_zoom": atelier.photo_zoom(a["photo_face"], creer=a["statut"] not in ("envoi", "en_file", "publiee")),
        "attente": chauffage.depart_prevu(a) if a["statut"] == "programmee" else None,
        "job_info": a["job_info"], "job_statut": a["job_statut"], "vinted_id": a["vinted_id"],
        "verif": a.get("verif") or "", "verif_note": a.get("verif_note") or "",
        "attend_verif": bool(a["photo_face"] and a["photo_dos"]) and a["statut"] in ("prete", "echec")
                        and atelier.attend_verification(a),
        "lien": fiche.get("lien") or p.get("lien", ""), "cree": a["cree"], "maj": a["maj"],
        "lecture_erreur": p.get("erreur", ""),
        "type": atelier.type_du_produit(p) if p else "vetement",
        "compte_statut": c.get("statut") or "", "compte_publiable": atelier.compte_publiable(c),
        "variante": (atelier.variante_de(fiche, atelier.demande_du_produit(p)) or {}).get("nom", "") if p else "",
        "nb_variantes": len(fiche.get("variantes") or []),
        "modif": {"vinted_id": a["remplace_vinted_id"], "etat": a["modif_etat"], "info": a["modif_info"],
                  "ancienne": json.loads(a["modif_ancienne"] or "{}")} if a["remplace_vinted_id"] else None,
    }
    if detail:
        analyse = json.loads(p.get("analyse") or "{}")
        d.update({
            "description": a["description"], "titre_base": a["titre_base"], "catalog_id": a["catalog_id"],
            "catalogue": a["catalogue"], "size_id": a["size_id"], "status_id": a["status_id"],
            "taille_requise": a.get("taille_requise", 1),
            "color_ids": json.loads(a["color_ids"] or "[]"), "material_ids": json.loads(a["material_ids"] or "[]"),
            "attributs": json.loads(a.get("attributs") or "{}"), "attributs_libelles": libelles_attributs(a),
            "package_size_id": a["package_size_id"], "prompt_face": a["prompt_face"], "prompt_dos": a["prompt_dos"],
            "essai": a["essai"], "cout_eur": round((a["cout"] or 0) * float(db.reglage("eur_par_usd") or 0.92), 4),
            "fiche": {k: fiche.get(k) for k in ("titre", "couleur", "prix", "prix_texte", "images", "tailles", "attributs",
                                                "categorie", "lien", "variantes", "couleurs_dispo")},
            "photos_site": atelier.photos_du_site(fiche), "avis": avis.pour_fiche(fiche), "photos_choisies": fiche.get("photos_choisies") or [],
            "photos_max": atelier.MAX_PHOTOS_CHOISIES, "verdict": fiche.get("verdict_avis"),
            "variante_a_choisir": atelier.variante_a_choisir(fiche, atelier.demande_du_produit(p)) if p else "",
            "prix_achat": atelier.prix_achat_produit(p) if p else 0,
            "prix_achat_manuel": bool(p.get("prix_achat_manuel")) if p else False,
            "type_manuel": bool(p.get("type_manuel")) if p else False,
            "autres_annonces": [{"id": x["id"], "compte": x["login"] or x["compte_id"], "statut": x["statut"]} for x in db.q(
                "SELECT a.id, a.compte_id, a.statut, c.login FROM annonces a LEFT JOIN comptes c ON c.id = a.compte_id "
                f"WHERE a.produit_id = ? AND a.id != ? AND a.{atelier.SQL_ANNONCE_VISIBLE}", (a["produit_id"], a["id"]))],
            "description_visuelle": analyse.get("description_visuelle", ""),
            "famille": analyse.get("famille") or "vetement",
            "famille_libelle": ia.FAMILLES.get(analyse.get("famille") or "vetement", ia.FAMILLES["autre"])[0],
            "style_photo": atelier.style_de(analyse),
            "porteur": analyse.get("porteur") or "",
            "usage": analyse.get("usage") or "", "utilisateur": analyse.get("utilisateur") or "",
            "photos_auto_en_cours": a["id"] in atelier.PHOTOS_EN_COURS,
            "fond_compte": atelier.utilise_fond_compte(analyse),
            "fond_compte_manuel": bool(analyse.get("fond_compte_manuel")),
            "vues": atelier.VUES[atelier.style_de(analyse)],
            "images_article": atelier.images_article(fiche, atelier.demande_du_produit(p)) if p else [],
        })
        cp = atelier.compte_photos(analyse, c)    # le fond du compte pour CE type d'article
        d.update({
            "fond": cp.get("fond_fichier", "") or "", "modele": cp.get("modele_fichier", "") or "",
            "scene": cp.get("scene_fichier", "") or "", "scene_description": cp.get("scene_description", "") or "",
            "modele_description": cp.get("modele_description", "") or "", "fond_description": cp.get("fond_description", "") or "",
            "fond_manquant": fond_manquant(analyse, cp),
            "photos_gardees": len(atelier.choix_photos(a)) if a["photos_choix"] else 0,     # 0 = choix normal (toutes)
            "photos_en_ligne": json.loads(a["photos_en_ligne"] or "[]"),
        })
    return d


def fond_manquant(analyse: dict, cp: dict) -> str:
    """Quel fond du compte manque pour cet article (« scene », « objet », « bijou »), ou "" s'il ne manque rien."""
    style = atelier.style_de(analyse)
    if style in ("objet", "autre"):
        if not atelier.utilise_fond_compte(analyse):
            return ""
        return "" if (cp.get("fond_fichier") and "objet" in (cp.get("fond_fichier") or "")) else "objet"
    if style == "bijou":
        return "" if cp.get("scene_fichier") else "scene"
    return "" if (cp.get("scene_fichier") or cp.get("fond_fichier")) else "scene"


def decrire_scenes_manquantes():
    """Scènes déposées avant la version 3.2 : l'IA écrit ce qu'on y voit (pour que Gemini la reconnaisse)."""
    for c in db.q("SELECT * FROM comptes WHERE scene_fichier != '' AND scene_description = ''"):
        f = IMAGES / c["scene_fichier"]
        if not f.is_file():
            continue
        ext = f.suffix.lower().lstrip(".")
        try:
            desc = ia.decrire_scene(f.read_bytes(), {"png": "image/png", "webp": "image/webp"}.get(ext, "image/jpeg"))
        except ia.ErreurIA:
            return
        if desc:
            db.ex("UPDATE comptes SET scene_description = ? WHERE id = ?", (desc, c["id"]))
            for a in db.q("SELECT id FROM annonces WHERE compte_id = ? AND statut IN ('a_photographier', 'prete', 'echec') AND titre_base != ''", (c["id"],)):
                atelier.refaire_prompts(a["id"])


def libelles_attributs(a: dict) -> list:
    """« Longueur : Jupe longue » pour l'affichage."""
    choix = json.loads(a.get("attributs") or "{}")
    if not choix or not a.get("catalog_id"):
        return []
    try:
        details = scalency.categorie(a["catalog_id"])
    except scalency.ErreurScalency:
        return []
    res = []
    for at in atelier.autres_attributs(details):
        noms = {o["id"]: o["title"] for o in at.get("options") or []}
        ids = choix.get(at["code"]) or []
        if ids:
            res.append(f"{(at.get('title') or at['code']).replace(' (recommandé)', '')} : {', '.join(noms.get(i, str(i)) for i in ids)}")
    return res


def copier_extension():
    try:
        if EXTENSION_DOSSIER.exists():
            shutil.rmtree(EXTENSION_DOSSIER, ignore_errors=True)
        shutil.copytree(EXTENSION_SOURCE, EXTENSION_DOSSIER)
    except OSError:
        pass


def synchroniser_comptes():
    return atelier.synchroniser_comptes()


def boucle_comptes(stop: threading.Event, intervalle=600):
    """Toutes les 10 minutes : état réel des comptes (bloqués, en pause…) relu dans Scalency."""
    while not stop.wait(20 if not db.q1("SELECT COUNT(*) AS n FROM comptes WHERE statut_maj > 0")["n"] else intervalle):
        if not config.get("SCALENCY_API_KEY"):
            continue
        try:
            synchroniser_comptes()
        except scalency.ErreurScalency:
            pass
        except Exception as e:  # noqa
            atelier.log_erreur("comptes", e)


def actualiser_ventes(maxi=3600):
    """Relit ce qui a plus d'une heure : Comptabilité et À acheter (compta_ventes), Best-sellers (ventes_commandes)."""
    for cle, module in (("compta_ventes", compta), ("ventes_commandes", ventes)):
        c = db.q1("SELECT quand FROM cache WHERE cle = ?", (cle,))
        if not c or time.time() - c["quand"] >= maxi:
            module.rafraichir()          # les erreurs sont gardées dans module.ETAT et montrées dans l'onglet


def boucle_ventes(stop: threading.Event, intervalle=600):
    """Les ventes restent à jour même si personne n'ouvre le site : âge vérifié toutes les 10 minutes, relues toutes les heures."""
    attente = 60
    while not stop.wait(attente):
        attente = intervalle
        if not config.get("SCALENCY_API_KEY"):
            continue
        try:
            actualiser_ventes()
        except Exception as e:  # noqa
            atelier.log_erreur("actualisation des ventes", e)
        try:
            modifier.rafraichir(modifier.FRAIS)
        except Exception as e:  # noqa
            atelier.log_erreur("lecture des annonces sur Vinted", e)
        try:
            averifier.liste()                    # rapproche les annonces du fichier, puis garde une copie de ce qui manque
            averifier.sauvegarder_si_besoin()
        except Exception as e:  # noqa
            atelier.log_erreur("copie des annonces à vérifier", e)


# ------------------------------------------------------------------ serveur HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "VintedAuto"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # ---- réponses
    def envoyer(self, code, corps: bytes, type_contenu="application/json; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", type_contenu)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)

    def json(self, obj, code=200, extra=None):
        self.envoyer(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), extra=extra)

    def fichier(self, chemin):
        if not chemin.is_file():
            return self.json({"erreur": "Introuvable"}, 404)
        type_c = mimetypes.guess_type(str(chemin))[0] or "application/octet-stream"
        if type_c.startswith("text/") or type_c in ("application/javascript",):
            type_c += "; charset=utf-8"
        self.envoyer(200, chemin.read_bytes(), type_c)

    # ---- sécurité
    def est_local(self) -> bool:
        if EN_LIGNE:      # en ligne, tout le monde passe par le mot de passe
            return False
        try:
            ip = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        hote = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return ip.is_loopback and hote in ("localhost", "127.0.0.1", "::1")

    def role(self):
        """admin (Ethan), equipe (employée avec tout le site sauf Réglages), employee (page Photos seulement)."""
        if self.est_local():
            return "admin"
        jeton = self.headers.get("X-Vinted-Session") or ""      # extension Chrome installée sur le PC de l'employée
        jar = SimpleCookie(self.headers.get("Cookie") or "")
        if not jeton and "va_session" in jar:
            jeton = jar["va_session"].value
        if jeton:
            s = db.q1("SELECT role FROM sessions WHERE jeton = ?", (jeton,))
            if s:
                if s["role"] == "employee" and (db.reglage("employe_acces") or "tout") == "tout":
                    return "equipe"
                return s["role"]
        return None

    def verifier_ecriture(self):
        if self.headers.get("X-Vinted-Auto") != "1":
            raise Refus("Requête refusée.", 403)
        origine = self.headers.get("Origin")
        if origine and not origine.startswith("chrome-extension://") and not origine.startswith("moz-extension://"):
            hote = urlparse(origine).netloc.lower()
            if hote != (self.headers.get("Host") or "").lower():
                raise Refus("Requête refusée (autre site).", 403)

    def corps(self, max_taille=2 * 1024 * 1024) -> bytes:
        if getattr(self, "_corps", None) is not None:
            return self._corps
        n = int(self.headers.get("Content-Length") or 0)
        if n > max_taille:
            self.close_connection = True      # corps non lu : la connexion ne peut pas resservir
            raise Refus("Fichier trop gros.", 413)
        self._corps = self.rfile.read(n) if n else b""
        return self._corps

    def corps_json(self) -> dict:
        b = self.corps()
        if not b:
            return {}
        try:
            return json.loads(b.decode("utf-8"))
        except ValueError:
            raise Refus("Données illisibles.")

    def noter_action(self, nom, chemin, role):
        """Action faite sur le site (par toi ou ton employée) : notée dans le journal du tableau de bord."""
        m = re.match(r"/api/annonces/(\d+)", chemin)
        mp = re.match(r"/api/(?:produits|brouillons)/(\d+)", chemin)
        detail = ""
        try:
            d = json.loads((self._corps or b"{}").decode("utf-8") or "{}")
            if nom == "r_importer":
                detail = f"{len(atelier.analyser_lignes(d.get('liens') or ''))} lien(s), {len(d.get('comptes') or [])} compte(s)"
            elif nom == "r_lancer":
                detail = f"{len(d.get('liens') or [])} lien(s), {len(d.get('comptes') or [])} compte(s)"
            elif nom == "r_variante":
                detail = str(d.get("variante") or d.get("nom") or "")
            elif nom in ("r_supprimer_plusieurs", "r_publier"):
                detail = f"{len(d.get('ids') or [])} annonce(s)" if d.get("ids") else ""
            elif nom == "r_chauffage":
                detail = f"{len(d.get('comptes') or [])} compte(s) : " + \
                    (f"{d.get('par_jour')} par jour" if d.get("actif") else "arrêté")
            elif nom == "r_produit_prix_achat":
                detail = f"{d.get('prix')} €"
        except (ValueError, AttributeError):
            pass
        db.noter(ACTIONS_NOTEES[nom], detail, annonce_id=int(m.group(1)) if m else None,
                 produit_id=int(mp.group(1)) if mp else None, qui=(role, 0 if (EN_LIGNE or self.est_local()) else 1))

    # ---- aiguillage
    def do_GET(self):
        self.traiter("GET")

    def do_HEAD(self):
        self.traiter("GET")

    def do_POST(self):
        self.traiter("POST")

    def do_DELETE(self):
        self.traiter("DELETE")

    def traiter(self, methode):
        url = urlparse(self.path)
        chemin = url.path
        self.params = {k: v[0] for k, v in parse_qs(url.query).items()}
        self._corps = None
        try:
            if chemin == "/api/ping":
                return self.json({"ok": True, "app": "vinted-auto", "version": VERSION})
            if chemin == "/extension.zip" and methode == "GET":
                return self.envoyer_extension()
            if methode == "GET" and not chemin.startswith("/api/") and not chemin.startswith("/fichiers/"):
                return self.statique(chemin)
            if methode != "GET":
                self.verifier_ecriture()
            if chemin == "/api/connexion" and methode == "POST":
                return self.connexion()
            role = self.role()
            if not role:
                raise Refus("Connecte-toi d'abord.", 401)
            if chemin.startswith("/fichiers/"):
                nom = chemin.rsplit("/", 1)[-1]
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", nom):
                    raise Refus("Introuvable", 404)
                return self.fichier(IMAGES / nom)
            for (m, motif, fonction, roles) in ROUTES:
                if m != methode:
                    continue
                res = re.fullmatch(motif, chemin)
                if res:
                    if role not in roles:
                        raise Refus("Réservé à l'administrateur.", 403)
                    db._local.qui = (role, 0 if (EN_LIGNE or self.est_local()) else 1)
                    db._local.pc = postes.propre(self.headers.get("X-Vinted-Pc"))
                    try:
                        retour = fonction(self, *res.groups())
                    finally:
                        db._local.qui = db._local.pc = None
                    if methode == "POST" and fonction.__name__ in ACTIONS_NOTEES:
                        self.noter_action(fonction.__name__, chemin, role)
                    if methode == "POST" and role in equipe.EQUIPE:
                        atelier.lancer(equipe.verifier_fin_de_journee, role)
                    return retour
            raise Refus("Adresse inconnue.", 404)
        except Refus as e:
            self.json({"erreur": str(e)}, e.http)
        except (ValueError, KeyError, RuntimeError) as e:
            self.json({"erreur": str(e)}, 400)
        except (scalency.ErreurScalency, ia.ErreurIA, photos.ErreurPhotos) as e:
            self.json({"erreur": str(e)}, 502)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa
            atelier.log_erreur(f"{methode} {self.path}", e)
            traceback.print_exc()
            try:
                self.json({"erreur": f"Erreur inattendue : {e}"}, 500)
            except OSError:
                pass
        finally:
            # Corps jamais lu (route sans données) : on le vide, sinon il polluerait la requête suivante
            # sur la même connexion (HTTP/1.1 garde la connexion ouverte)
            if self._corps is None:
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if 0 < n <= MAX_UPLOAD:
                        self.rfile.read(n)
                    elif n:
                        self.close_connection = True
                except (OSError, ValueError):
                    self.close_connection = True

    def statique(self, chemin):
        if chemin in ("/", "/index.html"):
            return self.fichier(WEB / "index.html")
        rel = chemin.lstrip("/")
        if rel.startswith("static/"):
            cible = (WEB / rel[len("static/"):]).resolve()
            if WEB.resolve() in cible.parents:
                return self.fichier(cible)
        if chemin == "/favicon.ico":
            return self.envoyer(204, b"", "image/x-icon")
        return self.fichier(WEB / "index.html")

    def ip_client(self) -> str:
        if EN_LIGNE:      # derrière le relais de l'hébergeur : il donne la vraie adresse (la dernière ajoutée)
            reelle = (self.headers.get("X-Real-IP") or "").strip()
            transmises = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()]
            return reelle or (transmises[-1] if transmises else self.client_address[0])
        return self.client_address[0]

    def adresse_site(self) -> str:
        """Adresse du site telle que ce navigateur l'a ouverte (ex : https://vinted-auto.up.railway.app)."""
        hote = (self.headers.get("Host") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9.\-]+(:\d{1,5})?", hote):
            raise Refus("Adresse du site illisible.")
        https = EN_LIGNE or (self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
        return ("https://" if https else "http://") + hote

    def envoyer_extension(self):
        """Extension Chrome avec l'adresse de ce site dedans (pour le PC de l'employée). Le code est déjà public."""
        self.envoyer(200, extension_zip.creer(EXTENSION_SOURCE, self.adresse_site()), "application/zip",
                     extra={"Content-Disposition": 'attachment; filename="vinted-auto-extension.zip"'})

    def connexion(self):
        d = self.corps_json()
        mdp = str(d.get("mot_de_passe") or "")
        admin = config.get("ADMIN_PASSWORD")
        employe = config.get("EMPLOYEE_PASSWORD")
        if not admin and not employe:
            if EN_LIGNE:
                raise Refus("Le site n'a pas encore de mot de passe : ajoute la variable ADMIN_PASSWORD chez l'hébergeur.", 403)
            raise Refus("L'accès à distance n'est pas encore activé : Ethan doit choisir les mots de passe dans Réglages.", 403)
        ip = self.ip_client()
        with _verrou_essais:
            recents = [t for t in ESSAIS_RATES.get(ip, []) if time.time() - t < 900]
            ESSAIS_RATES[ip] = recents
        if len(recents) >= 10:
            raise Refus("Trop d'essais ratés : réessaie dans 15 minutes.", 429)
        role = None
        if admin and hmac.compare_digest(mdp, admin):
            role = "admin"
        elif employe and hmac.compare_digest(mdp, employe):
            role = "employee"
        if not role:
            with _verrou_essais:
                ESSAIS_RATES.setdefault(ip, []).append(time.time())
            time.sleep(1)
            raise Refus("Mot de passe incorrect.", 401)
        jeton = secrets.token_urlsafe(32)
        db.ex("INSERT INTO sessions(jeton, role, quand) VALUES (?, ?, ?)", (jeton, role, time.time()))
        securise = "; Secure" if EN_LIGNE else ""
        self.json({"ok": True, "role": role},
                  extra={"Set-Cookie": f"va_session={jeton}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000{securise}"})


# ------------------------------------------------------------------ routes

def r_etat(h):
    cles = {k: bool(config.get(k)) for k in config.CLES}
    eur = float(db.reglage("eur_par_usd") or 0.92)
    compteurs = {r["statut"]: r["n"] for r in db.q(f"SELECT statut, COUNT(*) AS n FROM annonces WHERE {atelier.SQL_ANNONCE_VISIBLE} GROUP BY statut")}
    compteurs["a_verifier"] = equipe.nb_a_verifier()
    a_envoyer = None      # Ethan seul
    if h.role() == "admin":
        compteurs["dispo"] = dispo.nb_alertes()
        try:
            a_envoyer = envoi.alerte()
            compteurs["envoi"] = a_envoyer["prets"]
        except Exception as e:  # noqa — toutes les pages attendent cette réponse : l'alerte ne doit jamais bloquer le site
            atelier.log_erreur("alerte envoi", e)
    h.json({
        "role": h.role(), "local": h.est_local(), "en_ligne": EN_LIGNE, "version": VERSION, "cles": cles,
        "volume_manquant": transfert.volume_manquant(),
        "cout_jour_eur": round(db.cout_du_jour_usd() * eur, 6), "cout_mois_eur": round(db.cout_du_mois_usd() * eur, 6),
        "compteurs": compteurs, "envoi": a_envoyer, "pc_auto": postes.etat(db.pc_actuel()),
        "extension_dossier": str(EXTENSION_DOSSIER), "donnees": str(DONNEES),
        "publier_auto": db.reglage("publier_auto") == "1",
        "photos_auto": atelier.photos_auto_actives(),
        "photos_mode_api": atelier.photos_auto_actives(),
        "prix_regle": {k: db.reglage(k) for k in CLES_PRIX},
        "moteur": db.reglage("photos_moteur") or "gemini",
    })


def r_tableau(h):
    jours = h.params.get("jours") or "30"
    h.json(atelier.tableau_de_bord(h.params.get("jour", ""), int(jours) if jours.isdigit() else 30))


def r_mode(h):
    """Publication automatique ou bouton « Publier » (les photos passent toujours par l'API depuis la 4.11)."""
    d = h.corps_json()
    if "publier_auto" in d:
        db.set_reglage("publier_auto", "1" if d["publier_auto"] else "0")
    r_etat(h)


def r_annonces(h):
    sql, args = f"SELECT * FROM annonces WHERE {atelier.SQL_ANNONCE_VISIBLE}", []   # rien des comptes bannis
    if h.role() == "employee":
        sql += " AND statut IN ('a_photographier', 'prete')"
    if h.params.get("compte"):
        sql += " AND compte_id = ?"
        args.append(h.params["compte"])
    st = h.params.get("statut")
    if st:
        sql += f" AND statut IN ({','.join('?' * len(st.split(',')))})"
        args += st.split(",")
    sql += " ORDER BY id DESC LIMIT 400"
    h.json({"annonces": [json_annonce(a) for a in db.q(sql, args)]})


def _annonce(id_):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (int(id_),))
    if not a:
        raise Refus("Annonce introuvable.", 404)
    return a


def r_annonce(h, id_):
    h.json(json_annonce(_annonce(id_), detail=True))


def r_annonce_modifier(h, id_):
    a = _annonce(id_)
    d = h.corps_json()
    if a["statut"] == "publiee" and d.get("prix") not in (None, ""):
        # Annonce en ligne : seul le prix se change, directement sur Vinted (sans republier)
        try:
            atelier.changer_prix_vinted(a["id"], float(str(d["prix"]).replace(",", ".")))
        except ValueError as e:
            raise Refus(str(e))
        except scalency.ErreurScalency as e:
            raise Refus(f"Scalency a refusé le changement de prix : {e}")
        return h.json(json_annonce(_annonce(id_), detail=True))
    if a["statut"] == "en_file":
        raise Refus("Cette annonce attend dans la file de Scalency : clique d'abord sur « Retirer de la file d'attente », modifie-la, puis republie-la.")
    if a["statut"] in ("envoi", "publiee"):
        raise Refus("Cette annonce est déjà envoyée : on ne peut plus la modifier ici (sauf son prix).")
    champs = {}
    if "catalog_id" in d and d["catalog_id"]:
        cid = int(d["catalog_id"])
        chemins = dict(scalency.chemins_categories(None))
        champs["catalog_id"] = cid
        champs["catalogue"] = chemins.get(cid, "")
    for k, conv in (("prix", float), ("status_id", int), ("package_size_id", int)):
        if k in d and d[k] not in (None, ""):
            champs[k] = conv(str(d[k]).replace(",", "."))
    if "prix" in champs and abs(champs["prix"] - (a["prix"] or 0)) > 0.004:
        champs["prix_manuel"] = 1
    if "color_ids" in d:
        champs["color_ids"] = [int(x) for x in d["color_ids"]][:2]
    if champs:
        db.maj("annonces", a["id"], **champs)
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    noms_variantes = [v["nom"] for v in json.loads(p["donnees"] or "{}").get("variantes") or []]
    if "taille" in d and str(d["taille"]) in noms_variantes:
        # Chez Shein la taille choisie EST la variante (« Argent L ») : son prix d'achat change aussi
        atelier.choisir_variante(a["produit_id"], str(d["taille"]))
    elif "taille" in d:
        atelier.appliquer_taille(a["id"], str(d["taille"]))
    elif "catalog_id" in champs:
        atelier.appliquer_taille(a["id"], a["taille"])
    # Juste après la taille (qui réécrit le texte) et avant l'IA : un texte tapé à la main n'est jamais perdu si elle échoue
    textes = {}
    if d.get("titre"):
        textes["titre"] = str(d["titre"])[:100]
    if d.get("description"):
        textes["description"] = str(d["description"])[:2000]
    if textes:
        db.maj("annonces", a["id"], **textes)
    if "catalog_id" in champs or "taille" in d:
        atelier.remplir_attributs(a["id"])
    if "size_id" in d and d["size_id"]:
        db.maj("annonces", a["id"], size_id=int(d["size_id"]))
    a = _annonce(id_)
    if a["statut"] == "echec" and not atelier.verifier(a):
        db.maj("annonces", a["id"], statut="prete", erreur="")
    h.json(json_annonce(_annonce(id_), detail=True))


def r_photo(h, id_, vue):
    type_c = (h.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if type_c not in TYPES_IMAGES:
        raise Refus("Format refusé : envoie une photo JPG, PNG ou WEBP.")
    contenu = h.corps(MAX_UPLOAD)
    if len(contenu) < 1000:
        raise Refus("Photo vide ou abîmée.")
    atelier.enregistrer_photo(int(id_), vue, contenu, TYPES_IMAGES[type_c])
    h.json(json_annonce(_annonce(id_), detail=True))


def r_images_zip(h, id_):
    nom, octets = paquet.zip_de(int(id_), h.params.get("quoi", "tout"))
    from urllib.parse import quote
    h.envoyer(200, octets, "application/zip",
              {"Content-Disposition": f"attachment; filename=\"images.zip\"; filename*=UTF-8''{quote(nom)}"})


def r_images_ouvrir(h, id_):
    if not h.est_local():
        raise Refus("Le dossier ne peut s'ouvrir que sur le PC du site : utilise le bouton ZIP.")
    cible = paquet.ecrire_dossier(int(id_), (h.corps_json().get("quoi") or "tout"))
    h.json({"ok": True, "dossier": str(cible), "fichiers": sorted(f.name for f in cible.iterdir())})


def r_retirer_image(h, pid):
    d = h.corps_json()
    atelier.retirer_image(int(pid), str(d.get("url") or ""), bool(d.get("remettre")))
    h.json({"ok": True})


def r_fond_compte(h, pid):
    """Objet : choisir à la main entre le décor du compte (champ large) et une mise en situation propre (cadrage serré)."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (int(pid),))
    if not p:
        raise Refus("Article introuvable.", 404)
    analyse = json.loads(p["analyse"] or "{}")
    if atelier.style_de(analyse) not in ("objet", "autre"):
        raise Refus("Les articles portés par la femme du compte se photographient toujours dans son décor.")
    analyse["fond_compte"] = bool(h.corps_json().get("actif"))
    analyse["fond_compte_manuel"] = True
    db.maj("produits", int(pid), analyse=analyse)
    for a in db.q("SELECT id FROM annonces WHERE produit_id = ? AND titre_base != '' "
                  "AND statut NOT IN ('envoi', 'en_file', 'publiee')", (int(pid),)):
        atelier.refaire_prompts(a["id"])
    h.json({"ok": True})


def _produit(pid):
    p = db.q1("SELECT * FROM produits WHERE id = ?", (int(pid),))
    if not p:
        raise Refus("Article introuvable.", 404)
    return p


def r_produit_type(h, pid):
    _produit(pid)
    try:
        atelier.changer_type(int(pid), str(h.corps_json().get("type") or ""))
    except ValueError as e:
        raise Refus(str(e))
    h.json({"ok": True})


def r_produit_couleur(h, pid):
    _produit(pid)
    try:
        atelier.choisir_couleur(int(pid), str(h.corps_json().get("lien") or ""))
    except ValueError as e:
        raise Refus(str(e))
    h.json({"ok": True, "produits": [{"id": int(pid), "lien": _produit(pid)["lien"]}]})


def r_produit_prix_achat(h, pid):
    _produit(pid)
    try:
        atelier.changer_prix_achat(int(pid), float(str(h.corps_json().get("prix") or 0).replace(",", ".")))
    except ValueError as e:
        raise Refus(str(e))
    h.json({"ok": True})


def r_produit_supprimer(h, pid):
    _produit(pid)
    r = atelier.supprimer_produit(int(pid))
    h.json({"ok": True, "message": "Produit supprimé." if not r["gardes"] else
            f"Produit supprimé sauf {r['gardes']} annonce(s) en cours d'envoi à Scalency."})


def r_annonce_compte(h, id_):
    _annonce(id_)
    try:
        atelier.changer_compte(int(id_), str(h.corps_json().get("compte") or ""))
    except ValueError as e:
        raise Refus(str(e))
    h.json(json_annonce(_annonce(id_), detail=True))


def r_valider_photos(h, id_):
    atelier.valider_photos(int(id_))
    h.json(json_annonce(_annonce(id_), detail=True))


def r_photos_auto(h, id_):
    a = _annonce(id_)
    mod, _ = atelier.moteur_photos()
    if not mod.cle():
        raise Refus("Ajoute d'abord la clé " + ("OpenAI" if mod is chatgpt else "Gemini") + " dans Réglages "
                    "(ou choisis l'autre moteur de photos).")
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise Refus("Cette annonce est déjà envoyée.")
    if not a["prompt_face"]:
        raise Refus("L'annonce n'est pas encore rédigée.")
    if a["statut"] == "programmee":
        db.maj("annonces", a["id"], statut="prete", programmee_le=0)   # nouvelles photos : elle quitte l'attente (chauffage)
    atelier.ESSAIS_PHOTOS.pop(a["id"], None)     # demandé à la main : 3 nouveaux essais
    atelier.programmer_photos(a["id"])
    h.json(json_annonce(_annonce(id_), detail=True))


def r_refaire(h, id_):
    atelier.refaire_photos(int(id_))
    h.json(json_annonce(_annonce(id_), detail=True))


def r_variante(h, id_):
    a = _annonce(id_)
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise Refus("Cette annonce est déjà envoyée : on ne peut plus changer la variante.")
    nom = str(h.corps_json().get("nom") or "").strip()
    try:
        atelier.choisir_variante(a["produit_id"], nom)
    except ValueError as e:
        raise Refus(str(e))
    h.json(json_annonce(_annonce(id_), detail=True))


def r_choix(h, id_):
    """Variante et photos du site choisies ensemble. refaire : les photos de CETTE annonce sont recréées avec ce choix."""
    a, d = _annonce(id_), h.corps_json()
    if a["statut"] in ("envoi", "en_file", "programmee", "publiee"):
        raise Refus("Cette annonce est déjà envoyée : on ne peut plus changer la variante ni les photos.")
    atelier.valider_choix(a["produit_id"], str(d.get("variante") or "").strip(), d.get("photos") or [])
    a = _annonce(id_)
    if d.get("refaire") and a["titre_base"] and a["statut"] in ("prete", "echec", "annulee", "a_photographier"):
        if a["id"] in atelier.PHOTOS_EN_COURS:
            raise Refus("Choix enregistré, mais des photos sont déjà en cours : attends qu'elles soient finies pour les refaire.")
        atelier.refaire_photos(a["id"])
        if atelier.photos_auto_actives():
            atelier.ESSAIS_PHOTOS.pop(a["id"], None)
            atelier.programmer_photos(a["id"])
    h.json(json_annonce(_annonce(id_), detail=True))


def r_regenerer(h, id_):
    a = _annonce(id_)
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise Refus("Annonce déjà envoyée.")
    p = db.q1("SELECT statut FROM produits WHERE id = ?", (a["produit_id"],))
    if p["statut"] != "lu":
        raise Refus("La fiche produit n'a pas encore été lue.")
    db.maj("annonces", a["id"], statut="generation", erreur="")
    atelier.lancer(atelier.generer, a["produit_id"], [a["id"]])
    h.json({"ok": True})


def r_essai(h, id_):
    h.json({"message": atelier.essai(int(id_))})


def r_publier(h):
    d = h.corps_json()
    ids = [int(i) for i in d.get("ids") or []]
    if not ids:
        raise Refus("Aucune annonce choisie.")
    ids = [i for i in ids if not db.q1("SELECT 1 FROM annonces WHERE id = ? AND remplace_vinted_id != '' AND modif_etat != 'validee'", (i,))]
    if not ids:
        raise Refus("Ce sont des modifications d'annonces en ligne : ouvre-les et clique sur « Remplacer sur Vinted ».")
    attente = [i for i in ids if (a := db.q1("SELECT * FROM annonces WHERE id = ?", (i,))) and atelier.attend_verification(a)]
    if attente and len(attente) == len(ids):
        raise Refus("Pas encore vérifiée : valide-la d'abord dans « Vérification » (ou clique « C'est bon » ici)."
                    if len(ids) == 1 else "Ces annonces ne sont pas encore vérifiées (onglet « Ma journée »).")
    atelier.lancer(atelier.publier_plusieurs, ids, bool(d.get("ignorer_doublon")))
    chauffe = sum(1 for i in ids if i not in attente and (a := db.q1("SELECT compte_id FROM annonces WHERE id = ?", (i,)))
                  and chauffage.actif(db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],))))
    directes = len(ids) - len(attente) - chauffe
    msg = f"{directes} annonce(s) envoyée(s) à Scalency. Suis leur état dans la liste." if directes or not chauffe else ""
    if chauffe:
        msg = (msg + f" {chauffe} annonce(s) sur un compte en chauffage : elles partent dans l'ordre, selon la limite par jour.").strip()
    if attente:
        msg += f" {len(attente)} attendent encore la vérification (onglet « Vérification »)."
    h.json({"ok": True, "message": msg})


def r_relancer_apercu(h):
    """Ce que « Relancer les échecs » va faire : nombre d'annonces par étape."""
    produits = {int(i) for i in (h.params.get("produits") or "").split(",") if i.isdigit()}
    n = {}
    for a in atelier.annonces_en_echec(h.params.get("compte") or "", produits):
        n[a["relance"]] = n.get(a["relance"], 0) + 1
    h.json({"etapes": n})


LIBELLES_RELANCE = {"lecture": "fiche(s) à relire", "redaction": "en rédaction", "photos": "aux photos",
                    "verification": "à vérifier", "publication": "vers Vinted"}


def _relancer(h, annonces):
    r = atelier.relancer_echecs(annonces)
    if not r["faits"]:
        raise Refus(" ".join(r["erreurs"]) or "Rien à relancer : ces annonces sont à corriger à la main (ouvre-les pour voir pourquoi).")
    msg = "Relancé ✔ " + ", ".join(f"{n} {LIBELLES_RELANCE[e]}" for e, n in r["faits"].items()) + "."
    h.json({"ok": True, "message": " ".join([msg] + r["erreurs"]), "faits": r["faits"]})


def r_relancer(h):
    d = h.corps_json()
    _relancer(h, atelier.annonces_en_echec(str(d.get("compte") or ""), {int(i) for i in d.get("produits") or []}))


def r_relancer_annonce(h, id_):
    a = _annonce(id_)
    if a["statut"] != "echec":
        raise Refus("Cette annonce n'est plus en échec.")
    liste = atelier.annonces_en_echec(annonce_id=a["id"])
    if not liste:
        raise Refus("Le compte de cette annonce n'est plus disponible.")
    if liste[0]["relance"] == "doublon":
        raise Refus("Doublon : si ce n'en est pas un, utilise « Publier quand même » dans la fiche.")
    if liste[0]["relance"] == "completer":
        raise Refus("À compléter avant de relancer : " + ", ".join(atelier.verifier(a)) + ".")
    _relancer(h, liste)


def r_annuler(h, id_):
    a = _annonce(id_)
    if a["statut"] == "envoi":
        raise Refus("L'annonce est en train d'être envoyée à Scalency : attends une minute qu'elle soit « en file », puis retire-la.")
    if a["statut"] not in ("en_file", "programmee"):
        raise Refus("Cette annonce n'est pas dans la file d'attente.")
    try:
        atelier.annuler(int(id_))
    except scalency.ErreurScalency as e:
        raise Refus(f"Scalency n'a pas pu la retirer de la file (elle est peut-être déjà en train de partir) : {e}")
    h.json(json_annonce(_annonce(id_), detail=True))


def r_retirer_vinted(h, id_):
    _annonce(id_)
    try:
        info = atelier.retirer_de_vinted(int(id_))
    except ValueError as e:
        raise Refus(str(e))
    except scalency.ErreurScalency as e:
        raise Refus(f"Scalency a refusé la suppression : {e}")
    h.json(dict(json_annonce(_annonce(id_), detail=True), message=info))


def _supprimer_annonce(a):
    db.ex("DELETE FROM annonces WHERE id = ?", (a["id"],))
    if not db.q1("SELECT id FROM annonces WHERE produit_id = ?", (a["produit_id"],)):
        db.ex("DELETE FROM produits WHERE id = ?", (a["produit_id"],))


def r_supprimer(h, id_):
    a = _annonce(id_)
    if a["statut"] in ("envoi", "en_file"):
        raise Refus("Annule d'abord la publication en cours.")
    if atelier.attend_suppression(a):
        raise Refus("L'ancienne annonce n'est pas encore supprimée de Vinted : attends quelques minutes.")
    _supprimer_annonce(a)
    h.json({"ok": True})


def r_supprimer_plusieurs(h):
    """Supprime de la liste les annonces cochées (rien n'est supprimé sur Vinted).
    Celles en cours d'envoi ou en file Scalency sont gardées : il faut d'abord annuler la publication."""
    ids = [int(i) for i in (h.corps_json().get("ids") or []) if str(i).isdigit()]
    if not ids:
        raise Refus("Coche d'abord les articles à supprimer.")
    faits, gardes = 0, 0
    for i in ids:
        a = db.q1("SELECT * FROM annonces WHERE id = ?", (i,))
        if not a:
            continue
        if a["statut"] in ("envoi", "en_file") or atelier.attend_suppression(a):
            gardes += 1
            continue
        _supprimer_annonce(a)
        faits += 1
    msg = f"{faits} article(s) supprimé(s) de la liste."
    if gardes:
        msg += f" {gardes} gardé(s) car en cours de publication : annule-les d'abord."
    h.json({"ok": True, "supprimes": faits, "gardes": gardes, "message": msg})


def r_suivi(h):
    n = atelier.suivre_une_fois()
    modifier.finir()
    h.json({"ok": True, "suivies": n})


# ---- import Shein / Temu

def r_importer(h):
    d = h.corps_json()
    try:
        produits = atelier.importer(d.get("liens") or "", d.get("comptes") or [], d.get("tailles"), str(d.get("type") or ""),
                                    variante_auto=bool(d.get("variante_auto")))
    except ValueError as e:
        raise Refus(str(e))
    h.json({"produits": produits})


def r_preparer(h):
    try:
        h.json({"liens": atelier.preparer_liens(str(h.corps_json().get("liens") or ""))})
    except ValueError as e:
        raise Refus(str(e))


def r_preparer_etat(h):
    ids = [int(x) for x in re.findall(r"\d+", h.params.get("ids") or "")]
    h.json({"liens": atelier.etat_liens(ids)})


def r_preparer_couleur(h, pid):
    try:
        atelier.changer_couleur_lien(int(pid), str(h.corps_json().get("lien") or ""))
    except ValueError as e:
        raise Refus(str(e))
    h.json({"ok": True})


def r_preparer_supprimer(h, pid):
    try:
        atelier.supprimer_lien(int(pid))
    except ValueError:
        pass            # déjà lancé ou déjà supprimé : rien à faire
    h.json({"ok": True})


def r_lancer(h):
    d = h.corps_json()
    try:
        r = atelier.lancer_liens(d.get("liens") or [], d.get("comptes") or [], str(d.get("type") or ""), str(d.get("niche") or ""),
                                 auto=bool(d.get("auto")))
    except (TypeError, ValueError) as e:
        raise Refus(str(e))
    h.json(r)


def r_preparation(h):
    h.json(atelier.etat_preparation())


def r_a_lire(h):
    pc = db.pc_actuel()
    postes.passage(pc)
    produits, auto = atelier.produits_a_lire(pc), postes.auto(pc)      # auto : ce PC fait aussi les tâches automatiques
    # L'en-tête vient de l'extension 3.5 ou plus récente, la première à lire la catégorie Shein
    if h.headers.get("X-Vinted-Extension"):
        ventes.LECTURE_CAT["vu"] = time.time()
        if auto and not produits and not atelier.lecture_ailleurs(pc):
            produits = ventes.categories_a_lire() or dispo.a_lire(h.headers["X-Vinted-Extension"])
    # En-tête de l'extension 3.8 ou plus, quand elle est libre. Jamais l'employée : ce sont les achats d'Ethan.
    achats = bool(auto and not produits and h.headers.get("X-Vinted-Achats") and h.role() == "admin" and compta.achats_a_relire_auto())
    achats_temu = bool(auto and not produits and not achats and h.headers.get("X-Vinted-Achats-Temu") and h.role() == "admin"
                       and compta.achats_a_relire_auto("temu"))
    # Étapes des ventes dans Scalency (onglet Envoi) : dans la session d'Ethan, jamais l'employée
    etapes = auto and h.role() == "admin" and bool(config.get("SCALENCY_API_KEY")) and delais.a_lire_auto(h.headers.get("X-Vinted-Extension") or "")
    # Photos d'avis demandées : à part, car une extension d'avant la 3.11 les prendrait pour des fiches
    h.json({"produits": produits, "achats": achats, "achats_temu": achats_temu, "etapes": etapes, "avis": avis.a_lire(h.headers.get("X-Vinted-Extension") or "", pc),
            "recherche": recherche.a_lire(h.headers.get("X-Vinted-Extension") or "", pc)})


def r_pc_auto(h):
    try:
        postes.choisir(db.pc_actuel(), bool(h.corps_json().get("oui")))
    except ValueError as e:
        raise Refus(str(e))
    h.json(postes.etat(db.pc_actuel()))


def r_categorie_lue(h, gid):
    """Fiche ouverte en arrière-plan : elle donne à la fois la catégorie (Best-sellers) et le stock (onglet Stock)."""
    d = json.loads(h.corps(4 * 1024 * 1024).decode("utf-8") or "{}")
    if dispo.boutique_de(gid) == "shein":            # les catégories des best-sellers n'existent que chez Shein
        ventes.recevoir_categorie(gid, d)
    dispo.recevoir(gid, d)
    h.json({"ok": True})


def r_fiche(h, pid):
    d = json.loads(h.corps(4 * 1024 * 1024).decode("utf-8") or "{}")
    atelier.recevoir_fiche(int(pid), d)
    h.json({"ok": True})


def r_relire(h, pid):
    atelier.relire_fiche(int(pid))
    h.json({"ok": True})


def r_brouillon(h):
    d = json.loads(h.corps(4 * 1024 * 1024).decode("utf-8") or "{}")
    pid = atelier.creer_brouillon(d)
    h.json({"id": pid})


def r_brouillon_lire(h, pid):
    p = db.q1("SELECT * FROM produits WHERE id = ? AND brouillon = 1", (int(pid),))
    if not p:
        raise Refus("Cet article a déjà été traité.", 404)
    fiche = json.loads(p["donnees"])
    h.json({"id": p["id"], "fiche": fiche, "taille": p["taille_demandee"], "photos": atelier.photos_du_site(fiche),
            "avis": avis.pour_fiche(fiche)})


def r_brouillon_valider(h, pid):
    d = h.corps_json()
    try:
        atelier.valider_brouillon(int(pid), d.get("comptes") or [], d.get("taille") or "", str(d.get("variante") or ""),
                                  str(d.get("type") or ""), niche=str(d.get("niche") or ""), photos_voulues=d.get("photos") or [], auto=bool(d.get("auto")))
    except ValueError as e:
        raise Refus(str(e))
    h.json({"ok": True})


# ---- catégories

def r_categories(h):
    q = (h.params.get("q") or "").lower()
    res = [{"id": i, "chemin": c} for i, c in scalency.chemins_categories(None) if not q or q in c.lower()]
    res.sort(key=lambda x: (not x["chemin"].startswith("Femmes"), x["chemin"]))   # Femmes d'abord, comme avant
    h.json({"categories": res if h.params.get("tout") else res[:80]})


def r_categorie(h, id_):
    d = scalency.categorie(int(id_))
    tailles = []
    for g in d.get("size_groups") or []:
        for s in g.get("sizes") or []:
            tailles.append({"id": s["id"], "titre": s["title"]})
    h.json({"tailles": tailles, "etats": d.get("conditions") or []})


# ---- comptes

def avec_prompt_profil(comptes):
    for c in comptes:
        c["prompt_profil"] = prompt_profil(c)
    return comptes


def liste_comptes():
    # Seulement les comptes qui peuvent vendre (ou en pause passagère) : les comptes bannis ne sont plus montrés
    cs = [c for c in avec_prompt_profil(db.q("SELECT * FROM comptes ORDER BY relie DESC, login")) if not atelier.compte_mort(c)]
    for c in cs:
        c["publiable"] = atelier.compte_publiable(c)
        c["chauffe"] = chauffage.etat(c)
        c["statut"] = c.get("statut") or ("ok" if c.get("relie") else "non_relie")
        c["statut_libelle"] = atelier.ETATS_COMPTE.get(c["statut"], c["statut"])
    ordre = {"ok": 0, "pause": 1, "eteint": 2, "bloque": 3, "non_relie": 4}
    return sorted(cs, key=lambda c: (ordre.get(c["statut"], 5), c.get("login") or ""))


def r_comptes(h):
    # jour : objectif du jour du compte et ce qui est déjà ajouté (barre d'avancement dans « Nouvelle annonce »)
    jour = {c["id"]: c for c in equipe.objectifs_comptes(equipe.debut_jour())}
    h.json({"comptes": [dict(c, jour=jour.get(c["id"])) for c in liste_comptes()]})


def r_comptes_sync(h):
    n = synchroniser_comptes()
    h.json({"ok": True, "nombre": n, "comptes": liste_comptes()})


def _compte(id_):
    c = db.q1("SELECT * FROM comptes WHERE id = ?", (id_,))
    if not c:
        raise Refus("Compte introuvable.", 404)
    return c


def _rafraichir_prompts(compte_id):
    for a in db.q("SELECT id FROM annonces WHERE compte_id = ? AND statut IN ('a_photographier', 'prete', 'echec') AND titre_base != ''", (compte_id,)):
        atelier.refaire_prompts(a["id"])


def prompt_profil(c: dict) -> str:
    """Prompt de la photo de profil : le mannequin dans son fond (ou, sans mannequin, un joli coin du fond avec un objet)."""
    if c.get("scene_fichier"):
        vu = c.get("scene_description") or ""
        return "\n".join([
            "Crée une photo de profil pour un compte Vinted, à partir de la photo jointe (le mannequin du compte dans son "
            "logement" + (f" : {vu}" if vu else "") + ").",
            "Garde exactement la même femme (même peau, même silhouette, même couleur et même longueur de cheveux) dans le "
            "même logement (mêmes murs, mêmes meubles, même lumière naturelle de fenêtre) : c'est chez elle, un intérieur "
            "ordinaire et habité, jamais un studio ni un fond uni.",
            "Photo naturelle prise à l'iPhone par une amie, pas un rendu d'IA : par exemple de trois quarts dos, tête "
            "légèrement tournée, cheveux devant le visage. N'ajoute AUCUN miroir : seulement si un miroir existe déjà sur "
            "la photo jointe, elle peut se prendre en photo dedans.",
            "On ne voit PAS vraiment son visage (ni les yeux ni le nez), mais on reconnaît sa silhouette et son logement.",
            "Tenue simple et jolie. Cadrage CARRÉ 1:1, sujet bien centré pour un rond de photo de profil, rendu authentique "
            "(pas studio), sans texte, sans logo, sans filigrane.",
        ])
    vu = c.get("objet_description") or ""
    return "\n".join([
        "Crée une photo de profil pour un compte Vinted, à partir de la photo jointe (le logement du compte" +
        (f" : {vu}" if vu else "") + ").",
        "Un joli coin de CE logement, gardé tel quel (mêmes murs, mêmes meubles, même lumière naturelle), avec un objet "
        "déco simple posé sur un meuble (bougie, plante, pile de livres). Aucune personne.",
        "Photo naturelle prise à l'iPhone par une vraie personne, pas un rendu d'IA ni un studio. Cadrage CARRÉ 1:1, sujet "
        "centré pour un rond de photo de profil, sans texte, sans logo, sans filigrane.",
    ])


def r_compte_modifier(h, id_):
    c = _compte(id_)
    d = h.corps_json()
    champs = {}
    if "actif" in d:
        champs["actif"] = 1 if d["actif"] else 0
    for k in ("fond_description", "modele_description", "scene_description", "objet_description", "bijou_description"):
        if k in d:
            champs[k] = str(d[k] or "")[:1500]
    if champs:
        sets = ", ".join(f"{k} = ?" for k in champs)
        db.ex(f"UPDATE comptes SET {sets} WHERE id = ?", (*champs.values(), c["id"]))
        _rafraichir_prompts(c["id"])
    h.json(_compte(id_))


def r_compte_image(h, id_, quoi):
    c = _compte(id_)
    if quoi not in ("fond", "modele", "scene", "profil", "objet", "bijou"):
        raise Refus("Image inconnue.")
    if h.params.get("supprimer"):
        db.ex(f"UPDATE comptes SET {quoi}_fichier = '' WHERE id = ?", (c["id"],))
    else:
        type_c = (h.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if type_c not in TYPES_IMAGES:
            raise Refus("Format refusé : envoie une image JPG, PNG ou WEBP.")
        contenu = h.corps(MAX_UPLOAD)
        if len(contenu) < 1000:
            raise Refus("Image vide ou abîmée.")
        nom = f"compte-{re.sub(r'[^A-Za-z0-9_-]', '', c['id'])[:40]}-{quoi}-{int(time.time())}.{TYPES_IMAGES[type_c]}"
        enregistrer_image_compte(c, quoi, contenu, "image/jpeg" if type_c == "image/jpg" else type_c)
    _rafraichir_prompts(c["id"])
    h.json(_compte(id_))


def enregistrer_image_compte(c: dict, quoi: str, contenu: bytes, type_c: str):
    ext = {"image/png": "png", "image/webp": "webp"}.get(type_c, "jpg")
    nom = f"compte-{re.sub(r'[^A-Za-z0-9_-]', '', c['id'])[:40]}-{quoi}-{int(time.time())}.{ext}"
    (IMAGES / nom).write_bytes(contenu)
    db.ex(f"UPDATE comptes SET {quoi}_fichier = ? WHERE id = ?", (nom, c["id"]))
    if quoi in ("scene", "objet", "bijou"):
        try:   # l'IA décrit l'image : Gemini la reconnaîtra par son contenu, quel que soit l'ordre des images
            desc = ia.decrire_scene(contenu, type_c) if quoi == "scene" else ia.decrire_fond(contenu, type_c, quoi)
            if desc:
                db.ex(f"UPDATE comptes SET {quoi}_description = ? WHERE id = ?", (desc, c["id"]))
        except ia.ErreurIA:
            pass


def _image(c: dict, champ: str):
    f = c.get(champ)
    if not f or not (IMAGES / f).is_file():
        return None
    o = (IMAGES / f).read_bytes()
    return o, gemini.type_image(o)


def _reference(c: dict, quoi: str):
    """L'image du compte jointe à la création, pour que tout se passe dans le MÊME logement avec la MÊME personne :
    mannequin (« scene ») -> le fond ; fond (« objet ») -> le mannequin s'il existe déjà ; bijoux -> le mannequin ;
    profil -> le mannequin, sinon le fond. -> (octets, type, 'fond' ou 'scene') ou None."""
    ordre = {"scene": ["objet"], "objet": ["scene"], "bijou": ["scene"], "profil": ["scene", "objet"]}.get(quoi, [])
    for q in ordre:
        img = _image(c, f"{q}_fichier")
        if img:
            return img[0], img[1], q
    return None


def _scene_jointe(c: dict, quoi: str):
    ref = _reference(c, quoi)
    return (ref[0], ref[1]) if ref else None


def _prompt_fond(c: dict, quoi: str, idee: str) -> str:
    if quoi == "profil":
        return prompt_profil(c)
    ref = _reference(c, quoi)
    if ref and ref[2] == "objet":
        texte, _ = ia.prompt_identite(quoi, idee, avec_fond=c.get("objet_description") or "un logement")
        texte = texte.strip() + "\nLA PHOTO JOINTE est le fond du compte : place la femme dans CE logement, sans le changer."
    else:
        perso = ""
        if not ref and quoi in ("objet", "scene"):
            # Nouveau logement : une personnalité tirée au hasard, avec un style qu'aucun autre compte n'a déjà
            pris = [x["fond_style"] for x in db.q("SELECT fond_style FROM comptes WHERE id != ? AND fond_style != ''",
                                                  (c["id"],))]
            perso = ia.personnalite_fond(pris)
            db.ex("UPDATE comptes SET fond_style = ? WHERE id = ?", (ia.style_de_personnalite(perso), c["id"]))
        texte, _ = ia.prompt_identite(quoi, idee, (c.get("scene_description") or "une femme chez elle") if ref else "",
                                      personnalite=perso)
        texte = texte.strip()
        if ref:
            texte += ("\nLA PHOTO JOINTE est le mannequin du compte dans son logement : garde exactement le même logement" +
                      (" et la même femme" if quoi == "bijou" else ", sans la femme") + ".")
    db.ex(f"UPDATE comptes SET prompt_{quoi} = ? WHERE id = ?", (texte, c["id"]))
    return texte


def r_compte_generer(h, id_, quoi):
    """Crée le fond du compte (ou sa photo de profil) directement par l'API (ChatGPT ou Gemini), puis l'enregistre.
    Décor « objets », mannequin « bijoux » et profil : à partir de la scène du compte (même logement, même personne)."""
    c = _compte(id_)
    if quoi not in ("scene", "objet", "bijou", "profil"):
        raise Refus("Inconnu.")
    if quoi == "profil" and not (c.get("scene_fichier") or c.get("objet_fichier")):
        raise Refus("Crée d'abord le fond ou le mannequin du compte : la photo de profil est faite à partir d'eux.")
    d = h.corps_json()
    idee = str(d.get("idee") or "")[:600]
    prompt = str(d.get("prompt") or "").strip()
    if not prompt:   # toujours réécrit : il dépend de ce que le compte a déjà (fond, mannequin)
        prompt = _prompt_fond(c, quoi, idee)
    scene = _scene_jointe(c, quoi)
    images = [scene] if scene else []
    moteur = str(d.get("moteur") or "")
    if moteur not in ("openai", "gemini"):
        moteur = "openai" if chatgpt.cle() else "gemini"
    carre = quoi == "profil"
    try:
        if moteur == "openai":
            if images:
                octets = chatgpt.generer_image(prompt, images, db.reglage("openai_modele"),
                                               "1024x1024" if carre else "1024x1536")
            else:
                octets = chatgpt.creer_image(prompt, db.reglage("openai_modele"))
            db.ajouter_cout(chatgpt.prix(db.reglage("openai_modele")), f"fond {quoi} compte {c['login']}")
        else:
            octets = gemini.generer_image(prompt, images, db.reglage("gemini_modele"), "1:1" if carre else "3:4")
            db.ajouter_cout(gemini.prix(db.reglage("gemini_modele")), f"fond {quoi} compte {c['login']}")
    except (chatgpt.ErreurChatGPT, gemini.ErreurGemini) as e:
        raise Refus(str(e))
    enregistrer_image_compte(c, quoi, octets, gemini.type_image(octets))
    if quoi != "profil":
        _rafraichir_prompts(c["id"])
    h.json(_compte(id_))


def r_compte_prompt(h, id_, quoi):
    c = _compte(id_)
    idee = str(h.corps_json().get("idee") or "")[:600]
    if quoi not in ("scene", "objet", "bijou"):
        raise Refus("Inconnu.")
    _prompt_fond(c, quoi, idee)
    h.json(_compte(id_))


def r_compte_copier(h, id_):
    """Copie le fond et/ou le modèle d'un compte vers d'autres (pratique au début)."""
    c = _compte(id_)
    d = h.corps_json()
    for autre in d.get("vers") or []:
        _compte(autre)
        if "scene" in (d.get("quoi") or []):
            db.ex("UPDATE comptes SET scene_fichier = ?, scene_description = ? WHERE id = ?", (c["scene_fichier"], c["scene_description"], autre))
        if "fond" in (d.get("quoi") or []):
            db.ex("UPDATE comptes SET fond_fichier = ?, fond_description = ? WHERE id = ?", (c["fond_fichier"], c["fond_description"], autre))
        for q in ("objet", "bijou"):
            if q in (d.get("quoi") or []):
                db.ex(f"UPDATE comptes SET {q}_fichier = ?, {q}_description = ? WHERE id = ?", (c[f"{q}_fichier"], c[f"{q}_description"], autre))
        if "modele" in (d.get("quoi") or []):
            db.ex("UPDATE comptes SET modele_fichier = ?, modele_description = ? WHERE id = ?", (c["modele_fichier"], c["modele_description"], autre))
        _rafraichir_prompts(autre)
    h.json({"ok": True})


# ---- réglages

CLES_PRIX = ("prix_coef", "prix_remise_max", "prix_offre_likes", "prix_offre_likes_plancher", "prix_min")


def r_reglages(h):
    cles = {k: {"libelle": lib, "rempli": bool(config.get(k)),
                "apercu": config.masquer(config.get(k)) if k in config.SECRETES else config.get(k)}
            for k, lib in config.CLES.items()}
    h.json({"cles": cles, "reglages": db.reglages(), "profils_chrome": navigateur.profils() if h.est_local() else []})


def r_reglages_enregistrer(h):
    d = h.corps_json()
    modifs = {k: v for k, v in (d.get("cles") or {}).items() if k in config.CLES and str(v or "").strip()}
    for k in (d.get("effacer") or []):
        if k in config.CLES:
            modifs[k] = ""
    if modifs:
        config.enregistrer_env(modifs)
    prix_change = False
    for k, v in (d.get("reglages") or {}).items():
        if k in db.REGLAGES_DEFAUT:
            v = str(v).strip().replace(",", ".")
            prix_change = prix_change or (k in CLES_PRIX and v != db.reglage(k))
            db.set_reglage(k, v)
    if prix_change:
        atelier.recalculer_prix()
    # Premier mot de passe choisi : le site redémarre pour s'ouvrir aux autres appareils.
    if SERVEUR.get("hote") == "127.0.0.1" and (config.get("EMPLOYEE_PASSWORD") or config.get("ADMIN_PASSWORD")):
        h.json({"redemarre": True})
        threading.Thread(target=_redemarrer, daemon=True).start()
        return
    r_reglages(h)


def r_tester(h):
    quoi = h.corps_json().get("quoi")
    if quoi == "anthropic":
        rep = ia.tester()
        msg = f"Claude répond : {rep[:60]}"
    elif quoi == "scalency":
        m = scalency.moi()
        n = synchroniser_comptes()
        relies = db.q1("SELECT COUNT(*) AS n FROM comptes WHERE relie = 1")["n"]
        msg = f"Scalency OK ({(m.get('account') or {}).get('name', '')}) : {n} comptes trouvés, dont {relies} reliés à Scalency Plugin."
    elif quoi == "gemini":
        try:
            nom = gemini.tester(db.reglage("gemini_modele"))
        except gemini.ErreurGemini as e:
            raise Refus(str(e))
        msg = f"Gemini OK : le modèle « {nom} » est disponible. Chaque photo est facturée par Google (facturation à activer sur AI Studio)."
    elif quoi == "openai":
        try:
            nom = chatgpt.tester(db.reglage("openai_modele"))
        except chatgpt.ErreurChatGPT as e:
            raise Refus(str(e))
        msg = f"OpenAI OK : le modèle « {nom} » est disponible. Chaque photo est payée avec ton crédit OpenAI."
    elif quoi == "supabase":
        photos.preparer()
        msg = "Supabase OK : le dossier « vinted-photos » est prêt."
    else:
        raise Refus("Test inconnu.")
    h.json({"ok": True, "message": msg})


def r_stockage(h):
    """Place prise par les photos en ligne (Supabase)."""
    try:
        h.json(menage.etat())
    except photos.ErreurPhotos as e:
        raise Refus(str(e))


def r_stockage_changer(h):
    """Ethan lance le ménage, ou active / coupe le ménage automatique."""
    d = h.corps_json()
    if "auto" in d:
        db.set_reglage("menage_photos", "1" if d["auto"] else "0")
    try:
        bilan = menage.nettoyer() if d.get("nettoyer") else None
        h.json({**menage.etat(), "bilan": bilan})
    except photos.ErreurPhotos as e:
        raise Refus(str(e))


def r_maj_info(h):
    h.json({"version": VERSION, "disponible": "" if EN_LIGNE else maj.version_disponible(), "en_ligne": EN_LIGNE})


def r_jeton_extension(h):
    """Jeton que l'extension Chrome joint à ses envois (elle ne voit pas le cookie de connexion du site)."""
    role_base = "admin" if h.role() == "admin" else "employee"
    cle = "jeton_extension_" + role_base
    jeton = db.reglage(cle)
    if not jeton or not db.q1("SELECT 1 FROM sessions WHERE jeton = ?", (jeton,)):
        jeton = secrets.token_urlsafe(32)
        db.ex("INSERT INTO sessions(jeton, role, quand) VALUES (?, ?, ?)", (jeton, role_base, time.time()))
        db.set_reglage(cle, jeton)
    h.json({"jeton": jeton})


def r_export(h):
    """Toutes les données (base, images, clés) dans un ZIP : pour la mise en ligne ou une sauvegarde."""
    chemin = transfert.exporter()
    try:
        taille = chemin.stat().st_size
        h.send_response(200)
        h.send_header("Content-Type", "application/zip")
        h.send_header("Content-Length", str(taille))
        h.send_header("Cache-Control", "no-store")
        nom = "vinted-auto-donnees-" + time.strftime("%Y-%m-%d") + ".zip"
        h.send_header("Content-Disposition", f'attachment; filename="{nom}"')
        h.end_headers()
        with open(chemin, "rb") as f:
            shutil.copyfileobj(f, h.wfile, 1024 * 1024)
    finally:
        shutil.rmtree(chemin.parent, ignore_errors=True)


def r_import(h):
    """Reçoit l'export d'un autre PC par morceaux (l'hébergeur refuse les très gros envois d'un coup),
    puis redémarre pour l'installer (la base actuelle est gardée en copie)."""
    n = int(h.headers.get("Content-Length") or 0)
    debut = int(h.params.get("debut") or 0)
    total = int(h.params.get("total") or n)
    if n <= 0 or total <= 0:
        raise Refus("Fichier vide.")
    if total > transfert.MAX_IMPORT or n > MORCEAU_MAX:
        h.close_connection = True
        raise Refus("Fichier trop gros.", 413)
    tmp = transfert.EN_ATTENTE.with_suffix(".partiel")
    if debut == 0:
        if transfert.volume_manquant():
            h.close_connection = True
            raise Refus("Le site n'a pas de volume monté sur /data chez Railway : ajoute-le (Settings › Volumes, "
                        "« Mount path » = /data), attends le redémarrage, puis recommence l'import.")
        transfert.nettoyer_restes()
        besoin = total * 2 + 50 * 1024 * 1024     # le ZIP, puis son contenu une fois installé
        libre = transfert.place_libre()
        if libre < besoin:
            h.close_connection = True
            raise Refus(f"Pas assez de place sur le site : il faut environ {transfert.mo(besoin)}, il reste "
                        f"{transfert.mo(libre)}. Agrandis le volume chez Railway (Settings › Volumes), puis recommence.", 507)
    elif not tmp.exists() or tmp.stat().st_size != debut:
        h.close_connection = True
        raise Refus("Envoi interrompu : recommence l'import.")
    reste = n
    with open(tmp, "ab") as f:
        while reste:
            bloc = h.rfile.read(min(reste, 1024 * 1024))
            if not bloc:
                break
            f.write(bloc)
            reste -= len(bloc)
    h._corps = b""
    if reste:
        tmp.unlink(missing_ok=True)
        raise Refus("Envoi interrompu : recommence l'import.")
    recu = tmp.stat().st_size
    if recu < total:
        return h.json({"ok": True, "recu": recu})
    try:
        transfert.verifier(tmp)
    except ValueError as e:
        tmp.unlink()
        raise Refus(str(e))
    tmp.replace(transfert.EN_ATTENTE)
    h.json({"ok": True, "fini": True, "message": "Données reçues : le site redémarre pour les installer (1 minute)."})
    threading.Thread(target=_redemarrer, daemon=True).start()


def r_maj(h):
    if EN_LIGNE:
        raise Refus("En ligne, le site se met à jour tout seul à chaque modification envoyée sur GitHub.")
    maj.installer()
    h.json({"ok": True, "message": "Mise à jour installée : le site redémarre, la page va se recharger."})
    threading.Thread(target=_redemarrer, daemon=True).start()


def _redemarrer():
    time.sleep(1)
    CODE_SORTIE["code"] = 42
    SERVEUR["s"].shutdown()


def r_demarrage(h):
    h.json({"disponible": raccourcis.disponible() and h.est_local(), "actif": raccourcis.demarrage_actif()})


def r_demarrage_changer(h):
    if not h.est_local():
        raise Refus("Ce réglage se fait seulement sur le PC du site.")
    actif = bool(h.corps_json().get("actif"))
    if not raccourcis.demarrage_auto(actif):
        raise Refus("Windows a refusé de créer le raccourci de démarrage.")
    h.json({"ok": True, "actif": raccourcis.demarrage_actif()})


def r_chrome_essayer(h):
    if not h.est_local():
        raise Refus("Ce réglage se fait seulement sur le PC du site.")
    profil = str(h.corps_json().get("profil") or "")
    if profil and profil not in {p["dossier"] for p in navigateur.profils()}:
        raise Refus("Profil Chrome inconnu.")
    db.set_reglage("chrome_profil", profil)
    ok = navigateur.ouvrir("http://localhost:" + str(int(config.get("PORT", "8000") or 8000)) + "/#reglages", profil)
    h.json({"ok": True, "chrome": ok})


def r_acces(h):
    d = reseau.adresses() if h.est_local() else {"local": [], "tailscale": [], "tailscale_installe": False}
    d.update({"port": int(config.get("PORT", "8000") or 8000), "ouvert": SERVEUR.get("hote") == "0.0.0.0",
              "mdp_employee": bool(config.get("EMPLOYEE_PASSWORD"))})
    h.json(d)


def r_ouvrir_extension(h):
    copier_extension()
    if os.name == "nt" and h.est_local():
        os.startfile(str(EXTENSION_DOSSIER))  # noqa
    h.json({"dossier": str(EXTENSION_DOSSIER)})


PATRON = ("admin",)                    # Ethan seulement : clés, mots de passe, mises à jour, données
ADMIN = ("admin", "equipe")            # tout le travail (equipe = employée avec accès complet)
TOUS = ("admin", "equipe", "employee")
N = r"(\d+)"
ROUTES = [
    ("GET", r"/api/etat", r_etat, TOUS),
    ("GET", r"/api/tableau", r_tableau, ADMIN),
    ("POST", r"/api/mode", r_mode, ADMIN),
    ("POST", rf"/api/produits/{N}/type", r_produit_type, ADMIN),
    ("POST", rf"/api/produits/{N}/couleur", r_produit_couleur, ADMIN),
    ("POST", rf"/api/produits/{N}/prix-achat", r_produit_prix_achat, ADMIN),
    ("POST", rf"/api/produits/{N}/supprimer", r_produit_supprimer, ADMIN),
    ("POST", rf"/api/annonces/{N}/compte", r_annonce_compte, ADMIN),
    ("GET", r"/api/annonces", r_annonces, TOUS),
    ("GET", rf"/api/annonces/{N}", r_annonce, TOUS),
    ("POST", rf"/api/annonces/{N}", r_annonce_modifier, ADMIN),
    ("POST", rf"/api/annonces/{N}/photo/(face|dos)", r_photo, TOUS),
    ("POST", rf"/api/annonces/{N}/valider-photos", r_valider_photos, TOUS),
    ("POST", rf"/api/annonces/{N}/photos-auto", r_photos_auto, TOUS),
    ("GET", rf"/api/annonces/{N}/images.zip", r_images_zip, TOUS),
    ("POST", rf"/api/annonces/{N}/images/ouvrir", r_images_ouvrir, TOUS),
    ("POST", rf"/api/annonces/{N}/refaire", r_refaire, TOUS),
    ("POST", rf"/api/annonces/{N}/regenerer", r_regenerer, ADMIN),
    ("POST", rf"/api/annonces/{N}/relancer", r_relancer_annonce, ADMIN),
    ("GET", r"/api/relancer", r_relancer_apercu, ADMIN),
    ("POST", r"/api/relancer", r_relancer, ADMIN),
    ("POST", rf"/api/annonces/{N}/variante", r_variante, TOUS),
    ("POST", rf"/api/annonces/{N}/choix", r_choix, TOUS),
    ("POST", rf"/api/annonces/{N}/essai", r_essai, ADMIN),
    ("POST", rf"/api/annonces/{N}/annuler", r_annuler, ADMIN),
    ("POST", rf"/api/annonces/{N}/retirer-vinted", r_retirer_vinted, ADMIN),
    ("POST", rf"/api/annonces/{N}/supprimer", r_supprimer, ADMIN),
    ("POST", r"/api/annonces/supprimer", r_supprimer_plusieurs, ADMIN),
    ("POST", r"/api/publier", r_publier, ADMIN),
    ("POST", r"/api/suivi", r_suivi, ADMIN),
    ("POST", r"/api/importer", r_importer, ADMIN),
    ("GET", r"/api/a-lire", r_a_lire, ADMIN),
    ("POST", r"/api/pc-auto", r_pc_auto, ("admin",)),
    ("GET", r"/api/preparation", r_preparation, TOUS),
    ("POST", r"/api/preparer", r_preparer, ADMIN),
    ("GET", r"/api/preparer", r_preparer_etat, ADMIN),
    ("POST", rf"/api/preparer/{N}/couleur", r_preparer_couleur, ADMIN),
    ("DELETE", rf"/api/preparer/{N}", r_preparer_supprimer, ADMIN),
    ("POST", r"/api/lancer", r_lancer, ADMIN),
    ("POST", rf"/api/shein/{N}", r_fiche, ADMIN),
    ("POST", rf"/api/shein/cat-{N}", r_categorie_lue, ADMIN),
    ("POST", rf"/api/produits/{N}/relire", r_relire, ADMIN),
    ("POST", rf"/api/produits/{N}/retirer-image", r_retirer_image, TOUS),
    ("POST", rf"/api/produits/{N}/fond-compte", r_fond_compte, TOUS),
    ("POST", r"/api/shein/brouillon", r_brouillon, ADMIN),
    ("GET", rf"/api/brouillons/{N}", r_brouillon_lire, ADMIN),
    ("POST", rf"/api/brouillons/{N}/valider", r_brouillon_valider, ADMIN),
    ("GET", r"/api/categories", r_categories, ADMIN),
    ("GET", rf"/api/categories/{N}", r_categorie, ADMIN),
    ("GET", r"/api/comptes", r_comptes, ADMIN),
    ("POST", r"/api/comptes/synchroniser", r_comptes_sync, ADMIN),
    ("POST", r"/api/chauffage", chauffage.r_chauffage, ADMIN),
    ("POST", r"/api/comptes/([A-Za-z0-9_-]+)", r_compte_modifier, ADMIN),
    ("POST", r"/api/comptes/([A-Za-z0-9_-]+)/image/(fond|modele|scene|profil|objet|bijou)", r_compte_image, ADMIN),
    ("POST", r"/api/comptes/([A-Za-z0-9_-]+)/prompt/(scene|objet|bijou)", r_compte_prompt, ADMIN),
    ("POST", r"/api/comptes/([A-Za-z0-9_-]+)/generer/(scene|objet|bijou|profil)", r_compte_generer, ADMIN),
    ("POST", r"/api/comptes/([A-Za-z0-9_-]+)/copier", r_compte_copier, ADMIN),
    ("GET", r"/api/reglages", r_reglages, PATRON),
    ("POST", r"/api/reglages", r_reglages_enregistrer, PATRON),
    ("POST", r"/api/tester", r_tester, PATRON),
    ("GET", r"/api/stockage", r_stockage, PATRON),
    ("POST", r"/api/stockage", r_stockage_changer, PATRON),
    ("GET", r"/api/maj", r_maj_info, PATRON),
    ("POST", r"/api/maj", r_maj, PATRON),
    ("POST", r"/api/extension/ouvrir", r_ouvrir_extension, ADMIN),
    ("GET", r"/api/demarrage-auto", r_demarrage, PATRON),
    ("GET", r"/api/acces", r_acces, PATRON),
    ("POST", r"/api/chrome-profil", r_chrome_essayer, PATRON),
    ("POST", r"/api/demarrage-auto", r_demarrage_changer, PATRON),
    ("GET", r"/api/jeton-extension", r_jeton_extension, TOUS),
    ("GET", r"/api/donnees.zip", r_export, PATRON),
    ("POST", r"/api/donnees", r_import, PATRON),
]
ROUTES += multicompte.ROUTES   # le même article sur d'autres comptes (onglet « Articles »)
ROUTES += ventes.ROUTES   # tes ventes Scalency regroupées par article (onglet « Best-sellers »)
equipe.json_annonce = json_annonce
ROUTES += compta.ROUTES   # onglet « Comptabilité » : Ethan seul
ROUTES += panier.ROUTES   # onglet « À acheter » : Ethan seul
ROUTES += envoi.ROUTES    # onglet « Envoi » : Ethan seul
ROUTES += dispo.ROUTES    # onglet « Stock » : Ethan seul
ROUTES += avis.ROUTES     # photos des avis Shein (choix des photos de référence)
ROUTES += choix.ROUTES    # variante et photos choisies d'après les avis
ROUTES += recherche.ROUTES # onglet « Recherche produits »
ROUTES += modifier.ROUTES # onglet « Articles », vue « Sur Vinted » : annonces en ligne et leur modification
ROUTES += averifier.ROUTES # onglet « Articles », vue « À vérifier » : les annonces gardées après le tri d'Ethan
ROUTES += equipe.ROUTES   # onglet « Ma journée » : la liste de tâches de l'employée (vérifier, remettre, sourcer)

# Actions faites sur le site qui apparaissent dans le journal du tableau de bord (code -> libellé dans app.js)
ACTIONS_NOTEES = {
    "r_importer": "liens_ajoutes", "r_brouillon_valider": "liens_ajoutes", "r_lancer": "liens_ajoutes", "r_publier": "publication_lancee",
    "r_photo": "photo_main", "r_photos_auto": "photos_auto", "r_valider_photos": "photos_validees",
    "r_variante": "variante_choisie", "r_choix": "variante_choisie", "r_annonce_modifier": "annonce_modifiee", "r_refaire": "photos_refaites",
    "r_relancer": "relance", "r_relancer_annonce": "relance",
    "r_regenerer": "texte_refait", "r_annuler": "retiree_file", "r_retirer_vinted": "supprimee_vinted",
    "r_supprimer": "supprimee", "r_supprimer_plusieurs": "supprimees", "r_annonce_compte": "compte_change",
    "r_relire": "fiche_relue", "r_produit_supprimer": "produit_supprime", "r_produit_prix_achat": "prix_achat",
    "r_produit_type": "type_change", "r_produit_couleur": "couleur_changee", "r_retirer_image": "image_retiree",
    "r_reglages_enregistrer": "reglages", "r_mode": "mode", "r_chauffage": "chauffage",
}
SERVEUR = {}


def main():
    if transfert.appliquer_si_en_attente():
        print("  Données importées.")
    db.init()
    atelier.recalculer_prix_si_migration()
    copier_extension()
    port = int(config.get("PORT", "8000") or 8000)
    # Accès depuis un autre appareil seulement si un mot de passe est choisi (sinon : ce PC uniquement,
    # et Windows n'affiche pas d'alerte du pare-feu).
    hote = "0.0.0.0" if (EN_LIGNE or config.get("EMPLOYEE_PASSWORD") or config.get("ADMIN_PASSWORD")) else "127.0.0.1"
    try:
        s = ThreadingHTTPServer((hote, port), Handler)
    except OSError:
        print(f"\n  ERREUR : le port {port} est déjà utilisé par un autre programme.")
        print("  Ferme l'autre fenêtre noire de Vinted Auto, ou redémarre le PC.")
        sys.exit(3)
    s.daemon_threads = True
    SERVEUR["s"] = s
    SERVEUR["hote"] = hote
    stop = threading.Event()
    threading.Thread(target=atelier.boucle_suivi, args=(stop,), daemon=True).start()
    threading.Thread(target=boucle_comptes, args=(stop,), daemon=True).start()
    threading.Thread(target=boucle_ventes, args=(stop,), daemon=True).start()
    threading.Thread(target=menage.boucle, args=(stop,), daemon=True).start()
    if config.get("ANTHROPIC_API_KEY"):
        atelier.lancer(decrire_scenes_manquantes)
    atelier.reprendre_au_demarrage()
    recherche.reprendre_au_demarrage()
    if db.q1("SELECT COUNT(*) AS n FROM comptes")["n"] == 0 and config.get("SCALENCY_API_KEY"):
        atelier.lancer(synchroniser_comptes)
    adresse = f"http://localhost:{port}/"
    print("\n  ------------------------------------------------------------")
    print(f"   Le site est lancé : {adresse}")
    print("   Laisse cette fenêtre ouverte (tu peux la réduire).")
    print("   Pour arrêter le site : ferme cette fenêtre.")
    print("  ------------------------------------------------------------\n")
    if not os.environ.get("VINTED_AUTO_SANS_NAVIGATEUR") and not EN_LIGNE:
        threading.Timer(0.8, lambda: navigateur.ouvrir(adresse)).start()
    try:
        s.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        s.server_close()
    sys.exit(CODE_SORTIE["code"])


if __name__ == "__main__":
    main()
