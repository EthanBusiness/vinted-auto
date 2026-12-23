// Remplissage du panier Shein par la vraie extension, avec un faux Shein (fiche, bouton et panier relevés le 2026-12-22).
// Lancement : node tests/test_panier.js   (variable PY = Python avec « anthropic », et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https"), http = require("http");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8768, SITE = 8814, SHEIN = 8444;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-panier-"));
const DONNEES = path.join(TMP, "donnees"), SORTIE = path.join(RACINE, "tests", "_sortie");
fs.mkdirSync(SORTIE, { recursive: true });
let n = 0;
const ok = m => console.log(`  ✔ ${++n}. ${m}`);
async function jusqua(fn, msg, max = 40000) {
  const t0 = Date.now();
  while (Date.now() - t0 < max) { try { const v = await fn(); if (v) return v; } catch (e) { /* on réessaie */ } await new Promise(r => setTimeout(r, 300)); }
  throw new Error("Délai dépassé : " + msg);
}
const exiger = (v, m) => { if (!v) throw new Error(m); };

// ---- faux Scalency : seulement les ventes
const iso = j => new Date(Date.now() - j * 86400000).toISOString().slice(0, 19) + "Z";
const V = (id, titre, sku, lien, prix) => ({ id, order_date: iso(2), title: titre, account: "compte_un", subtotal: prix.toFixed(2), currency: "EUR", state: "to_order", normalized_status: "label_sent",
  items: [{ id, sku, title: titre, selling_price: prix.toFixed(2), supplier_link: lien, vinted_id: null }] });
const VENTES = [V("a1", "Duo de bougeoirs dorés", null, "https://fr.shein.com/b-p-100001.html", 29.9), V("a2", "Duo de bougeoirs dorés vintage", null, "https://fr.shein.com/b-p-100001.html", 27.9),
  V("a3", "Broche tête de loup", null, "https://us.shein.com/l-p-100002.html", 9.9), V("a4", "Nappe en satin", null, "https://fr.shein.com/n-p-100003.html", 24.9),
  V("a5", "Rideau de four", null, "https://fr.shein.com/r-p-100004.html", 19.9), V("a6", "Boucles d'oreilles", "TEMU-601", "https://www.temu.com/fr/a-g-601099512345678.html", 12)];
const scalency = (req, res) => { res.setHeader("Content-Type", "application/json"); res.end(JSON.stringify(req.url.includes("/orders") ? { data: VENTES, has_more: false } : { data: [], has_more: false })); };

// ---- faux Shein
const FICHES = {
  100001: [["I1", "M", 20], ["I2", "L", 20], ["I3", "M+L", 20]], 100002: [["I4", "Taille Unique", 5]],
  100003: [["I5", "148*304cm", 0]], 100004: [["I6", "Taille Unique", 20]],
};
const panier = { I4: 0 }, demandes = []; let puzzle = true, paiement = 0;
const fiche = gid => {
  const vs = FICHES[gid], attr = (v, i) => [{ attr_id: "87", attr_value_id: String(i + 1), attr_name: "Taille", attr_value_name: v[1] }];
  const brut = { modules: { productInfo: { goods_id: gid, goods_sn: "sh" + gid, goods_name: "Article " + gid, currentSkcImgInfo: { skcImages: ["//img.ltwebstatic.com/x.jpg"] } },
    saleAttr: { multiLevelSaleAttribute: { sku_list: vs.map((v, i) => ({ sku_code: v[0], stock: String(v[2]), sku_sale_attr: attr(v, i), mall_price: [{ salePrice: { amount: (9 + i).toFixed(2) } }] })) } } } };
  return `<html><head><title>Article</title></head><body>${vs.map((v, i) => `<div class="product-intro__size-radio" data-attr_id="87" data-size-radio="${i + 1}" data-attr_value_name="${v[1]}" role="radio" aria-checked="${vs.length === 1}" aria-disabled="false">${v[1]}</div>`).join("")}
    <button class="bs-product-card__btn-add-cart" onclick="fetch('/bff-api/order/add_to_cart',{method:'POST',body:'MAUVAIS'})">AJOUTER AU PANIER</button><button id="ProductDetailAddBtn">AJOUTER AU PANIER</button>
    <script>var gbRawData = ${JSON.stringify(brut)};
    var R = [...document.querySelectorAll('.product-intro__size-radio')];
    R.forEach(r => r.onclick = () => setTimeout(() => R.forEach(x => x.setAttribute('aria-checked', String(x === r))), 200));
    document.querySelector('#ProductDetailAddBtn').onclick = () => { var c = R.findIndex(x => x.getAttribute('aria-checked') === 'true');
      if (c >= 0) fetch('/bff-api/order/add_to_cart', { method: 'POST', body: gbRawData.modules.saleAttr.multiLevelSaleAttribute.sku_list[c].sku_code }); };</script></body></html>`;
};
function shein(req, res) {
  const u = new URL(req.url, "https://fr.shein.com"), rep = h => { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(h); };
  if (/checkout|pay/.test(u.pathname)) { paiement++; return rep(""); }
  if (u.pathname === "/user/orders/list") return rep(`<script>var gbRawData = {"sum":0,"order_list":[]};</script>`);
  if (u.pathname === "/bff-api/order/add_to_cart") { let b = ""; req.on("data", d => b += d).on("end", () => { demandes.push(b); if (b !== "I6" || demandes.filter(x => x === "I6").length > 1) panier[b] = (panier[b] || 0) + 1; rep("{}"); }); return; }     // I6 : le 1er clic se perd
  if (u.pathname === "/cart") return rep(`<html><body>panier<script>if (window.hasOwnProperty('gbRawData')) {}
    var gbCartSsrData = ${JSON.stringify({ piege: "accolade } et \" dans un texte", originCartInfo: { mallCartInfo: { mallCarts: [{ shops: [{ contentData: [{ productLineInfoList: Object.keys(panier).filter(k => panier[k]).map(k => ({ itemSku: k, skuCode: "X" + k, quantity: String(panier[k]), isInvalid: "0" })) }] }] }] } } })};
    window.fini = 1;</script></body></html>`);
  const gid = (/-p-(\d+)\.html/.exec(u.pathname) || [])[1];
  if (gid === "100002" && puzzle) return rep("<html><head><title>captcha</title></head><body>puzzle</body></html>");
  return rep(FICHES[gid] ? fiche(gid) : "<html><body>introuvable</body></html>");
}

(async () => {
  const procs = []; let code = 1, ctx;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=fr.shein.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const srv = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, shein).listen(SHEIN), sc = http.createServer(scalency).listen(FAUX);
    procs.push({ kill: () => { srv.close(); sc.close(); } });
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP, SCALENCY_API_KEY: "scal_live_test",
      SCALENCY_BASE_URL: `http://127.0.0.1:${FAUX}/api/pub/public_api/v1`, HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "inherit" }));
    const url = `http://localhost:${SITE}/`, lire = async () => (await fetch(url + "api/panier")).json();
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(DONNEES, "extension-chrome");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1360, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP fr.shein.com:443 127.0.0.1:${SHEIN}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    const p = await ctx.newPage(), erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url);
    await jusqua(() => p.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée");
    await p.click('#menu a[href="#acheter"]');
    await p.waitForSelector("text=Mettre 5 article(s) au panier Shein", { timeout: 20000 });
    await p.waitForSelector("text=Ouvrir sur Temu");
    ok("L'onglet liste les 5 articles à acheter sur Shein ; l'article Temu est à part");

    await p.click("#acLancer");
    await p.waitForSelector("text=Shein demande une vérification", { timeout: 60000 });
    ok("Vérification Shein : le site prévient et l'extension attend");
    puzzle = false;
    const onglet = await jusqua(() => ctx.pages().find(x => x.url().includes("100002")), "onglet Shein");
    await onglet.reload();
    let r = await jusqua(async () => { const x = await lire(); return x.etat.finie_le && x; }, "panier rempli", 150000);
    exiger(!demandes.some(x => x === "MAUVAIS"), "un autre article de la page a été ajouté");
    exiger(panier.I4 === 1 && panier.I6 === 1 && !panier.I5 && !panier.I1 && !panier.I2 && !panier.I3, JSON.stringify(panier));
    ok("Article à version unique au panier (même quand le 1er clic se perd) ; variante inconnue et article épuisé : rien n'est ajouté");
    await jusqua(() => ctx.pages().some(x => x.url() === "https://fr.shein.com/cart"), "panier affiché");
    ok("À la fin, le panier Shein s'affiche");
    await p.bringToFront();
    await p.waitForSelector("text=Épuisé sur Shein");
    await jusqua(async () => await p.locator("select[data-variante]").count() === 2, "choix des variantes proposé");
    for (let i = 0; i < 2; i++) { await p.locator("select[data-variante]").first().selectOption("M+L"); await jusqua(async () => await p.locator("select[data-variante]").count() === 1 - i, "variante enregistrée"); }
    exiger((await lire()).acheter.some(g => g.variante === "M+L" && g.qte === 2), "groupe M+L");
    await p.screenshot({ path: path.join(SORTIE, "acheter.png"), fullPage: true });
    ok("Les variantes lues sur Shein sont proposées, Ethan choisit M+L pour les deux ventes");

    const avant = r.etat.finie_le;
    await p.click("#acLancer");
    r = await jusqua(async () => { const x = await lire(); return x.etat.finie_le > avant && x; }, "2e remplissage", 150000);
    exiger(panier.I3 === 2 && panier.I4 === 1 && panier.I6 === 1 && !panier.I1 && !panier.I2, JSON.stringify(panier));
    ok("Relancé : 2 × M+L ajoutés, ce qui était déjà au panier n'est pas remis");
    exiger(paiement === 0, "page de paiement ouverte");
    ok("Jamais de page de paiement");
    if (erreurs.length) throw new Error("Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message + "\n" + JSON.stringify({ panier, demandes })); }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
