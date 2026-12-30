/* Onglet « Vérification » : modifier l'annonce d'un clic (titre, prix, description, couleurs, catégorie, taille) dans un vrai navigateur.
   Tout est faux (Scalency, Claude) : rien ne part sur Vinted.
   Lancement : PY=python3 node tests/test_modif_verification.js */
const { chromium } = require("playwright");
const { spawn, spawnSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path");

const RACINE = path.join(__dirname, ".."), PY = process.env.PY || "python3", FAUX = 8941, SITE = 8942;
const URL_SITE = `http://127.0.0.1:${SITE}/`, DONNEES = fs.mkdtempSync(path.join(os.tmpdir(), "va-mv-"));
const SORTIE = path.join(RACINE, "tests", "_sortie");
const env = Object.assign({}, process.env, {
  VINTED_AUTO_DONNEES: DONNEES, PORT: String(SITE), VINTED_AUTO_SANS_NAVIGATEUR: "1", HOME: DONNEES, PYTHONPATH: RACINE,
  ANTHROPIC_BASE_URL: `http://127.0.0.1:${FAUX}`, SCALENCY_BASE_URL: `http://127.0.0.1:${FAUX}/api/pub/public_api/v1`,
  VINTED_BASE_URL: `http://127.0.0.1:${FAUX}/vinted`, ANTHROPIC_API_KEY: "sk-ant-test", SCALENCY_API_KEY: "scal_live_test",
  HTTPS_PROXY: "", HTTP_PROXY: "", https_proxy: "", http_proxy: "", NO_PROXY: "*", no_proxy: "*",
});
const SEMENCE = `
import io, json
from PIL import Image
from vinted_auto import atelier, db
from vinted_auto.config import IMAGES
db.init(); IMAGES.mkdir(parents=True, exist_ok=True)
db.set_reglage("publier_auto", "0"); db.set_reglage("photos_auto", "0")
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'lea', 1, 1, 'ok')")
o = io.BytesIO(); Image.new("RGB", (300, 400), (190, 170, 150)).save(o, "PNG")
for titre in ("Robe satinée noire", "Jupe plissée"):
    fiche = {"titre": titre, "lien": "https://fr.shein.com/x-p-1.html", "images": [], "tailles": [{"taille": "S"}, {"taille": "M"}, {"taille": "L"}], "variantes": []}
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, analyse, type_produit, type_manuel, cree, maj) VALUES (?, 'lu', ?, ?, 'vetement', 1, 0, 0)", (fiche["lien"], json.dumps(fiche), json.dumps({"famille": "vetement"})))
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, titre_base, corps, description, prix, catalog_id, catalogue, taille, color_ids, size_id, taille_requise, cree, maj) VALUES (?, 'c1', 'a_photographier', ?, ?, 'Très jolie pièce.', 'Très jolie pièce.', 14.9, 1, 'Femmes', 'M', '[1]', 1, 1, 0, 0)", (pid, titre + " taille M", titre))
    for vue in ("face", "dos"): atelier.enregistrer_photo(aid, vue, o.getvalue(), "png")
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
    const texte = (c) => page.textContent(`#vfVinted [data-champ="${c}"]`);
    await page.goto(URL_SITE + "#verification");
    await page.waitForSelector('[data-champ="titre"]');
    const id = await page.evaluate(() => VF.carte.id);
    await photo("modif-verif-1.png");

    await page.click('[data-champ="titre"]');
    await page.fill("input.vf-saisie", "Robe satinée corrigée");
    await page.keyboard.press("Enter");
    await jusqua(async () => (await texte("titre")) === "Robe satinée corrigée", "titre affiché");
    let a = await lire(id);
    if (a.titre !== "Robe satinée corrigée" || a.verif) throw new Error("titre / validée par erreur : " + a.titre + a.verif);
    ok("Titre : clic, Entrée → enregistré, et l'annonce n'est PAS validée");

    await page.click('[data-champ="prix"]');
    await page.fill("input.vf-prix", "abc"); await page.keyboard.press("Enter"); await attendre(300);
    if (!(await page.$("input.vf-prix"))) throw new Error("prix faux accepté");
    await page.click('[data-vf="ok"]'); await attendre(300);
    if ((await lire(id)).verif) throw new Error("validée avec un prix faux");
    await page.fill("input.vf-prix", "19,90");
    // Passer d'un champ à l'autre : le 1er s'enregistre, le 2e s'ouvre au premier clic
    await page.click('[data-champ="description"]');
    await page.waitForSelector("textarea.vf-saisie");
    if ((await lire(id)).prix !== 19.9) throw new Error("prix");
    ok("Prix : faux prix refusé (et rien n'est validé), 19,90 enregistré en cliquant sur la description");

    await page.fill("textarea.vf-saisie", "Ma description"); await page.keyboard.press("End"); await page.keyboard.press("Enter");
    await page.keyboard.type("r m s à la ligne");
    await photo("modif-verif-2.png");
    await page.click("#vf .vf-progres");
    await jusqua(async () => (await lire(id)).description === "Ma description\nr m s à la ligne", "description");
    if ((await lire(id)).verif) throw new Error("validée par erreur");
    await page.waitForSelector('[data-champ="description"]');
    await page.click('[data-champ="description"]'); await page.fill("textarea.vf-saisie", "à jeter"); await page.keyboard.press("Escape");
    if (!(await texte("description")).startsWith("Ma description")) throw new Error("Échap");
    ok("Description : Entrée va à la ligne, R/M/S s'écrivent, clic ailleurs enregistre, Échap annule");

    await page.click('[data-champ="couleurs"]');
    await page.check('#vfEditeur input[value="9"]');
    await photo("modif-verif-3.png");
    await page.click("#vfChampOk");
    await jusqua(async () => (await lire(id)).color_ids.join() === "1,9", "couleurs");
    ok("Couleurs changées");

    await page.waitForSelector('[data-champ="categorie"]');
    await page.click('[data-champ="categorie"]');
    await page.waitForFunction(() => document.querySelectorAll("#vfCat option:not([disabled])").length > 1);
    const cat = await page.evaluate(() => { const o = [...document.querySelectorAll("#vfCat option")].find((x) => !x.selected); return o.value; });
    await page.selectOption("#vfCat", cat);
    await page.click("#vfChampOk");
    await jusqua(async () => (await lire(id)).catalog_id === Number(cat), "catégorie");
    await page.waitForSelector("#vfEditeur:empty", { state: "attached" });
    a = await lire(id);
    if (a.titre !== "Robe satinée corrigée" || !a.description.startsWith("Ma description") || a.prix !== 19.9) throw new Error("texte perdu : " + a.titre);
    ok("Catégorie changée, titre, description et prix corrigés à la main gardés");

    await page.waitForSelector('[data-champ="titre"]');
    const ordre = () => page.evaluate(() => [...document.querySelectorAll("#vfVinted .vf-ph")].map((x) => x.dataset.cle).join());
    await page.click('[data-ph="retirer"][data-cle="dos"]');
    await jusqua(async () => (await ordre()) === "face,zoom", "3e photo retirée");
    await photo("modif-verif-4.png");
    await page.click('[data-ph="avant"][data-cle="zoom"]');
    await jusqua(async () => (await ordre()) === "zoom,face", "ordre changé");
    await page.click('[data-ph="remettre"]');
    await jusqua(async () => (await ordre()) === "zoom,face,dos", "remise");
    await page.dragAndDrop('.vf-ph[data-cle="dos"]', '.vf-ph[data-cle="zoom"]');
    await jusqua(async () => (await ordre()) === "dos,zoom,face", "glissée");
    await page.click('[data-ph="retirer"][data-cle="dos"]');
    await jusqua(async () => (await ordre()) === "zoom,face", "retirée encore");
    if ((await lire(id)).verif) throw new Error("validée par erreur");
    ok("Photos : retirer, remettre, changer l'ordre (boutons et glisser)");

    await page.click('[data-champ="titre"]');
    await page.fill("input.vf-saisie", "Dernier titre");
    await page.click('[data-vf="ok"]');
    await jusqua(async () => (await lire(id)).verif === "ok", "validée");
    if ((await lire(id)).titre !== "Dernier titre") throw new Error("validée avec l'ancien titre");
    if ((await lire(id)).photos_gardees !== 2) throw new Error("validée avec les 3 photos");
    ok("« Valider » avec un champ ouvert : le champ est enregistré avant");

    await page.waitForFunction((x) => VF.carte && VF.carte.id !== x && document.querySelector('[data-champ="taille"]'), id);
    const id2 = await page.evaluate(() => VF.carte.id);
    await page.click('[data-champ="taille"]');
    await page.selectOption("#vfTaille", "L"); await page.click("#vfChampOk");
    await jusqua(async () => /taille L/.test(await texte("titre")), "taille dans le titre");
    if ((await lire(id2)).taille !== "L") throw new Error("taille");
    ok("Taille changée : le titre suit");
    await page.keyboard.press("Enter");
    await jusqua(async () => (await lire(id2)).verif === "ok", "validée au clavier");
    ok("Aucun champ ouvert : Entrée valide comme avant");
    if (erreurs.length) throw new Error("JS : " + erreurs.join(" | "));
    console.log("\nTout est bon ✔");
    await fin(0);
  } catch (e) { console.error("ÉCHEC :", e.message); await fin(1); }
})();
