// Étapes des ventes (« J'ai expédié ») lues par la vraie extension dans un faux Scalency, avec la session du navigateur.
// Lancement : node tests/test_etapes.js   (variable PY = Python du site, et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https"), http = require("http");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3";
const FAUX = 8771, SITE = 8817, PORT_SCALENCY = 8447;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-etapes-")), DONNEES = path.join(TMP, "donnees");
let n = 0;
const ok = m => console.log(`  ✔ ${++n}. ${m}`);
const exiger = (v, m) => { if (!v) throw new Error(m); };
async function jusqua(fn, msg, max = 30000) {
  const t0 = Date.now();
  while (Date.now() - t0 < max) { try { const v = await fn(); if (v) return v; } catch (e) { /* on réessaie */ } await new Promise(r => setTimeout(r, 250)); }
  throw new Error("Délai dépassé : " + msg);
}
const iso = h => new Date(Date.now() + h * 3600000).toISOString().slice(0, 19) + "Z";
const vente = (no, deadline, steps) => ({ id: "ag-" + no, order_date: iso(-200), title: "Vente " + no, account: "un", subtotal: "20.00", currency: "EUR", state: "to_order", normalized_status: "label_sent",
  deadline, has_label: true, carrier: "Mondial Relay", buyer_login: "SECRET-ACHETEUR", vinted_transaction_id: String(no), items: [{ sku: "SHEIN-sh1", title: "Vente " + no, selling_price: "20.00" }], flow: { steps } });
const VENTES = [vente(1, iso(-6), [{ key: "shipped", at: iso(-18), detail: "x" }]), vente(2, iso(-5), []), vente(3, iso(90), [{ key: "ext_accepted", at: iso(-50) }])];
const relues = [];
const json = (res, o, c = 200) => { res.statusCode = c; res.setHeader("Content-Type", "application/json"); res.end(JSON.stringify(o)); };
// l'API avec clé : sans les étapes, comme la vraie
const api = (req, res) => json(res, { data: req.url.includes("/orders") ? VENTES.map(v => Object.assign({}, v, { flow: undefined })) : [], has_more: false });
// le site : seulement avec le cookie de connexion, 2 ventes par page
function site(req, res) {
  const u = new URL(req.url, "https://app.scalencyai.com");
  if (u.pathname === "/connexion") { res.setHeader("Set-Cookie", "s=1; Path=/; HttpOnly; Secure; SameSite=Lax"); return res.end("<html><body>ok</body></html>"); }
  if (!/(^|; )s=1/.test(req.headers.cookie || "")) return json(res, { detail: "Non connecté" }, 401);
  if (u.pathname === "/api/orders/table") {
    const l = u.searchParams.get("state") === "active" ? VENTES : [], p = Number(u.searchParams.get("page"));
    return json(res, { total: l.length, page: p, per_page: 2, orders: l.slice(2 * p - 2, 2 * p) });
  }
  const m = /^\/api\/orders\/(ag-\d+)\/refresh(\/t1)?$/.exec(u.pathname);
  if (m && !m[2] && req.method === "POST") { relues.push(m[1]); VENTES[1].flow.steps = [{ key: "shipped", at: iso(-17) }]; return json(res, { task: "t1" }); }
  if (m && m[2]) return json(res, { status: "done" });
  json(res, {}, 404);
}

(async () => {
  const procs = []; let code = 1, ctx;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=app.scalencyai.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const s1 = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, site).listen(PORT_SCALENCY), s2 = http.createServer(api).listen(FAUX);
    procs.push({ kill: () => { s1.close(); s2.close(); } });
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP, SCALENCY_API_KEY: "scal_live_test",
      SCALENCY_BASE_URL: `http://127.0.0.1:${FAUX}/api/pub/public_api/v1`, HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "ignore" }));
    const url = `http://localhost:${SITE}/`, lire = async () => (await fetch(url + "api/envoi")).json();
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    await jusqua(async () => (await lire()).pret, "ventes lues");
    const ext = path.join(DONNEES, "extension-chrome");
    ctx = await chromium.launchPersistentContext(path.join(TMP, "chrome"), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1360, height: 900 },
      args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP app.scalencyai.com:443 127.0.0.1:${PORT_SCALENCY}`, "--no-proxy-server", "--ignore-certificate-errors"] });
    const p = await ctx.newPage(), erreurs = [];
    p.on("pageerror", e => erreurs.push(e.message));
    await p.goto(url + "#envoi");
    await jusqua(async () => /Connecte-toi à Scalency/.test((await lire()).etapes.erreur), "erreur de connexion", 60000);
    await p.reload();
    await p.waitForSelector("#enEtapes");
    ok("Pas connecté à Scalency : la page Envoi le dit, avec un lien");
    const c = await ctx.newPage(); await c.goto("https://app.scalencyai.com/connexion"); await c.close();
    await p.click("#enEtapes");
    const cas = async () => { const r = await lire(), t = {}; r.inconnus.forEach(x => { t[x.transaction] = x.cas; }); return t; };
    await jusqua(async () => (await cas())[1] === 1, "étapes lues");
    exiger((await cas())[3] === 2, "vente 3 (2e page)");
    ok("Connecté : « J'ai expédié » est lu avec la session du navigateur, toutes les pages");
    await jusqua(async () => (await cas())[2] === 1, "vente relue");
    exiger(relues.join() === "ag-2", "relues : " + relues);
    ok("Date passée sans clic connu : Scalency relit cette vente seulement, puis les étapes sont relues");
    const r = await lire();
    exiger(r.etapes.a_jour && !r.etapes.erreur, JSON.stringify(r.etapes));
    await p.reload(); await p.waitForSelector("#en h2");
    exiger(!await p.locator("#enEtapes").count(), "avertissement encore là");
    ok("L'avertissement disparaît");
    exiger(!erreurs.length, "Erreurs JavaScript : " + erreurs.join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message); }
  if (ctx) await ctx.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
