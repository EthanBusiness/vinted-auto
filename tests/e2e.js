// Test de bout en bout : vrai navigateur Chromium + vraie extension + site + faux Claude/Scalency/Supabase/Shein.
// Lancement : node tests/e2e.js  (depuis le dossier du dépôt)
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const RACINE = path.resolve(__dirname, "..");
const FAUX = 8765, SITE = 8811;
const PY = process.env.PY || "python3";
const DONNEES = fs.mkdtempSync(path.join(os.tmpdir(), "va-donnees-"));
const MAISON = fs.mkdtempSync(path.join(os.tmpdir(), "va-maison-"));
const SORTIE = path.join(RACINE, "tests", "_sortie");
fs.mkdirSync(SORTIE, { recursive: true });
const URL_SITE = `http://localhost:${SITE}/`;
let etape = 0;
function ok(msg) { console.log(`  ✔ ${++etape}. ${msg}`); }
function attendre(ms) { return new Promise(r => setTimeout(r, ms)); }
async function jusqua(fn, msg, max = 30000) {
  const t0 = Date.now();
  while (Date.now() - t0 < max) { try { const v = await fn(); if (v) return v; } catch (e) { /* on réessaie */ } await attendre(400); }
  throw new Error("Délai dépassé : " + msg);
}
async function apiGet(chemin) { const r = await fetch(URL_SITE.slice(0, -1) + chemin); const t = await r.text(); try { return JSON.parse(t); } catch (e) { throw new Error("GET " + chemin + " : " + r.status + " " + t.slice(0, 300)); } }

(async () => {
  const procs = [];
  const faux = spawn(PY, [path.join(RACINE, "tests", "faux_services.py"), String(FAUX)], { stdio: "inherit" });
  procs.push(faux);
  const env = Object.assign({}, process.env, {
    VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: MAISON,
    VINTED_AUTO_IMAGES_SHEIN: `http://127.0.0.1:${FAUX}`,
    ANTHROPIC_BASE_URL: `http://127.0.0.1:${FAUX}`, SCALENCY_BASE_URL: `http://127.0.0.1:${FAUX}/api/pub/public_api/v1`,
    VINTED_BASE_URL: `http://127.0.0.1:${FAUX}/vinted`, VINTED_AUTO_NICHES_DEMARRAGE: "1", VINTED_AUTO_NICHES_PAUSE: "0.05", VINTED_AUTO_NICHES_CONTROLE: "2",
    ANTHROPIC_API_KEY: "", ANTHROPIC_AUTH_TOKEN: "", HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*",
  });
  const site = spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "inherit" });
  procs.push(site);
  const fin = (code) => { procs.forEach(p => { try { p.kill(); } catch (e) { /* rien */ } }); process.exit(code); };
  try {
    await jusqua(async () => (await fetch(URL_SITE + "api/ping")).ok, "site lancé", 20000);
    ok("Le site démarre (python -m vinted_auto.serveur)");

    const ext = path.join(DONNEES, "extension-chrome");
    if (!fs.existsSync(path.join(ext, "manifest.json"))) throw new Error("extension non copiée dans le dossier de données");
    ok("L'extension est copiée dans le dossier de données : " + ext);

    const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "va-chrome-")), {
      channel: "chromium", headless: true, viewport: { width: 1280, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP fr.shein.com 127.0.0.1`, "--no-proxy-server"],
    });
    let [sw] = ctx.serviceWorkers();
    if (!sw) sw = await ctx.waitForEvent("serviceworker");
    ok("Chrome charge l'extension (service worker actif)");

    const page = await ctx.newPage();
    const erreursJs = [];
    page.on("pageerror", e => erreursJs.push(e.message + " @ " + (e.stack || "").split("\n").slice(1, 3).join(" ")));
    page.on("dialog", d => d.accept());
    await page.goto(URL_SITE);
    await page.waitForSelector("#menu a");
    await jusqua(() => page.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée par la page");
    ok("La page détecte l'extension");
    const post = (chemin, corps) => fetch(URL_SITE + chemin, { method: "POST", headers: { "Content-Type": "application/json", "X-Vinted-Auto": "1" }, body: JSON.stringify(corps || {}) }).then(r => r.json());

    // Un best-seller jamais passé par Vinted Auto : l'extension doit aller lire sa catégorie toute seule (vérifié à la fin)
    const sql = (code) => { const r = require("child_process").spawnSync(PY, ["-c", `import sqlite3,json,time;c=sqlite3.connect(r"${path.join(DONNEES, "base.sqlite")}",timeout=20);${code};c.commit()`]); if (r.status !== 0) throw new Error(String(r.stderr)); return String(r.stdout).trim(); };
    sql(`c.execute("INSERT INTO cache(cle, valeur, quand) VALUES ('ventes_commandes', ?, ?)", (json.dumps([{"id": 1, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "compte": "compte_un", "annulee": False, "items": [{"sku": "", "titre": "Robe vendue", "photo": "", "lien": "http://fr.shein.com:${FAUX}/Robe-p-55500123.html", "vinted_id": "", "prix": 20, "achat": 5}]}]), time.time()))`);

    // ---- Réglages : clés + nouvelle règle de prix
    await page.goto(URL_SITE + "#reglages");
    await page.waitForSelector('[data-cle="ANTHROPIC_API_KEY"]');
    await page.fill('[data-cle="ANTHROPIC_API_KEY"]', "sk-ant-test");
    await page.fill('[data-cle="SCALENCY_API_KEY"]', "scal_live_test");
    await page.fill('[data-cle="SUPABASE_URL"]', `http://127.0.0.1:${FAUX}`);
    await page.fill('[data-cle="SUPABASE_KEY"]', "sb_secret_test");
    await page.click("#sauver");
    await jusqua(async () => (await page.textContent("#r")).includes("✔ remplie"), "clés enregistrées");
    const regl = (await apiGet("/api/reglages")).reglages;
    if (regl.prix_coef !== "3" || regl.prix_remise_max !== "20" || regl.prix_offre_likes !== "5" || regl.prix_offre_likes_plancher !== "10") throw new Error("règle de prix : " + JSON.stringify(regl));
    ok("Clés enregistrées ; règle de prix : x3 après négociation (remise max 20 %, offre aux likes -5 €)");
    await page.click('[data-test="scalency"]');
    await jusqua(async () => /^✔/.test(await page.textContent("#toast")), "test Scalency");
    ok("Test Scalency OK (comptes lus)");

    // ---- Comptes : état réel
    const cs = (await apiGet("/api/comptes")).comptes;
    // Comptes bannis ou non reliés : plus montrés nulle part (demande d'Ethan du 2026-12-20)
    if (cs.find(c => c.id === "vt-9" || c.id === "x-3")) throw new Error("compte banni ou non relié encore listé");
    if (!cs.find(c => c.id === "vt-1").publiable) throw new Error("compte OK non publiable");
    await page.goto(URL_SITE + "#comptes");
    await page.waitForSelector("#c-vt-1");
    if (await page.$("#c-vt-9")) throw new Error("le compte banni a une carte d'identité");
    const png = path.join(SORTIE, "_image.png");
    await page.screenshot({ path: png, clip: { x: 0, y: 0, width: 300, height: 400 } });
    await attendre(500);
    for (const q of ["scene", "objet"]) {
      const [fc] = await Promise.all([page.waitForEvent("filechooser"), page.click(`#c-vt-1 .depot[data-quoi="${q}"]`)]);
      await fc.setFiles(png);
      await jusqua(async () => (await page.$(`#c-vt-1 .depot.rempli[data-quoi="${q}"] img`)), "fond " + q);
    }
    if (await page.$('[data-gen]')) throw new Error("le bouton « Prompt pour Gemini » des fonds devrait avoir disparu (4.11 : tout par l'API)");
    if (!(await page.$('#c-vt-2 [data-api="objet"]'))) throw new Error("bouton « Créer par l'API » du fond absent");
    await page.screenshot({ path: path.join(SORTIE, "2-comptes.png"), fullPage: true });
    ok("Comptes : banni exclu ; fonds vêtement + objet déposés ; fond créé par l'API (plus de prompt à copier)");

    // ---- Nouvelle annonce
    await page.goto(URL_SITE + "#ajouter");
    await page.waitForSelector(".cc");
    if (!(await page.isVisible('.cc[value="vt-1"]')) || await page.locator(".cc:checked").count()) throw new Error("les comptes doivent être visibles et non cochés");
    if (!(await page.$(".compte-case .jr-barre"))) throw new Error("barre d'avancement du compte absente");
    if (await page.$('.cc[value="vt-9"]')) throw new Error("le compte banni est proposé");
    await page.fill("#lien", `http://fr.shein.com:${FAUX}/SHEIN-LUNE-Robe-p-24616628.html?src=x`);
    await page.press("#lien", "Enter");
    await page.waitForSelector('.lien-prep [data-variante="M"]', { timeout: 60000 });
    if ((await page.textContent("#nbLiens")).trim() !== "1") throw new Error("le lien collé + Entrée n'est pas compté");
    const txtVar = await page.textContent(".lien-prep .variantes");
    if (!/12,40/.test(txtVar) || !/3,20/.test(txtVar)) throw new Error("prix des variantes non lus : " + txtVar);
    ok("Lien collé + Entrée : la fiche est lue tout de suite et ses variantes (avec leur prix) s'affichent dans la liste");
    await page.click('[data-type="vetement"]');
    await page.click('.cc[value="vt-1"]');
    await page.click('.cc[value="vt-2"]');
    // Choix à la main (le choix automatique, coché d'office, est vérifié dans test_recherche.js)
    if (!(await page.isChecked("#toutSeul"))) throw new Error("le choix automatique doit être coché d'office");
    await page.uncheck("#toutSeul");
    await page.click("#go");
    await page.waitForSelector("#res .erreur");
    if (!/variante/.test(await page.textContent("#res"))) throw new Error("Lancer sans variante choisie n'est pas bloqué");
    if ((await apiGet("/api/annonces")).annonces.length) throw new Error("annonces créées sans variante");
    await page.click('.lien-prep [data-variante="M"]');
    await page.screenshot({ path: path.join(SORTIE, "3-ajouter.png"), fullPage: true });
    await page.reload();
    await page.waitForSelector('.lien-prep [data-variante="M"].actif');
    // Photos du site : les 4 de la fiche sont proposées, on en choisit 2 (dont une que le tri automatique aurait écartée)
    if (await page.locator(".lien-prep [data-photo]").count() !== 4) throw new Error("toutes les photos de la fiche ne sont pas proposées");
    await page.locator(".lien-prep [data-photo]").nth(1).click();
    await page.locator(".lien-prep [data-photo]").nth(2).click();
    if (await page.locator(".lien-prep .photo-choix.actif").count() !== 2) throw new Error("photos non sélectionnées");
    await page.screenshot({ path: path.join(SORTIE, "3-photos-choisies.png"), fullPage: true });
    await page.reload();
    await page.waitForSelector(".lien-prep .photo-choix.actif");
    ok("Toutes les photos de la fiche s'affichent ; celles choisies restent après un rechargement");
    ok("Pas de « Lancer » sans variante choisie ; la liste et le choix restent après un rechargement de la page");
    await page.waitForSelector(".cc");
    await page.click("#go");
    await page.waitForSelector("#res .erreur");
    if (!/au moins un compte/.test(await page.textContent("#res"))) throw new Error("Lancer sans compte coché n'est pas bloqué");
    await page.click('[data-type="vetement"]');
    await page.click('.cc[value="vt-1"]');
    await page.click('.cc[value="vt-2"]');
    await page.click("#go");
    await page.waitForURL(/#articles/);
    const creees = await jusqua(async () => { const r = await apiGet("/api/annonces"); return r.annonces.length === 2 && r.annonces.every(a => a.statut === "a_photographier") ? r.annonces : null; }, "rédaction sur la variante choisie");
    const a1 = creees.find(a => a.compte_id === "vt-1"), a2 = creees.find(a => a.compte_id === "vt-2");
    const d1 = await apiGet("/api/annonces/" + a1.id);
    // 12,40 x 2,5 + 5 = 36 → 34,90 (arrondi « psychologique » en 4,90 / 9,90 à 2 € près)
    if (d1.prix_achat !== 12.4 || Math.abs(d1.prix - 46.9) > 0.01) throw new Error("prix variante M : " + d1.prix_achat + " → " + d1.prix);
    if (d1.taille !== "M" || !/taille M/.test(d1.titre) || !/VARIANTE VENDUE : « M »/.test(d1.prompt_face)) throw new Error("variante M non appliquée : " + d1.titre);
    if (d1.photos_choisies.length !== 2 || JSON.stringify(d1.images_article) !== JSON.stringify(d1.photos_choisies) || !/guide02/.test(d1.images_article.join()) || !/choisies une par une/.test(d1.prompt_face)) throw new Error("photos choisies non suivies : " + JSON.stringify(d1.images_article));
    if (d1.catalog_id !== 1065) throw new Error("catégorie (2e passage) non appliquée : " + d1.catalog_id);
    ok("Lancer : annonces rédigées sur la variante M choisie : prix d'achat 12,40 € → objectif 37,20 € → 46,50 € (÷ 0,80) → 46,90 €, taille M dans le titre, prompts sur la variante, catégorie vérifiée par un 2e passage");
    await page.goto(URL_SITE + "#article/" + a1.id);
    await page.waitForSelector('[data-variante="S"]');
    await page.click('[data-variante="S"]');
    await attendre(500);
    if ((await apiGet("/api/annonces/" + a1.id)).variante !== "M") throw new Error("la variante change avant d'être validée");
    await page.click("#choixOk");
    const d1b = await jusqua(async () => { const d = await apiGet("/api/annonces/" + a1.id); return d.variante === "S" && d.taille === "S" ? d : null; }, "variante S");
    // 3,20 < 5 € → x3 + 5 = 14,60 → 14,90
    if (Math.abs(d1b.prix - 12.9) > 0.01) throw new Error("prix variante S : " + d1b.prix);
    ok("Changer pour la variante S (3,20 €) change vraiment le prix : objectif 9,60 € → 12 € → 12,90 €, et la taille du titre");
    const d2 = await apiGet("/api/annonces/" + a2.id);
    if (d2.titre === d1b.titre || d2.description === d1b.description || d2.prompt_face === d1b.prompt_face) throw new Error("annonces identiques entre comptes");
    ok("2 comptes = 2 annonces différentes (titre, description et consignes photo)");
    if (!d1b.scene || d2.fond_manquant !== "scene") throw new Error("fonds par compte : " + d1b.scene + " / " + d2.fond_manquant);
    ok("Le compte 1 utilise sa scène ; le compte 2 (sans fond) est signalé « fond manquant »");

    // ---- Type changé à la main : bijou
    await post("api/produits/" + a1.produit_id + "/type", { type: "objet" });
    const dObj = await apiGet("/api/annonces/" + a1.id);
    if (dObj.type !== "objet" || !/objet/.test(dObj.fond) || dObj.style_photo !== "objet") throw new Error("type objet : " + JSON.stringify([dObj.type, dObj.fond, dObj.style_photo]));
    await post("api/produits/" + a1.produit_id + "/type", { type: "vetement" });
    ok("Changer le type (vêtement → objet) bascule sur le décor « objets » du compte ; retour en vêtement");

    // ---- Photos manuelles puis publication manuelle
    await page.goto(URL_SITE + "#article/" + a1.id);
    await page.waitForSelector('.depot[data-vue="face"]');
    await page.screenshot({ path: path.join(SORTIE, "5-article.png"), fullPage: true });
    for (const v of ["face", "dos"]) {
      const [fc] = await Promise.all([page.waitForEvent("filechooser"), page.click(`.depot[data-vue="${v}"]`)]);
      await fc.setFiles(png);
      await attendre(600);
    }
    await jusqua(async () => (await apiGet("/api/annonces/" + a1.id)).statut === "prete", "prête");
    ok("Mode manuel : 2 photos déposées → « Prête à publier » (pas de publication automatique)");
    await page.goto(URL_SITE + "#article/" + a1.id);
    // Vérification avant publication (onglet « Ma journée ») : « C'est bon » sur la fiche de l'annonce
    await page.waitForSelector("#verifOk");
    if (!(await apiGet("/api/annonces/" + a1.id)).attend_verif) throw new Error("annonce pas en attente de vérification");
    await page.click("#verifOk");
    await jusqua(async () => (await apiGet("/api/annonces/" + a1.id)).verif === "ok", "vérifiée");
    ok("Annonce pas encore vérifiée : bouton « C'est bon » sur sa fiche");
    await page.goto(URL_SITE + "#article/" + a1.id);
    await page.waitForSelector("#publier");
    await page.click("#publier");
    await jusqua(async () => (await apiGet("/api/annonces/" + a1.id)).statut === "en_file", "en file");
    ok("Bouton « Publier » : l'annonce part en file Scalency");

    // ---- Compte banni : annonce coincée en file → libérée
    const j = await post("api/importer", { liens: `http://fr.shein.com:${FAUX}/Autre-robe-p-11112222.html`, comptes: ["vt-9"] }).catch(e => ({ erreur: String(e) }));
    if (!j.erreur || !/bloqu/.test(j.erreur)) throw new Error("import sur compte banni accepté : " + JSON.stringify(j));
    ok("Impossible de créer une annonce sur un compte banni");
    await page.evaluate(async (id) => {
      // simulation : une ancienne annonce « en file » sur le compte banni (comme celles d'Ethan)
      await fetch("/api/annonces/" + id + "/compte", { method: "POST", headers: { "X-Vinted-Auto": "1", "Content-Type": "application/json" }, body: "{}" });
    }, a2.id);
    const py = require("child_process").spawnSync(PY, ["-c", `import sqlite3;c=sqlite3.connect(r"${path.join(DONNEES, "base.sqlite")}");c.execute("UPDATE annonces SET compte_id='vt-9', statut='en_file', job_id=4242 WHERE id=${a2.id}");c.commit()`]);
    if (py.status !== 0) throw new Error(String(py.stderr));
    await post("api/comptes/synchroniser");
    const dB = await apiGet("/api/annonces/" + a2.id);
    if (dB.statut !== "bloquee" || !/bloqué/.test(dB.erreur)) throw new Error("annonce en file sur compte banni non libérée : " + dB.statut);
    ok("Une annonce « en file Scalency » sur un compte banni passe en « Compte indisponible » (retirée de la file)");
    const liste = (await apiGet("/api/annonces")).annonces;
    if (liste.find(x => x.id === a2.id)) throw new Error("l'annonce du compte banni est encore dans Articles");
    if ((await apiGet("/api/etat")).compteurs.bloquee) throw new Error("compteur des annonces du compte banni");
    ok("Elle disparaît des Articles et des compteurs (rien des comptes bannis n'est montré)");

    // ---- Tableau de bord, langue, thème
    await page.goto(URL_SITE + "#accueil");
    await page.waitForSelector(".kpi");
    await page.screenshot({ path: path.join(SORTIE, "7-tableau-de-bord.png"), fullPage: true });
    await page.click("#theme");
    await attendre(200);
    await page.screenshot({ path: path.join(SORTIE, "8-tableau-sombre.png"), fullPage: true });
    if ((await page.getAttribute("html", "data-theme")) !== "dark") throw new Error("mode sombre");
    await page.click("#langue");
    await page.waitForSelector("text=Dashboard");
    await page.goto(URL_SITE + "#article/" + a1.id);
    await page.waitForSelector("#titre");
    const titreEn = await page.inputValue("#titre");
    const pageEn = await page.textContent("#page");
    if (titreEn !== d1b.titre || !/Product bought/.test(pageEn) || /Produit acheté/.test(pageEn)) throw new Error("anglais : " + titreEn);
    await page.screenshot({ path: path.join(SORTIE, "9-article-anglais-sombre.png"), fullPage: true });
    ok("Mode sombre ; anglais : toute l'interface en anglais, mais le titre Vinted reste en français");
    await page.click("#langue");

    // ---- Échec de rédaction (clé Claude refusée) : relancer depuis la fiche, puis tous d'un coup
    const enEchec = `c.execute("UPDATE annonces SET statut='echec', titre_base='', titre='', erreur='Rédaction : Claude refuse la clé Anthropic : vérifie-la dans Réglages.' WHERE id=${a1.id}")`;
    sql(enEchec);
    await post("api/reglages", { cles: { ANTHROPIC_API_KEY: "sk-ant-refusee" } });
    await page.goto(URL_SITE + "#article/" + a1.id);
    await page.reload();
    await page.click("#relancer");
    await jusqua(async () => /refuse la clé/.test(await page.textContent("#toast")), "clé refusée annoncée");
    if ((await apiGet("/api/annonces/" + a1.id)).statut !== "echec") throw new Error("relancée avec une clé refusée");
    await post("api/reglages", { cles: { ANTHROPIC_API_KEY: "sk-ant-test" } });
    await jusqua(async () => { await page.click("#relancer", { timeout: 2000 }); return true; }, "bouton Relancer de la fiche");
    await jusqua(async () => { const d = await apiGet("/api/annonces/" + a1.id); return d.statut === "prete" && d.titre_base; }, "relancée depuis la fiche");
    ok("Fiche en échec : « Relancer » prévient si la clé Claude est refusée, sinon l'annonce est rédigée");
    sql(enEchec);
    await page.goto(URL_SITE + "#articles?statut=echec");
    await page.reload();
    await page.waitForSelector(".produit .b-echec");
    await page.screenshot({ path: path.join(SORTIE, "10-relancer.png") });
    await page.click("#relancer");
    await jusqua(async () => { const d = await apiGet("/api/annonces/" + a1.id); return d.statut === "prete" && d.titre_base; }, "relancée depuis la liste");
    ok("Articles : « Relancer les échecs » relance tout d'un coup");
    sql(`c.execute("UPDATE annonces SET statut='echec', erreur='À vérifier sur Vinted : compte pas relu' WHERE id=${a1.id}")`);
    await page.goto(URL_SITE + "#article/" + a1.id);
    await page.reload();
    await page.waitForSelector("#relancer");
    if (!/pas sur Vinted/.test(await page.textContent("#forcer"))) throw new Error("bouton « Elle n'est pas sur Vinted » absent");
    await page.screenshot({ path: path.join(SORTIE, "11-captcha.png") });
    ok("Annonce bloquée par un captcha, compte pas relu : « Relancer » et « Elle n'est pas sur Vinted : la renvoyer »");
    sql(`c.execute("UPDATE annonces SET statut='en_file' WHERE id=${a1.id}")`);

    // ---- Suppression d'un produit
    const avant = (await apiGet("/api/annonces")).annonces.length;
    const rs = await fetch(URL_SITE + "api/produits/" + a1.produit_id + "/supprimer", { method: "POST", headers: { "X-Vinted-Auto": "1" } });
    if (!rs.ok) throw new Error("suppression : " + rs.status + " " + (await rs.text()).slice(0, 200));
    const apres = (await apiGet("/api/annonces")).annonces.length;
    // (l'annonce déplacée sur le compte banni est cachée : une seule des 2 annonces du produit est visible)
    if (apres !== avant - 1) throw new Error("suppression produit : " + avant + " → " + apres);
    ok("Supprimer un produit retire toutes ses annonces (celle en file est retirée de la file)");

    await jusqua(() => sql(`print(c.execute("SELECT cat_id FROM categories_shein WHERE goods_id = '55500123'").fetchone())`).includes("1727"), "catégorie du best-seller lue par l'extension", 100000);
    if (!sql(`print(c.execute("SELECT cat_id FROM categories_shein WHERE goods_id = '24616628'").fetchone())`).includes("1727")) throw new Error("catégorie de l'article ajouté non retenue");
    await page.goto(URL_SITE + "#bestsellers");
    await page.click("[data-ouvrir]");
    if (await page.getAttribute(".bs-detail a[data-niche]", "href") !== "https://fr.shein.com/categorie-c-1727.html") throw new Error("bouton « même catégorie »");
    ok("Best-seller : l'extension lit sa catégorie en arrière-plan, le bouton ouvre la catégorie Shein exacte");

    const r403 = await fetch(URL_SITE + "api/importer", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    if (r403.status !== 403) throw new Error("protection : " + r403.status);
    ok("Une autre page web ne peut rien déclencher sur le site (protection)");
    if (erreursJs.length) throw new Error("Erreurs JavaScript : " + erreursJs.join(" | "));
    ok("Aucune erreur JavaScript dans les pages");
    await ctx.close();
    console.log("\n  TOUT EST OK\n");
    fin(0);
  } catch (e) {
    console.error("\n  ÉCHEC :", e.message, "\n", process.env.E2E_PILE ? e.stack : "");
    fin(1);
  }
})();
