# Vinted Auto

Tu colles un lien Shein ou Temu (et tu choisis la taille), le site te donne : la description Vinted avec les mesures en français, le prix en ,90, les images à mettre dans Gemini (d'un coup, dans l'ordre) et les 2 prompts Gemini (face et dos) à partir de la scène du compte (fond + modèle en une seule image). Ton employée dépose les photos, puis tu publies sur tes comptes Vinted via Scalency.

## Installer (une seule fois)

1. Télécharge le ZIP : bouton vert **Code** › **Download ZIP** sur cette page GitHub.
2. Clic droit sur le ZIP › **Extraire tout**. Range le dossier où tu veux (par exemple dans Documents).
3. Ouvre le dossier et double-clique sur **lancer.bat**.
   - Si Windows affiche « Windows a protégé votre ordinateur » : **Informations complémentaires** › **Exécuter quand même**.
   - La première fois, il prépare Python (1 à 2 minutes). Ensuite le site s'ouvre tout seul dans ton navigateur.
   - Un raccourci **Vinted Auto** est créé sur ton Bureau : la prochaine fois, double-clique simplement dessus.
   - Il est aussi dans le menu Démarrer : touche **Windows**, tape **vinted**, **Entrée**.
   - Le plus pratique : clic droit sur l'icône du Bureau › **Épingler à la barre des tâches** (Windows 11 : « Afficher plus d'options » d'abord).
   - Dans **Réglages**, tu peux cocher « Lancer Vinted Auto tout seul quand j'allume le PC ».
4. Dans le site, page **Réglages** : colle tes clés (Claude, Scalency, Supabase) et clique sur **Tester** pour chacune.
5. Installe l'extension Chrome « lecteur Shein et Temu » : le site te guide (page **Extension**, 2 minutes).
6. Page **Comptes** : ajoute la scène de chaque compte (la femme dans son décor, en une seule image), ou génère un prompt pour la créer dans Gemini.

## Utiliser (version 4)

- **Tableau de bord** : ce qui s'est passé aujourd'hui, ce qu'il reste à faire, l'état de chaque compte.
- **Nouvelle annonce** : colle le lien Shein ou Temu, choisis le type (Auto, Vêtement, Objet, Bijou) et coche les comptes.
  Les comptes bloqués, en pause ou éteints dans Scalency ne peuvent pas être cochés.
- **Variante** : s'il y a plusieurs tailles / couleurs / modèles, l'article attend ton choix. Les photos, le prix et le texte
  se font sur la variante choisie (jamais sur l'annonce générique).
- **Prix** : tu touches au moins 3 × le prix d'achat **après** la négociation de Scalency. Prix affiché = le plus grand de « objectif ÷ 0,80 » (offres acceptées jusqu'à -20 %) et « objectif + 5 € » (offre aux likes), arrondi au ,90 au-dessus. Ex. : Shein 10 € → 37,90 €. Remise max et offre aux likes modifiables dans Réglages.
- **Photos** : interrupteur en haut de la page. « Manuel » = images et prompt à copier dans Gemini ; « API » = Gemini ou
  ChatGPT les crée tout seul.
- **Publication** : interrupteur en haut. « Manuelle » = bouton « Publier » ; « Auto » = l'annonce part dès que ses photos sont faites.
- **Plusieurs comptes** : même produit, mais titre, description et photos différents sur chaque compte.
- **Comptes** : état réel (lu dans Scalency toutes les 10 minutes) et identité du compte : un fond pour les vêtements
  (mannequin dans son décor), un pour les objets (décor), un pour les bijoux (mannequin). Pas encore de fond ? Prompt à
  copier dans Gemini, ou création directe par l'API.
- Les annonces en file sur un compte devenu bloqué passent en « Compte indisponible » : déplace-les vers un autre compte.
- Mode sombre et anglais (boutons en bas à gauche). En anglais, ce qui part sur Vinted reste en français.

## Ma journée : la liste de tâches de ton employée

Quand ton employée se connecte, elle arrive sur **☀️ Ma journée**, avec 3 missions dans l'ordre :

1. **Vérifier les annonces** : photos du site et photos créées côte à côte, avec le prix, la taille et les mesures.
   ✅ « C'est bon » (l'annonce peut partir, toute seule si la publication auto est activée), 🔁 « Refaire les photos »
   (avec la raison : la correction est ajoutée aux prompts) ou ⚑ « Signaler à Ethan » (texte faux, prix bizarre…).
   Tant que **Vérification avant publication** est cochée dans Réglages, une annonce non vérifiée ne part pas sur Vinted.
2. **Remettre les best-sellers** vendus ces 30 derniers jours sur les comptes où ils ne sont pas encore.
3. **Trouver des articles** : objectif du jour (20 par défaut, réglable par toi), avec une barre de progression.

Toi, tu as l'onglet **👥 Équipe** : la même page, plus ce qu'elle a fait aujourd'hui (heure par heure) et ce qu'elle
t'a signalé. Sur la fiche d'une annonce pas encore vérifiée, un bouton « C'est bon » te permet de la valider toi-même.

## Best-sellers : tes propres ventes

Onglet **🏆 Best-sellers**. Toutes tes ventes lues dans Scalency (relues toutes les 15 minutes quand tu ouvres l'onglet,
ou avec **🔄 Actualiser**), regroupées par article, sur 7 jours, 30 jours, 90 jours ou depuis le début :

- combien de ventes, le chiffre d'affaires, le prix moyen, les annulations, et la marge quand Vinted Auto connaît le prix Shein ;
- sur quels comptes l'article s'est vendu, sur lesquels il est en ligne en ce moment ;
- **Mettre sur ces comptes** : coche les comptes libres, l'article repart dans le circuit normal (texte et photos propres
  à chaque compte). S'il n'est jamais passé par Vinted Auto, la fiche Shein est relue depuis le lien connu de Scalency.
- un tableau des ventes par compte (clique sur un compte pour ne voir que ses ventes).

Le même compte qu'une vente n'est pas proposé : la remise en vente sur le même compte, c'est le Restocker de Scalency.

## Niches : ce qui se vend le mieux sur Vinted

Onglet **📈 Niches**. Tant que le site est ouvert, il regarde chaque jour **toutes les catégories Vinted** (vêtements,
maison, jeux, high-tech, enfants, animaux…) **sans se connecter à ton compte**, comme un simple visiteur :

- il note les annonces les plus récentes de chaque catégorie, puis revient ~1 h 30 plus tard : celles qui ont
  disparu ont presque toujours été vendues ;
- il compte le nombre d'annonces en ligne (la concurrence) et les prix.

Tu y trouves : ce qui se vend en masse, les pépites (beaucoup de demande, peu d'offre), ce qui monte et ce qui baisse,
les articles précis qui partent le plus vite (avec photo et prix), les tailles, couleurs, marques et prix qui marchent,
et la marge estimée (avec tes vrais prix Shein quand tu as déjà publié dans la catégorie). Tes ventes Scalency
s'affichent à côté pour confirmer.

Il n'y a rien à lancer : laisse simplement le site ouvert (case « Lancer Vinted Auto tout seul quand j'allume le PC »
dans Réglages). Le classement devient fiable après 3 à 7 jours. La collecte est volontairement lente (une requête
toutes les ~7 secondes, 3000 par jour au plus) et se met en pause toute seule si Vinted demande de ralentir.

## Mettre à jour

Page **Réglages** › **Mettre à jour maintenant**. Le site télécharge la dernière version et redémarre tout seul.
Si le site ne démarre plus : double-clique sur **mise_a_jour.bat**.

## Mettre le site en ligne (pour toi et ton employée)

En ligne, Vinted Auto tourne chez Railway (environ 5 $ par mois) : une seule adresse pour vous deux, les mêmes clés,
comptes et annonces, et chaque modification envoyée sur GitHub arrive toute seule sur le site en 1 à 2 minutes.

1. Sur railway.com : **New Project** › **Deploy from GitHub repo** › `vinted-auto`.
2. Dans le service : **Settings** › **Volumes** › ajoute un volume monté sur `/data` (base, photos et clés y restent).
3. **Variables** : `ADMIN_PASSWORD` = ton mot de passe (long). **Settings** › **Networking** › **Generate Domain**.
4. Sur le PC actuel : Réglages › **Exporter mes données**. Sur le site en ligne : Réglages › **Importer**.
5. Arrête Vinted Auto sur le PC (et décoche le démarrage automatique) : un seul site doit publier.
6. Sur chaque PC : ouvre l'adresse en ligne › page Extension › télécharge et installe l'extension.

L'employée se connecte avec son mot de passe (Réglages › Accès de ton employée) : elle a tout le site sauf les
Réglages. Les profils Vinted et Scalency Plugin restent sur le mini-PC, ils ne dépendent pas de Vinted Auto.

## Où sont mes données ?

Dans le dossier **VintedAuto-donnees** de ton dossier personnel (`C:\Users\<toi>\VintedAuto-donnees`) :
clés (`.env`), base des articles, images. Elles ne sont jamais sur GitHub et ne sont jamais écrasées par une mise à jour.

## En cas de problème

La fenêtre noire reste ouverte et affiche l'erreur : fais-en une capture d'écran. Les erreurs détaillées sont aussi
dans `VintedAuto-donnees\erreurs.log`.

## Pour les développeurs

- Serveur : Python (bibliothèque standard + `anthropic`), base SQLite, pages HTML/JS sans framework.
- Test de bout en bout (Chromium + extension + faux services) : `node tests/e2e.js` (variable `PY` = Python avec `anthropic`).
- Test du traqueur de niches (faux Vinted) : `python tests/test_niches.py`.
- Test de l'onglet Best-sellers (faux Scalency) : `python tests/test_bestsellers.py`.
- Test de l'onglet Ma journée (vérification, signalements, sourcing) : `python tests/test_journee.py`.
- Test du site en ligne (mots de passe, employée, extension, transfert des données) : `python tests/test_en_ligne.py`.
- En ligne : `Dockerfile` + `railway.json` ; `VINTED_AUTO_EN_LIGNE=1` (ou Railway détecté), données dans `VINTED_AUTO_DONNEES=/data`.
