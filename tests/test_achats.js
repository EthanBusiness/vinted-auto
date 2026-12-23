// Lecture des commandes Shein par la vraie extension, avec une fausse page « Mes commandes » (structure relevée le 2026-12-22).
// Lancement : node tests/test_achats.js   (variable PY = Python avec « anthropic », et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8767, SITE = 8813, SHEIN = 8443;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-achats-"));
const DONNEES = path.join(TMP, "donnees"), SORTIE = path.join(RACINE, "tests", "_sortie");
fs.mkdirSync(SORTIE, { recursive: true });
let n = 0;
const ok = m => console.log(`  ✔ ${++n}. ${m}`);
async function jusqua(fn, msg, max = 40000) {
  const t0 = Date.now();
  while (Date.now() - t0 < max) { try { const v = await fn(); if (v) return v; } catch (e) { /* on réessaie */ } await new Promise(r => setTimeout(r, 300)); }
  throw new Error("Délai dépassé : " + msg);
}
const euro = x => ({ amount: x.toFixed(2), amountWithSymbol: x.toFixed(2).replace(".", ",") + "€" });
const jour = j => Math.floor(Date.parse(j + "T15:00:00Z") / 1000);
let connecte = false;
const lectures = {};
const COMMANDES = [
  { no: "GSO0000000001A", date: "2026-12-19", frais: 2.49, arts: [["90000001", "sh2600000001", 8.22, 16], ["90000002", "sh2600000002", 4.79, 16]] },
  { no: "GSO0000000002B", date: "2026-11-06", frais: 0, arts: [["90000003", "sz2600000003", 8.14, 7], ["90000004", "sz2600000004", 11.99, 18]] },
  { no: "GSO0000000003C", date: "2026-04-08", frais: 0, arts: [["1", "sz1", 5, 54]] },
];
const page = o => `<html><head><script>if (window.hasOwnProperty('gbRawData')) {}</script></head><body>commandes<script>var gbRawData = ${JSON.stringify(o)};</script></body></html>`;
function shein(req, res) {
  const u = new URL(req.url, "https://fr.shein.com");
  const rep = h => { res.setHeader("Content-Type", "text/html; charset=utf-8"); res.end(h); };
  if (u.pathname === "/user/auth/login") return rep("<html><body>connexion</body></html>");
  if (!connecte) { res.statusCode = 302; res.setHeader("Location", "/user/auth/login"); return res.end(); }
  if (u.pathname === "/user/orders/list") {
    const p = Number(u.searchParams.get("page") || 1);
    return rep(page({ sum: 3, order_list: COMMANDES.slice(p - 1, p).map(c => ({ billno: c.no, addTime: jour(c.date), orderStatus: 10, piege: "accolade } et \\\" dans un texte",
      orderGoodsList: c.arts.map(a => ({ goods_id: a[0], goods_sn_relation_goods_list: [{ status: a[3] }] })) })) }));
  }
  const c = COMMANDES.find(x => u.pathname === "/user/orders/detail/" + x.no);
  if (!c) { res.statusCode = 404; return res.end(); }
  lectures[c.no] = (lectures[c.no] || 0) + 1;
  return rep(page({ orderInfo: { billno: c.no, currency_code: "EUR", finalShippingPrice: euro(c.frais), shippingAddress: "SECRET-ADRESSE", orderGoodsList: c.arts.map(a => ({
    goods_id: a[0], quantity: 1, status: a[3], avgPrice: euro(a[2]), unitPrice: euro(a[2] + 3), goods_attr: "Noir / S", product: { goods_sn: a[1], goods_name: "Article " + a[0], goods_thumb: "//img.ltwebstatic.com/x.jpg" } })) } }));
}
(async () => {
  const procs = []; let code = 1, ctx;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=fr.shein.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const srv = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, shein).listen(SHEIN);
    procs.push({ kill: () => srv.close() });
    procs.push(spawn(PY, [path.join(RACINE, "tests", "faux_services.py"), String(FAUX)], { stdio: "inherit" }));
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP, SCALENCY_API_KEY: "scal_live_test",
      SCALENCY_BASE_URL: `http://127.0.0.1:${FAUX}/api/pub/public_api/v1`, HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "inherit" }));
    const url = `http://localhost:${SITE}/`;
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(DONNEES, "extension-chrome");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1360, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP fr.shein.com:443 127.0.0.1:${SHEIN}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    const p = await ctx.newPage(), erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url);
    await jusqua(() => p.evaluate(() => !!document.documentElement.getAttribute("data-extension-vinted")), "extension détectée");
    await p.click('#menu a[href="#compta"]');
    await p.waitForSelector("text=n'ont pas encore été lus");
    ok("L'onglet Comptabilité s'ouvre et demande de lire les achats");

    await p.click("#coAchats");
    await p.waitForSelector("text=Connecte-toi à ton compte Shein", { timeout: 40000 });
    ok("Pas connecté à Shein : message clair, l'onglet Shein reste ouvert pour se connecter");
    connecte = true;
    await p.click("#coAchats");
    const lu = await jusqua(async () => { const r = await (await fetch(url + "api/compta")).json(); return r.achats && r.achats.lecture.finie_le && r; }, "commandes lues", 60000);
    if (lu.achats.paye !== 27.49 || lu.achats.rembourses !== 8.14 || lu.achats.articles !== 3) throw new Error(JSON.stringify(lu.achats));
    if (lectures.GSO0000000003C) throw new Error("commande trop ancienne lue");
    ok("Les commandes depuis la date choisie sont lues : prix après réduction, livraison, remboursement ; la plus ancienne est laissée");
    if (fs.readdirSync(DONNEES).filter(f => f.startsWith("base")).some(f => fs.readFileSync(path.join(DONNEES, f)).includes("SECRET-ADRESSE"))) throw new Error("adresse enregistrée");
    ok("L'adresse de livraison n'est ni envoyée ni gardée");

    COMMANDES[1].arts[1][3] = 7;       // un article de plus est remboursé : seule cette commande change
    const avant = lu.achats.lecture.finie_le;
    await jusqua(() => p.evaluate(() => !document.querySelector("#co .alerte.bleu")), "page à jour");
    await p.click("#coAchats");
    const r2 = await jusqua(async () => { const r = await (await fetch(url + "api/compta")).json(); return r.achats.lecture.finie_le > avant && r; }, "relecture", 60000);
    if (lectures.GSO0000000001A !== 1 || lectures.GSO0000000002B !== 2) throw new Error("relectures : " + JSON.stringify(lectures));
    if (r2.achats.paye !== 15.5) throw new Error("payé " + r2.achats.paye);
    ok("Relecture : seule la commande dont l'état a changé est relue");
    // Relecture automatique : on fait croire que la dernière lecture date d'il y a deux jours
    const vieillir = () => execFileSync(PY, ["-c", `import sqlite3, json, sys, time, glob, os
f = [x for x in glob.glob(os.path.join(sys.argv[1], "*")) if os.path.isfile(x) and open(x, "rb").read(15) == b"SQLite format 3"][0]
c = sqlite3.connect(f, timeout=20)
e = json.loads(c.execute("SELECT valeur FROM reglages WHERE cle = 'compta_lecture'").fetchone()[0])
e["finie_le"] = time.time() - 2 * 86400
c.execute("UPDATE reglages SET valeur = ? WHERE cle = 'compta_lecture'", (json.dumps(e),))
c.commit()`, DONNEES]);
    const lecture = async () => (await (await fetch(url + "api/compta")).json()).achats.lecture;
    const ongletsShein = () => ctx.pages().filter(x => /shein/.test(x.url())).length;
    // l'onglet laissé ouvert par le premier essai (pas connecté) n'est pas concerné
    for (const x of ctx.pages()) if (/shein/.test(x.url())) await x.close();
    vieillir();
    const vieux = (await lecture()).finie_le;
    await jusqua(async () => (await lecture()).finie_le > vieux + 86400, "relecture automatique", 90000);
    await jusqua(() => !ongletsShein(), "onglet Shein refermé");
    ok("Lecture trop ancienne : l'extension relit les commandes toute seule et referme l'onglet Shein");
    connecte = false;
    vieillir();
    await jusqua(async () => /Relecture automatique impossible/.test((await lecture()).erreur), "erreur montrée", 90000);
    await jusqua(() => !ongletsShein(), "onglet Shein refermé après l'échec");
    connecte = true;
    await p.click("#coAchats");
    await jusqua(async () => { const l = await lecture(); return !l.erreur && l.finie_le > Date.now() / 1000 - 60; }, "lecture à la main après l'échec", 60000);
    ok("Plus connecté à Shein : message dans Comptabilité, aucun onglet laissé ouvert, et le bouton marche toujours");
    if (erreurs.length) throw new Error("Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message); }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
