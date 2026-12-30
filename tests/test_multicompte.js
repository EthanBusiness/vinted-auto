/* Onglet « Articles » : « Ajouter sur d'autres comptes », depuis « Sur Vinted » et depuis la fiche d'un article, dans un vrai navigateur.
   Tout est faux (Scalency, Claude) : rien ne part sur Vinted.
   Lancement : PY=python3 node tests/test_multicompte.js */
const { chromium } = require("playwright");
const { spawn, spawnSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path");

const RACINE = path.join(__dirname, ".."), PY = process.env.PY || "python3", FAUX = 8951, SITE = 8952;
const URL_SITE = `http://127.0.0.1:${SITE}/`, DONNEES = fs.mkdtempSync(path.join(os.tmpdir(), "va-mc-"));
const SORTIE = path.join(RACINE, "tests", "_sortie");
const env = Object.assign({}, process.env, {
  VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: DONNEES, PYTHONPATH: RACINE,
  ANTHROPIC_BASE_URL: `http://127.0.0.1:${FAUX}`, SCALENCY_BASE_URL: `http://127.0.0.1:${FAUX}/api/pub/public_api/v1`,
  VINTED_BASE_URL: `http://127.0.0.1:${FAUX}/vinted`, ANTHROPIC_API_KEY: "sk-ant-test", SCALENCY_API_KEY: "scal_live_test",
  HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*",
});
const SEMENCE = `
import json, time
from vinted_auto import db, modifier
db.init()
db.set_reglage("publier_auto", "0"); db.set_reglage("photos_auto", "0")
for i, (nom, st) in enumerate((("lea", "ok"), ("nora", "ok"), ("zoe", "ok"), ("ines", "ok"), ("lila", "pause"), ("bannie", "bloque")), 1):
    db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, ?)", ("c%d" % i, nom, st))
U = ["https://img.ltwebstatic.com/%d.jpg" % k for k in range(4)]
fiche = {"titre": "Robe satinée", "lien": "https://fr.shein.com/x-p-24616628.html", "goods_id": "24616628", "images": U, "photos_choisies": U[:2], "tailles": [{"taille": "M"}], "variantes": [], "prix": "5"}
pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, analyse, type_produit, type_manuel, cree, maj) VALUES (?, '24616628', 'sz1', 'lu', ?, ?, 'vetement', 1, 0, 0)", (fiche["lien"], json.dumps(fiche), json.dumps({"famille": "vetement"})))
db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, titre_base, corps, description, prix, prix_manuel, catalog_id, catalogue, taille, size_id, taille_requise, cree, maj) VALUES (?, 'c1', 'prete', 'Robe satinée noire', 'Robe satinée noire', 'x', 'x', 24.9, 1, 1, 'Femmes', 'M', 1, 1, 0, 0)", (pid,))
def l(i, t, sku="", lien=""): return {"id": i, "titre": t, "prix": 18.5, "vues": 12, "favoris": 3, "publiee_le": time.time() - 86400, "etat": "en_ligne", "sku": sku, "lien": lien, "photos": [], "avant": []}
lignes = {"c2": [l("501", "Lampe champignon", "SHEIN-sz2", "https://fr.shein.com/l-p-55512345.html"), l("502", "Vase sans lien")], "c3": [l("503", "Autre titre", "sz2")]}
db.cache_set(modifier.CLE, {"c%d" % i: {"lignes": lignes.get("c%d" % i, []), "anciennes": {}, "anciennes_le": time.time(), "quand": time.time()} for i in range(1, 6)})
`;
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
async function jusqua(fn, quoi, ms = 8000) {
  const fin = Date.now() + ms; let err = "";
  while (Date.now() < fin) { try { if (await fn()) return; } catch (e) { err = e.message; } await attendre(50); }
  throw new Error("pas arrivé : " + quoi + " " + err);
}
let n = 0; const ok = (m) => console.log(`  ✔ ${++n}. ${m}`);
const lire = async (id) => (await fetch(URL_SITE + "api/annonces/" + id)).json();

(async () => {
  const procs = [spawn(PY, [path.join(RACINE, "tests", "faux_services.py"), String(FAUX)], { stdio: "ignore" })];
  let nav;
  const fin = async (code) => { if (nav) await nav.close(); procs.forEach((p) => p.kill()); process.exit(code); };
  try {
    const s = spawnSync(PY, ["-c", SEMENCE], { cwd: RACINE, env });
    if (s.status !== 0) throw new Error(String(s.stderr));
    procs.push(spawn(PY, ["-m", "vinted_auto.serveur"], { cwd: RACINE, env, stdio: ["ignore", "ignore", "inherit"] }));
    await jusqua(async () => (await fetch(URL_SITE + "api/ping")).ok, "site lancé", 20000);
    nav = await chromium.launch();
    const page = await nav.newPage({ viewport: { width: 1280, height: 900 }, locale: "fr-FR", deviceScaleFactor: 2 });
    const erreurs = []; page.on("pageerror", (e) => erreurs.push(e.message));
    const photo = (nom) => { fs.mkdirSync(SORTIE, { recursive: true }); return page.screenshot({ path: path.join(SORTIE, nom) }); };
    const cases = () => page.evaluate(() => Object.fromEntries([...document.querySelectorAll(".ajout-comptes .compte-case")].map((c) => [c.querySelector(".etire").firstChild.textContent, !c.querySelector("input").disabled])));
    const egal = (x, y) => { if (JSON.stringify(x) !== JSON.stringify(y)) throw new Error(JSON.stringify(x) + " au lieu de " + JSON.stringify(y)); };

    // ---- fiche d'un article, ouverte en cliquant sur son titre
    await page.goto(URL_SITE + "#articles?vue=ici");
    await page.click(".produit a.t");
    await page.click("#ajouterComptes");
    await page.waitForSelector(".ajout-comptes .compte-case");
    egal(await cases(), { ines: true, nora: true, zoe: true, lea: false, lila: false });
    if (!(await page.isDisabled(".ajout-comptes [data-ok]"))) throw new Error("bouton actif sans compte");
    ok("Clic sur l'article, puis « Ajouter sur d'autres comptes » : libres cochables, déjà pris et en pause bloqués, banni absent");
    await page.check('.ajout-comptes input[value="c2"]'); await page.check('.ajout-comptes input[value="c4"]');
    await photo("multicompte-1.png");
    await page.click(".ajout-comptes [data-ok]");
    await jusqua(async () => (await (await fetch(URL_SITE + "api/annonces")).json()).annonces.length === 3, "2 annonces créées");
    let toutes = (await (await fetch(URL_SITE + "api/annonces")).json()).annonces;
    egal(toutes.map((x) => x.compte).sort(), ["ines", "lea", "nora"]);
    await jusqua(async () => (await (await fetch(URL_SITE + "api/annonces")).json()).annonces.every((x) => ["prete", "a_photographier"].includes(x.statut) && x.prix === 24.9), "rédigées au même prix", 15000);
    await page.waitForFunction(() => /#article\/[23]/.test(location.hash) && /Même produit sur/.test(document.querySelector("#a").textContent));
    ok("Deux annonces créées et rédigées, même prix, la fiche de la première s'ouvre");

    // ---- Sur Vinted
    await page.goto(URL_SITE + "#articles?vue=vinted");
    await page.click('[data-v="501"] [data-ajouter]');
    await page.waitForSelector('[data-v="501"] .compte-case');
    egal(await cases(), { ines: true, lea: true, nora: false, zoe: false, lila: false });
    await page.evaluate(() => { document.querySelector(".ajout-comptes").scrollIntoView({ block: "center" }); document.querySelector("#toast") && (document.querySelector("#toast").style.display = "none"); }); await photo("multicompte-2.png");
    await page.click('[data-v="501"] [data-ajouter]');
    if (await page.$(".ajout-comptes")) throw new Error("panneau pas refermé");
    ok("Sur Vinted : même SKU sous un autre titre reconnu, un 2e clic referme");
    await page.click('[data-v="502"] [data-ajouter]');
    await page.waitForSelector('[data-v="502"] [data-lien]');
    await page.check('.ajout-comptes input[value="c1"]'); await page.click(".ajout-comptes [data-ok]"); await attendre(300);
    if (!(await page.$(".ajout-comptes"))) throw new Error("parti sans lien");
    await page.fill("[data-lien]", "https://fr.shein.com/Vase-p-77712345.html");
    await page.click(".ajout-comptes [data-ok]");
    await page.waitForFunction(() => /#article\/4/.test(location.hash));
    const a = await lire(4);
    egal([a.compte, a.statut, a.lien], ["lea", "lecture", "https://fr.shein.com/Vase-p-77712345.html"]);
    ok("Lien Shein inconnu : demandé, puis la fiche est à lire");
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto(URL_SITE + "#articles?vue=vinted");
    await page.click('[data-v="501"] [data-ajouter]'); await page.waitForSelector('[data-v="501"] .compte-case');
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) throw new Error("déborde sur téléphone");
    await page.evaluate(() => document.querySelector(".ajout-comptes").scrollIntoView({ block: "center" })); await photo("multicompte-3.png");
    ok("Tient sur un téléphone");
    if (erreurs.length) throw new Error("JS : " + erreurs.join(" | "));
    console.log("\nTout est bon ✔");
    await fin(0);
  } catch (e) { console.error("ÉCHEC :", e.message); await fin(1); }
})();
