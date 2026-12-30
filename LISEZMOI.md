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
- **Nouvelle annonce** : colle le lien Shein ou Temu, choisis le type (Auto, Vêtement, Objet, Bijou) ; il part sur un seul compte.
  Les comptes bloqués, en pause ou éteints dans Scalency ne peuvent pas être cochés.
- **Variante** : s'il y a plusieurs tailles / couleurs / modèles, l'article attend ton choix. Les photos, le prix et le texte
  se font sur la variante choisie (jamais sur l'annonce générique).
- **Prix** : tu touches au moins 3 × le prix d'achat **après** la négociation de Scalency. Prix affiché = le plus grand de « objectif ÷ 0,80 » (offres acceptées jusqu'à -20 %) et « objectif + 5 € » (offre aux likes), arrondi au ,90 au-dessus. Ex. : Shein 10 € → 37,90 €. Remise max et offre aux likes modifiables dans Réglages.
- **Relancer les échecs** (page Articles) : chaque annonce en échec repart de l'étape où elle s'est arrêtée (lecture, texte, photos,
  vérification ou publication). Coche des produits pour ne relancer que ceux-là. Le bouton **Relancer** est aussi dans la fiche.
  Les doublons et les annonces à compléter ne sont jamais relancés tout seuls.
  Une annonce bloquée par un captcha Vinted (« À vérifier » dans Scalency) passe en échec : **Relancer** regarde si elle est
  déjà en ligne, annule l'ancienne demande et en refait une. Si Scalency n'a pas relu le compte depuis, le site te demande
  de regarder sur Vinted avant de la renvoyer.
- **Photos** : interrupteur en haut de la page. « Manuel » = images et prompt à copier dans Gemini ; « API » = Gemini ou
  ChatGPT les crée tout seul.
  Vêtements et chaussures portés : la photo est cadrée de près sur l'article (il remplit 70 à 80 % de l'image), dans le décor du
  compte qu'on aperçoit à peine autour.
  Objets : l'IA comprend à quoi sert l'article (nom, fiche et photos choisies) et le montre en train de servir : un chat dans le
  canapé pour chat, des mains qui utilisent l'ustensile, la lampe allumée. Chaque compte garde toujours le même animal.
- **Publication** : interrupteur en haut. « Manuelle » = bouton « Publier » ; « Auto » = l'annonce part dès que ses photos sont faites.
- **Plusieurs comptes** : même produit, mais titre, description et photos différents sur chaque compte.
- **Comptes** : état réel (lu dans Scalency toutes les 10 minutes) et identité du compte : un fond pour les vêtements
  (mannequin dans son décor), un pour les objets (décor), un pour les bijoux (mannequin). Pas encore de fond ? Prompt à
  copier dans Gemini, ou création directe par l'API.
- Les annonces en file sur un compte devenu bloqué passent en « Compte indisponible » : déplace-les vers un autre compte.
- Mode sombre et anglais (boutons en bas à gauche). En anglais, ce qui part sur Vinted reste en français.

## Mode chauffage : les comptes neufs

Page **Comptes**, carte **Mode chauffage** : coche les comptes neufs, choisis le nombre d'annonces par jour (5 par défaut)
et la durée (7 jours par défaut, 0 = jusqu'à ce que tu l'arrêtes), puis **Mettre en chauffage**.

- **Nouveau compte** : dès qu'il est relié à Scalency, il passe tout seul en chauffage (5 par jour pendant 7 jours), puis
  publie normalement. Les comptes déjà là avant la version 4.20.1 ne changent pas.
- Tu publies ou valides autant d'annonces que tu veux : la limite du jour part vers Scalency, le reste passe en
  « En attente (chauffage) » et part les jours suivants à partir de 8 h, dans l'ordre. Rien ne se perd si le site redémarre.
- Les annonces encore en file chez Scalency comptent dans la limite. Si tu actives le mode alors que trop d'annonces y
  attendent déjà, les dernières reviennent en attente dans Vinted Auto.
- Durée écoulée : les nouvelles annonces partent normalement, celles qui attendaient continuent au même rythme.
  Arrêt à la main : tout ce qui attendait part, sans limite par jour.
- Ce que tu publies ou remets en ligne directement dans Scalency (Restocker compris) n'est pas compté.

## Ajouter plein de liens et laisser tourner

1. **Nouvelle annonce** : colle un lien et appuie sur **Entrée**. La fiche est lue (par l'extension de ce Chrome, sinon par ton mini PC en 30 s environ), puis ses variantes s'affichent avec leur photo et leur prix : clique sur celle que tu vends (et change de couleur si besoin). Pendant la lecture, colle déjà le lien suivant. La liste reste si tu fermes la page.
2. Choisis **toi-même le ou les comptes** : rien n'est coché d'avance. Sous chaque compte, une barre montre où en est son objectif du jour (vide = tout reste à faire, verte = terminé). Les comptes les moins avancés sont en premier. Un compte bloqué, en pause ou éteint ne peut pas être coché.
3. Clique aussi sur **les photos qui montrent le vrai article** (toutes celles du site sont proposées, 12 au maximum) : l'IA ne
   s'appuie que sur celles-là. Si tu n'en choisis aucune, le tri automatique s'en charge. L'idéal : 3 à 6 photos nettes, dont une du dos (sans photo du dos, la 3e photo reste de trois quarts, pour ne rien inventer). Pour un objet, la 3e photo est prise d'un autre point de vue : le téléphone se déplace, l'article et son décor changent d'angle ensemble. Le logiciel ne choisit jamais une variante au hasard : « Lancer » est bloqué tant qu'une variante manque (encadré orange).
4. Clique sur **Lancer**, puis ferme le site si tu veux : texte, prix et photos API (si « Photos automatiques » est coché dans Réglages) se font sur le serveur, et les annonces arrivent dans « Ma journée » pour être vérifiées. Si le serveur redémarre, les photos reprennent toutes seules.

**Limite Shein** : Shein bloque la lecture depuis le serveur. Ce sont les Chrome avec l'extension Vinted Auto qui lisent les fiches (5 par 5). Garde Chrome ouvert sur ton mini PC : il lit tout seul, même site fermé. Le voyant « Lecteur Shein » (Nouvelle annonce et Ma journée) dit si un Chrome lit en ce moment, combien de liens attendent, et si Shein demande son puzzle : il faut alors le résoudre dans l'onglet Shein ouvert sur ce PC.

## Ma journée : la liste de tâches de ton employée

Quand ton employée se connecte, elle arrive sur **☀️ Ma journée**, avec les objectifs que **tu** as fixés. Chaque mission a sa barre ;
quand tout est rempli, sa journée est terminée :

1. **Trouver de nouveaux articles** : un nombre par jour pour chaque compte.
2. **Trouver des articles proches des best-sellers** : un autre nombre par jour pour chaque compte. Pas le même article (tu te ferais concurrence),
   mais un autre de la même catégorie. « Voir la même catégorie » ouvre la catégorie Shein exacte de l'article vendu.
   Dans « Nouvelle annonce », la barre de chaque compte montre où il en est (tes ajouts comptent aussi). Un compte en chauffage ne dépasse
   jamais sa limite (les articles proches des best-sellers passent d'abord).
3. **Vérifier les annonces** (par défaut, autant que le total à ajouter).
   Tant que **Vérification avant publication** est cochée dans Réglages, une annonce non vérifiée ne part pas sur Vinted.

En bas, elle peut t'écrire **un mot** : il s'affiche sur ton tableau de bord jusqu'à ce que tu cliques « Vu ».

Toi seul as l'onglet **👥 Équipe** : tu y fixes les deux nombres de chaque compte, une note (affichée jusqu'à ce que tu l'effaces) et une
tâche spéciale qu'elle coche quand c'est fait. Dessous : où elle en est, le détail heure par heure et ce qu'elle t'a signalé.

## Vérification : chaque annonce vérifiée par l'employée avant Vinted

Onglet **🔎 Vérification** (« Checking » en anglais) : dès que les photos d'une annonce sont faites, elle arrive ici
(pas de contrôle par l'IA avant : retiré le 2026-12-23, ça coûtait et ça ralentissait). Une annonce à la fois :
l'annonce Vinted (3 photos, titre, prix, taille, variante, description) à gauche, avec dessous **les fonds choisis
pour le compte** (logement avec la mannequin, décor des objets, mannequin des bijoux ; celui de l'annonce est encadré)
pour voir si les photos ont bien été prises dedans ; la fiche Shein (photos, variante, mesures, caractéristiques) à droite.
**Un clic sur le titre, le prix, la taille, les couleurs, la catégorie ou la description** permet de les changer sur place.
Entrée ou un clic ailleurs enregistre (dans la description, Entrée va à la ligne), Échap annule. Tant qu'un champ est ouvert,
Entrée ne valide pas l'annonce ; « Valider » enregistre d'abord le champ ouvert.
**Photos** : ✕ retire une photo (l'annonce part avec celles qui restent, une au minimum ; « Remettre » la rend), ‹ › ou glisser
change l'ordre ; la 1re est la photo de couverture. Des photos refaites reviennent toutes, dans l'ordre normal.
- ✅ **Valider** (« Approve », touche Entrée) → l'annonce peut partir ;
- 🔁 **Refaire par l'IA** (« Redo with AI », R) → un clic sur la raison : nouvelles photos API ;
- ✋ **Refaire moi-même** (M) → images à télécharger, prompts à copier dans Gemini ou ChatGPT, zones où déposer les
  photos ; l'annonce revient ensuite à vérifier ;
- ⚑ **Signaler à Ethan** (« Flag to Ethan », S), ⏭ **Passer** (→).

Toi, tu as l'onglet **👥 Équipe** (voir « Ma journée »). Sur la fiche d'une annonce pas encore vérifiée, un bouton « C'est bon » te permet de la valider toi-même.

## Ajouter un article sur d'autres comptes

Dans **Articles**, clique sur un article puis sur **Ajouter sur d'autres comptes** (le bouton est aussi sur chaque ligne de
« Sur Vinted » et « À vérifier »), et coche les comptes.

- **Une nouvelle annonce par compte**, avec son texte et ses photos, au même prix. Elle suit le circuit normal : photos,
  Vérification, publication (et la limite du jour d'un compte en chauffage). L'annonce de départ ne change pas.
- **Déjà dessus** : un compte qui a déjà l'article (même SKU ou même numéro Shein, même masqué) ne peut pas être coché. Un compte
  en pause ou éteint non plus ; un compte banni n'apparaît pas.
- **Article modifié** : la variante, les photos choisies et le prix de la modification sont repris.
- **Annonce jamais faite avec Vinted Auto** : sa fiche Shein est relue, puis tu choisis la variante et les photos une seule fois
  pour tous les comptes cochés. Lien Shein inconnu : il est demandé.

## Modifier une annonce déjà en ligne

**Articles › Sur Vinted** : toutes les annonces des comptes actifs (jamais un compte banni ou éteint), relues chaque heure.
Cherche par SKU, titre ou numéro, filtre par compte, état ou lien Shein, puis clique sur l'annonce.

- **Prix** : change directement sur Vinted, l'annonce garde ses vues et ses favoris.
- **Photos, titre, description** : Vinted Auto prépare une annonce corrigée (même formulaire : variante, photos de référence,
  texte). Rien ne part tant que tu n'as pas cliqué sur **Remplacer sur Vinted** : la nouvelle annonce est publiée, puis
  l'ancienne est supprimée une fois la nouvelle en ligne. Les vues et les favoris de l'ancienne sont perdus, car Scalency ne
  sait pas changer les photos ni le texte d'une annonce en ligne.
- **Quitter et revenir** : tout ce qui est enregistré reste sur le serveur ; bouton « Reprendre » dans la liste. Le site prévient
  avant de quitter avec un changement pas enregistré.
- **Mode vacances** : enlève-le avant de remplacer. L'ancienne annonce n'est supprimée que si la nouvelle est visible.
- **SKU ou lien inconnu** : colle le lien Shein de l'article quand il est demandé.
- **Extension 3.10** : à installer pour voir toutes les photos de la fiche (30 au maximum) et celles de chaque variante.

**Articles › À vérifier** : la liste des annonces que tu gardes après un tri, à revoir une par une.

- **Importer un fichier Excel** (.xlsx) avec au moins les colonnes « Compte » et « Article » (et si possible SKU, Vues, Favoris,
  Prix, Catégorie). Le compte peut être un prénom (« Inès » = ineshabits). Réimporter ajoute seulement les nouvelles lignes.
- **Modifier** et **Prix** : les mêmes que dans « Sur Vinted ». Une annonce remplacée reste dans la liste, avec la nouvelle.
- **Valider** : coche l'annonce, elle passe dans « Validées ». Rien n'est envoyé à Vinted.
- **Remettre les validées sur Vinted** (dans « Validées ») : refait d'un coup toutes les annonces validées, modifiées ou non, même
  si l'ancienne est déjà supprimée. Une confirmation donne le détail avant. Une annonce déjà repartie ne repart pas deux fois.
  Restent de côté, avec la raison : compte en pause ou banni, et annonce jamais faite avec Vinted Auto (Scalency
  ne donne pas sa description : l'ouvrir une fois dans « Modifier »). Les envois sont étalés sur chaque compte.
  Le mode vacances ne bloque pas : la confirmation rappelle seulement les comptes que Scalency n'a pas encore relus.
- **Copies gardées ici** : la fiche (titre, prix, SKU, lien) et les photos de chaque annonce de la liste sont copiées sur le site,
  les validées d'abord, pour pouvoir la refaire une fois supprimée de Vinted. Le nombre de copies est affiché en haut.
- Dans « Validées », chaque annonce dit si elle est **prête à repartir**, **à ouvrir dans « Modifier »** (avec la raison) ou déjà repartie.

### Photos des avis clients

Sous les photos du site, **Chercher les photos d'avis** (extension 3.11, ou 3.14 pour Temu) ouvre un court moment les avis Shein ou Temu dans ton Chrome et
rapporte les photos des clients qui ont acheté **la même variante** (tous les avis s'il n'y a pas de variante, ou si la variante
n'est qu'une taille de vêtement ; la même couleur s'il y en a plusieurs). L'IA vérifie chaque photo : les floues, trop petites,
emballées ou d'une autre version sont rangées dans « Écartées », avec la raison. Tu choisis ensuite, comme pour les photos du site.

- Ces photos servent de **référence à l'IA et ne sont jamais publiées** : elles appartiennent aux clients.
- Shein renomme parfois ses variantes : les avis sous un autre nom sont dans « Autres variantes, ou ancien nom de la même ».
- Si Shein ou Temu demande de confirmer que tu es humain (Temu : un puzzle, puis parfois ta connexion), fais-le dans l'onglet ouvert : la lecture reprend toute seule. L'extension ne
  le fait jamais à ta place.
- **Temu** met la couleur et la taille dans la même variante : pour « Kaki / M », on prend les avis de tous ceux qui ont acheté le Kaki.

### Recherche produits

Onglet **Recherche produits** (extension 3.16). Tu écris ce que tu veux aujourd'hui, tu choisis low, mid ou high ticket, et
**Lancer la recherche**. Le Chrome qui fait les tâches automatiques ouvre les pages de résultats Shein et Temu, puis la fiche et les avis
de chaque article, lentement exprès. La sélection se remplit au fur et à mesure ; tu peux fermer la page.

- **Tes critères**, tous modifiables : note au-dessus de 4,5, 1 000 ventes et 50 avis sur Temu, 100 avis sur Shein (Shein n'affiche pas
  ses ventes), 2 bonnes photos de clients. Low ticket : achat jusqu'à 6 € ; mid : 6 à 15 € ; high : 15 à 60 €.
- **Choisir** les articles qui te plaisent (la variante conseillée est la mieux montrée par les clients), puis les comptes, puis **Préparer**.
- Puzzle Shein ou Temu : fais-le dans l'onglet ouvert. Sans réponse en 20 minutes, la recherche se met en pause, puis **Reprendre**.

### Choix automatique de la variante et des photos

Pour les articles choisis dans la recherche, et pour les liens collés (case cochée d'office en haut de « Nouvelle annonce » ; tu peux choisir la variante, les photos se choisissent quand même toutes seules) : le logiciel
lit les avis, prend la variante la mieux photographiée (ou la tienne si tu l'as choisie), puis compare de très près les photos des
clients à celles de l'annonce. Elles correspondent : il mélange les deux. Un écart, même petit : il ne prend que celles des clients.

- **Vérification** montre les photos sur lesquelles l'IA s'est appuyée, « Avis client » ou « Annonce », et ce que la comparaison a donné.
- Un lien collé hors de tes critères est signalé, jamais bloqué. Aucune photo d'avis : l'annonce se fait et Vérification te prévient.
- Avis illisibles : l'article attend dans Articles, avec un bouton pour réessayer.
- Coût estimé : environ 0,10 € par article (pas par compte) pour la comparaison, faite par Claude Opus 5.6.

## Best-sellers : tes propres ventes

Onglet **🏆 Best-sellers**. Toutes tes ventes lues dans Scalency (relues toutes seules toutes les heures, plus souvent quand
l'onglet est ouvert, ou avec **🔄 Actualiser**), regroupées par article, sur les 7 ou 30 derniers jours (les ventes plus anciennes ne sont pas lues) :

- combien de ventes, le chiffre d'affaires, le prix moyen, les annulations, et la marge quand Vinted Auto connaît le prix Shein ;
- sur quels comptes l'article s'est vendu, sur lesquels il est en ligne en ce moment ;
- **Voir la même catégorie** : ouvre la catégorie Shein exacte de l'article vendu (lue par l'extension 3.5 en arrière-plan ;
  Temu : une recherche par mots) ;
- en option repliée, **copier ce même article sur d'autres comptes** : coche les comptes libres, l'article repart dans le circuit normal (texte et photos propres
  à chaque compte). Si tu as modifié l'article en choisissant ses photos (« Articles › Sur Vinted »), les copies partent de ces photos-là (annonce et avis)
  et de la même variante, au prix de la modification ; elles s'affichent avant de cliquer. S'il n'est jamais passé par Vinted Auto, la fiche Shein est relue depuis le lien connu de Scalency.
- un tableau des ventes par compte (clique sur un compte pour ne voir que ses ventes).

Le même compte qu'une vente n'est pas proposé : la remise en vente sur le même compte, c'est le Restocker de Scalency.

## À acheter (toi seul)

Onglet **À acheter** : les articles vendus dont le colis n'est pas prêt et que tu n'as pas encore commandés sur Shein ou Temu.
**Mettre au panier** fait tout le reste, dans le Chrome où tu es connecté à Shein et Temu (extension 3.7, ou 3.15 pour Temu) :

1. tes commandes et tes ventes sont relues, pour ne rien racheter en double ni acheter une vente annulée ;
2. chaque fiche s'ouvre, la bonne variante est choisie, l'article est ajouté (compte 10 à 20 secondes par article) ;
3. ton panier s'affiche : vérifie et paie. L'extension ne passe jamais commande et ne paie jamais.

- **Variante** : celle de l'annonce Vinted Auto. Si elle n'est pas connue, elle est lue sur la fiche ; s'il y en a plusieurs, tu la
  choisis dans la liste puis tu relances. Elle n'est jamais devinée.
- **Relancer** ne met que ce qui manque : ce qui est déjà au panier n'est pas remis.
- **À acheter toi-même** : article sans lien Shein ou Temu connu (colle le lien pour le faire monter dans la liste).
- **Shein et Temu** ont chacun leur panier : si l'un ne peut pas être relu, l'autre se remplit quand même.
- **Peut-être déjà en stock** : un achat plus vieux que la vente correspond. Clique « Il faut l'acheter » si tu ne l'as plus.
- Après avoir payé : **J'ai payé : relire mes commandes**, et les articles sortent de la liste.

## Stock (toi seul)

Onglet **Stock** : tu achètes après la vente, donc un article épuisé entre-temps t'oblige à annuler. Le logiciel relit
tout seul la fiche Shein ou Temu de tes articles en ligne et te montre ceux qui posent problème. **Rien n'est retiré ni changé sur
Vinted tout seul** : tu décides.

- **Épuisé** : l'article entier, ou seulement la variante que tu vends. **Fiche introuvable** : la page ne s'ouvre plus, à deux
  lectures espacées d'au moins 6 heures.
- **Plus cher** : au moins 10 % et 0,50 € de plus que quand tu l'as ajouté, avec le prix de vente conseillé par ta règle.
  Les baisses sont repliées en dessous.
- **Changer le prix** passe tes annonces au prix conseillé (modifiable dans la case) sans les republier. Scalency le fait dans
  sa file, en quelques minutes ou plus selon les pauses du compte. **Appliquer les prix conseillés** fait toutes les hausses
  d'un coup. Shein plus cher : une annonce déjà au-dessus du prix conseillé n'est jamais baissée. Une fois le changement fait,
  l'alerte disparaît ; si Scalency le refuse, la raison s'affiche.
- **Le nouveau prix reste** : si Scalency republie l'annonce (Repost, Restocker) à son ancien prix, le logiciel remet le nouveau
  tout seul, dans l'heure environ. Un prix que tu changes toi-même ensuite n'est jamais touché. Les prochaines annonces du même
  article dans Vinted Auto partent aussi du nouveau prix Shein.
- **Vu** cache l'alerte tant que rien ne change. Pour un prix, le nouveau devient la référence.
- **Rythme** : une fiche toutes les 5 minutes, chaque article environ une fois par jour, dans un Chrome ouvert avec l'extension
  (3.10 conseillée : elle voit aussi les articles retirés de la vente). Si Shein ou Temu demande une vérification,
  pause de 4 heures pour cette boutique, l'autre continue.
- **Temu** : il faut l'extension 3.14 et être connecté à temu.com dans le Chrome qui fait les tâches automatiques. Les prix Temu lus
  ne comptent pas les frais d'importation, ajoutés au paiement.
- **Pas vérifiées** : les annonces sans lien Shein ou Temu connu (leur nombre est affiché).
- Variante inconnue : seul un article entièrement épuisé est signalé, rien n'est deviné.

## Envoi (toi seul)

Onglet **Envoi** : les articles vendus que Shein ou Temu t'a livrés et que tu n'as pas encore envoyés, donc ceux que tu as chez toi.

1. **Préparer les bordereaux** : un seul PDF d'étiquettes 10 × 15 cm (imprimante thermique), le plus urgent d'abord,
   dans l'ordre de la page. En bas de chaque bordereau : le numéro de transaction, rien d'autre.
2. **Commencer la session d'envoi** : un colis à l'écran, dans le même ordre que les bordereaux, avec la photo Vinted, la photo Shein,
   le SKU, la variante et le numéro de transaction. **Entrée** = colis fait, suivant. **←** = revenir. **Mettre de côté** = pas trouvé.
   Tu peux quitter et reprendre plus tard. Une vente annulée après l'impression est signalée.

- **Je ne l'ai pas** / **Je l'ai** corrige la liste. À part : à vérifier dans ton stock (acheté avant la vente), en route, aucun achat trouvé
  (choisis l'achat dans Comptabilité, ou clique sur « Je l'ai »).
- Un lot de plusieurs articles attend que tout soit arrivé. Plusieurs ventes du même article : ce qui arrive va aux
  ventes les plus urgentes. Un colis « Déjà emballé », « Je l'ai » ou dont le bordereau est préparé garde son article.
- **À déposer avant** : la vraie limite, pas la date de Scalency (gardée en petit). « Dernière étape » : « J'ai expédié » est cliqué,
  il reste 4 jours de semaine après ce clic. « Estimée » : Scalency cliquera 12 h avant sa date, puis 4 jours de semaine.
  « À vérifier dans Vinted » : date passée sans clic connu, montrée en premier. Scalency annule 1 heure avant la limite ; en rouge sous 48 h.
- **« J'ai expédié »** est lu dans Scalency par l'extension 3.12, toutes les 30 minutes, dans le Chrome où tu es connecté à
  app.scalencyai.com (la clé Scalency n'y donne pas accès). Seuls le numéro de vente, l'étape et sa date sont lus. Une date passée sans
  clic connu : l'extension demande à Scalency de relire la vente (10 à la fois, une fois toutes les 2 heures). Pas lu : la page le dit.
- **Ventes qui restent sans article** : pas assez d'exemplaires reçus, ou annulation proche, avec leur date d'annulation.
- Vente sans SKU retrouvée par le produit ou le titre : « À confirmer », après les autres. Ventes d'un compte bloqué : à part.
- Colis fait sans passer par la session : bouton **Déjà emballé**, il quitte la liste et son article n'est plus proposé pour une autre vente.
- « Livré » vient de tes commandes Shein et Temu (relues toutes les 2 heures de 9 h à 21 h, ou avec le lien en bas de page).
- **Alerte** : dès que des colis sont arrivés et pas encore envoyés, l'onglet Envoi passe en rouge dans le menu avec leur nombre, et un
  bandeau l'indique sur le tableau de bord. Le bandeau passe au rouge si Scalency en annule un dans moins de 48 heures, ou s'il est à vérifier.
- Rien n'est changé sur Vinted ni dans Scalency, sauf si tu cliques sur **Obtenir le bordereau** (demande faite par Scalency).

## Comptabilité (toi seul)

Onglet **Comptabilité**, invisible et interdit pour l'employée. Il rapproche tes ventes Vinted (lues dans Scalency) de tes
commandes Shein et Temu, article par article grâce au SKU ou au lien, depuis le 1er septembre 2026.

- **Lire mes achats** : l'extension Chrome (version 3.6, ou 3.15 pour Temu) lit tes commandes dans TES sessions Shein et Temu. À faire
  dans le Chrome où tu y es connecté. Aucun mot de passe, adresse ou moyen de paiement n'est lu ni gardé.
- **Mise à jour automatique** : les ventes sont relues toutes les heures. Après une première lecture à la main, les achats
  sont relus toutes les 2 heures de 9 h à 21 h par l'extension 3.8 (un onglet s'ouvre en arrière-plan puis se ferme). Chrome
  fermé à cette heure-là : ce sera à sa prochaine ouverture. Si Shein ou Temu demande une connexion ou une vérification, l'onglet le dit.
- **La période** : aujourd'hui, cette semaine, ce mois, tout, ou les dates de ton choix. Les totaux, la liste et le fichier Excel
  suivent. Une vente compte à sa date de vente.
- **La liste** : tous les articles vendus, du plus récent au plus ancien : article, SKU, prix de vente, prix d'achat retrouvé
  dans tes commandes (bons de réduction déduits, livraison et frais d'importation Temu compris) et bénéfice.
- **Pas trouvé dans tes achats** (autre SKU, pas encore acheté) : l'article reste dans la liste, tape son prix d'achat dans la case.
  Le bouton **À remplir** ne montre que ceux-là. **Corriger** permet aussi de choisir l'achat qui correspond.
- **En haut, les totaux** : argent récolté, achats des articles, dépenses, cotisations et impôt, vrai bénéfice. Le bénéfice ne porte
  que sur les articles dont le prix d'achat est connu : rien n'est deviné. **Comment c'est calculé** montre le détail.
- **Dépenses** : tape tes abonnements (Scalency, Claude…), comptés en entier le 1er de chaque mois, et tes dépenses ponctuelles
  (emails, numéros de téléphone, API, autre), comptées à leur date. **Arrêter** garde les mois passés, **Supprimer** les efface.
- **Cotisations et impôt** : micro-entreprise, achat-revente, versement libératoire, sans ACRE, en % du prix de vente. Les taux sont en
  haut de `vinted_auto/depenses.py`. La CFE n'est pas calculée.
- Repliés sous la liste, pas comptés : les achats pas vendus, et les ventes annulées, suspendues ou écartées.
- **Télécharger pour Excel** : toutes les lignes dans un fichier.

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

### Portable et mini PC

Le site fait seul, sans aucun PC : ventes (toutes les heures), comptes, suivi des publications, chauffage, textes et photos de l'IA.
Ce qui passe par Shein, Temu ou la session Scalency demande un Chrome ouvert avec l'extension : fiches collées, commandes
Shein et Temu, stock, catégories, photos d'avis, « J'ai expédié ». Pour le confier au mini PC, toujours allumé :

1. Sur le mini PC, dans Chrome : ouvre l'adresse en ligne (`….up.railway.app`), connecte-toi, page Extension, installe l'extension (3.16).
2. En bas de cette page : **Ce PC fait les tâches automatiques**.
3. Dans ce même Chrome : connecte-toi à fr.shein.com, à temu.com et à app.scalencyai.com.
4. Windows : mise en veille sur **Jamais**, et un raccourci de Chrome dans le dossier `shell:startup`. Laisse une fenêtre de Chrome ouverte.
5. Sur le portable : mets aussi l'extension en 3.16 et recharge le site. Ne clique pas sur le bouton.

- Une fiche ou des photos d'avis lancées sur le portable s'ouvrent sur le portable, jamais en double. Portable fermé depuis 2 minutes :
  le mini PC finit les fiches. Les photos d'avis attendent le portable (l'onglet s'ouvre devant, avec parfois un puzzle).
- Lancé depuis un téléphone : c'est le mini PC. Mini PC muet depuis 10 minutes : un autre Chrome ouvert prend le relais.
- Remplir le panier se fait toujours dans le Chrome où tu cliques.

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
- Test de l'onglet Best-sellers (faux Scalency) : `python tests/test_bestsellers.py`.
- Test de la comptabilité (faux Scalency) : `python tests/test_compta.py`.
- Test de l'actualisation automatique : `python tests/test_actualisation.py` (serveur) et `node tests/test_achats.js` (extension).
- Test de l'onglet À acheter : `python tests/test_panier.py` (règles) et `node tests/test_panier.js` (extension et faux Shein).
- Test de l'onglet Stock : `python tests/test_dispo.py` (règles) et `node tests/test_dispo.js` (extension et faux Shein).
- Test du mode chauffage (limite par jour, redémarrage, pas de doublon) : `python tests/test_chauffage.py`.
- Test de l'onglet Ma journée (vérification, signalements, sourcing) : `python tests/test_journee.py`.
- Test des modifications d'un clic dans Vérification (Chromium) : `node tests/test_modif_verification.js`.
- Test de l'ajout sur d'autres comptes : `python tests/test_multicompte.py` (règles) et `node tests/test_multicompte.js` (Chromium).
- Test du portable et du mini PC (deux Chrome avec la vraie extension) : `node tests/test_deux_pc.js`.
- Test du site en ligne (mots de passe, employée, extension, transfert des données) : `python tests/test_en_ligne.py`.
- Test du ménage des photos en ligne (Supabase) : `python tests/test_menage.py`.
- En ligne : `Dockerfile` + `railway.json` ; `VINTED_AUTO_EN_LIGNE=1` (ou Railway détecté), données dans `VINTED_AUTO_DONNEES=/data`.
