// Onglet « Stock » avec la vraie extension et un faux Shein (champs de la fiche relevés le 2026-12-23).
// Lancement : node tests/test_dispo.js   (variable PY = Python avec « anthropic », et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https"), http = require("http");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8769, SITE = 8815, SHEIN = 8445;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-dispo-"));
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

// ---- faux Scalency : seulement les annonces en ligne et leur compte
const I = (id, titre, gid) => ({ id, account_id: "c1", title: titre, price: 24.9, status: "active", sku: null, supplier_link: gid ? `https://fr.shein.com/a-p-${gid}.html` : null, photo_url: null });
const ANNONCES = [I("1", "Nappe en satin", "100003"), I("2", "Rideau de four", "100004"), I("3", "Bougeoirs dorés", "100001"), I("4", "Broche", "100002"), I("5", "Sans lien", ""),
  Object.assign(I("6", "Veste Temu", ""), { supplier_link: "https://www.temu.com/fr/veste-g-606702766230522.html" })];
const scalency = (req, res) => {
  res.setHeader("Content-Type", "application/json");
  const d = req.url.includes("/items") ? ANNONCES : req.url.includes("/accounts") ? [{ id: "c1", login: "compte_un", linked: true, agent: { active: true, paused_actions: [], profiles: [] } }] : [];
  res.end(JSON.stringify({ data: d, has_more: false }));
};

// ---- faux Shein : [variantes [code, nom, stock]], en vente
const FICHES = { 100001: [[["I1", "M", 20], ["I2", "L", 0]], "1"], 100003: [[["I5", "148*304cm", 0]], "1"], 100004: [[["I6", "Taille Unique", 20]], "0"] };
const ouvertes = [];
let puzzleTemu = true;
function temu(req, res) {        // forme relevée le 2026-12-30
  ouvertes.push("temu"); res.setHeader("Content-Type", "text/html; charset=utf-8");
  const img = { url: "https://img.kwcdn.com/product/a.jpg", type: 1 };
  const store = puzzleTemu ? { goods: {}, sku: [], error: { errorCode: 54001, verifyAuthToken: "x" } } : { goods: { goodsId: 606702766230522, goodsName: "Veste léopard", isOnsale: 1, gallery: [img] },
    sku: ["S", "M"].map((t, i) => ({ skuId: 11 + i, specs: [{ specKey: "Taille", specValue: t, specValueId: i }], salePrice: 900, stockQuantity: 0, isOnsale: 1, thumbUrl: img.url })) };
  res.end(`<html><head><title>Temu</title></head><body>Veste<script>window.rawData = ${JSON.stringify({ store })}</script></body></html>`);
}
function shein(req, res) {
  if (/temu/.test(req.headers.host)) return temu(req, res);
  const gid = (/-p-(\d+)\.html/.exec(req.url) || [])[1];
  res.setHeader("Content-Type", "text/html; charset=utf-8");
  if (gid) ouvertes.push(gid);
  if (gid === "100002") return res.end("<html><head><title>captcha</title></head><body>puzzle</body></html>");
  if (!FICHES[gid]) return res.end("<html><body>rien</body></html>");
  const brut = { modules: { productInfo: { goods_id: gid, goods_sn: "sh" + gid, goods_name: "Article " + gid, is_on_sale: FICHES[gid][1], stock: "20", currentSkcImgInfo: { skcImages: ["//img.ltwebstatic.com/x.jpg"] } },
    saleAttr: { multiLevelSaleAttribute: { sku_list: FICHES[gid][0].map((v, i) => ({ sku_code: v[0], stock: String(v[2]), sku_sale_attr: [{ attr_id: "87", attr_value_id: String(i), attr_value_name: v[1] }], mall_price: [{ salePrice: { amount: "9.00" } }] })) } } } };
  res.end(`<html><head><title>Article</title></head><body><script>var gbRawData = ${JSON.stringify(brut)};</script></body></html>`);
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
    const url = `http://localhost:${SITE}/`, lire = async () => (await fetch(url + "api/dispo")).json();
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(DONNEES, "extension-chrome");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1360, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP fr.shein.com:443 127.0.0.1:${SHEIN},MAP www.temu.com:443 127.0.0.1:${SHEIN}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    const p = await ctx.newPage(), erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url);
    await jusqua(() => p.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée");
    await p.click('#menu a[href="#dispo"]');
    await jusqua(async () => (await lire()).suivis === 5, "annonces en ligne lues", 90000);
    ok("Les 4 articles Shein et l'article Temu en ligne sont suivis, sans rien cliquer");
    const reprendre = b => fetch(url + "api/dispo/reprendre", { method: "POST", headers: { "X-Vinted-Auto": "1", "Content-Type": "application/json" }, body: JSON.stringify({ boutique: b }) });
    const avancer = async () => { const b = (await lire()).bloque; await reprendre(b.shein ? "temu" : "shein"); };      // garde la pause de l'autre
    await jusqua(() => ouvertes.length === 1, "1re fiche ouverte toute seule", 60000);
    await jusqua(async () => (await lire()).lus === 1, "1re fiche lue");
    await new Promise(r => setTimeout(r, 35000));
    exiger(ouvertes.length === 1, "plusieurs fiches d'affilée : " + ouvertes);
    ok("Une seule fiche ouverte, pas de rafale");
    await jusqua(async () => { const r = await lire(); if (r.bloque.shein && r.bloque.temu && r.lus === 3) return true; if (r.lus < 3 || !ouvertes.includes("100002") || !ouvertes.includes("temu")) await avancer(); return false; }, "les autres fiches, puis la vérification", 240000);
    const r = await lire();
    exiger(r.lus === 3 && r.lignes.map(l => l.titre + ":" + l.etat).join() === "Nappe en satin:epuise,Rideau de four:epuise", JSON.stringify(r));
    ok("Épuisé et retiré de la vente signalés ; une taille épuisée sur deux, variante inconnue : pas d'alerte");
    await jusqua(() => !ctx.pages().some(x => /shein|temu/.test(x.url())), "onglets Shein refermés");
    await p.reload();
    await p.waitForSelector("text=Shein demande une vérification");
    await p.waitForSelector("text=Temu demande une vérification");
    exiger(await p.locator('#menu a[href="#dispo"] .nb').innerText() === "2", "pastille du menu");
    await p.screenshot({ path: path.join(SORTIE, "stock-shein.png"), fullPage: true });
    ok("Vérification Shein : lecture en pause, le site l'explique, aucun onglet laissé ouvert");
    await p.locator("#di [data-vu]").first().click();
    await jusqua(async () => await p.locator("#di [data-vu]").count() === 1 && await p.locator('#menu a[href="#dispo"] .nb').innerText() === "1", "alerte vue");
    puzzleTemu = false;
    await p.click('[data-reprendre="temu"]');
    await jusqua(async () => { const b = (await lire()).bloque; return !b.temu && b.shein; }, "lecture Temu reprise, Shein toujours en pause");
    ok("« Vu » retire l'alerte et met la pastille à jour ; la lecture reprend à la demande");
    await jusqua(async () => (await lire()).lignes.some(l => l.titre === "Veste Temu" && l.etat === "epuise"), "veste Temu relue", 90000);
    await p.reload();
    await p.waitForSelector('#di a[href*="temu.com/fr/goods.html?goods_id=606702766230522"]');
    await p.screenshot({ path: path.join(SORTIE, "stock-temu.png"), fullPage: true });
    ok("Article Temu épuisé signalé, avec le lien de sa fiche");
    if (erreurs.length) throw new Error("Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message + "\n" + ouvertes); }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
