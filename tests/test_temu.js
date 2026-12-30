// Temu par la vraie extension, avec un faux Temu (forme des fiches, fenêtre des avis et puzzle relevés sur le vrai Temu le 2026-12-30).
// Lancement : node tests/test_temu.js   (variable PY = Python avec « anthropic », et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8771, SITE = 8817, TEMU = 8447;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-temu-"));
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

// ---- faux Temu
const GID = "606702766230522", PARTI = "601099963353289", IMG = "https://img.kwcdn.com/product/";
const COULEURS = [["Kaki", 15067], ["Rose Rouge", 16057]], TAILLES = [["S", 10004], ["M", 9005]];
const g = (nom, i) => ({ id: i, url: `${IMG}${nom}.jpg`, videoUrl: "", width: 1728, height: 2304, type: 1 });
const store = {
  goods: { goodsId: Number(GID), goodsName: "Veste à capuche challenge léopard", isOnsale: 1, minOnSalePriceStr: "40,62€",
    gallery: [g("kaki1", 1), g("kaki2", 2), { id: 3, url: `${IMG}avisvideo.jpg`, videoUrl: "https://v/1.mp4", type: 18 }],
    skc: COULEURS.map(c => ({ specId: c[1], specValue: c[0], gallery: [g(c[0].slice(0, 4).toLowerCase() + "1", 1), g(c[0].slice(0, 4).toLowerCase() + "dos", 2)] })) },
  sku: TAILLES.flatMap((t, i) => COULEURS.map((c, j) => ({ skuId: Number(`11328956032${i}${j}`), specs: [{ specKey: "Couleur", specValue: c[0], specKeyId: 1001, specValueId: c[1] }, { specKey: "Taille", specValue: t[0], specKeyId: 3001, specValueId: t[1] }],
    normalPriceStr: "x", salePrice: j ? 4062 : 4782, isOnsale: 1, stockQuantity: i && j ? 0 : 12, thumbUrl: `https://img.kwcdn.com/thumbnail/s/vignette${j}.jpg`,
    sizeDescHoverLists: [{ title: "Dimensions du produit", sizeDescList: [{ name: "", content: `Tour de poitrine: ${104 + 4 * i} cm, Longueur: 59 cm` }] }] }))),
  goodsProperty: [{ key: "Composition", values: ["95% Polyester", "5% Élasthanne"] }], crumbOptList: [{ optName: "Accueil" }, { optName: "Manteaux et Vestes femme" }],
  currentSpecIdSelect: { 1001: 15067, 3001: null }, review: { reviewData: { reviewInfoList: [] } }
};
const AVIS = [["Rose Rouge / Taille de l'étiquette : S", ["rose1"]], ["Kaki / Taille de l'étiquette : S", ["kaki1", "kaki2flou"]], ["Kaki / Taille de l'étiquette : M", ["kaki3"]]];
const SUITE = [["Kaki / Taille de l'étiquette : S", ["kaki4"]]];           // n'arrive qu'en descendant dans la fenêtre
let puzzle = false, demandes = []; const clicsHumain = [];
const ligne = a => `<div style="height:420px"><div>CLIENT SECRET</div><div>A acheté : ${a[0]}</div><div>Coupe : Taille juste</div><div><p>COMMENTAIRE SECRET</p>${a[1].map(x => `<div role="button"><img width="80" src="https://rewimg-eu.kwcdn.com/review-image/21/${x}.jpeg?imageMogr2/format/avif/thumbnail/236x"></div>`).join("")}</div></div>`;
function temu(req, res) {
  const u = new URL(req.url, "https://" + req.headers.host), rep = h => { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(h); };
  if (/kwcdn/.test(req.headers.host)) {
    const c = u.search ? 236 : 1200;
    res.setHeader("Content-Type", "image/svg+xml");
    return res.end(`<svg xmlns="http://www.w3.org/2000/svg" width="${c}" height="${c}"><rect width="100%" height="100%" fill="${/rose/.test(u.pathname) ? "#c36" : "#b9a37a"}"/></svg>`);
  }
  if (u.pathname === "/humain") { clicsHumain.push(1); puzzle = false; return rep("ok"); }
  demandes.push(u.pathname + u.search);
  if (u.href.includes(PARTI)) return rep(`<html><head><title>Cet article n’est plus au catalogue - Temu France</title></head><body>Accueil<script>window.rawData = {store: {goods: {}, sku: []}}</script></body></html>`);
  if (puzzle) return rep(`<html><head><title>Temu</title></head><body><div>Vérification de la sécurité <button id="h">Glissez</button></div><script>window.rawData = {store: {goods: {}, sku: [], error: {errorCode: 54001, verifyAuthToken: "x"}}}; h.onclick = () => fetch('/humain').then(() => location.reload())</script></body></html>`);
  return rep(`<html><head><title>veste challenge - Temu France</title></head><body><h1>Veste</h1><div role="radio" aria-checked="true" aria-label="Image produit 1 sur 3"></div><div role="radio" aria-checked="true" aria-label="Kaki">Kaki</div>
    <div style="height:1500px"></div><div role="button" tabindex="0" id="tous"><span>Voir tous les avis</span></div><img src="${IMG}autrearticle.jpg"><img src="https://rewimg-eu.kwcdn.com/review-image/21/autremagasin.jpeg"><div id="b"></div><script>
    window.rawData = {store: ${JSON.stringify(store)}};
    const T = ${JSON.stringify(AVIS.map(ligne))}, S = ${JSON.stringify(SUITE.map(ligne))};
    tous.onclick = () => setTimeout(() => { b.innerHTML = '<div role="dialog" style="position:fixed;inset:40px;background:#fff"><div role="button" id="ph">Photos/Vidéos(4)<br>Photos/Vidéos(4)</div><div id="z" style="height:400px;overflow-y:auto"><div>A acheté : Kaki / M<p>sans photo</p></div></div></div>';
      ph.onclick = () => setTimeout(() => { z.innerHTML = T.join(""); let fait = 0; z.onscroll = () => { if (!fait++) setTimeout(() => z.insertAdjacentHTML("beforeend", S.join("")), 400); }; }, 400); }, 500);
  </script></body></html>`);
}

(async () => {
  const procs = []; let code = 1, ctx, p;
  const url = `http://localhost:${SITE}/`;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=www.temu.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const srv = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, temu).listen(TEMU);
    procs.push({ kill: () => srv.close() }, spawn(PY, [path.join(RACINE, "tests", "faux_services.py"), String(FAUX)], { stdio: "inherit" }));
    const B = `http://127.0.0.1:${FAUX}`;
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP, VINTED_AUTO_IMAGES_SHEIN: B + "/images", ANTHROPIC_API_KEY: "sk-ant-test", ANTHROPIC_AUTH_TOKEN: "", ANTHROPIC_BASE_URL: B,
      SCALENCY_API_KEY: "scal_live_test", SCALENCY_BASE_URL: B + "/api/pub/public_api/v1", HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "inherit" }));
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(DONNEES, "extension-chrome");
    const carte = ["www.temu.com", "img.kwcdn.com", "rewimg-eu.kwcdn.com"].map(h => `MAP ${h}:443 127.0.0.1:${TEMU}`).join(",");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=${carte}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    p = await ctx.newPage(); const erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url + "#ajouter");
    await jusqua(() => p.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée");

    await p.uncheck("#toutSeul");      // choix à la main (le choix automatique est dans test_recherche.js)
    await p.fill("#lien", `https://www.temu.com/us-fr/veste-challenge-g-${GID}.html?refer_page_name=home&_x_sessn_id=abc`);
    await p.press("#lien", "Enter");
    await p.waitForSelector(".lien-prep .avis-shein", { timeout: 60000 });
    exiger(demandes[0] === `/fr/veste-challenge-g-${GID}.html`, "adresse ouverte : " + demandes[0]);
    ok("Lien d'un autre pays : la fiche française s'ouvre, sans les paramètres de suivi");
    const etat = await (await fetch(url + `api/produits/1/avis`)).json();
    const noms = await p.$$eval(".lien-prep [data-variante]", l => l.map(x => x.dataset.variante));
    exiger(noms.join() === "Kaki / S,Rose Rouge / S,Kaki / M,Rose Rouge / M", noms.join());
    exiger(!(await p.$(".lien-prep .variante.actif")) && await p.isDisabled("[data-avis]"), "variante devinée d'après la couleur cochée d'office");
    exiger(etat.avis.boutique === "Temu" && etat.avis.cles["Kaki / M"] === "Kaki", JSON.stringify(etat));
    ok("Toutes les variantes couleur × taille ; la couleur cochée d'office par Temu n'est pas prise pour un choix");
    const photos = await p.$$eval(".lien-prep .photos-choix [data-photo]", l => l.map(x => x.dataset.photo.split("/").pop()));
    exiger(["kaki1.jpg", "kaki2.jpg", "kakidos.jpg", "rose1.jpg", "rosedos.jpg", "vignette0.jpg"].every(x => photos.includes(x)) && !photos.some(x => /autre|video/.test(x)), photos.join());
    ok("Photos de l'article et de chaque couleur ; jamais celles d'un autre article ni d'une vidéo");

    puzzle = true;
    await p.click('.lien-prep [data-variante="Kaki / S"]');
    await p.click("[data-avis]");
    await p.waitForSelector("text=Temu demande une vérification", { timeout: 60000 });
    const onglet = await jusqua(() => ctx.pages().find(x => x.url().includes("temu.com")), "onglet Temu");
    await new Promise(r => setTimeout(r, 4000));
    exiger(!clicsHumain.length, "l'extension a touché au puzzle");
    ok("Puzzle Temu : le site prévient, l'extension attend et n'y touche pas");
    await onglet.click("#h");                    // Ethan
    const r = await jusqua(async () => { const x = (await (await fetch(url + "api/produits/1/avis")).json()).avis.lectures.Kaki; return x.etat === "fini" && x; }, "avis lus et triés", 90000);
    const court = l => l.map(x => x.url.split("/").pop().split(".")[0]).sort().join();
    exiger(court(r.memes) === "kaki1,kaki2flou,kaki3,kaki4" && court(r.autres) === "rose1", JSON.stringify(r));
    ok("Avis de la même couleur (toutes tailles), suite de la liste comprise ; l'autre couleur à part, aucun avis d'un autre article");
    exiger(r.memes.every(x => !x.url.includes("?")) && !/SECRET/.test(JSON.stringify(r)), JSON.stringify(r.memes));
    exiger(r.memes.filter(x => x.bonne === false).map(x => x.raison).join() === "photo floue", JSON.stringify(r.memes));
    await jusqua(() => !ctx.pages().some(x => x.url().includes("temu.com")), "onglet Temu refermé");
    ok("Photos en grand, floue écartée, ni nom ni commentaire des clients ; l'onglet Temu se referme");

    await p.bringToFront();
    await p.waitForSelector('.avis-shein [data-photo*="kaki3"]');
    await p.locator('.avis-shein [data-photo*="kaki3"]').click();
    await p.locator('.photos-choix [data-photo*="kakidos"]').click();
    await p.screenshot({ path: path.join(SORTIE, "temu.png"), fullPage: true });
    await p.click('.cc[value="vt-1"]');
    await p.click("#go");
    await p.waitForURL(/#articles/);
    const a = await jusqua(async () => { const l = (await (await fetch(url + "api/annonces")).json()).annonces[0]; const d = await (await fetch(url + "api/annonces/" + l.id)).json(); return d.prompt_face && d; }, "annonce rédigée");
    exiger(a.photos_choisies.length === 2 && a.images_article.some(x => /kaki3/.test(x)) && /prises chez eux par des clients/.test(a.prompt_face), JSON.stringify(a.images_article));
    exiger(/^S\b/.test(a.taille), "taille de l'annonce : " + a.taille);
    ok("Annonce rédigée sur la variante « Kaki / S » : bonne taille, photos choisies, consigne des photos de clients");

    await p.goto(url + "#ajouter");
    await p.fill("#lien", `https://www.temu.com/fr/bougeoir-g-${PARTI}.html`);
    await p.press("#lien", "Enter");
    await p.waitForSelector("text=n'est plus vendu sur Temu", { timeout: 90000 });
    ok("Article retiré de Temu : c'est dit clairement");
    if (erreurs.length) throw new Error("Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message); if (p) { await p.screenshot({ path: path.join(SORTIE, "temu-echec.png"), fullPage: true }).catch(() => {}); console.error((await fetch(url + "api/produits/1/avis").then(r => r.text()).catch(() => "")).slice(0, 1500)); } }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
