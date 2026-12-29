// Portable + mini PC : deux Chrome avec la vraie extension, sur le site en ligne (mot de passe, jeton), faux Shein vide.
// Lancement : node tests/test_deux_pc.js   (variable PY = Python du site, et openssl installé)
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), https = require("https");

const RACINE = path.resolve(__dirname, ".."), PY = process.env.PY || "python3", SITE = 8819, SHEIN = 8449;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "va-2pc-")), DONNEES = path.join(TMP, "donnees"), url = `http://localhost:${SITE}/`;
let n = 0;
const ok = m => console.log(`  ✔ ${++n}. ${m}`);
const exiger = (v, m) => { if (!v) throw new Error(m); };
const vues = [];         // pages ouvertes sur le faux Shein, avec le PC (écrit dans le navigateur)
const attendre = ms => new Promise(r => setTimeout(r, ms));
async function jusqua(fn, msg, max = 70000) {
  const t0 = Date.now();
  while (Date.now() - t0 < max) { try { const v = await fn(); if (v) return v; } catch (e) { /* on réessaie */ } await attendre(250); }
  throw new Error("Délai dépassé : " + msg);
}
const sql = (q, ...a) => JSON.parse(execFileSync(PY, ["-c", "import sys,json,sqlite3;c=sqlite3.connect(sys.argv[1]+'/base.sqlite',timeout=20);r=c.execute(sys.argv[2],sys.argv[3:]).fetchall();c.commit();print(json.dumps(r))", DONNEES, q, ...a.map(String)]));

(async () => {
  const procs = [], ctxs = []; let code = 1;
  try {
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=fr.shein.com", "-keyout", path.join(TMP, "k.pem"), "-out", path.join(TMP, "c.pem")], { stdio: "ignore" });
    const s = https.createServer({ key: fs.readFileSync(path.join(TMP, "k.pem")), cert: fs.readFileSync(path.join(TMP, "c.pem")) }, (q, r) => { vues.push((q.headers["user-agent"] || "") + " " + q.url); r.setHeader("Content-Type", "text/html"); r.end("<html><body>vide</body></html>"); }).listen(SHEIN);
    procs.push({ kill: () => s.close() });
    const env = Object.assign({}, process.env, { VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_EN_LIGNE: "1", ADMIN_PASSWORD: "motdepasse-de-test", VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: TMP,
      HTTPS_PROXY: "http://127.0.0.1:9", https_proxy: "http://127.0.0.1:9", NO_PROXY: "", no_proxy: "" });
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: "ignore" }));
    await jusqua(async () => (await fetch(url + "api/ping")).ok, "site lancé");
    const ext = path.join(RACINE, "extension");
    async function pc(nom) {
      const ctx = await chromium.launchPersistentContext(path.join(TMP, nom), { channel: "chromium", headless: true, ignoreHTTPSErrors: true, viewport: { width: 1360, height: 900 },
        args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`, `--host-resolver-rules=MAP fr.shein.com:443 127.0.0.1:${SHEIN}`, "--no-proxy-server", "--user-agent=PC-" + nom, "--ignore-certificate-errors"] });
      ctxs.push(ctx);
      const o = { nom, ctx, get shein() { return vues.filter(v => v.startsWith("PC-" + nom + " ") && /-p-/.test(v)); }, erreurs: [] };
      o.passe = async () => (ctx.serviceWorkers()[0] || await ctx.waitForEvent("serviceworker")).evaluate(() => chercherALire());      // sans attendre les 30 s
      o.p = await ctx.newPage(); o.p.on("pageerror", e => o.erreurs.push(e.message));
      o.p.on("dialog", d => d.accept());
      await o.p.goto(url + "#extension");
      if (await jusqua(async () => await o.p.locator("#mdp").count(), "connexion")) { await o.p.fill("#mdp", "motdepasse-de-test"); await o.p.click("form button"); }
      await jusqua(async () => await o.p.locator("#pcOui").count(), "carte " + nom);
      return o;
    }
    const mini = await pc("mini"), portable = await pc("portable");
    await mini.p.click("#pcOui");
    await mini.p.waitForSelector("#pcAuto .alerte.vert");
    await portable.p.reload(); await portable.p.waitForSelector("#pcAuto .alerte");
    exiger(/autre PC/.test(await portable.p.textContent("#pcAuto")), "carte du portable");
    if (process.env.CAPTURE) { await mini.p.locator("#pcAuto").screenshot({ path: process.env.CAPTURE + "-mini.png" }); await portable.p.locator("#pcAuto").screenshot({ path: process.env.CAPTURE + "-portable.png" }); }
    ok("Le mini PC est choisi depuis sa page Extension ; le portable le voit");
    const num = async o => o.p.evaluate(() => numeroPc()), nMini = await num(mini), nPort = await num(portable);
    exiger(nMini && nPort && nMini !== nPort, "numéros");

    await portable.p.goto(url + "#ajouter"); await portable.p.waitForSelector("#lien");
    await portable.p.fill("#lien", "https://fr.shein.com/a-p-1001.html"); await portable.p.press("#lien", "Enter");
    await jusqua(() => portable.shein.some(u => /1001/.test(u)), "fiche ouverte sur le portable");
    await mini.passe(); await attendre(3000);
    exiger(!mini.shein.length, "ouverte aussi sur le mini PC : " + mini.shein);
    exiger(sql("SELECT pc FROM produits")[0][0] === nPort, "PC de la fiche");
    ok("Fiche collée sur le portable : ouverte sur le portable, pas sur le mini PC");

    sql("INSERT INTO avis_shein(goods_id, variante, lien, produit_id, etat, quand, pc) VALUES ('1002', '', 'https://fr.shein.com/b-p-1002.html', 0, 'attente', strftime('%s','now'), ?)", nPort);
    await portable.p.evaluate(() => window.postMessage({ source: "vinted-auto-site", type: "avis" }, location.origin));
    await jusqua(() => portable.shein.some(u => /1002/.test(u)), "avis sur le portable", 90000);
    exiger(!mini.shein.length, "avis ouverts sur le mini PC");
    ok("Photos d'avis demandées sur le portable : ouvertes sur le portable");

    sql("INSERT INTO produits(lien, goods_id, statut, brouillon, cree, maj) VALUES ('https://fr.shein.com/c-p-1003.html', '1003', 'lecture', 1, 1, 1)");
    await portable.passe(); await mini.passe();
    await jusqua(() => mini.shein.some(u => /1003/.test(u)), "fiche du téléphone sur le mini PC", 90000);
    exiger(!portable.shein.some(u => /1003/.test(u)), "aussi sur le portable");
    ok("Fiche lancée d'un appareil sans extension : ouverte sur le mini PC");

    exiger(!mini.erreurs.length && !portable.erreurs.length, "Erreurs JavaScript : " + mini.erreurs.concat(portable.erreurs).join(" | "));
    code = 0; console.log("\nTout est bon.");
  } catch (e) { console.error("\n✘ " + e.message + "\n" + vues.join("\n")); }
  for (const c of ctxs) await c.close().catch(() => {});
  procs.forEach(x => { try { x.kill(); } catch (e) { /* rien */ } });
  process.exit(code);
})();
