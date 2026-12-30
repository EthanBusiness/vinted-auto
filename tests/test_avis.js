// Photos des avis Shein par la vraie extension, avec un faux Shein (fiche, page des avis, filtre et vérification relevés le 2026-12-29).
// Lancement : node tests/test_avis.js   (variable PY = Python avec « anthropic », et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8769, SITE = 8815, SHEIN = 8445;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-avis-"));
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

// ---- faux Shein
const OR = "4 pièces - Or 25 cm (en boîte)", NOIR = "4 pièces - Noir 25 cm (en boîte)";
const AVIS = [["Multicolore", "1 boîte - Or (4 pièces)", ["ancien1"]], ["Multicolore", NOIR, ["noir1"]], ["Multicolore", OR, ["or1", "or2flou"]], ["Rouge", OR, ["rouge1"]]];
const CACHES = [["Multicolore", OR, ["or3"]]];       // n'apparaît qu'une fois le filtre choisi
let puzzle = true; const clicsHumain = [];
const GID = "447617834", vs = [NOIR, OR];
const brut = { modules: { productInfo: { goods_id: GID, goods_sn: "sh1", goods_name: "Bougies torsadées", currentSkcImgInfo: { skcImages: ["//img.ltwebstatic.com/bougie1.jpg", "//img.ltwebstatic.com/bougie2.jpg"], skuImages: { N: "//img.ltwebstatic.com/noir.jpg", O: "//img.ltwebstatic.com/or.jpg" } } },
  saleAttr: { mainSaleAttribute: { info: [{ goods_id: GID, attr_value: "Multicolore" }, { goods_id: "447617835", attr_value: "Rouge" }] },
    multiLevelSaleAttribute: { sku_list: vs.map((v, i) => ({ sku_code: "NO"[i], stock: "9", sku_sale_attr: [{ attr_id: "87", attr_value_id: String(i), attr_name: "Taille", attr_value_name: v }], mall_price: [{ salePrice: { amount: "8.58" } }] })) } } } };
const ligne = a => `<div class="common-reviews-new__list-item j-expose__common-reviews__list-item-con"><div>g***d <span>29 Sep,2026</span></div><div><span>Couleur: ${a[0]}, Taille: ${a[1]}</span> <span>Couleur: ${a[0]}</span><span>Taille: ${a[1]}</span></div><p>COMMENTAIRE SECRET</p>${a[2].map(x => `<div class="pic-item"><img class="j-review-img lazyload" data-src="//img.shein.com/v4/j/${x}_thumbnail_x460.webp" src="data:,"></div>`).join("")}</div>`;
function shein(req, res) {
  const u = new URL(req.url, "https://" + req.headers.host), rep = h => { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(h); };
  if (req.headers.host.startsWith("img.")) {
    if (/v4\/j\/.*\.jpg$/.test(u.pathname)) { res.statusCode = 404; return res.end(); }      // pas de .jpg en grand : on retombe sur le .webp
    const c = /thumbnail/.test(u.pathname) ? 460 : 1200;
    res.setHeader("Content-Type", "image/svg+xml");
    return res.end(`<svg xmlns="http://www.w3.org/2000/svg" width="${c}" height="${c}"><rect width="100%" height="100%" fill="${/or/.test(u.pathname) ? "#d9b13b" : /noir/.test(u.pathname) ? "#444" : "#c66"}"/></svg>`);
  }
  if (u.pathname === "/humain") { clicsHumain.push(1); puzzle = false; return rep("ok"); }
  if (/-review-\d+/.test(u.pathname)) {
    if (puzzle) return rep(`<html><head><title>SHEIN</title></head><body><div>Veuillez cliquer pour effectuer les actions suivantes afin de vérifier que vous êtes humain <label id="h">Je suis humain</label></div><script>h.onclick = () => fetch('/humain').then(() => location.reload())</script></body></html>`);
    return rep(`<html><head><title>SHEIN</title></head><body><button class="tab">Tous</button><button class="tab j-expose__review-image-tab-target">Photo</button>
      <button class="common-reviews__select-box-input" role="combobox">Tout</button><div id="menu"></div><div id="l">${ligne(AVIS[0])}</div><script>
      const T = ${JSON.stringify(AVIS.map(ligne))}, C = ${JSON.stringify(CACHES.concat(AVIS.filter(a => a[1] === OR)).map(ligne))};
      document.querySelector(".j-expose__review-image-tab-target").onclick = () => setTimeout(() => l.innerHTML = T.join(""), 300);
      document.querySelector("[role=combobox]").onclick = () => { menu.innerHTML = '<div class="review-filter_panel"><ul class="review-filter_panel-sizes">${vs.map(v => `<li role="option"><span>${v}</span></li>`).join("")}</ul></div>';
        menu.querySelectorAll("li").forEach(x => x.onclick = () => setTimeout(() => l.innerHTML = x.textContent === ${JSON.stringify(OR)} ? C.join("") : "", 500)); };
    </script></body></html>`);
  }
  return rep(`<html><head><title>Bougies</title></head><body><h1>Bougies</h1><div style="height:1500px"></div><div class="common-reviews__viewall" onclick="location.href='/x-review-${GID}.html'">Voir plus</div><script>var gbRawData = ${JSON.stringify(brut)};</script></body></html>`);
}

(async () => {
  const procs = []; let code = 1, ctx, p;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=fr.shein.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const srv = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, shein).listen(SHEIN);
    procs.push({ kill: () => srv.close() }, spawn(PY, [path.join(RACINE, "tests", "faux_services.py"), String(FAUX)], { stdio: "inherit" }));
    const B = `http://127.0.0.1:${FAUX}`;
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP, VINTED_AUTO_IMAGES_SHEIN: B + "/images", ANTHROPIC_API_KEY: "sk-ant-test", ANTHROPIC_AUTH_TOKEN: "", ANTHROPIC_BASE_URL: B,
      SCALENCY_API_KEY: "scal_live_test", SCALENCY_BASE_URL: B + "/api/pub/public_api/v1", HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "inherit" }));
    const url = `http://localhost:${SITE}/`;
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(DONNEES, "extension-chrome");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP fr.shein.com:443 127.0.0.1:${SHEIN},MAP img.shein.com:443 127.0.0.1:${SHEIN},MAP img.ltwebstatic.com:443 127.0.0.1:${SHEIN}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    p = await ctx.newPage(); const erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url + "#ajouter");
    await jusqua(() => p.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée");
    await p.uncheck("#toutSeul");      // choix à la main (le choix automatique est dans test_recherche.js)
    await p.fill("#lien", `https://fr.shein.com/Bougies-p-${GID}.html`);
    await p.press("#lien", "Enter");
    await p.waitForSelector(".lien-prep .avis-shein", { timeout: 60000 });
    exiger(await p.isDisabled("[data-avis]"), "recherche possible sans variante");
    ok("Fiche lue : le bloc « Photos des avis clients » attend le choix de la variante");
    await p.click(`.lien-prep [data-variante="${OR}"]`);
    await p.click("[data-avis]");
    await p.waitForSelector("text=confirmer que tu es humain", { timeout: 90000 });
    const onglet = await jusqua(() => ctx.pages().find(x => x.url().includes("-review-")), "onglet des avis");
    await new Promise(r => setTimeout(r, 6000));
    exiger(!clicsHumain.length, "l'extension a touché à la vérification");
    ok("Vérification Shein : le site prévient, l'extension attend et n'y touche pas");
    await onglet.click("#h");                    // Ethan
    const lire = async () => { const a = (await (await fetch(url + "api/produits/1/avis")).json()).avis; return a.lectures[a.cles[OR]]; };
    const r = await jusqua(async () => { const x = await lire(); return x.etat === "fini" && x; }, "avis lus et triés", 90000);
    const noms = l => l.map(x => /j\/(\w+?)(_|\.)/.exec(x.url)[1]).sort().join();
    exiger(noms(r.memes) === "or1,or2flou,or3" && noms(r.autres) === "ancien1,noir1,rouge1", JSON.stringify(r));
    ok("Seuls les avis de la même variante et de la même couleur sont retenus, le filtre de Shein en trouve davantage ; le reste est à part");
    exiger(r.memes.every(x => /j\/\w+\.webp$/.test(x.url)), "photo en grand : " + r.memes[0].url);
    exiger(!/SECRET|g\*\*\*d/.test(JSON.stringify(r)), "nom ou commentaire d'un client envoyé");
    ok("Photos prises en grand ; ni nom ni commentaire des clients");
    exiger(r.memes.filter(x => x.bonne === false).map(x => x.raison).join() === "photo floue" && r.memes.filter(x => x.bonne).length === 2, JSON.stringify(r.memes));
    await jusqua(() => !ctx.pages().some(x => x.url().includes("shein.com")), "onglet Shein refermé");
    ok("L'IA écarte la photo floue avec sa raison ; l'onglet Shein se referme");
    await p.bringToFront();
    await p.waitForSelector('.avis-shein [data-photo*="or1"]');
    await p.locator('.avis-shein [data-photo*="or1"]').click();
    await p.locator('.photos-choix [data-photo*="bougie2"]').click();
    await p.click('.avis-shein summary:has-text("Écartées")');
    await p.screenshot({ path: path.join(SORTIE, "avis.png"), fullPage: true });
    await p.waitForSelector('.cc[value="vt-1"]', { state: "attached" });
    await p.click('[data-type="objet"]');
    await p.click('.cc[value="vt-1"]');
    await p.click("#go");
    await p.waitForURL(/#articles/);
    const a = await jusqua(async () => { const l = (await (await fetch(url + "api/annonces")).json()).annonces[0]; const d = await (await fetch(url + "api/annonces/" + l.id)).json(); return d.prompt_face && d; }, "annonce rédigée");
    exiger(a.photos_choisies.length === 2 && a.images_article.some(x => /or1/.test(x)) && /prises chez eux par des clients/.test(a.prompt_face), JSON.stringify(a.images_article));
    exiger(!JSON.stringify(a.photos_en_ligne).includes("or1"), "photo d'un client publiée");
    ok("L'IA s'appuie sur la photo d'avis et la photo du site choisies, avec la consigne de ne reprendre que l'article");
    await p.goto(url + "#article/" + a.id);
    await p.waitForSelector('#photosGrille .avis-shein .photo-choix.actif [data-photo*="or1"]');
    ok("Fiche de l'annonce : les photos d'avis et le choix y sont aussi");
    if (erreurs.length) throw new Error("Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message); if (p) { await p.screenshot({ path: path.join(SORTIE, "avis-echec.png"), fullPage: true }).catch(() => {}); console.error(await fetch(`http://localhost:${SITE}/api/produits/1/avis`).then(r => r.text()).catch(() => "")); } }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
