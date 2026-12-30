// Recherche de produits par la vraie extension, sur un faux Shein et un faux Temu (pages relevées le 2026-12-30), jusqu'à « Vérification ».
// Lancement : node tests/test_recherche.js   (variable PY = Python avec les dépendances du site, et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8779, SITE = 8825, BOUT = 8455;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-rech-"));
const DONNEES = path.join(TMP, "donnees"), SORTIE = path.join(RACINE, "tests", "_sortie");
fs.mkdirSync(SORTIE, { recursive: true });
let n = 0;
const ok = m => console.log(`  ✔ ${++n}. ${m}`);
const attendre = ms => new Promise(r => setTimeout(r, ms));
async function jusqua(fn, msg, max = 60000) {
  const t0 = Date.now();
  while (Date.now() - t0 < max) { try { const v = await fn(); if (v) return v; } catch (e) { /* on réessaie */ } await attendre(400); }
  throw new Error("Délai dépassé : " + msg);
}
const exiger = (v, m) => { if (!v) throw new Error(m); };

// ---- fausses boutiques
const SHEIN = { 5001: ["Griffoir chat en sisal", "7.90", "4.85", 1001], 5002: ["Griffoir mal noté", "7.90", "4.30", 1001], 5003: ["Griffoir hors sujet tapis", "7.90", "4.90", 800] };
const TEMU = { 6010001: ["Coussin chat moelleux trompeur", 899, 4.8, "5.2K+", "2 140"], 6010002: ["Coussin peu vendu", 899, 4.8, "53", "104"], 6010003: ["Coussin sans photo client", 990, 4.7, "12K+", "900"] };
const visites = [], clicsHumain = [];
let puzzle = true;
const brutShein = id => ({ modules: { productInfo: { goods_id: id, goods_sn: "sh" + id, goods_name: SHEIN[id][0], currentSkcImgInfo: { skcImages: ["//img.ltwebstatic.com/reel/site" + id + ".jpg"], skuImages: { G: "//img.ltwebstatic.com/reel/gris.jpg", B: "//img.ltwebstatic.com/reel/beige.jpg" } } },
  saleAttr: { multiLevelSaleAttribute: { sku_list: ["Gris", "Beige"].map((v, i) => ({ sku_code: "GB"[i], stock: "9", sku_sale_attr: [{ attr_value_id: String(i), attr_value_name: v }], mall_price: [{ salePrice: { amount: "7.90" } }] })) } } } });
const avisShein = l => l.map(a => `<div class="j-expose__common-reviews__list-item-con"><div>g***d <span>29 Sep,2026</span></div><div><span>Taille: ${a[0]}</span><span>Taille: ${a[0]}</span></div><p>COMMENTAIRE SECRET</p>${a[1].map(x => `<img class="j-review-img" src="//img.shein.com/reel/${x}_thumbnail_x460.webp">`).join("")}</div>`).join("");
const photo = "<svg xmlns='http://www.w3.org/2000/svg' width='900' height='1200'><rect width='100%' height='100%' fill='COUL'/><circle cx='450' cy='600' r='260' fill='#fff8'/></svg>";
function boutique(req, res) {
  const hote = req.headers.host, u = new URL(req.url, "https://" + hote);
  const rep = h => { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(h); };
  if (/^(img|rewimg)/.test(hote)) {
    if (/avis.*\.jpg$/.test(u.pathname) && hote === "img.shein.com") { res.statusCode = 404; return res.end(); }
    res.setHeader("Content-Type", "image/svg+xml");
    return res.end(photo.replace("COUL", { b: "#c9a878", g: "#8d949c", s: "#7a8f5a" }[/avis(b|g)/.test(u.pathname) ? RegExp.$1 : "s"]));
  }
  visites.push(hote + u.pathname);
  if (u.pathname === "/humain") { clicsHumain.push(1); puzzle = false; return rep("ok"); }
  let m;
  if (hote === "fr.shein.com") {
    if (u.pathname.startsWith("/pdsearch/")) {
      if (puzzle) return rep(`<html><head><title>SHEIN</title></head><body>Veuillez cliquer afin de vérifier que vous êtes humain <label id="h">Je suis humain</label><script>h.onclick = () => fetch('/humain').then(() => location.reload())</script></body></html>`);
      const l = Object.keys(SHEIN).map(i => ({ goods_id: i, goods_name: SHEIN[i][0], goods_img: "//img.ltwebstatic.com/reel/v" + i + "_thumbnail_405x552.jpg", salePrice: { amount: SHEIN[i][1] }, comment_rank_average: SHEIN[i][2], comment_num: SHEIN[i][3], comment_num_show: "1000+", detail_url: "/Griffoir-p-" + i + ".html?src=x", is_on_sale: "1" }));
      return rep(`<html><head><title>Recherche | SHEIN</title></head><body>Résultats<script>var gbRawData = ${JSON.stringify({ results: { bffProductsInfo: { products: l } } })}</script></body></html>`);
    }
    if (/-review-/.test(u.pathname)) return rep(`<html><head><title>SHEIN</title></head><body><button class="j-expose__review-image-tab-target">Photo</button>${avisShein([["Gris", ["avisg1"]], ["Beige", ["avisb1", "avisb2"]], ["Beige", ["avisb3", "avisb4flou"]]])}</body></html>`);
    if ((m = /-p-(\d+)/.exec(u.pathname))) return rep(`<html><head><title>Griffoir</title><script type="application/ld+json">{"@type":"Product","aggregateRating":{"@type":"AggregateRating","ratingValue":"4.85","reviewCount":"1000"}}</script></head><body><h1>Griffoir</h1><div style="height:1200px"></div><div class="common-reviews__viewall" onclick="location.href='/x-review-${m[1]}.html'">Voir plus</div><script>var gbRawData = ${JSON.stringify(brutShein(m[1]))}</script></body></html>`);
  }
  if (hote === "www.temu.com") {
    if (/search_result/.test(u.pathname)) {
      const l = Object.keys(TEMU).map(i => ({ data: { goodsId: +i, title: TEMU[i][0], thumbUrl: "https://img.kwcdn.com/product/reel/v" + i + ".jpg", salesNum: TEMU[i][3], priceInfo: { price: TEMU[i][1] }, comment: { goodsScore: TEMU[i][2], commentNumTips: TEMU[i][4] }, seoLinkUrl: "/fr/coussin-g-" + i + ".html?x=1" } }));
      return rep(`<html><head><title>Recherche - Temu</title></head><body>Résultats<script>window.rawData = ${JSON.stringify({ store: { goodsList: l } })}</script></body></html>`);
    }
    if ((m = /-g-(\d+)\.html/.exec(u.pathname))) {
      const i = m[1], avec = i === "6010001";
      const store = { goods: { goodsId: i, goodsName: TEMU[i][0], gallery: [{ url: "https://img.kwcdn.com/product/reel/site" + i + ".jpg" }], isOnsale: 1, soldQuantity: 5200, minOnSalePriceStr: "8,99 €" }, sku: [{ skuId: 1, specs: [{ specKey: "Couleur", specValue: "Gris", specValueId: 1 }], salePrice: 899, stockQuantity: 9, thumbUrl: "https://img.kwcdn.com/product/reel/gris.jpg" }],
        review: { reviewData: { goodsScore: 4.8, reviewNum: 2140, reviewInfoList: avec ? [1, 2, 3].map(k => ({ specs: [{ spec_value: "Gris" }], list: ["https://rewimg-eu.kwcdn.com/review-image/reel/avisg" + k + ".jpg"] })) : [] } } };
      return rep(`<html><head><title>Coussin - Temu</title></head><body><h1>Coussin</h1><div style="height:900px"></div><script>window.rawData = ${JSON.stringify({ store })}</script></body></html>`);
    }
  }
  res.statusCode = 404; res.end();
}

(async () => {
  const procs = []; let code = 1, ctx, p;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=fr.shein.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const srv = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, boutique).listen(BOUT);
    procs.push({ kill: () => srv.close() }, spawn(PY, [path.join(RACINE, "tests", "faux_services.py"), String(FAUX)], { stdio: "inherit" }));
    const B = `http://127.0.0.1:${FAUX}`;
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP, VINTED_AUTO_IMAGES_SHEIN: B + "/images", ANTHROPIC_API_KEY: "sk-ant-test", ANTHROPIC_AUTH_TOKEN: "", ANTHROPIC_BASE_URL: B,
      SCALENCY_API_KEY: "scal_live_test", SCALENCY_BASE_URL: B + "/api/pub/public_api/v1", HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "inherit" }));
    const url = `http://localhost:${SITE}/`, lire = async c => (await fetch(url + c)).json();
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(DONNEES, "extension-chrome");
    // Mêmes gestes que la vraie extension, sans ses longues pauses entre deux pages
    const fond = path.join(ext, "background.js"), lent = "pause(6000 + Math.random() * 6000)", texte = fs.readFileSync(fond, "utf8");
    exiger(texte.includes(lent), "pauses de l'extension introuvables");
    fs.writeFileSync(fond, texte.split(lent).join("pause(300)"));
    const hotes = ["fr.shein.com", "img.shein.com", "img.ltwebstatic.com", "www.temu.com", "img.kwcdn.com", "rewimg-eu.kwcdn.com"].map(h => `MAP ${h}:443 127.0.0.1:${BOUT}`).join(",");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2,
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=${hotes}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    p = await ctx.newPage(); const erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url + "#recherche");
    await p.waitForSelector("#re_go");
    await jusqua(() => p.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée");
    await p.fill("#re_demande", "accessoires pour chat");
    await p.click('[data-ticket="mid"]');
    exiger(await p.inputValue("#re_prix_min") === "6" && /18,00.*45,00/.test(await p.textContent("#re_vente")), "ticket : " + await p.textContent("#re_vente"));
    await p.screenshot({ path: path.join(SORTIE, "recherche-formulaire.png"), fullPage: true });
    await p.click("#re_go");
    const onglet = await jusqua(() => ctx.pages().find(x => x.url().includes("pdsearch")), "page de résultats Shein", 90000);
    await jusqua(async () => (await lire("api/recherche/1")).attend_ethan, "puzzle signalé", 90000);
    await attendre(5000);
    exiger(!clicsHumain.length, "l'extension a touché à la vérification");
    ok("Recherche lancée ; vérification Shein : le site prévient, l'extension attend et n'y touche pas");
    await onglet.click("#h");             // Ethan
    const r = await jusqua(async () => { const x = await lire("api/recherche/1"); return x.etat === "finie" && x; }, "recherche finie", 300000);
    exiger(r.articles.map(x => x.boutique + x.image.match(/v(\d+)/)[1]).sort().join() === "shein5001,temu6010001", JSON.stringify(r.articles));
    exiger(r.ecartes.map(x => x.raison).sort().join("|") === "aucune photo de client|ne correspond pas à ta demande, ou déjà présent dans la liste", JSON.stringify(r.ecartes));
    ok("Sélection : bien notés, très vendus, avec de vraies photos de clients ; le reste écarté avec sa raison");
    const sh = r.articles.find(x => x.boutique === "shein");
    exiger(sh.variante === "Beige" && sh.photos.length === 3 && sh.nb_avis === 1001, JSON.stringify(sh));
    exiger(!/SECRET|g\*\*\*d/.test(JSON.stringify(r)), "nom ou commentaire d'un client envoyé");
    exiger(!visites.some(v => /5002|5003|6010002/.test(v)), "fiche ouverte pour rien : " + visites);
    await jusqua(() => !ctx.pages().some(x => /shein|temu/.test(x.url())), "onglets refermés");
    ok("Variante la mieux photographiée conseillée ; aucune fiche ouverte pour rien ; onglets refermés");
    await p.bringToFront();
    await p.waitForSelector("[data-re-choix]");
    const avant = visites.length;
    for (let k = 0; k < 2; k++) await p.locator("[data-re-choix]").nth(k).click();
    await p.waitForSelector('.cc[value="vt-1"]', { state: "attached" });
    await p.click('.cc[value="vt-1"]');
    await p.click('#reLancer [data-type="objet"]');
    exiger(await p.isChecked('.cc[value="vt-1"]'), "compte décoché en changeant de type");
    await p.screenshot({ path: path.join(SORTIE, "recherche-selection.png"), fullPage: true });
    await p.click("#re_ok");
    const pretes = await jusqua(async () => { const l = (await lire("api/annonces")).annonces; const d = await Promise.all(l.map(x => lire("api/annonces/" + x.id))); return d.length === 2 && d.every(x => x.prompt_face) && d; }, "annonces rédigées");
    exiger(visites.length === avant, "Shein ou Temu rouvert après le choix");
    ok("Deux articles choisis : annonces rédigées sans rouvrir Shein ni Temu");
    const vrai = pretes.find(x => /Griffoir/.test(x.fiche.titre)), faux = pretes.find(x => /trompeur/.test(x.fiche.titre));
    exiger(vrai.verdict.fidele === true && vrai.images_article.some(x => /avisb/.test(x)) && vrai.images_article.some(x => /beige/.test(x)) && vrai.variante === "Beige", JSON.stringify([vrai.verdict, vrai.images_article]));
    exiger(faux.verdict.fidele === false && faux.images_article.length === 3 && faux.images_article.every(x => /review-image/.test(x)), JSON.stringify([faux.verdict, faux.images_article]));
    exiger(!JSON.stringify(pretes.map(x => x.photos_en_ligne)).includes("avis"), "photo d'un client publiée");
    ok("Annonce fidèle : mélange avis et annonce. Annonce trompeuse : photos des clients seulement");
    // Photos créées posées à la main (pas d'API d'images ici), puis Vérification
    const jpg = Buffer.from(await (await fetch(B + "/images/reel/faite.jpg")).arrayBuffer());
    for (const a of pretes) for (const v of ["face", "dos"]) {
      const x = await fetch(url + "api/annonces/" + a.id + "/photo/" + v, { method: "POST", headers: { "Content-Type": "image/jpeg", "X-Vinted-Auto": "1" }, body: jpg });
      exiger(x.ok, "photo posée : " + await x.text());
    }
    await p.goto(url + "#verification");
    await p.waitForSelector(".vf-ref");
    const voir = async () => ({ v: await p.textContent(".verdict"), n: await p.locator(".vf-ref").count(), c: await p.locator(".vf-ref figcaption.client").count() });
    const vus = [await voir()];
    await p.screenshot({ path: path.join(SORTIE, "recherche-verification-1.png"), fullPage: true });
    await p.click('[data-vf="passer"]'); await attendre(1500); vus.push(await voir());
    await p.screenshot({ path: path.join(SORTIE, "recherche-verification-2.png"), fullPage: true });
    exiger(vus.some(x => /plastique/.test(x.v) && x.n === 3 && x.c === 3) && vus.some(x => /montrent bien/.test(x.v) && x.c < x.n), JSON.stringify(vus));
    ok("Vérification : les photos de référence, leur origine et le résultat de la comparaison sont affichés");
    // Lien collé
    await p.goto(url + "#ajouter");
    await p.fill("#lien", "https://fr.shein.com/Griffoir-p-5002.html"); await p.press("#lien", "Enter");
    SHEIN[5002][0] = "Griffoir que je veux";
    await p.waitForSelector(".lien-prep .variantes", { timeout: 60000 });
    exiger(await p.isChecked("#toutSeul"), "choix automatique pas coché d'office");
    // Il choisit la variante : aucune photo ne lui est demandée
    await p.click('.lien-prep [data-variante="Gris"]');
    await p.waitForSelector('.lien-prep [data-variante="Gris"].actif');
    exiger(/tu n'as rien à choisir/.test(await p.textContent(".photos-auto")) && !(await p.locator(".lien-prep [data-photo]").first().isVisible()), "des photos sont encore demandées");
    await p.waitForSelector('.cc[value="vt-2"]', { state: "attached" });
    await p.click('.cc[value="vt-2"]');
    await p.screenshot({ path: path.join(SORTIE, "recherche-lien-colle.png"), fullPage: true });
    await p.click("#go");
    await p.waitForURL(/#articles/);
    const c = await jusqua(async () => { const l = (await lire("api/annonces")).annonces.find(x => x.compte_id === "vt-2"); const d = await lire("api/annonces/" + l.id); return d.prompt_face && d; }, "lien collé rédigé", 120000);
    exiger(c.variante === "Gris" && c.verdict && c.images_article.some(x => /avisg/.test(x)) && !c.images_article.some(x => /avisb|beige/.test(x)), JSON.stringify([c.variante, c.verdict, c.images_article]));
    ok("Lien collé, variante choisie par Ethan : avis lus et photos de cette variante choisies tout seul, sans rien demander");
    if (erreurs.length) throw new Error("Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message); if (p) { await p.screenshot({ path: path.join(SORTIE, "recherche-echec.png"), fullPage: true }).catch(() => {}); console.error((await fetch(`http://localhost:${SITE}/api/recherche/1`).then(r => r.text()).catch(() => "")).slice(0, 2500)); } }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
