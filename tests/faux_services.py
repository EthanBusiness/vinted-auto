"""Faux services pour tester tout le circuit sans rien publier pour de vrai :
Claude (API Anthropic), Scalency, Supabase et une fiche Shein (copie de la vraie structure gbRawData).

Lancement : python tests/faux_services.py 8765
"""
import hashlib
import io
import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

JOURNAL = {"anthropic": [], "scalency_post": [], "supabase": [], "jobs_lus": 0}
JOBS = {}
ITEMS_LUS = {}      # annonces lues une par une (GET /items/{id}) : prix, replaced_by
FICHIERS = {}
DATES = {}          # nom du fichier -> date de création (tests)

CATALOGUES = [
    {"id": 1904, "title": "Femmes", "parent_id": None},
    {"id": 4, "title": "Vêtements", "parent_id": 1904},
    {"id": 10, "title": "Robes", "parent_id": 4},
    {"id": 1065, "title": "Robes d'été", "parent_id": 10},
    {"id": 1774, "title": "Mini-robes", "parent_id": 10},
    {"id": 12, "title": "Hauts et t-shirts", "parent_id": 4},
    {"id": 221, "title": "T-shirts", "parent_id": 12},
    {"id": 5, "title": "Hommes", "parent_id": None},
    {"id": 2050, "title": "Vêtements", "parent_id": 5},
    {"id": 1918, "title": "Maison", "parent_id": None},
    {"id": 1920, "title": "Décoration", "parent_id": 1918},
    {"id": 1934, "title": "Lampes", "parent_id": 1920},
]
DETAIL_LAMPE = {"attributes": [{"code": "material", "options": [{"id": 70, "title": "Verre"}, {"id": 71, "title": "Bois"}]}],
                "conditions": [{"id": 2, "title": "Très bon état"}], "size_groups": []}
DETAIL = {
    "attributes": [{"code": "material", "options": [{"id": 45, "title": "Polyester"}, {"id": 53, "title": "Élasthanne"}, {"id": 44, "title": "Coton"}]},
                   {"code": "length", "title": "Longueur", "required": True, "selection_limit": 1,
                    "options": [{"id": 901, "title": "Mini"}, {"id": 902, "title": "Genou"}, {"id": 903, "title": "Midi"}, {"id": 904, "title": "Longue"}]}],
    "conditions": [{"id": 2, "title": "Très bon état"}, {"id": 6, "title": "Neuf avec étiquette"}],
    "size_groups": [
        {"id": 4, "title": "Taille", "sizes": [{"id": 2, "title": "XS / 34 / 6"}, {"id": 3, "title": "S / 36 / 8"}, {"id": 4, "title": "M / 38 / 10"}, {"id": 5, "title": "L / 40 / 12"}, {"id": 6, "title": "XL / 42 / 14"}, {"id": 7, "title": "XXL / 44 / 16"}]},
        {"id": 80, "title": "Taille", "sizes": [{"id": 1738, "title": "S"}]},
    ],
}
ITEMS_EXISTANTS = {"vt-2": [{"id": "999", "account_id": "vt-2", "title": "Robe déjà en ligne", "sku": "SHEIN-sz2310071691901000", "status": "active"}]}

# Ventes (GET /orders), au format réel de Scalency (champs raccourcis) : onglet « Best-sellers »
COMMANDES = []


def gb_raw_data(goods_id="24616628", sn="sz2310071691901000"):
    # Structure copiée d'une vraie fiche fr.shein.com (novembre 2026), contenu raccourci
    img = "//img.ltwebstatic.com/images3_pi/2023/10/13/02/16971684628a3ce766b3e854f3cedee214437dd785_thumbnail_900x.webp"
    img2 = "//img.ltwebstatic.com/images3_pi/2023/10/13/9f/169716846484c3da950090f770457b566f551cb3a2_thumbnail_900x.webp"
    return {"modules": {
        "productInfo": {
            "goods_id": goods_id, "goods_sn": sn, "goods_name": "SHEIN LUNE Robe Col Surplis Manches Bouffantes À Ruchés",
            "cat_id": "1727", "cate_name": "Robes pour femmes",
            "cateInfos": {"1727": {"category_name": "Robes courtes pour femmes"}},
            "currentSkcImgInfo": {"spuImages": ["//img.ltwebstatic.com/images3_spmp/2023/10/13/aa/tableau01.jpg"], "skcImages": [img, "//img.ltwebstatic.com/images3_spmp/2023/10/13/bb/guide02.jpg", img2]},
            "productDescriptionInfo": {"goods_desc": "", "productDetails": [
                {"attr_name": "Couleur", "attr_value": "Fushia"}, {"attr_name": "Encolure", "attr_value": "Col en V"},
                {"attr_name": "Type de manches", "attr_value": "Manches bishop"}, {"attr_name": "Détails", "attr_value": "Plissé, Froncé"},
                {"attr_name": "Composition", "attr_value": "95% Polyester, 5% Élasthanne"}]},
        },
        "saleAttr": {
            "mainSaleAttribute": {"info": [{"goods_id": "20832200", "attr_value": "Noir"}, {"goods_id": goods_id, "attr_value": "Fushia"}]},
            # Variantes (tailles) avec LEUR prix, rangé comme sur les vraies pages : mall_price[0].salePrice
            "multiLevelSaleAttribute": {"sku_list": [
                {"sku_code": "I1", "stock": 5, "sku_sale_attr": [{"attr_value_name": "XS"}], "mall_price": [{"salePrice": {"amount": "3.20", "amountWithSymbol": "3,20€"}}]},
                {"sku_code": "I2", "stock": 5, "sku_sale_attr": [{"attr_value_name": "S"}], "mall_price": [{"salePrice": {"amount": "3.20", "amountWithSymbol": "3,20€"}}]},
                {"sku_code": "I3", "stock": 2, "sku_sale_attr": [{"attr_value_name": "M"}], "mall_price": [{"salePrice": {"amount": "12.40", "amountWithSymbol": "12,40€"}}]}]},
            "sizeInfo": {"sizeInfo": [
                {"attr_id": "87", "attr_name": "Taille", "attr_value_id": "755", "attr_value_name": "XS", "Carrure ": " 34 cm", "Tour de poitrine ": " 86 cm", "Longueur ": " 88 cm"},
                {"attr_id": "87", "attr_name": "Taille", "attr_value_id": "568", "attr_value_name": "S", "Carrure ": " 35 cm", "Tour de poitrine ": " 90 cm", "Longueur ": " 90 cm"},
                {"attr_id": "87", "attr_name": "Taille", "attr_value_id": "417", "attr_value_name": "M", "Carrure ": " 36 cm", "Tour de poitrine ": " 94 cm", "Longueur ": " 92 cm"}]},
        },
        "priceInfo": {"salePrice": {"amount": "10.05", "amountWithSymbol": "10,05€"}},
    }}


def page_shein(goods_id, sn):
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>SHEIN LUNE Robe | SHEIN FRANCE</title></head><body>
<h1>SHEIN LUNE Robe Col Surplis Manches Bouffantes À Ruchés</h1>
<div class="productPriceContainer"><div class="productPrice"><div class="productPrice__main">10,05€</div></div></div>
<div class="product-intro__size-radio">34 (XS)</div><div class="product-intro__size-radio">36 (S)</div><div class="product-intro__size-radio">38 (M)</div>
<script>window.gbRawData = {json.dumps(gb_raw_data(goods_id, sn))};</script></body></html>"""


def reponse_claude(corps):
    texte_user = json.dumps(corps.get("messages", []), ensure_ascii=False)
    fmt = (corps.get("output_config") or {}).get("format")
    if fmt and "TRI_PHOTOS" in texte_user:
        import base64
        photos = [b for b in corps["messages"][0]["content"] if b.get("type") == "image"]
        garder = [i for i, b in enumerate(photos) if b"guide02" not in base64.b64decode(b["source"]["data"])]
        texte = json.dumps({"photos_article": garder})
    elif fmt and "PHOTOS_AVIS" in texte_user:
        import base64
        c = corps["messages"][0]["content"]
        vues = [(int(x["text"][6:-2]), base64.b64decode(c[k + 1]["source"]["data"])) for k, x in enumerate(c) if re.fullmatch(r"Photo \d+ :", x.get("text", ""))]
        texte = json.dumps({"photos": [{"numero": n, "bonne": b"flou" not in o, "raison": "photo floue" if b"flou" in o else ""} for n, o in vues]})
    elif fmt and "COMPARER_PHOTOS" in texte_user:
        JOURNAL.setdefault("comparaisons", []).append(corps.get("model"))
        n = lambda q: len(re.findall(q + r" \d+ :", texte_user))
        trompeur = "trompeur" in texte_user.lower()
        texte = json.dumps({"fidele": not trompeur, "raison": "Le pied est en plastique, pas en bois comme sur l'annonce." if trompeur else "Même forme, même couleur, mêmes attaches.",
                            "annonce": [] if trompeur else [0], "avis": list(range(min(3, n("Avis"))))})
    elif fmt and "MOTS_RECHERCHE" in texte_user:
        texte = json.dumps({"recherches": ["griffoir chat", "coussin chat"]})
    elif fmt and "TRI_RECHERCHE" in texte_user:
        t = corps["messages"][0]["content"]
        texte = json.dumps({"gardes": [int(x) for x, titre in re.findall(r"^(\d+)\. (.*)$", t, re.M) if "hors sujet" not in titre.lower()]})
    elif fmt and "PHOTOS_VARIANTE" in texte_user:
        nb = sum(1 for b in corps["messages"][0]["content"] if b.get("type") == "text" and b.get("text", "").startswith("Photo "))
        texte = json.dumps({"photos_variante": list(range(nb))[:1]})
    elif fmt and "TYPE_PRODUIT" in texte_user:
        lampe = "Lampe" in texte_user
        texte = json.dumps({"famille": "maison_deco" if lampe else "vetement", "univers": 1918 if lampe else 1904})
    elif fmt and "CATEGORIE_VINTED" in texte_user:
        texte = json.dumps({"categorie_id": 1934 if "Lampe" in texte_user else 1065})
    elif fmt and "CHOIX_ATTRIBUTS" in texte_user:
        texte = json.dumps({"choix": [{"code": "length", "ids": [903, 999]}]})
    elif fmt:
        m = re.search(r"Nombre d'annonces à rédiger : (\d+)", texte_user)
        n = int(m.group(1)) if m else 1
        if "maison_deco" in texte_user:
            res = {
                "description_visuelle": "Lampe de chevet champignon en verre ambré, pied arrondi, environ 25 cm de haut, câble blanc avec interrupteur.",
                "type_article": "Lampe de chevet", "couleurs": ["Orange"], "matieres": ["Verre"], "categorie_id": 1934,
                "mise_en_situation": "Posée sur une table de chevet en bois clair dans une chambre cosy, le soir, lampe allumée, lumière chaude ; un livre et une petite plante à côté.",
                "second_angle": "Gros plan sur le verre ambré et la lumière diffusée, lampe allumée.", "fond_compte": False, "presentation": "objet_seul", "porteur": "",
                "usage": "Lampe de chevet qui éclaire doucement la chambre le soir.", "utilisateur": "",
                "annonces": [{"titre": f"Lampe de chevet champignon en verre ambré {i + 1}", "description": f"Jolie lampe champignon. Très bon état. Version {i + 1}.\n#deco #lampe #chambre"} for i in range(n)],
            }
            return {"id": "msg_test", "type": "message", "role": "assistant", "model": corps.get("model"),
                    "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "stop_reason": "end_turn", "stop_sequence": None,
                    "usage": {"input_tokens": 3000, "output_tokens": 400, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}
        res = {
            "description_visuelle": "Robe courte fuchsia vif, col en V croisé, manches bouffantes resserrées aux poignets, taille froncée, jupe évasée.",
            "type_article": "Robe courte", "couleurs": ["Rose"], "matieres": ["Polyester", "Élasthanne"], "categorie_id": 1774,
            "mise_en_situation": "", "second_angle": "", "fond_compte": True, "presentation": "femme_du_compte", "porteur": "",
            "annonces": [{"titre": f"Robe courte fuchsia à manches bouffantes {i + 1}", "description": f"Jolie robe fuchsia, col croisé. Très bon état. Version {i + 1}.\n#robe #fuchsia #mode"} for i in range(n)],
        }
        texte = json.dumps(res, ensure_ascii=False)
    else:
        texte = "Photo réaliste d'une chambre lumineuse… (prompt de test)"
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": corps.get("model"),
            "content": [{"type": "text", "text": texte}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 3000, "output_tokens": 400, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}


# ---------------------------------------------------------------- faux Vinted (recherche publique, visiteur anonyme)
# Chaque catégorie reçoit des annonces au fil du temps ; une partie disparaît (= vendue), surtout les robes noires.
VINTED_POP = {1065: 0.5, 1774: 0.15, 221: 0.05, 3001: 0.3}
VINTED_ARTS = {}
VINTED_ID = [100000]
VINTED_VERROU = threading.Lock()
VINTED_JOURNAL = {"accueil": 0, "recherches": 0, "sans_cookie": 0}
MOTS_TEST = ["Robe midi noire manches bouffantes", "Robe longue bordeaux", "Pull col roulé blanc", "Robe fleurie été",
             "Lot Lego Star Wars", "T-shirt basique gris"]


def vinted_arbre():
    return {"catalogs": [
        {"id": 1904, "title": "Femmes", "catalogs": [{"id": 4, "title": "Vêtements", "catalogs": [
            {"id": 10, "title": "Robes", "catalogs": [{"id": 1065, "title": "Robes d'été", "catalogs": []}, {"id": 1774, "title": "Mini-robes", "catalogs": []}]},
            {"id": 12, "title": "Hauts et t-shirts", "catalogs": [{"id": 221, "title": "T-shirts", "catalogs": []}]}]}]},
        {"id": 1918, "title": "Divertissement", "catalogs": [{"id": 3001, "title": "Lego", "catalogs": []}]}]}


def vinted_avancer(cat):
    """Ajoute quelques annonces et en fait disparaître (vendre) une partie."""
    import random
    r = random.Random(cat * 1000 + len(VINTED_ARTS.get(cat, [])))
    arts = VINTED_ARTS.setdefault(cat, [])
    n = 30
    for k in range(n):
        VINTED_ID[0] += 1
        titre = MOTS_TEST[r.randrange(len(MOTS_TEST))]
        arts.append({"id": VINTED_ID[0], "title": titre, "price": {"amount": str(r.choice([12.9, 19.9, 29.9, 34.9])), "currency_code": "EUR"},
                     "brand_title": r.choice(["SHEIN", "Zara", ""]), "size_title": r.choice(["S", "M", "L"]),
                     "status": "Neuf avec étiquette", "favourite_count": r.randint(0, 20), "view_count": r.randint(0, 200),
                     "user": {"id": r.randint(1, 50)}, "url": f"/items/{VINTED_ID[0]}-test",
                     "photo": {"url": f"http://127.0.0.1/vinted-photo/{VINTED_ID[0]}.jpg",
                               "high_resolution": {"timestamp": int(time.time()) - (n - k) * 90}}})
    pop = VINTED_POP.get(cat, 0.1)
    garde = []
    for a in arts:
        bonus = 0.3 if "noire" in a["title"] else 0
        if r.random() < pop + bonus and a["id"] < VINTED_ID[0] - 5:
            continue
        garde.append(a)
    VINTED_ARTS[cat] = garde


def vinted_get(h, p, q):
    if p in ("/vinted", "/vinted/"):
        VINTED_JOURNAL["accueil"] += 1
        b = b"<html>Vinted</html>"
        h.send_response(200)
        h.send_header("Content-Type", "text/html")
        h.send_header("Set-Cookie", "access_token_web=visiteur; Path=/")
        h.send_header("Content-Length", str(len(b)))
        h.end_headers()
        h.wfile.write(b)
        return
    if "access_token_web=visiteur" not in (h.headers.get("Cookie") or ""):
        VINTED_JOURNAL["sans_cookie"] += 1
        return h.rep(401, {"code": 100, "message": "Token invalide"})
    if p == "/vinted/api/v2/catalogs":
        return h.rep(200, vinted_arbre())
    if p == "/vinted/api/v2/catalog/items":
        VINTED_JOURNAL["recherches"] += 1
        cat = int(q.get("catalog_ids") or 0)
        page, par_page = int(q.get("page") or 1), int(q.get("per_page") or 96)
        with VINTED_VERROU:
            if page == 1:
                vinted_avancer(cat)
            arts = sorted(VINTED_ARTS.get(cat, []), key=lambda a: -a["id"])
        morceau = arts[(page - 1) * par_page: page * par_page]
        return h.rep(200, {"items": morceau, "pagination": {"current_page": page, "total_entries": len(arts) * 37, "per_page": par_page}})
    return h.rep(404, {"message": "introuvable"})


BORDEREAUX = {}      # commande -> PDF


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def rep(self, code, obj=None, brut=None, type_c="application/json"):
        b = brut if brut is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", type_c)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def corps(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        hote = (self.headers.get("Host") or "")
        if "shein" in hote:
            m = re.search(r"-p-(\d+)", u.path)
            if not m:
                return self.rep(404, brut=b"not found", type_c="text/html")
            sn = "sz2310071691901000" if m.group(1) == "24616628" else "sz" + m.group(1)
            return self.rep(200, brut=page_shein(m.group(1), sn).encode(), type_c="text/html; charset=utf-8")
        p = u.path
        if p.startswith("/vinted"):
            return vinted_get(self, p, q)
        if p.startswith("/images"):   # fausses photos produit Shein (img.ltwebstatic.com)
            JOURNAL.setdefault("images", []).append(p)
            if "/reel/" in p:                 # vraie image (la comparaison des photos l'ouvre), avec son nom à la suite
                from PIL import Image
                t = io.BytesIO()
                Image.new("RGB", (600, 800), "#" + hashlib.md5(p.encode()).hexdigest()[:6]).save(t, "JPEG")
                return self.rep(200, brut=t.getvalue() + p.encode() + b"\x00" * 600, type_c="image/jpeg")
            return self.rep(200, brut=b"\xff\xd8\xff\xe0" + p.encode() + b"\x00" * 2000, type_c="image/jpeg")
        if p.startswith("/api/pub/public_api/v1"):
            if self.headers.get("Authorization") != "Bearer scal_live_test":
                return self.rep(401, {"error": {"code": "cle_invalide", "message": "Clé inconnue ou révoquée."}})
            p = p[len("/api/pub/public_api/v1"):]
            if p == "/me":
                return self.rep(200, {"account": {"name": "Test"}, "limits": {"requests_per_minute": 60}})
            if p == "/accounts":
                ok = {"active": True, "paused_actions": [], "profiles": [{"online": True}]}
                tout = ["accept_offer", "answer_offer", "block_user", "delete_item", "edit_item", "favourite_item", "follow_user", "hide_item",
                        "mark_sold", "publish_item", "relist_item", "reply_message", "send_offer", "sync_items"]
                return self.rep(200, {"data": [{"id": "vt-1", "login": "compte_un", "linked": True, "agent": ok},
                                               {"id": "vt-2", "login": "compte_deux", "linked": True, "agent": ok},
                                               {"id": "vt-9", "login": "compte_banni", "linked": True, "agent": {"active": False, "paused_actions": tout, "profiles": [{"online": False}]}},
                                               {"id": "x-3", "login": "pas_relie", "linked": False}], "has_more": False, "next_cursor": None})
            if p == "/catalogs":
                o = int(q.get("cursor") or 0)
                page = CATALOGUES[o:o + 5]
                plus = o + 5 < len(CATALOGUES)
                return self.rep(200, {"data": page, "has_more": plus, "next_cursor": str(o + 5) if plus else None})
            if re.fullmatch(r"/catalogs/\d+", p):
                cid = int(p.rsplit("/", 1)[1])
                return self.rep(200, dict(DETAIL_LAMPE if cid == 1934 else DETAIL, id=cid))
            if re.fullmatch(r"/items/\w+", p):
                vid = p.split("/")[2]
                it = ITEMS_LUS.get(vid) or next((x for l in ITEMS_EXISTANTS.values() for x in l if x["id"] == vid), None)
                return self.rep(200, it) if it else self.rep(404, {"error": {"code": "introuvable", "message": "Annonce inconnue."}})
            if p == "/items":
                if not q.get("account_id"):     # toutes les annonces (en ligne) de tous les comptes
                    tout = [a for l in ITEMS_EXISTANTS.values() for a in l if a.get("status") == q.get("status", a.get("status"))]
                    return self.rep(200, {"data": tout, "has_more": False, "next_cursor": None})
                du_compte = [a for a in ITEMS_EXISTANTS.get(q["account_id"], []) if a.get("status") == q.get("status", a.get("status"))]
                return self.rep(200, {"data": du_compte, "has_more": False, "next_cursor": None})
            if p == "/orders":
                o = int(q.get("cursor") or 0)
                JOURNAL["orders_pages"] = JOURNAL.get("orders_pages", 0) + 1
                tri = sorted(COMMANDES, key=lambda c: c["order_date"], reverse=True)   # comme Scalency : les plus récentes d'abord
                page = tri[o:o + 2]          # petites pages : on vérifie que toutes sont lues
                plus = o + 2 < len(COMMANDES)
                return self.rep(200, {"data": page, "has_more": plus, "next_cursor": str(o + 2) if plus else None, "total": len(COMMANDES)})
            if re.fullmatch(r"/orders/[^/]+/label", p):
                JOURNAL.setdefault("bordereaux", []).append((p.split("/")[2], q))
                b = BORDEREAUX.get(p.split("/")[2])
                return self.rep(200, brut=b, type_c="application/pdf") if b else self.rep(404, {"error": {"code": "introuvable", "message": "Bordereau pas encore reçu."}})
            if re.fullmatch(r"/items/\d+", p):
                return self.rep(200, {"id": p[7:], "photo_url": f"https://images1.vinted.net/grande/{p[7:]}.jpeg"})
            if p == "/jobs":
                if q.get("ids"):
                    JOURNAL["jobs_lus"] += 1
                    res = []
                    for i in q["ids"].split(","):
                        j = JOBS.get(int(i))
                        if j:
                            if j["status"] == "queued":
                                j["status"], j["status_label"], j["new_item_id"] = "done", "Terminée", 5550000 + j["id"]
                            res.append(j)
                    return self.rep(200, {"data": res, "has_more": False, "next_cursor": None})
                return self.rep(200, {"data": [], "has_more": False, "next_cursor": None})
        if p.startswith("/storage/v1/bucket/"):
            return self.rep(200, {"id": "vinted-photos", "public": True})
        if p.startswith("/storage/v1/object/public/"):
            b = FICHIERS.get(p.split("/public/", 1)[1])
            return self.rep(200 if b else 404, brut=b or b"", type_c="image/jpeg")
        if p == "/journal":
            return self.rep(200, {**JOURNAL, "jobs": JOBS})
        self.rep(404, {"error": {"code": "introuvable", "message": "?"}})

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        b = self.corps()
        if p == "/v1/messages":
            corps = json.loads(b)
            JOURNAL["anthropic"].append({"headers": {k.lower(): v for k, v in self.headers.items() if k.lower() in ("x-api-key", "authorization", "anthropic-version")}, "corps": corps})
            if self.headers.get("x-api-key") != "sk-ant-test" and self.headers.get("Authorization") != "Bearer sk-ant-test":
                return self.rep(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
            return self.rep(200, reponse_claude(corps))
        if p.startswith("/api/pub/public_api/v1"):
            if self.headers.get("Authorization") != "Bearer scal_live_test":
                return self.rep(401, {"error": {"code": "cle_invalide", "message": "Clé inconnue ou révoquée."}})
            p = p[len("/api/pub/public_api/v1"):]
            corps = json.loads(b or b"{}")
            if p == "/items":
                JOURNAL["scalency_post"].append(corps)
                manque = [k for k in ("account_id", "title", "description", "price", "catalog_id", "status_id", "photos") if not corps.get(k)]
                if manque:
                    return self.rep(400, {"error": {"code": "requete_invalide", "message": "Champs manquants : " + ", ".join(manque)}})
                if corps.get("dry_run"):
                    return self.rep(200, {"dry_run": True, "would_queue": True, "reason": "", "message": "Essai à blanc : rien n'est mis en file ni envoyé."})
                jid = 1000 + len(JOBS) + 1
                JOBS[jid] = {"id": jid, "account_id": corps["account_id"], "type": "publish", "status": "queued", "status_label": "En file",
                             "reason": "En file : part après la publication en cours sur ce compte.", "title": corps["title"], "refs": {"sku": corps.get("sku")}}
                return self.rep(202, {"status": "queued", "job": JOBS[jid]})
            if re.fullmatch(r"/orders/[^/]+/label", p):
                JOURNAL.setdefault("bordereaux_demandes", []).append(p.split("/")[2])
                return self.rep(200, {"status": "queued", "message": "Demande envoyée."})
            if re.fullmatch(r"/jobs/\d+/cancel", p):
                j = JOBS.get(int(p.split("/")[2]))
                if not j:
                    return self.rep(404, {"error": {"code": "introuvable", "message": "Demande inconnue."}})
                j["status"] = "cancelled"
                return self.rep(200, {"status": "cancelled", "job": j})
        if p == "/storage/v1/object/list/vinted-photos":
            d = json.loads(b)
            noms = sorted(FICHIERS)[d["offset"]:d["offset"] + d["limit"]]
            return self.rep(200, [{"name": n.split("/", 1)[1], "created_at": DATES.get(n, "2026-12-23T10:00:00.000Z"),
                                   "metadata": {"size": len(FICHIERS[n])}} for n in noms])
        if p == "/storage/v1/bucket":
            return self.rep(200, {"name": "vinted-photos"})
        if p.startswith("/storage/v1/object/vinted-photos/"):
            nom = p.split("/storage/v1/object/", 1)[1]
            FICHIERS[nom] = b
            JOURNAL["supabase"].append({"nom": nom, "taille": len(b), "type": self.headers.get("Content-Type"), "apikey": bool(self.headers.get("apikey"))})
            return self.rep(200, {"Key": nom})
        self.rep(404, {"error": {"code": "introuvable", "message": "?"}})

    do_PUT = do_POST

    def do_PATCH(self):
        """Changement de prix d'une annonce (PATCH /items/{id}). « 409 » dans le numéro : compte indisponible."""
        corps, vid = json.loads(self.corps() or b"{}"), urlparse(self.path).path.rsplit("/", 1)[1]
        JOURNAL.setdefault("prix", []).append(dict(corps, id=vid))
        if "409" in vid:
            return self.rep(409, {"error": {"code": "compte_indisponible", "message": "Compte en pause."}})
        jid = 1000 + len(JOBS) + 1
        JOBS[jid] = {"id": jid, "account_id": corps.get("account_id"), "type": "price", "status": "queued", "status_label": "En file", "reason": "En file."}
        self.rep(202, {"status": "queued", "job": JOBS[jid]})

    def do_DELETE(self):
        if urlparse(self.path).path == "/storage/v1/object/vinted-photos":
            noms = json.loads(self.corps())["prefixes"]
            faits = [n for n in noms if FICHIERS.pop("vinted-photos/" + n, None) is not None]
            return self.rep(200, [{"name": n} for n in faits])
        m = re.fullmatch(r"/api/pub/public_api/v1/items/(\d+)", urlparse(self.path).path)
        if m:                           # suppression d'une annonce sur Vinted
            JOURNAL.setdefault("supprimees", []).append(m.group(1))
            for l in ITEMS_EXISTANTS.values():
                for x in l:
                    if x["id"] == m.group(1):
                        x["status"] = "deleted"
            return self.rep(202, {"status": "queued", "job": {"id": 9999}})
        self.rep(404, {"error": {"code": "introuvable", "message": "?"}})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    s = ThreadingHTTPServer(("0.0.0.0", port), H)
    print(f"faux services sur {port}", flush=True)
    s.serve_forever()
