# Guide de PurePDF

PurePDF modifie des PDF sur ce PC : tourner et réorganiser des pages, ajouter du texte, une
signature ou remplir un formulaire, corriger le texte d'un PDF de logiciel ou d'un PDF scanné, lire et modifier la
structure du document, poser ou retirer un mot de passe. Les fichiers ne quittent jamais le PC : le serveur interne
n'écoute que l'adresse locale `127.0.0.1` et aucune donnée des documents n'est envoyée. Deux exceptions, voulues :
un PDF que vous ouvrez ou enregistrez dans un dossier partagé ou sur un NAS est lu et écrit à sa place, par Windows,
comme le fait l'Explorateur ; et une fois par jour, PurePDF lit sur github.com/nerolave/PurePDF si une version plus
récente existe, puis télécharge son installeur après votre clic (voir « Mettre à jour PurePDF »). La case
« Rechercher les mises à jour chaque jour », dans « À propos », coupe cette lecture.

## Lancer l'application sur ce PC

Sur ce PC, l'application se lance par le Python du dépôt : `.venv\Scripts\pythonw.exe`, signé par la Python Software
Foundation, démarre `-m app` sans fenêtre de console, depuis la racine du dépôt. Il faut le `.venv` du projet, avec
les dépendances de `requirements.txt`, et, pour la reconnaissance du texte des scans, le dossier `tessdata` de la
racine du dépôt (`fra.traineddata` et `eng.traineddata` ; la variable `EDITEUR_PDF_TESSDATA` peut désigner un
autre dossier).

### Poser le raccourci et « Ouvrir avec »

Dans PowerShell, depuis la racine du dépôt (aucun droit d'administrateur n'est demandé ; seul l'utilisateur courant
est concerné) :

```
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\installer.ps1
```

Le script pose :

* un raccourci « PurePDF » sur le bureau, qui lance `.venv\Scripts\pythonw.exe -m app` avec la racine du dépôt
  pour dossier de travail ; un double clic ouvre la fenêtre vide ;
* l'entrée « Ouvrir avec » des fichiers `.pdf`, sous `HKCU\Software\Classes` : clic droit sur un PDF, « Ouvrir
  avec », puis « PurePDF ». Sous Windows 11, l'entrée peut se trouver sous « Choisir une autre application ».
  Elle lance `pythonw.exe packaging\launcher.py` sur le fichier ; ce petit script se place lui-même dans la racine
  du dépôt, car Windows ne fixe pas de dossier de travail à une commande « Ouvrir avec ».

L'application par défaut des PDF ne change pas. Paramètres facultatifs : `-Racine <dossier>` (racine du dépôt, par
défaut le dossier au-dessus de `packaging`), `-Python <chemin de pythonw.exe>` (par défaut celui du `.venv` de la
racine), `-Bureau <dossier>` (dossier du raccourci) et `-RacineRegistre <chemin>` (racine des clés). Si le dépôt
est déplacé, relancez l'installeur depuis son nouvel emplacement. Sans le `.venv` ou sans `app`, l'installeur
s'arrête et dit ce qui manque.

Sur ce PC, n'installez pas l'installeur `PurePDF-Setup_v<version>.exe` à côté de ce lanceur : il écrit la même
clé `EditeurPDF.Document` et le même raccourci « PurePDF » que `installer.ps1`, et son désinstalleur efface
l'entrée « Ouvrir avec » du lanceur. N'en gardez qu'un ; si l'installeur y a servi, désinstallez-le puis relancez
`installer.ps1` (`docs/installation.md`, « Pas sur le PC du lanceur Python »).

### Autres façons de lancer

* `.venv\Scripts\pythonw.exe -m app "C:\chemin\fichier.pdf"`, depuis la racine du dépôt, ouvre la fenêtre sur ce
  fichier.
* Pendant le chargement, une fenêtre de démarrage montre le logo, la version et l'avancement ; elle disparaît d'elle-même
  dès que l'éditeur est prêt, et ne paraît ni pour les commandes « Assembler » et « Rendre cherchable » de
  l'Explorateur, ni quand une fenêtre déjà ouverte reçoit le fichier.
* Un fichier PDF déposé dans la fenêtre s'ouvre aussi.
* Quand la fenêtre est déjà ouverte, un PDF lancé par l'une de ces voies (« Ouvrir avec », double clic, ligne de
  commande) s'ouvre dans un nouvel onglet de cette fenêtre, au lieu d'ouvrir une seconde fenêtre.

Fermer la fenêtre arrête l'application. Si des modifications ne sont pas enregistrées, quelles qu'elles soient,
la fenêtre « Fermer PurePDF » pose la question avec trois boutons : « Enregistrer » enregistre le document
(« Enregistrer sous » pour un document qui n'a pas encore de fichier) puis ferme, et un enregistrement abandonné
ou en échec laisse la fenêtre ouverte ; « Ne pas enregistrer » ferme sans rien écrire ; « Annuler » ou Échap
laisse la fenêtre ouverte. Sans modification, la fenêtre se ferme sans question.

Les cases de l'outil « Texte » pas encore validées (cadre orange) ne se perdent jamais sans question. Changer de
page ou de tâche, tourner, déplacer ou insérer des pages, « Annuler » et « Rétablir » ne demandent rien : chaque
case reste sur sa page. Supprimer une page qui porte des cases, ou annuler et rétablir ce qui la retire, demande d'abord confirmation, en nommant la page et le nombre de cases. « Enregistrer », « Enregistrer sous » et
Ctrl+S demandent « Appliquer les textes en attente ? » : « Oui » valide toutes les cases puis enregistre, « Non »
les abandonne puis enregistre ; Échap ne fait rien. Fermer la fenêtre, ou l'onglet qui porte ces cases, pose
la même question avec « Annuler » en plus, qui ne fait rien ; à la fermeture, la question des modifications suit.
Ouvrir un autre PDF (« Ouvrir », Ctrl+O, un fichier glissé sur la fenêtre, « Images vers PDF ») ne la pose pas :
il s'ouvre dans un nouvel onglet, et les cases restent dans le leur. Si une case refuse sa
validation, l'action s'arrête : la case reste orange, sa page s'affiche et le message dit pourquoi.

### Désinstaller

Depuis la racine du dépôt, avec les mêmes paramètres que l'installation s'il y en a eu :

```
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\desinstaller.ps1
```

Il retire le raccourci (seulement s'il lance bien ce Python avec `-m app` : un raccourci du même nom vers un autre
programme reste en place) et les clés que l'installeur a posées, rien d'autre. Il retire aussi l'entrée « Ouvrir
avec » d'une ancienne installation de `EditeurPDF.exe`, s'il la trouve.

## L'exécutable, pour un autre PC

L'exécutable porte la version dans son nom : `PurePDF_v<version>.exe`, par exemple `PurePDF_v1.02.exe`.
Sur ce PC, jusqu'au 16 novembre 2026, le Contrôle intelligent des applications de Windows bloquait
`PurePDF_v<version>.exe` (message « Une stratégie de contrôle d'application a bloqué ce fichier ») ; le
17 novembre 2026, une construction non signée y a fini avec le code 0, Windows laissant démarrer l'exe, pour une
raison non confirmée (`docs/installation.md`). L'exécutable sert donc d'abord sur un autre PC, dont Windows le
laisse démarrer ; sur ce PC, le lanceur Python ci-dessus reste la voie sûre. La construction le signe quand le
certificat auto-signé existe, ce qui ne lève pas un blocage du Contrôle intelligent.

La voie normale d'export est l'installeur `PurePDF-Setup_v<version>.exe`, que la même construction produit dans
`packaging\dist\` : il se copie sur l'autre PC et s'y installe hors ligne par double clic. Joignez-y toujours
l'installation par Python, `PurePDF-Python_v<version>.zip`, livrée par `packaging\build_client.py`, pour un PC où
le Contrôle intelligent bloque l'exe, et selon le PC cible le fichier `.cer` du certificat ou le programme
d'installation de WebView2. `docs/installation.md` dit comment construire l'installeur, ce qu'il faut sur ce PC
(Inno Setup 7), ce qu'il pose, ce que retire son désinstalleur, quand joindre chacun de ces fichiers, et décrit
l'installation par Python.

Pour le construire, depuis la racine du dépôt, avec le Python du `.venv` du projet :

```
.venv\Scripts\python.exe packaging\build.py
```

La construction dure environ une minute et demie (mesuré : 80 secondes sur ce PC, installeur compris). Elle produit le dossier `packaging\dist\PurePDF\` (ignoré par git), qui
contient `PurePDF_v<version>.exe`, `PurePDF_v<version>.pkg` (le code de l'application), le dossier `_internal` (Python et les
bibliothèques), le dossier `tessdata` (langues de l'OCR), `LICENSE.txt` (licence de PurePDF), `LICENCES.txt` (celles des
composants) et `SOURCE-FINGERPRINT.txt` (empreinte du
code d'où vient la construction). La construction est reproductible : à version égale, l'exécutable a la même empreinte quel
que soit le code, qui va dans le `.pkg`. Une fois construit, l'exécutable est lancé une fois sans fenêtre
puis arrêté, pour vérifier que Windows le laisse démarrer. S'il démarre, la construction finit avec le code 0 et
écrit `SOURCE-FINGERPRINT.txt` en dernier, comme sur ce PC le 17 novembre 2026. Si Windows le bloque, comme sur ce
PC jusqu'au 16 novembre 2026, la construction s'arrête en le disant (code de sortie 3) et renvoie au lanceur
ci-dessus : le dossier est bien construit, mais `SOURCE-FINGERPRINT.txt` n'y est pas écrit ; l'installeur, compilé
avant ce contrôle, est produit quand même.

Options :

* `--dist <dossier>` place le dossier construit ailleurs ; un dossier existant n'est remplacé que s'il contient
  déjà un `PurePDF_v<version>.exe`, ou un exécutable de l'ancien nom, `EditeurPDF` (construction précédente).
* `--tessdata <dossier>` désigne le dossier qui contient `fra.traineddata` et `eng.traineddata`. Sans cette option,
  la construction prend la variable `EDITEUR_PDF_TESSDATA`, puis le premier dossier `tessdata` trouvé en remontant
  depuis `packaging\`. Sans aucun dossier valable, elle s'arrête et le dit.

Sans installeur, le dossier construit se copie aussi tel quel où l'on veut : il n'a besoin ni de Python ni du
dépôt. La reconnaissance du
texte échoue quand le chemin du dossier de l'application contient un accent (par exemple `C:\Outils\Éditeur`) :
copiez l'exécutable dans un dossier dont le chemin n'a pas d'accent, et gardez de même le dépôt hors d'un tel
chemin. Il ne marche que
sous Windows, avec le moteur WebView2 de Microsoft (présent sur Windows 10 et 11 à jour). Sur l'autre PC, un double
clic sur `PurePDF_v<version>.exe` ouvre la fenêtre vide, et `PurePDF_v<version>.exe "C:\chemin\fichier.pdf"` l'ouvre sur ce
fichier. Les scripts `installer.ps1` et `desinstaller.ps1` ne posent que le lanceur Python de ce PC, pas
l'exécutable.

## Sur un Mac

PurePDF tourne aussi sur un Mac à processeur Apple (M1 ou plus récent) avec macOS 13 (Ventura) ou plus
récent. Il n'existe pas d'application `.app` : elle ne se construit que sur un Mac. On envoie à la place un kit,
`PurePDF-Mac_v<version>.zip`, qui contient l'éditeur, un Python pour macOS et tous ses paquets. Le kit ne demande
ni compte, ni mot de passe administrateur, ni connexion à Internet.

### Construire le kit

Sur ce PC, depuis Git Bash, à la racine du dépôt :

```
.venv/Scripts/python.exe packaging/build_mac.py
```

Le premier passage télécharge le Python pour macOS (python-build-standalone, vérifié par son empreinte) et les paquets
pour macOS (PyPI), puis les garde dans `tmp/mac-cache/` ; `--offline` reconstruit sans réseau à partir de ce cache.
Le kit va dans `versions/mac/`, avec son empreinte SHA256 dans `versions/mac/SHA256SUMS.txt`. Il pèse environ
190 Mo.

### Ce que fait la personne qui reçoit le kit

1. Elle décompresse le zip et range le dossier où elle veut.
2. Elle double-clique sur « PurePDF.command ». macOS refuse la première fois un programme qui ne vient pas de
   l'App Store : `LISEZMOI.txt` explique comment passer cet avertissement (clic droit puis « Ouvrir » sur macOS 13
   et 14, « Ouvrir quand même » dans Réglages Système sur macOS 15).
3. Le premier lancement installe l'éditeur dans le dossier du kit, en une à deux minutes ; les suivants sont
   immédiats. Une fenêtre de Terminal reste ouverte à côté de l'éditeur.
4. Pour un essai, « Fiche d'essai.txt » liste une vingtaine de gestes, et « Relevé pour le développeur.command »
   rassemble dans un zip la fiche remplie, les journaux, la version de macOS et le modèle de la puce, sans aucun PDF.

### Mettre à jour le kit

Le kit se met à jour comme la version Windows : une fois par jour, ou à la demande dans « À propos », PurePDF lit
sur GitHub si une version plus récente existe. « Mettre à jour » télécharge le nouveau kit (environ 200 Mo). Après
« Installer maintenant » ou « Installer à la fermeture », la fenêtre de Terminal remplace les fichiers du dossier,
puis rouvre PurePDF et vos documents. Vos réglages restent en place.

* Si la nouvelle version ne démarre pas, la précédente est remise en place toute seule. Si elle se fige et que
  vous forcez sa fermeture, le lancement suivant vous propose de revenir à la précédente.
* Si une autre fenêtre de PurePDF est ouverte, l'installation attend que toutes soient fermées.
* Un document que vous aviez rangé parmi les fichiers de PurePDF n'est pas perdu : il passe dans « Fichiers
  gardés », à côté de « PurePDF.command ».
* Le dossier garde le nom qu'il avait à la décompression, même si ce nom porte un ancien numéro.
* Si le dossier est protégé en écriture, « À propos » le dit et rien n'est téléchargé.
* Les kits jusqu'à la version 1.48 ne savent pas se mettre à jour : il faut télécharger une fois le kit suivant.

Pour désinstaller, on jette le dossier. L'éditeur ne laisse ailleurs que ses préférences, dans
`~/Library/Application Support/EditeurPDF/`.

### Ce qui change sur un Mac

* Les raccourcis utilisent la touche Cmd (⌘) : ⌘O ouvre, ⌘S enregistre, ⇧⌘S enregistre sous, ⌘Z annule, ⇧⌘Z
  rétablit, ⌘W ferme, ⌘ + molette agrandit. Les bulles d'aide les écrivent ainsi.
* Les fenêtres d'ouverture, d'enregistrement et d'impression sont celles du Mac. L'impression ne part que du premier
  onglet : pour imprimer un autre document, fermez les autres onglets ou ouvrez-le en premier.
* Un second lancement de l'éditeur ouvre une seconde fenêtre, au lieu d'un onglet de la première comme sous
  Windows.
* Un PDF sur un partage réseau s'ouvre depuis le dossier où le Finder monte le partage (`/Volumes/<partage>/...`),
  comme un fichier du Mac.
* Les polices de remplacement (Arial, Times New Roman, Courier New) sont celles de macOS ; une police absente est
  remplacée par la police du même genre de PDF.

## La fenêtre

La fenêtre montre de gauche à droite : les vignettes des pages, la page au centre, puis le panneau de la tâche
choisie et, tout à droite, le rail des tâches.

### Replier les volets

Chaque volet se replie contre son bord pour laisser toute la largeur à la page : la flèche en haut à droite du volet de gauche (« Replier le volet de gauche ») le replie à gauche, la flèche en haut à droite du panneau (« Fermer le panneau ») le replie à droite. Une petite languette reste alors au bord de la page, avec une flèche vers l'intérieur : un clic sur elle rouvre le volet (« Rouvrir le volet de gauche », « Rouvrir le panneau »). Flèches et languettes se prennent aussi au clavier, par Tab puis Entrée.

L'éditeur retient d'un lancement à l'autre quels volets sont repliés, ainsi que la place, la taille et l'état de la fenêtre (normale, agrandie ou en plein écran). F11 passe en plein écran, et F11 encore en fait sortir. En plein écran, amenez la souris tout en haut de l'écran : trois boutons s'affichent à droite, « Réduire », « Quitter le plein écran » et « Fermer PurePDF ». Ils s'affichent aussi quelques secondes au passage en plein écran. Si la fenêtre était sur un écran débranché depuis, elle s'ouvre au centre de l'écran principal.

### Au doigt

Sur un écran tactile, le doigt fait ce que fait la souris : il déplace ou redimensionne une zone de texte, une image, une zone à masquer ou un champ, sélectionne un texte sous « Sélectionner », fait défiler la page sous « Main » et change l'ordre des pages par un appui long sur une vignette, qui pâlit alors, puis un glissé ; ailleurs, glisser le doigt fait défiler la page.

### À deux doigts

Sur un écran tactile, écartez deux doigts sur la page pour zoomer et rapprochez-les pour dézoomer : le point entre les doigts reste sous eux, comme avec Ctrl et la molette.

### Écran vide

Sans document, le centre montre un grand bouton « Ouvrir un PDF » et rappelle qu'on peut aussi déposer un PDF depuis
l'Explorateur de fichiers. À côté, le bouton « Nouvelle page vierge » crée un document d'une page vierge, comme l'icône de la barre du haut (voir ci-dessous).

### Les pages au centre

Les pages du document se suivent de haut en bas, comme dans un lecteur de PDF : la molette passe du bas d'une page
au haut de la suivante sans saut, et remonte de même. Seules les pages proches de la vue sont dessinées : un document
de plusieurs centaines de pages s'ouvre et défile sans attendre.

La page courante, celle sur laquelle agissent les outils et les commandes de « Pages », suit la page la plus visible.
Quand la molette s'arrête, la page qui occupe la plus grande hauteur de la vue devient courante, sans que rien ne bouge
à l'écran ; le compteur « Page n / N » et la vignette en surbrillance la suivent. Tant qu'un bloc de texte ou un mot
choisi est ouvert dans le panneau, la page courante reste la sienne, même quand la molette montre d'autres pages.

Un clic sur une autre page la rend courante, à sa place. Avec un outil armé (« Texte », « Image », « Signature »,
« Cocher », « Corriger le texte », mot d'un scan), le même clic agit sur la page cliquée, au point visé ; si un texte
est en cours dans le panneau, l'éditeur demande d'abord s'il faut l'abandonner.

Le zoom et « Ajuster à la largeur » redimensionnent toutes les pages et gardent en haut de la vue le même endroit de
la page courante ; « Ajuster à la largeur » prend la largeur de la page courante. Le bouton à sa droite, une loupe
marquée 1:1 (infobulle « Réinitialiser le zoom (100 %) »), remet le zoom à 100 %, comme Ctrl+0, sans changer de page ;
il est grisé quand le zoom vaut déjà 100 %.

### Une page ou deux pages côte à côte

Les pages se rangent d'elles-mêmes côte à côte : autant de pages par rangée que la zone des pages en contient au zoom
courant, au moins une, dans l'ordre du document, à tout zoom, 100 % compris. Sur un écran de 1 920 points, un document
A4 montre donc deux pages côte à côte à 100 % ; une fenêtre plus étroite que deux pages en montre une seule par rangée.
Deux pages de tailles ou d'orientations différentes sont alignées par le haut. En dézoomant, on passe à trois, quatre
pages ou plus par rangée, pour une vue d'ensemble.

Deux boutons voisins de la barre de zoom choisissent l'affichage d'un geste. Celui qui correspond à ce qui est à
l'écran est marqué ; à trois pages ou plus par rangée, aucun ne l'est.

Le bouton « Une page », une seule feuille, montre en entier la page regardée, seule sur sa rangée. Les autres pages se
suivent de haut en bas, une par rangée, même si la fenêtre est assez large pour en montrer deux. Un changement de zoom à
la main (« Zoom avant », « Zoom arrière », « Ajuster à la largeur », Ctrl et la molette, Ctrl+0) rend les rangées
ordinaires.

Le bouton « Deux pages côte à côte », deux feuilles l'une à côté de l'autre, règle d'un geste le
zoom où la page regardée et sa voisine remplissent la largeur (pages 1 et 2, 3 et 4, et ainsi de suite ; la dernière
page d'un document impair reste seule sur sa rangée). Il pose ce zoom, rien de plus : « Zoom avant » et « Zoom
arrière » repartent ensuite du pas voisin. Le bouton est grisé sans document et pour un document d'une seule page.

Ouvrir ou fermer le panneau, ou changer la taille de la fenêtre, ne change pas le zoom : les rangées se refont, et la
page regardée garde sa place à l'écran. « Ajuster à la largeur » donne toute la largeur à une seule page, et
« Réinitialiser le zoom (100 %) » revient à 100 %, où les pages coulent selon la largeur comme à tout zoom.

Le défilement se fait par rangées. Le compteur nomme toutes les pages de la rangée regardée : « Page 3 / 12 »,
« Pages 3 et 4 / 12 », « Pages 1 à 5 / 12 ». Un clic
sur une vignette amène sa rangée en haut de la vue ; les touches Pg Suiv et Pg Préc, comme les liens « Page suivante »
et « Page précédente » d'un PDF, passent à la rangée suivante ou précédente (une rangée d'une page, c'est une page).
Elles agissent sur les pages même juste après un clic sur un bouton, une case à cocher ou un bouton radio, sauf
pendant une saisie ou dans un champ qui se sert de ces touches (zone de texte, liste, champ de texte ou de valeur,
curseur), dans une
fenêtre ouverte, et dans les vignettes, le panneau ou le volet de navigation tant qu'ils ont encore de quoi
défiler dans le sens de la touche : ils défilent alors eux-mêmes.
Un clic sur la page de droite la rend courante : les outils (« Sélectionner », « Texte », « Signature », « Cocher »,
ceux de « Corriger », les champs de « Formulaire ») et les commandes de « Pages » agissent sur la page cliquée, à
droite comme à gauche. Ctrl et la molette zooment autour du point visé, sur la page sous la souris. Les zones de
texte ouvertes, les champs et les poignées restent sur leur page quand on zoome, défile ou que les rangées se refont.

L'affichage ne modifie jamais le PDF.

### Afficher ou masquer les aides visuelles

PurePDF pose sur la page trois aides que le PDF ne contient pas : l'icône verte « Tableau » d'un tableau à copier,
les cadres bleus et verts et la pastille « fx » des champs de calcul, et la teinte bleue des champs de formulaire.
Le bouton « Aides visuelles » de la barre de zoom, un œil, les masque d'un clic et les affiche au clic suivant ; l'œil
barré dit qu'elles sont masquées. Masquées, les champs gardent un fond blanc, leur valeur, la marque des champs
obligatoires et le cadre du champ visé : on les remplit comme avant.

Pour ne plus les voir du tout, coupez « Aides visuelles » dans « Options », rubrique « Sur la page » : les
aides disparaissent et le bouton quitte la barre de zoom ; rallumez-les pour les retrouver. PurePDF retient les deux
choix, le bouton comme l'option, d'une ouverture à l'autre.

Ce n'est qu'un affichage : masquer ou afficher les aides ne change ni le PDF, ni un calcul, ni la saisie dans un champ,
ni l'enregistrement, ni l'impression.

### Le mode « Présentation »

F5, ou la commande « Présentation » de la tâche « Pages », montre le document seul, en plein écran, comme une
présentation PowerPoint : ni volet, ni onglets, ni barre de l'éditeur. La fenêtre passe en plein écran si elle n'y est
pas déjà, et reprend sa taille en sortant. Si vous fermez PurePDF pendant la présentation, il se rouvre comme il était
avant elle.

Le fond autour des pages prend la couleur du thème. Pour un fond noir, ouvrez « Options », rubrique « Apparence »,
et choisissez « Noir » dans « Fond de la présentation ». PurePDF retient ce choix.

Une barre discrète s'affiche en bas de l'écran. Elle s'efface quand la souris ne bouge plus, et revient au premier
mouvement, au toucher ou au clavier. Elle reste affichée tant que la souris est dessus.

Ses deux premiers boutons choisissent le mode :

* **« Présenter »**, la main : la page se regarde et se déplace, aucun clic ne modifie le document. C'est le mode de
  chaque entrée, quel que soit l'outil choisi avant dans l'éditeur.
* **« Modifier »**, le crayon : la barre montre les outils pour remplir, corriger, surligner, raturer et commenter.
  « Remplir » est aussitôt allumé.

La page et les commentaires sont les mêmes dans les deux modes. Un paragraphe ou un mot que vous corrigiez dans
l'éditeur est enregistré dans le document avant l'entrée ; s'il est refusé, PurePDF reste dans l'éditeur et dit pourquoi.

| Bouton | Ce qu'il fait | Au clavier |
| --- | --- | --- |
| « Présenter » | revient à la lecture seule | P, ou Échap |
| « Modifier » | montre les outils et allume « Remplir » | M |
| « Zoom arrière », « Zoom avant » | réduit ou agrandit le document, qui reste centré | moins, plus ; 0 rend la taille de départ |
| « Une page » | une page en largeur | 1 |
| « Deux pages côte à côte » | deux pages par rangée | 2 (3 ou 4 pour trois ou quatre pages) |
| « Remplir » | permet de remplir le formulaire, de cocher ses cases et d'écrire sur la page (« Modifier ») | E ; Échap pour terminer |
| « Corriger » | ouvre le paragraphe cliqué pour changer son texte (« Modifier ») | T |
| « Surligneur » | surligne le texte sur lequel vous glissez, dans la couleur choisie (« Modifier ») | S |
| Pastilles jaune, verte, rose, bleue | choisissent la couleur du surligneur | |
| « Raturer » | barre le texte sur lequel vous glissez (« Modifier ») | R |
| « Commenter » | ajoute un commentaire à l'endroit cliqué, ou sur le texte glissé (« Modifier ») | C |
| « Afficher les commentaires » | montre les commentaires dans les marges, ou les cache ; le chiffre dit combien il y en a | V |
| « Pointeur laser » | un point rouge suit la souris, ou le doigt, sur la page (« Présenter ») | L |
| Numéro de page | la page affichée et le nombre de pages | |
| « Quitter la présentation » | rend l'éditeur | Échap |

* → ↓ Pg Suiv, Espace ou Entrée montrent la page suivante ; ← ↑ Pg Préc ou Retour arrière la précédente ; Début et
  Fin la première et la dernière. La molette ou un doigt défile librement, comme dans l'éditeur.
* Avec une page par rangée, les pages se suivent au défilement ; une page plus large que haute (une diapositive) tient
  entière à l'écran. Avec plusieurs, les flèches passent d'une rangée à la suivante. PurePDF retient le nombre de pages
  côte à côte pour la présentation suivante.
* Ctrl et la molette, ou deux doigts qui s'écartent, changent aussi le zoom. Une page plus grande que l'écran se
  déplace en la faisant glisser à la souris, au doigt, ou par Maj et une flèche.
* La touche d'un outil passe d'elle-même au mode de cet outil. Quand « Remplir » ou « Corriger » est allumé,
  les lettres servent à écrire : choisissez alors l'outil dans la barre.
* Les commentaires affichés dans l'éditeur le sont aussi en présentation, et inversement. Ils se lisent à gauche et à
  droite de la page, à la hauteur de leur endroit ; un trait les y relie. La page rétrécit pour leur faire de la
  place, et reprend toute la largeur quand vous les cachez. Avec deux pages côte à côte, chacune a les siens de son
  côté.
* Cliquez sur un commentaire pour encadrer son endroit et lire son texte en entier. Cliquez sur une bulle ou sur un
  passage commenté pour ouvrir son commentaire, même s'ils étaient cachés.
* En mode « Modifier », les blocs des commentaires se modifient, se colorent et se déplacent comme dans l'éditeur :
  voyez « Les commentaires à côté de la page ». Ctrl+Z revient sur chacun de ces changements.
* Le texte d'une note privée reste masqué tant que vous ne cliquez pas dessus ; PurePDF demande alors son mot de passe
  si la note est verrouillée. Il est masqué de nouveau à la présentation suivante.
* Le pointeur laser ne laisse aucune trace dans le document.
* Le surligneur et la rature prennent des mots entiers ; un clic sur un mot marque ce mot seul. Ctrl+Z annule la
  dernière annotation ou le dernier changement de la présentation.
* Au clavier seul : choisissez le surligneur, la rature ou le commentaire, puis Alt et une flèche pour aller au mot
  voulu, Alt, Maj et une flèche pour en prendre plusieurs, et Entrée pour les marquer.
* Au doigt, un outil choisi remplace le défilement (sauf « Remplir » et « Corriger ») ; deux doigts changent toujours
  le zoom.
* En sortant, si vous avez annoté, PurePDF demande « Garder les annotations ? ». « Oui » les garde dans le document, à
  enregistrer comme toute modification ; « Non » les retire toutes et remet les autres commentaires comme avant.
* Tab entre dans la barre et passe d'un bouton à l'autre, puis d'un commentaire affiché à l'autre ; Entrée ou Espace
  l'actionne. Maj+Tab commence par le dernier commentaire.
* Échap revient d'abord à « Présenter », puis quitte la présentation. L'éditeur revient tel qu'il était : la même page,
  le même zoom, le même outil.

**Remplir pendant la présentation.** « Remplir » s'allume avec « Modifier ». Une fois allumé :

* Les champs du formulaire se remplissent sur place : textes, cases, boutons ronds, listes. Tab passe au champ suivant,
  Maj+Tab au précédent, d'une page à l'autre ; après le dernier champ, Tab entre dans la barre.
* Un clic sur une case seulement dessinée la coche, d'un point dans un rond, d'une coche dans un carré.
* Un clic ailleurs sur la page ouvre un petit texte, écrit avec le style de l'outil « Texte ». Entrée passe à la ligne ;
  un clic ailleurs, Ctrl+Entrée ou Échap l'écrit. Cliquez dessus pour le reprendre ; videz-le pour le retirer.
* Les flèches et la molette changent toujours de page. Les lettres et les chiffres ne commandent plus rien.
* Ctrl+Z revient sur chaque champ, chaque case et chaque texte, jusqu'au début de la présentation, pas au-delà.
* Un clic sur la bulle d'un commentaire l'ouvre, au lieu d'écrire sur la page.
* Échap quitte la saisie, puis « Modifier », puis la présentation. Une saisie en cours est toujours écrite.
* Ce que vous avez rempli reste dans le document, sans question, à enregistrer comme toute modification. « Garder les
  annotations ? » ne porte que sur les annotations : « Non » ne retire rien de ce qui est rempli.
* Si les restrictions du PDF interdisent de le remplir, PurePDF le dit. Pour signer, revenez dans l'éditeur.

**Corriger un paragraphe pendant la présentation.** Passez à « Modifier », puis choisissez « Corriger » :

* Un clic sur un paragraphe, un titre ou un élément de liste l'ouvre sur la page, encadré. Changez son texte ; les
  raccourcis de mise en forme (Ctrl+G, Ctrl+I, Ctrl+U) y marchent aussi.
* Ctrl+Entrée, ou un clic ailleurs, écrit la correction. Un clic sur un autre paragraphe l'écrit et ouvre celui-là. Un
  bouton de la barre l'écrit aussi avant d'agir.
* Échap laisse le paragraphe comme il était, puis revient à « Présenter », puis quitte la présentation.
* Si le nouveau texte est refusé (vide, ou trop long pour la place), le paragraphe reste ouvert et la raison reste
  affichée. Corrigez-le, ou appuyez sur Échap.
* Tant qu'aucun paragraphe n'est ouvert, la page se déplace en la faisant glisser ; la molette, le zoom et les flèches
  marchent comme d'habitude.
* Ctrl+Z revient sur chaque correction, jusqu'au début de la présentation. Dans un paragraphe ouvert, il revient sur la
  frappe.
* Une correction reste dans le document, sans question à la sortie, à enregistrer comme toute modification.
* Au clavier seul : Alt et une flèche choisissent un mot, Entrée ouvre son paragraphe.
* Un texte ajouté avec « Texte » ou « Remplir » se modifie avec « Remplir ». Une page scannée se corrige dans l'éditeur,
  après la présentation.

Les modifications pas encore enregistrées se voient telles quelles en présentation et restent là au retour ; le fichier
n'est pas enregistré.

### Suivre un lien

Au survol d'un lien du PDF, le pointeur devient une main et une bulle dit où il mène : « Page 12 », le nom de la
destination, l'adresse internet ou le nom du fichier. Un clic suit le lien :

* **Une page du document** : la page s'affiche à l'endroit et au zoom que le lien demande (toute la page, la largeur,
  un cadre précis), comme dans Adobe Reader.
* **Une adresse internet** : l'Éditeur demande « Ouvrir https://… dans votre navigateur ? ». Seul « Ouvrir » l'ouvre,
  dans votre navigateur habituel ; « Annuler » ou Échap ne font rien. Une adresse de messagerie (`mailto:`) s'ouvre de
  même dans votre messagerie. Seules les adresses `http`, `https` et `mailto` s'ouvrent.
* **Un autre PDF** : il s'ouvre dans un nouvel onglet, à la page visée. Un fichier absent est signalé dans les
  messages.

Un glisser qui part d'un lien sélectionne le texte comme d'habitude : seul un clic sans mouvement suit le lien.

Avec un outil qui pose ou corrige quelque chose (« Texte », « Corriger le texte », les outils de « Formulaire »…),
un clic garde son effet habituel : pour suivre un lien sous cet outil, faites **Ctrl+clic**.

Certains liens ne sont jamais suivis, par sécurité, et un message dit pourquoi : un lien qui lance un programme, un
lien qui exécute un script, une adresse d'un autre type (`javascript:`, `file:`…), un fichier qui n'est pas un PDF,
un PDF placé sur un autre ordinateur du réseau (ouvrez-le vous-même avec « Ouvrir »). Un lien qui mène à une page
absente le dit aussi : « Ce lien mène à une page qui n'existe pas. ».

### Revenir en arrière

« Précédent » (Alt+Gauche) ramène à la page, à l'endroit et au zoom d'avant le lien ou le signet suivi ; « Suivant »
(Alt+Droite) y retourne. Les deux boutons sont au début de la pastille du zoom, en bas de la page. Chaque onglet garde
son propre historique, qui repart de zéro quand un autre document s'y ouvre.

### Sélectionner et copier

L'outil « Sélectionner », une flèche dans la barre du haut à droite de « Rétablir », est actif dès qu'un document
s'ouvre : son bouton est alors enfoncé. Choisir un autre outil (« Texte », « Cocher », « Préparer » d'un formulaire…)
le désactive ; quitter cet outil (Échap, ou un clic sur « Sélectionner ») le réactive. Sous cet outil, la souris prend la forme d'un I
sur toute la page, comme dans Word.

* Glisser la souris sur la page sélectionne les mots sous elle ; Ctrl+C les copie dans l'ordre de lecture, une espace
  entre les mots et un retour à la ligne entre les lignes, accents et ligatures rendus en lettres. Maj+clic étend la
  sélection depuis le dernier clic jusqu'au point cliqué. Ctrl+A sélectionne
  tout le texte de la page affichée.
* Tout le texte se copie : texte du PDF en toute police, texte tourné, textes ajoutés par « Texte », valeurs des
  champs d'un formulaire, notes visibles. Un document qui interdit la copie se copie quand même.
* L'éditeur lit une page scannée dès l'ouverture, en arrière-plan : « Lecture du texte de la page N… » s'affiche
  en bas à gauche, la page affichée d'abord, puis les autres, et l'éditeur reste utilisable pendant ce temps. Ce
  texte ne sert qu'à la sélection : rien n'est écrit dans le PDF, qui n'est pas marqué modifié. Pour enregistrer le
  texte d'un scan dans le fichier, « Reconnaissance Textuelle du document (OCR) » garde son rôle. Sans les fichiers de langue de l'OCR,
  une page scannée n'a rien à sélectionner.
* Un clic droit sur la page ouvre le menu de l'outil : « Copier » sur une sélection ; dans un tableau, « Copier le
  tableau » et « Enregistrer le tableau en CSV… » ; sur une image, « Copier l'image » et « Enregistrer l'image
  sous… » ; partout, « Copier tout le texte du document », pages séparées par une ligne vide. Le menu se parcourt
  avec les flèches et Entrée, et se ferme par Échap, un clic ailleurs ou la molette.
* Un tableau copié se colle comme un vrai tableau dans Word, Excel ou LibreOffice, et comme du texte à tabulations
  ailleurs. Le fichier CSV est en UTF-8, cellules séparées par des points-virgules : Excel l'ouvre avec ses accents.
  Une cellule qui commence par `=`, `+`, `-` ou `@` y est écrite avec une apostrophe devant : Excel la montre comme du
  texte et ne la calcule jamais. Un nombre signé, comme `-12,50`, reste un nombre. Un tableau copié est protégé de même.
  Une sélection qui couvre des cellules copie aussi un tableau.
* Une icône verte, suivie de « Tableau », se place au-dessus du coin gauche de chaque tableau ; l'icône reste seule
  quand la place manque. Au survol, tout le tableau se colore. Un clic sur l'icône, ou Entrée au clavier, ouvre son
  menu : « Copier le tableau entier » ; « Copier le tableau de cette page », si le tableau a plusieurs pages ;
  « Copier le tableau en entier en texte », sans mise en forme, une tabulation entre les colonnes ; « Enregistrer pour
  Excel… », un classeur .xlsx ; « Enregistrer en CSV… ». L'icône n'est ni imprimée ni écrite dans le PDF.
* Un tableau qui continue sur les pages suivantes se copie et s'enregistre comme un seul, son en-tête de colonnes gardé
  une fois, même par le clic droit. L'icône affiche alors « Tableau, 3 pages » sur la première page, et « Suite du
  tableau » sur les autres. Les pages sont réunies quand les colonnes sont les mêmes et que seul un en-tête ou un pied
  de page sépare les morceaux. Une ligne coupée par le changement de page reste en deux lignes : recollez-la à la main.
* L'éditeur lit aussi un tableau posé comme une image dans une page de texte : son icône apparaît après quelques
  secondes. Relisez les chiffres d'un tableau scanné ou en image avant de vous en servir : la lecture peut se tromper.
* **Tableaux d'un scan ou d'une photo** : PurePDF redresse la page couchée, à l'envers ou un peu penchée pour la lire,
  sans rien changer au document, puis retrouve les traits, les cases réunies et le texte de chaque case. Un tableau sans
  traits est reconnu quand ses colonnes sont bien alignées. PurePDF lit aussi la photo d'une feuille posée sur
  un fond plus sombre, nette et prise de près.
* « Reconnaissance Textuelle du document (OCR) » lit elle aussi un tableau à traits case par case. Son icône apparaît
  ensuite avec l'outil « Sélectionner », même dans un PDF fait par « Microsoft Print to PDF ».
* **Ce que PurePDF ne lit pas** : l'écriture à la main. Le tableau garde alors ses cases, vides, et un message le dit à la
  copie et à l'enregistrement. Un message compte de même les cases imprimées restées illisibles : complétez-les vous-même.
  La photo d'un écran donne des erreurs : contrôlez chaque valeur, ou demandez plutôt le PDF d'origine.
* Un tableau mal lu, ou pas trouvé, se relit par l'IA facultative : « Relire le tableau… », dans le menu de son icône
  ou par un clic droit sur le tableau. Voir « Relire un tableau par IA ».
* Dans Excel, « 1 234,56 » devient un nombre. Une valeur douteuse reste du texte, telle qu'elle a été lue.
* La lecture d'un long tableau dit sa page ; « Arrêter » y met fin aussitôt, et rien n'est copié ni enregistré.
* « Copier l'image » copie l'image telle qu'elle est dans le PDF, à sa résolution d'origine, transparence gardée.
  Quand plusieurs images se superposent, la première est celle du dessus, et un autre clic droit au même endroit
  passe à la suivante. « Enregistrer l'image sous… » propose `<nom du PDF>_page<N>_image<M>`, en .jpg pour une
  photo JPEG, en .png sinon ; la boîte de Windows demande avant de remplacer un fichier.
* Un clic simple sur la page garde son effet habituel : un texte ajouté par « Texte » s'ouvre, un champ de formulaire
  se remplit, une autre page devient courante.

### Barre du haut

* « Nouvelle page vierge » (Ctrl+N), la première icône de la barre, une page avec un signe plus, crée un document
  « Sans titre.pdf » d'une seule page vierge au format A4 portrait, sans boîte de choix. On y ajoute du texte, une
  signature ou des pages comme dans tout PDF. Rien n'est écrit sur le disque avant le premier enregistrement :
  « Enregistrer » ouvre alors « Enregistrer sous », avec le nom proposé « Sans titre.pdf ». Tant qu'on n'y a rien
  fait, la page vierge ne compte pas comme modifiée : la remplacer ou fermer la fenêtre ne pose aucune question.
  L'icône reste active quand un PDF est ouvert : la page vierge s'ouvre alors dans un nouvel onglet, et le PDF
  reste dans le sien, sans question (voir « Plusieurs PDF : les onglets »).
* « Ouvrir » (Ctrl+O) choisit un PDF, qui s'ouvre dans un nouvel onglet quand un document est déjà ouvert. Un PDF
  protégé demande son mot de passe ; un PDF signé numériquement est
  signalé par un bandeau, car toute modification invalide la signature.
* « Enregistrer » (Ctrl+S) écrit le document dans son fichier d'origine. L'écriture passe par un fichier temporaire,
  puis le remplacement : un plantage en cours d'écriture ne détruit pas le PDF. Un PDF protégé garde sa protection
  telle quelle (mot de passe d'ouverture, mot de passe des droits, actions permises), sans question, même s'il a été
  ouvert avec un seul de ses deux mots de passe ou s'il n'a que des restrictions ; le fichier écrit est relu avant
  le remplacement, et si la protection n'a pas pu être gardée, rien n'est écrit et le fichier d'origine reste
  intact. Changer ou retirer une protection se fait dans la tâche « Protection » (voir plus bas).
* « Enregistrer sous » (Ctrl+Maj+S) écrit le document dans un autre fichier ; Windows demande avant de remplacer un
  fichier existant.
* Le menu « Enregistrer » propose aussi deux copies ; le document ouvert ne change pas. « Enregistrer une copie
  allégée… » réduit les grandes images et dit le poids gagné. « Enregistrer une copie protégée… » demande un mot de
  passe, exigé ensuite à chaque ouverture de la copie : sans lui, elle ne s'ouvre plus.
* « Imprimer » (Ctrl+P), l'imprimante à droite de « Enregistrer sous », ouvre la fenêtre « Imprimer » : imprimante,
  pages, mise en page, papier, et l'aperçu de chaque feuille (chapitre « Imprimer »). Le document s'imprime tel qu'il
  est affiché, modifications non enregistrées comprises. Le bouton reste inactif tant qu'aucun document n'est ouvert,
  et rien ne quitte le PC.
* « Fermer le document » (Ctrl+W), la croix à droite de l'imprimante, ferme le document de l'onglet montré : avec
  plusieurs onglets, son onglet disparaît ; le dernier document fermé ramène l'écran d'accueil. S'il a des modifications non enregistrées, l'éditeur demande d'abord s'il faut les abandonner. Si le
  document est occupé par un long calcul, un message le dit ; l'éditeur le ferme, ou pose cette question, dès la fin de ce calcul.
* « Annuler » (Ctrl+Z) et « Rétablir » (Ctrl+Y), deux flèches, défont et refont les opérations, une à une. Leur
  infobulle nomme l'opération concernée.
* Au milieu de la barre, le nom du document ouvert, suivi de « modifié » tant qu'il a des modifications non
  enregistrées.
* À droite, « Rechercher » (Ctrl+F) cherche dans le document et parmi les commandes (voir « Chercher dans le
  document et lancer une commande »), puis « Partager » remet une copie du document à une autre application, à
  votre messagerie ou au presse-papiers (voir « Partager le document »).
* « Main », juste après « Sélectionner », fait défiler le document en le tirant, comme une feuille sur une table : appuyez sur la page puis glissez, dans tous les sens. Le curseur devient une main ouverte, puis fermée tant que le bouton reste enfoncé. La main ne sélectionne rien et ne modifie rien. Échap, un second clic sur « Main » ou le choix d'un autre outil la quitte.

### L'historique d'annulation

L'historique d'annulation de chaque document ouvert garde au plus 512 Mo de copies du document, et toujours les cinq dernières opérations, quel que soit leur poids. Au-delà, les opérations les plus anciennes restent faites mais ne peuvent plus être annulées : un message le dit la première fois, puis quand « Annuler » revient à la plus ancienne opération gardée. Le plafond se mesure après chaque nouvelle opération, pas pendant une série d'annulations : annuler puis rétablir ne fait jamais perdre un « Rétablir ».

### Plusieurs PDF : les onglets

Chaque PDF s'ouvre dans son propre onglet, dans la même fenêtre. Dès que deux documents sont ouverts, une barre
d'onglets paraît tout en haut : un onglet par document, avec le nom du fichier, un point orange tant qu'il a des
modifications non enregistrées, et une croix pour le fermer ; le chemin complet s'affiche au survol. L'onglet montré
se distingue des autres ; quand les onglets ne tiennent plus dans la largeur, la barre défile et garde l'onglet montré
en vue. Avec un seul document, la barre ne paraît pas.

* « Ouvrir » (Ctrl+O), un PDF déposé sur la fenêtre et un PDF ouvert depuis l'Explorateur de fichiers (double clic,
  « Ouvrir avec ») ouvrent un nouvel onglet, qui devient l'onglet montré. Quand l'éditeur est déjà ouvert,
  l'Explorateur lui passe le fichier au lieu d'ouvrir une seconde fenêtre. Un onglet vide (sans document) est
  réutilisé, et un PDF déjà ouvert montre son onglet au lieu d'en ouvrir une seconde copie.
* « Nouvelle page vierge » (Ctrl+N) et « Images vers PDF » ouvrent aussi leur document dans un nouvel onglet quand
  l'onglet montré a déjà un document.
* Changer d'onglet : un clic sur l'onglet, Ctrl+Tab (le suivant), Ctrl+Maj+Tab (le précédent), Ctrl+1 à Ctrl+8 (du
  premier au huitième), Ctrl+9 (le dernier). Au clavier, Tab atteint la barre, puis les flèches gauche et droite,
  Début et Fin passent d'un onglet à l'autre. Chaque onglet est rendu tel qu'on l'a laissé : page, zoom,
  défilement, outil, sélection, zones de texte ouvertes et historique d'annulation.
* « Annuler », « Rétablir », « Enregistrer », « Imprimer », « Protection », « Sélectionner » et les autres commandes
  n'agissent que sur le document de l'onglet montré ; « Enregistrer sous » propose le nom de ce document.
* Fermer un onglet : sa croix, un clic du bouton du milieu de la souris, Ctrl+W, ou Suppr quand l'onglet a le focus
  du clavier. Un document modifié pose d'abord la question de « Fermer le document » ; refusée, l'onglet reste. Le
  dernier onglet ne disparaît pas : son document se ferme, et la fenêtre revient à l'écran d'accueil.
* Fermer la fenêtre pose la question de fermeture dans chaque onglet modifié, l'un après l'autre, en montrant
  l'onglet concerné ; « Annuler » à l'une d'elles garde la fenêtre et tous ses onglets.
* Chaque onglet a son propre programme de traitement (voir « Un document qui ne répond plus ») : un document qui ne
  répond plus ne bloque que son onglet, et « Fermer de force » ne ferme que lui ; les autres onglets restent
  utilisables et gardent leurs modifications. Chaque onglet occupe environ 275 Mo de mémoire : 85 Mo pour son
  programme de traitement, et 190 Mo pour la lecture des tableaux de « Sélectionner », qui démarre une fois sa page
  affichée. Un nouvel onglet montre sa première page en moins d'une seconde (mesuré sur dix onglets ouverts ensemble).

### Le volet de navigation : « Pages » et « Signets »

La colonne de gauche a deux onglets dans son en-tête, comme dans Adobe Reader : « Pages », les vignettes, et
« Signets », la table des matières du PDF. Un PDF s'ouvre toujours sur « Pages », qu'il ait des signets ou non ;
un clic sur « Signets » les montre, et pour un PDF sans signet l'onglet dit « Ce document n'a pas de signet. ».

Les signets s'affichent avec leurs niveaux, et en face de chacun le numéro de sa page. Un triangle replie ou déplie un
niveau, comme le PDF le prévoit à l'ouverture. Un clic sur un signet va à sa destination, comme un lien, et le volet
reste ouvert pendant la lecture. Le signet de la partie affichée est surligné et suit le défilement. Au clavier :
flèches haut et bas pour passer d'un signet à l'autre, droite et gauche pour déplier et replier, Entrée pour y aller.

Le premier bouton de la barre du zoom, en bas de la page, masque le volet, pour lire en pleine largeur, et le rouvre (« Afficher le
volet de navigation »). Tirez le bord droit du volet pour l'élargir ou le rétrécir. Chaque onglet de document garde
son propre volet : onglet choisi, signets dépliés, largeur, ouvert ou masqué.

La liste des signets de « Structure » reste un simple relevé, sans clic.

Dans « Pages », un clic sur une vignette amène sa page en haut de la vue et la rend courante, Ctrl+clic en
sélectionne plusieurs. Au survol d'une vignette (ou quand elle a le focus du clavier, puis Tab), un bouton « … » en
haut à droite, nommé « Actions de la page N », ouvre le menu de la page décrit plus bas, comme un clic droit.

### Rail et panneau

Le rail de droite porte huit tâches, dans cet ordre : « Pages », « Ajouter », « Annoter », « Corriger », « Formulaire »,
« Structure », « Protection » et « Convertir ». Un clic sur une tâche ouvre son panneau, contre le rail : un titre, une phrase qui
dit à quoi sert la tâche, puis ses commandes, chacune avec son icône, son nom et une phrase d'explication. Une seule
tâche est montrée à la fois. Le rail se parcourt au clavier : Tab ou les flèches, Début et Fin, puis Entrée ou
Espace pour choisir.

En bas du rail :

* « À propos » (icône information) ouvre, dans le panneau, le volet « À propos » décrit plus bas ; un second clic
  ou son bouton de retour le ferme.
* « Changer de thème » passe du thème clair (celui du premier lancement) au thème sombre, et inversement. Le
  choix est retenu d'un lancement à l'autre.
* « Options » (icône roue crantée) ouvre la fenêtre des réglages, rangés en six rubriques (voir « La fenêtre
  Options »). La touche Échap la ferme.

La flèche « Fermer le panneau », en haut du panneau, le replie contre le bord droit et rend sa largeur à la page ; la languette « Rouvrir le panneau » le rouvre (voir « Replier les volets »). Dans une fenêtre étroite (1024 pixels de large), replier le panneau laisse toute la place à la page.

### Le volet « À propos »

Le bouton « À propos » du rail ouvre ce volet dans le panneau, même sans document ouvert, et rouvre le panneau s'il
était masqué. Le volet défile dans le panneau et montre, dans cet ordre :

* « Version » : la version en cours (celle du titre de la fenêtre), puis l'historique de chaque version, daté, avec
  ses changements. Cet historique vient du logiciel lui-même. Dessous, « Rechercher une mise à jour » lit la
  dernière version publiée sur GitHub (voir « Mettre à jour PurePDF »).
* « Créateur » : Nerolave.
* « Confidentialité » : tout reste sur le PC, le serveur local n'écoute que `127.0.0.1`, aucune donnée des
  documents ne part sur Internet ; seuls la recherche de mise à jour, une fois par jour, et le téléchargement de la
  lecture des scans par IA, si vous l'installez, passent par GitHub.
* « Raccourcis clavier » : Ctrl+O, Ctrl+N, Ctrl+S, Ctrl+Maj+S, Ctrl+P, Ctrl+W, Ctrl+Z, Ctrl+Y, Ctrl+C et Ctrl+A pour copier et sélectionner le texte de la page, Ctrl+0 pour le zoom à 100 %, Ctrl+Tab, Ctrl+Maj+Tab et Ctrl+1 à Ctrl+9 pour changer d'onglet, Ctrl+clic pour décocher, la molette pour le
  défilement continu, Ctrl+molette pour le zoom, F11 pour le plein écran, Échap pour quitter un outil, Ctrl+Maj+C et Ctrl+Maj+V pour copier
  puis appliquer une mise en forme dans un bloc ouvert ou dans une case de « Texte », Suppr pour supprimer la zone de
  texte sélectionnée. Dans « Préparer », Maj+clic choisit plusieurs champs, Ctrl+glisser les copie, et Échap retire
  les propositions de « Détecter les champs ».
* « Mentions techniques et licences » : PurePDF et PyMuPDF sous AGPL, pywebview et WebView2, Tesseract avec
  les langues `fra` et `eng` (détail au chapitre « Licences »).

Le bouton de retour, un second clic sur « À propos » ou un clic sur une tâche ferme le volet ; le panneau retrouve
alors la tâche et l'état d'avant.

### Suggérez une amélioration

L'ampoule « Suggérer », en bas à droite de la fenêtre, et le bouton « Suggérez une amélioration » de « À propos »
ouvrent la même fenêtre : pour signaler un problème, proposer une idée ou poser une question. PurePDF n'envoie rien
lui-même : il prépare le message, vous le relisez et vous l'envoyez. L'adresse du destinataire,
purepdf.contact@gmail.com, est encadrée au-dessus des boutons, avec « Copier l'adresse ».

1. Choisissez « Problème », « Idée » ou « Autre », donnez un titre, puis décrivez.
2. Regardez la ligne « Joindre » : la version de PurePDF, celle de Windows, la forme du logiciel (version installée,
   version sans installation ou kit Python) et l'échelle d'affichage. Décochez-la pour ne rien joindre, ou cliquez
   sur « Choisir » pour retirer une seule information.
3. Choisissez la voie :

| Bouton | Ce qui se passe | À savoir |
| --- | --- | --- |
| « Par mail » | votre messagerie s'ouvre sur un mail déjà écrit à purepdf.contact@gmail.com | il faut une messagerie réglée sur ce PC |
| « Sur GitHub » | votre navigateur s'ouvre sur un ticket déjà rempli | il faut un compte GitHub, et le message est public |
| « Copier » | le message va dans le presse-papiers | collez-le où vous voulez |

PurePDF n'ajoute jamais le nom, le chemin ni le contenu d'un document. Ce que vous écrivez vous-même part tel quel :
n'y mettez rien de confidentiel, surtout sur GitHub.

Un message trop long n'est jamais coupé : PurePDF dit de combien le raccourcir, et « Copier » reste possible.
La limite est d'environ 1 000 caractères par mail et 2 500 sur GitHub, selon le nombre d'espaces et d'accents.
Le texte saisi reste dans la fenêtre si vous la fermez, jusqu'à la fermeture de l'onglet ou de PurePDF.

### Soutenir PurePDF

« À propos » porte aussi un bouton « Soutenir PurePDF », pour faire un don si l'envie vous en prend. « Offrir un café
avec Ko-fi » ouvre la page de l'auteur dans votre navigateur. Les icônes rondes mènent aux autres moyens : PayPal et
Buy Me a Coffee. « Bitcoin » et « Ethereum » affichent une adresse à
copier et son QR code, à lire avec votre portefeuille. L'adresse Ethereum (ETH) reçoit aussi l'USDT et l'USDC, par le
réseau Ethereum seulement : envoyés par un autre réseau, ils risquent d'être perdus. PurePDF ne voit ni l'argent ni qui le donne, et rien ne change dans le logiciel.

### Mettre à jour PurePDF

Une fois par jour au plus, quelques secondes après l'ouverture, PurePDF lit sur github.com/nerolave/PurePDF le
numéro de la dernière version publiée. Rien n'est envoyé : ni document, ni nom de fichier, ni identifiant. Sans
connexion, rien ne s'affiche, et ni l'ouverture ni la fermeture n'attendent. Dans « À propos »,
sous la version, le bouton « Rechercher une mise à jour » la fait à la demande, et la case « Rechercher les mises
à jour chaque jour », cochée par défaut, la coupe une fois décochée.

La mise à jour automatique existe dans la version installée sur Windows par son installeur et dans le kit Mac (voir
« Mettre à jour le kit »). Le kit Python et un dossier de l'exécutable copié à la main ne lisent rien sur GitHub : « À propos » le dit sous la
version, sans bouton ni case.

Quand une version plus récente existe, un point s'allume sur le bouton « À propos » du rail, et un encadré
s'affiche en tête de cette vue, avec les nouveautés ; aucune fenêtre ne s'ouvre seule.

* « Mettre à jour » télécharge l'installeur, avec sa progression (« 71 Mo sur 115 ») : vous pouvez continuer à
  travailler, et « Annuler » l'arrête.
* « Plus tard » masque l'encadré et le point jusqu'au lendemain ; « Ignorer cette version » les masque pour
  cette version.
* Une fois le fichier téléchargé et contrôlé, « Installer à la fermeture » installe la nouvelle version quand vous
  fermez PurePDF ; « Installer maintenant » ferme PurePDF tout de suite, après la question habituelle pour un
  document non enregistré. L'installation prend quelques secondes, puis PurePDF se rouvre avec les documents qui
  étaient ouverts. « Ne pas installer » annule l'installation prévue.

Rien ne s'installe sans trois contrôles : la signature du fichier de version (faite par le créateur, la clé publique
est dans PurePDF), une version plus récente que la vôtre, et l'empreinte exacte du fichier téléchargé. Un contrôle
qui échoue l'affiche dans l'encadré ; votre version reste utilisable. Seuls HTTPS, le dépôt
github.com/nerolave/PurePDF et les serveurs de téléchargement de GitHub sont acceptés. Vos réglages, signatures
gardées, mentions et fichiers récents restent en place.

Les versions installées avant la 1.43 ne savent pas se mettre à jour : installez la 1.43 à la main une fois.

#### Publier une version (pour le créateur)

PurePDF lit deux fichiers à la racine de la branche `main` du dépôt GitHub :

* `latest.json`, en UTF-8 :

  ```json
  {
    "version": "1.43",
    "release_date": "2026-12-18",
    "download_url": "https://github.com/nerolave/PurePDF/releases/download/v1.43/PurePDF-Setup_v1.43.exe",
    "sha256": "<empreinte SHA-256 de l'installeur, 64 caractères hexadécimaux>",
    "size": 114522357,
    "notes": ["Copier un tableau entier vers Excel", "Ouverture plus rapide des gros fichiers"]
  }
  ```

  `version` : des nombres séparés par des points, comparés nombre par nombre (1.10 est après 1.9).
  `download_url` : l'adresse de l'installeur, sous `https://github.com/nerolave/PurePDF/releases/download/`, nom
  en lettres, chiffres, points, tirets ou soulignés, terminé par `.exe`. `size` : sa taille exacte en octets.
  `notes` : une phrase, ou une liste de 20 phrases au plus, montrées dans l'encadré.
* `latest.json.sig` : la signature de `latest.json`, sur une ligne, en base64. Elle porte sur les octets exacts du
  fichier publié : signez en dernier, et ne touchez plus `latest.json` ensuite.
* `latest-mac.json` et `latest-mac.json.sig` : les mêmes champs et la même clé pour le kit Mac. Seuls changent
  `download_url`, terminé par `.zip` (`PurePDF-Mac_v<version>.zip`, joint à la même publication), `sha256` et `size`.
  Un Mac ne lit que ce fichier, et Windows ne le lit jamais : une version Mac peut être annoncée seule.

La paire de clés se crée une seule fois par `python packaging/signer_mise_a_jour.py cle` : la clé privée va dans
`%APPDATA%\PurePDF-signature\cle_privee.json`, jamais dans le dépôt, et l'outil affiche la clé publique à coller dans
`app/mise_a_jour.py`. Copiez la clé privée sur une clé USB ou un disque rangé à part : perdue, plus aucune
mise à jour ne serait acceptée. Pour chaque version : écrire `latest.json`, puis
`python packaging/signer_mise_a_jour.py signer latest.json`, qui écrit `latest.json.sig` et le vérifie avec la clé
publique de l'application ; publier l'installeur dans la version GitHub, puis les deux fichiers.

### Pastilles et messages

* En bas de la page flotte la pastille du zoom : « Zoom arrière », le facteur de zoom, « Zoom avant », « Une page »,
  « Deux pages côte à côte », « Ajuster à la largeur », « Réinitialiser le zoom », « Aides visuelles » et le compteur
  « Page n / N ». Dans une fenêtre étroite, elle passe sur plusieurs lignes et garde tous ses boutons. Ctrl+molette sur la page zoome aussi, d'un cran du zoom par cran de la
  molette, en gardant sous la souris le point visé.
* Quand un outil attend un clic sur la page (« Texte », une signature à poser, « Cocher », « Corriger le texte »,
  « Modifier la ligne », « Modifier le paragraphe », « Corriger le scan »), une pastille en haut de la page donne
  son nom et une consigne courte, avec « Quitter » : ce bouton, comme la touche Échap, quitte l'outil sans rien
  écrire.
* Chaque message s'affiche dans un bandeau en haut de la page, avec la couleur et l'icône de son niveau. Une réussite
  ou une information s'efface après environ cinq secondes, un avertissement après environ huit ; une erreur reste
  jusqu'à ce que vous la fermiez par sa croix. Tant que la souris est sur un bandeau, ou que le clavier y est (touche
  Tab, puis Échap ou Entrée pour le fermer), aucun ne s'efface. Trois bandeaux au plus s'affichent à la fois : le
  plus ancien laisse sa place au nouveau, mais une erreur ne part que pour une autre erreur. Les bandeaux se placent
  sous l'outil en cours, sans le couvrir.
* Un lecteur d'écran annonce chaque message une fois, et retrouve les 50 derniers dans l'historique « Messages » du
  panneau de droite, qui ne s'affiche plus à l'écran.

### Un document qui ne répond plus

Un PDF très lourd ou abîmé peut occuper l'éditeur longtemps (un formulaire de plusieurs milliers de champs, par
exemple). La fenêtre, elle, répond toujours : chaque document est traité à part, dans un programme à lui, un par onglet,
que la fenêtre lance à l'ouverture de l'onglet et arrête à sa fermeture. Un document qui ne répond plus ne bloque
que son onglet : les autres restent utilisables.

* Sans réponse du document depuis 5 secondes, un bandeau paraît en haut de la page : « Le document ne
  répond plus depuis N s. », le compte avançant chaque seconde. Il part de lui-même dès que la réponse arrive.
* « Attendre » cache le bandeau ; il revient si la réponse manque encore 10 secondes plus tard.
* « Fermer de force » arrête le traitement du document de cet onglet seul, en relance un neuf, et revient à
  l'écran d'accueil de l'onglet en quelques secondes, avec le message « Le document a été fermé de force. ». Il suffit ensuite de rouvrir le PDF.
* Ce qu'on perd : les modifications non enregistrées du document fermé de force, et son historique d'annulation.
  Le bandeau le rappelle par « Les modifications non enregistrées seront perdues. » quand il y en a. Le fichier
  sur le disque, lui, reste tel qu'il était au dernier enregistrement réussi, même si un enregistrement était en
  cours : l'éditeur écrit toujours dans un fichier temporaire avant de remplacer l'original.
* Si le traitement du document s'est arrêté de lui-même, le même bandeau l'annonce, sans « Attendre », avec « Relancer », qui fait comme « Fermer de force ».
* Dans un navigateur (mode `--serve`), le bandeau propose « Attendre » seulement : pour fermer le document,
  fermer l'éditeur puis le relancer.
* À la fermeture de la fenêtre, un enregistrement en cours a encore 10 secondes pour finir ; au-delà, le
  traitement est arrêté et rien de l'éditeur ne reste ouvert sur le PC.

### Mise en forme dans le panneau

Pendant la saisie d'un bloc (« Texte », « Modifier le paragraphe », « Modifier la ligne »), le panneau devient
« Mise en forme » : police, taille, gras, italique, souligné, couleur, alignement et interligne, puis « Annuler » et
« Valider » en bas. Rien ne flotte sur le texte ; le bouton de retour, en haut du panneau, ramène à la tâche.
Dans « Texte », « Modifier le paragraphe » et « Modifier la ligne », le groupe du style porte aussi le pinceau
« Reproduire la mise en forme », décrit au chapitre « Corriger le texte ».

### Barrer et surligner un texte

Deux styles de plus dans la mise en forme du texte : « Barré » trace un trait au milieu des lettres, de la couleur du
texte ; « Surligné » pose un fond de couleur derrière les lettres, sans les cacher.

#### Où sont les boutons

Dans le panneau « Mise en forme », juste à droite du groupe « Style » (Gras, Italique, Souligné, et le pinceau), le
groupe « Barré et surligné » porte trois boutons :

* « Barré » (raccourci Ctrl+Maj+X) ;
* « Surligné » (raccourci Ctrl+Maj+H) ;
* la flèche « Teinte du surlignage », qui ouvre la petite palette.

Ils sont là pour les cases de l'outil « Texte » (tâche Ajouter) comme pour « Modifier la ligne » et « Modifier le
paragraphe » (tâche Corriger).

#### Barrer, surligner

Sélectionnez des lettres, puis cliquez sur « Barré » ou « Surligné » : seules les lettres choisies changent. Sans
sélection, tout le texte de la case change. Le curseur posé sans sélection, le raccourci vaut pour le texte que vous
saisissez ensuite. Les deux styles se cumulent entre eux et avec Gras, Italique, Souligné et la couleur du texte.

La case montre déjà le trait et le fond tels qu'ils seront écrits dans le PDF. Après « Valider », le texte surligné
reste lisible, sélectionnable et copiable comme avant.

#### La palette

« Surligné » surligne en jaune au premier clic. La flèche « Teinte du surlignage » ouvre quatre couleurs claires :
jaune, vert, rose et bleu. Un clic sur l'une d'elles surligne la sélection de cette couleur. La couleur choisie reste
celle des surlignages suivants, jusqu'à la fermeture de l'éditeur. Échap referme la palette sans rien changer.

#### Retirer un style

Sélectionnez les lettres et cliquez de nouveau sur « Barré » ou « Surligné » : le bouton se relâche et le style part.
Une case de l'outil « Texte » rouverte retrouve ses passages barrés et surlignés, avec leur couleur. Une ligne ou un
paragraphe barré ou surligné par l'éditeur et rouvert par « Modifier la ligne » ou « Modifier le paragraphe » les
retrouve aussi, lettre par lettre, boutons enfoncés au curseur : corriger une lettre puis valider les garde. Retirer le
style puis valider récrit le PDF sans laisser de trait ni de fond. Seuls les traits et les fonds que l'éditeur a
écrits sont relus ou retirés : un filet, un fond de cellule ou un surlignage venu d'un autre logiciel reste tel quel,
et n'est pas montré comme un style. Annuler (Ctrl+Z) défait l'écriture, Rétablir (Ctrl+Y) la
remet.

## Les fonctions, bouton par bouton

Chaque fonction est une commande du panneau d'une tâche du rail.

### Pages

Tâche « Pages » du rail : ses commandes agissent sur les pages sélectionnées dans les vignettes.

* « Tourner à gauche » et « Tourner à droite » tournent les pages sélectionnées d'un quart de tour ; la case
  « Tourner toutes les pages », une fois activée, leur fait tourner tout le document au lieu de la seule sélection.
* « Supprimer » retire les pages sélectionnées ; un document garde toujours au moins une page.
* « Insérer un PDF » insère les pages d'un autre PDF après la page affichée (ses signets ne sont pas copiés). Il
  remplace l'ancien bouton « Fusionner » : pour ajouter un PDF à la fin, insérez-le après la dernière page.
  Quand le PDF inséré porte un champ de formulaire dont le nom existe déjà dans le document, ce champ est
  renommé : son nom d'origine suivi de « _2 », ou de « _3 » si « _2 » est déjà pris, et ainsi de suite.
* On déplace une page en faisant glisser sa vignette à la souris : un trait montre où elle ira, Échap ou un
  relâchement hors de la colonne annule. Tenue au bord de la colonne, la vignette la fait défiler. Plusieurs vignettes choisies par Ctrl+clic se déplacent ensemble, et un
  seul Ctrl+Z rend l'ordre d'origine.
* Un clic droit sur une vignette, ou son bouton « … », ouvre un menu : « Tourner à gauche », « Tourner à droite », « Supprimer »,
  « Enregistrer dans un nouveau PDF » et « Insérer un PDF après cette page ». Si la vignette fait partie des pages
  sélectionnées, le menu agit sur toutes ; sinon il agit sur cette seule page, qu'il sélectionne. Il se pilote
  aussi au clavier (flèches, Entrée, Échap pour le fermer).
* « Enregistrer dans un nouveau PDF » écrit les pages visées dans un nouveau fichier, sans changer le document
  ouvert ; il n'existe que dans ce menu.
* La touche Suppr, quand une vignette a le focus, supprime les pages sélectionnées comme « Supprimer ». Elle
  n'agit pas pendant une saisie dans un champ ou dans une fenêtre.
* « Présentation » (F5) montre le document en plein écran, en lecture seule tant que « Modifier » n'est pas choisi : voir « Le mode
  « Présentation » » plus haut.
* « Numéros et tampons », dans la tâche « Ajouter », numérote les pages ou y pose une mention : voir `docs/e53_guide.md`.
* Chaque opération se défait par Ctrl+Z.

### Convertir

Tâche « Convertir » du rail, en deux parties : créer un PDF, exporter ce PDF.

* « Images vers PDF » fait un PDF d'une ou plusieurs images.
* « PDF vers images » écrit les pages en images PNG.
* « PDF vers Word » écrit un document Word (`.docx`) ; la mise en page obtenue est approximative. L'étape et
  l'avancement s'affichent sous le bouton ; vous continuez à lire pendant ce temps, et « Arrêter la conversion »
  l'arrête aussitôt, sans écrire de fichier.
* « Exporter » écrit les pages choisies en texte (`.txt`), en Markdown (`.md`) ou en page web (`.html`).
* « Données du formulaire » écrit les valeurs des champs d'un formulaire dans un fichier `.json`, ou remplit le
  formulaire ouvert depuis un tel fichier : voir `docs/e63_guide.md`.
* Pour un PDF qui interdit la copie de son contenu, « PDF vers images » et « PDF vers Word » demandent d'abord
  s'il faut continuer, car le fichier écrit n'aura pas ces restrictions ; si vous refusez, rien n'est écrit.

### Ajouter par-dessus

Tâche « Ajouter » du rail : poser par-dessus la page, sans toucher au texte.

* « Texte » : cliquez ensuite sur la page à l'endroit voulu (la pastille du haut le rappelle), saisissez le texte,
  puis « Valider ». Le panneau « Mise en forme » règle la police (polices standard du PDF ou polices de Windows), la
  taille, le gras, l'italique, le souligné, la couleur, l'alignement et l'interligne.

  Réglez la mise en forme mot par mot, comme dans un traitement de texte. Sélectionnez quelques lettres, puis
  choisissez un réglage du panneau : seules ces lettres le prennent. Sans sélection, le réglage vaut pour tout le
  texte de la case, comme sur une case sélectionnée par un clic sur son cadre. Ctrl+G (ou Ctrl+B), Ctrl+I et
  Ctrl+U, le curseur posé sans sélection, donnent leur style au texte tapé ensuite. L'alignement et l'interligne
  valent pour toute la case. Le panneau montre la mise en forme du texte au curseur. Un collage n'apporte que le
  texte, dans le style du curseur. Le texte validé garde chaque mise en forme dans le PDF, et la case rouverte la
  rend telle quelle. Un texte tapé ou collé sur une sélection prend la mise en forme de la première lettre
  remplacée, comme dans Word.

  Un texte dont une lettre sortirait de la page est refusé à « Valider » (ou Ctrl+Entrée), y compris sur une page
  tournée : un message le dit, la case reste ouverte avec son texte et sa mise en forme, et rien n'est écrit.
  Réduisez la taille ou raccourcissez le texte, ou déplacez la case par sa poignée « Déplacer » jusqu'à ce qu'il
  tienne dans la page, puis validez de nouveau. Un texte déjà posé, déplacé hors de la page, est refusé de même
  et reste à sa place.

  Le pinceau « Reproduire la mise en forme » sert aussi dans une case. Un clic copie la mise en forme du texte au
  curseur et l'alignement de la case. Un clic sur un mot d'une case, la même ou une autre, sur cette page ou une
  autre, lui donne cette mise en forme ; un clic sur le cadre d'une case la donne à tout son texte. Un clic sur un
  texte déjà posé le rouvre sans rien changer, et le clic suivant dans sa case applique. Échap relâche le pinceau
  sans fermer la case ; quitter l'outil « Texte » ou la tâche « Ajouter » le relâche aussi. Rien n'est écrit dans
  le PDF avant « Valider ».

  Plusieurs cases s'ouvrent à la fois, sur une ou plusieurs pages, chacune avec sa mise en forme : chaque clic
  sur la page en pose une nouvelle, encadrée d'orange tant qu'elle attend. « Valider » et Ctrl+Entrée valident
  la case active seule, qui devient un texte encadré de bleu ; « Annuler » et Échap ferment la case active seule.
  Ctrl+Z rend aussitôt une case neuve fermée ainsi, avec son texte.
  La case active est celle du dernier clic ou celle où le curseur est entré au clavier (Tab, Maj+Tab) : son
  cadre orange est plus épais, entouré d'un halo, et le panneau « Mise en forme » montre ses réglages.
  Dans une case, Ctrl+Z et Ctrl+Y défont et refont la saisie et chaque changement de mise en forme de cette case
  seule. Les cadres ne se voient que
  dans la tâche « Ajouter » ou quand « Texte » est armé, jamais dans le PDF enregistré.

  Un clic sur le cadre d'une case (son bord ou sa poignée « Déplacer ») la sélectionne : le curseur quitte son
  texte et son cadre devient pointillé. La touche Suppr supprime alors la case sélectionnée, sans question, et le
  message « Texte supprimé. » le confirme. Une case pas encore validée disparaît sans rien écrire dans le PDF ;
  Ctrl+Z ou « Annuler » la rétablit à sa place, avec son texte et ses réglages, tant que le document n'a pas
  changé, et Ctrl+Y la supprime de nouveau. Pendant la saisie, dans une case ou dans un autre champ, Suppr efface
  le caractère qui suit le curseur, comme partout dans Windows, et la case reste. Un clic sur la page à côté de
  toute case, sans outil armé, laisse les cases ouvertes mais n'en rend aucune active.

  Le texte posé reste retouchable. Quand aucun outil n'est armé, ou quand « Texte » l'est, le survol d'un tel
  texte l'encadre et la souris devient une main :
  * un clic rouvre sa case à sa place, avec son contenu et tous ses réglages ; « Valider » remplace le texte,
    « Annuler » ou Échap le rend tel qu'il était ;
  * sous l'outil « Texte », glisser le texte (bouton enfoncé, déplacement, relâche) le déplace, comme la poignée
    « Déplacer » de la case ouverte ; un clic sans déplacement ouvre la case. Sous l'outil « Sélectionner »,
    glisser sur ce texte sélectionne ses mots pour les copier et ne déplace rien ;
  * « Supprimer », dans la case ouverte, ou la touche Suppr sur la case sélectionnée par un clic sur son cadre, le
    retire ;
  * chaque ajout, modification, déplacement et suppression se défait par Ctrl+Z et se refait par Ctrl+Y.

  Le texte suit sa page quand on la tourne, la déplace, en insère ou en supprime. Il reste retouchable après
  « Enregistrer », et quand le fichier est rouvert dans l'éditeur ; un autre logiciel (Edge, Acrobat) le montre
  comme un texte ordinaire, qui se sélectionne et se copie. Si sa police n'est plus installée sur le PC, la case
  le dit et la police par défaut la remplace. « Corriger le texte » et « Corriger le scan » ne le modifient pas :
  un clic dessus avec ces outils rappelle de le retoucher avec « Texte ». Les textes posés avant la version qui
  a apporté cette retouche, les signatures et les images restent gravés dans la page à « Valider ».
* « Signature » ouvre la fenêtre « Signature », à deux cadres : « Ma signature » et « Ma date manuscrite ». Le premier
  a trois onglets ; les trois façons de signer sont aussi des boutons du panneau, qui ouvrent la fenêtre sur leur
  onglet. Les onglets se choisissent à la souris ou au clavier (flèches), et Échap ou « Annuler » ferme la fenêtre :
  * « Image » prend l'image d'une signature manuscrite (PNG ou JPEG) choisie sur le PC, et la montre dans le cadre ;
  * « Dessiner » montre un cadre où l'on trace sa signature à la souris, au stylet ou au doigt. Sous le cadre, « Couleur »
    propose trois encres d'un clic (noire, bleu nuit, bleue ; le bleu nuit au départ), puis un quatrième disque,
    « Autre couleur », qui ouvre le choix de couleur de Windows ; « Épaisseur » règle le trait. « Effacer » pour
    recommencer (un cadre vide est refusé). Le tracé devient une image à fond transparent, recadrée sur l'encre ;
  * « Saisir son nom » propose les polices manuscrites installées sur ce PC (Segoe Script, Segoe Print, Ink Free,
    Lucida Handwriting et d'autres quand elles sont présentes), avec un aperçu du nom dans la police choisie, et les
    mêmes encres que « Dessiner ». Le nom est écrit comme du texte, police embarquée : un caractère que la police ne
    sait pas écrire est refusé.

  Dans « Ma date manuscrite », écrivez la date vous-même, à la souris, au stylet ou au doigt. Trois boutons posent
  ensuite ce que vous voulez : « Poser la date seule », « Poser la signature seule » ou « Poser les deux ». Un
  bouton pâle attend encore une écriture : un clic dessus dit laquelle.

  Sur la page, la signature et la date sont deux blocs séparés. Chacun se déplace, s'agrandit, se valide ou
  s'annule seul, pour aller dans sa case. Rien n'est écrit avant « Valider » ; Ctrl+Z retire ensuite l'une puis
  l'autre. Échap abandonne le bloc du dessus, et Ctrl+Z, tant que les deux attendent, les abandonne ensemble. Ce
  n'est pas une signature électronique certifiée. Poser une autre signature ou une autre date valide d'abord ce qui
  attend encore : rien n'est perdu.
* La tâche « Formulaire » du rail remplit les champs d'un formulaire AcroForm, dans son panneau.
* Les mêmes champs se remplissent aussi directement sur la page : chacun est surligné en bleu clair à sa place
  (en gris, et non modifiable, s'il est en lecture seule), suit le zoom et la rotation, et se remplit comme dans un
  formulaire en ligne. Un clic place le curseur, Tab passe au champ suivant et Maj+Tab au précédent ; un texte trop
  long pour le champ s'arrête à sa longueur maximale. Cases à cocher, boutons radio (un seul par groupe), listes
  déroulantes et listes à choix multiple (Ctrl+clic) se choisissent sur place. Ctrl+clic sur une case cochée ou sur
  un bouton radio choisi le décoche : tout le groupe du bouton radio reste alors sans choix, et Ctrl+Z le rétablit
  (un clic simple sur un bouton radio choisi le laisse choisi). L'info-bulle des cases et des boutons radio le
  rappelle. La valeur s'écrit en quittant le
  champ (ou par Entrée dans un champ d'une ligne) ; chaque valeur se défait par Ctrl+Z, et le panneau « Formulaire »
  montre toujours les mêmes valeurs que la page. Après « Enregistrer sous », les valeurs et leur aspect (la coche,
  le point du radio) se retrouvent dans le fichier.
  * Un champ de signature affiche « Signer ici » : un clic ouvre la fenêtre « Signature », et la signature va
    dans le cadre du champ, encore déplaçable avant « Valider ».
  * Un bouton du PDF (« Envoyer », « Imprimer »…) est montré en gris pointillé : il ne fait rien dans l'éditeur.
  * Le JavaScript d'un PDF (calculs automatiques, contrôles de saisie) reste bloqué tant que vous ne l'activez
    pas, et le bandeau en haut du document le dit à l'ouverture ; la section « Le JavaScript d'un PDF »
    ci-dessous explique ce choix. Bloqué, PurePDF fait lui-même les calculs les plus courants et applique
    les formats usuels (nombre, date, code postal), sans exécuter le script du PDF.

### Corriger le texte

Tâche « Corriger » du rail, en deux parties : « PDF de logiciel » et « PDF scanné ». Choisissez l'outil, puis
cliquez sur le texte de la page ; la pastille du haut rappelle l'outil en cours et « Quitter » (ou Échap) en sort.

* « Corriger le texte » (PDF de logiciel) : cliquez sur un mot (Maj+clic étend la sélection sur la même ligne),
  saisissez le nouveau texte, puis « Remplacer ». L'ancien texte est effacé et le nouveau est écrit dans la police
  d'origine quand elle dessine toutes les lettres, sinon dans une police de remplacement, signalée.
* Le bouton « Corriger », un crayon dans la barre du haut à droite de « Sélectionner », lance « Modifier le
  paragraphe » d'un clic, sans ouvrir d'abord ce panneau ; il reste enfoncé tant qu'un outil qui corrige le texte
  est en cours, et un second clic en sort.
* « Modifier le paragraphe » (PDF de logiciel) : cliquez sur un titre, un paragraphe ou un élément de liste
  (Maj+clic ajoute le bloc suivant de la même colonne). Le texte s'ouvre avec sa mise en forme ; le panneau
  « Mise en forme » règle police, taille, gras, italique, souligné, couleur, alignement et interligne. « Valider » (ou Ctrl+Entrée)
  réécrit le bloc ; Échap ou « Annuler » le laisse tel quel. Un texte plus long grandit vers le bas sur une
  zone vide, sinon il est réduit et un message le dit. Un texte tapé ou collé sur une sélection du bloc prend la
  mise en forme de la première lettre remplacée, comme dans Word.
* « Modifier la ligne » : la même chose pour une seule ligne du bloc.
* Le pinceau « Reproduire la mise en forme », dans le panneau « Mise en forme » de ces deux outils, copie la mise
  en forme du texte au curseur : police, taille, couleur, gras, italique et souligné de la lettre qui suit le
  curseur (ou de la première lettre sélectionnée), avec l'alignement et l'interligne du bloc. Un clic le charge
  pour une seule fois : cliquez ensuite sur un mot d'un bloc ouvert, ou sélectionnez quelques lettres, et ce texte
  prend la mise en forme copiée, le bloc son alignement et son interligne. Un double clic le garde chargé pour
  plusieurs mots, même après « Valider » ou « Annuler », sur un autre bloc, une autre page ou dans l'autre outil.
  Échap, ou un nouveau clic sur le pinceau, le relâche. Rien n'est écrit dans le PDF avant « Valider », et Ctrl+Z
  défait chaque application. Au clavier, Ctrl+Maj+C copie la mise en forme au curseur et Ctrl+Maj+V l'applique à
  la sélection, ou au mot sous le curseur. Une police venue d'une autre page du document est reprise telle quelle ;
  une variante absente du document (un gras que la police n'a pas) passe par une police de remplacement, signalée.
* La copie du pinceau est commune à « Corriger » et à « Texte » : copiée dans un bloc ouvert, elle s'applique dans
  une case par Ctrl+Maj+V, et l'inverse. La dernière copie remplace la précédente. Une police propre au document,
  absente de la liste d'une case, n'y passe pas. Les lettres gardent alors leur police, ou prennent la police de la
  liste qui porte le même nom, et un message le signale ; le reste de la copie s'applique.
* « Reconnaissance Textuelle du document (OCR) » lit le texte de chaque page, même une page sans image dont les lettres sont dessinées (un PDF fait par « Microsoft Print to PDF », par exemple). Sur une page qui a déjà du texte, seul le texte encore absent est ajouté ; le texte existant reste tel quel. La reconnaissance pose une couche de texte invisible, reconnue en français et en anglais, sur
  les mots lus. Pendant la lecture, un bandeau en haut de la page donne la part du document déjà lue, par exemple « Reconnaissance du texte en cours : 40 %, 2 pages sur 5 ». Il reste affiché jusqu'à la fin, même quand le panneau est fermé. « Annuler », à droite du bandeau, arrête la lecture, et aucun texte n'est ajouté. Vous pouvez continuer à lire le document et l'enregistrer ; une modification est refusée jusqu'à la fin, avec un message, et votre saisie en cours reste à l'écran. Une valeur saisie dans « Formulaire » ou dans les métadonnées est écrite dès la fin de la lecture. « Rendre le texte modifiable » affiche le même bandeau.
* À l'ouverture d'un PDF dont aucune page n'a de texte, un encart en haut de la page annonce « Le PDF est en mode image » et propose deux gestes. « Identifier le texte », pour rechercher et copier, lance la même lecture que « Reconnaissance Textuelle du document (OCR) » : la page reste une image. « Indexer tout le contenu », pour modifier le texte, s'affiche quand une page est un scan et fait comme « Rendre le texte modifiable » (voir « Un PDF scanné » plus bas). La croix ferme l'encart jusqu'à la prochaine ouverture du fichier. Une page vierge et un PDF dont une partie des pages a déjà du texte n'affichent pas l'encart.
* « Corriger le scan » : après la reconnaissance, cliquez sur un mot de l'image, saisissez le nouveau texte, puis « Remplacer ». Le mot est effacé de l'image, le fond relevé autour de lui, et le nouveau texte écrit à sa place.

#### Un PDF scanné

Un PDF scanné est une image de papier : son texte n'est fait que de points, et les outils de texte ne peuvent pas le
retoucher tel quel. PurePDF repère seul, à l'ouverture, les pages scannées (une image couvre presque toute la
page et aucun texte n'y est écrit). S'il y en a, le panneau « Corriger » l'annonce en tête : « Ce PDF contient
3 pages scannées. », avec le bouton « Rendre le texte modifiable ». Un PDF créé par un logiciel n'affiche rien de plus.

Ce bouton reste là après une simple reconnaissance du texte, parce qu'elle laisse la page en image. Le panneau le
dit alors : « Son texte est reconnu, pour le rechercher et le copier, mais la page reste une image ».

#### Rendre le texte modifiable

1. Ouvrez la tâche « Corriger », puis cliquez sur « Rendre le texte modifiable ». Dans l'encart affiché à
   l'ouverture d'un PDF scanné, « Indexer tout le contenu » fait la même chose.
2. Choisissez « La page affichée » ou « Toutes les pages scannées », puis confirmez.
3. La conversion avance page par page ; la tête du panneau dit quelle page est lue. « Arrêter » l'interrompt sans
   rien changer au document. Pendant ce temps, vous pouvez faire défiler et agrandir les pages ; une modification du
   document attend la fin de la conversion.

Chaque mot lu dans l'image devient du vrai texte, au même endroit, à la même taille et dans la même couleur, en gras
quand le trait l'est. Le fond sous le mot est repeint de la couleur du papier. Le texte prend une police de
remplacement proche de celle du scan : Arial, Times New Roman, ou Courier New pour une lettre tapée à la machine.
Les photos, signatures, tampons, logos et dessins restent dans l'image, intacts.

Un mot mal lu (sous un tampon, collé à un autre mot) reste dans l'image : le message de fin dit combien. Corrigez-le
avec « Corriger le scan ». Un texte écrit de bas en haut dans la marge reste aussi dans l'image, comme un code dont
les zéros et les lettres O se confondent.

Ensuite, « Corriger le texte », « Modifier la ligne », « Modifier le paragraphe » et « Sélectionner » marchent sur
la page comme sur un PDF de logiciel. « Annuler » (Ctrl+Z) défait toute la conversion d'un coup.

Si la conversion ne vous convient pas, le panneau « Corriger » garde deux boutons tant que vous n'avez rien changé
d'autre :

* « Annuler la conversion » rend le scan comme avant.
* « Essayer une IA locale… » annule la conversion, puis relit le scan avec l'IA choisie, « Lecture rapide » ou
  « Analyse poussée ». Ce sont les deux lectures qui relisent aussi les tableaux (voir plus bas). Une IA absente se
  télécharge par son bouton « Installer ». Tout se passe sur le PC : aucun document n'est envoyé.

La fenêtre « Rendre le texte modifiable » propose les mêmes lectures dès le départ, sous « Lecture du texte ».

| Lecture | Temps par page | Pour quoi |
| --- | --- | --- |
| « Lecture ordinaire » | quelques secondes | un scan net |
| « Lecture rapide » | environ 10 secondes | des codes, des petits caractères |
| « Analyse poussée » | environ une minute avec une carte graphique, bien plus sans | un scan difficile |

Même lue par une IA, une page peut contenir une erreur : relisez les montants et les codes.

#### Relire un tableau par IA

Deux lectures par IA, facultatives, relisent un tableau scanné. Tout se passe sur le PC : aucun document n'est envoyé.
Elles existent sur Windows seulement. La tâche « Corriger » les présente sous « Tableaux scannés, lecture par IA » et
dit si chacune est installée ; « Installer dans les options… » ouvre « Options » à la bonne rubrique, « Sécurité et
mises à jour ». Une fois une lecture installée, ce bouton devient « Gérer dans les options… ».

| Lecture | Pour quoi | Temps par tableau | Place |
| --- | --- | --- | --- |
| « Lecture rapide » | un tableau net | quelques secondes, davantage pour un très grand tableau | 0,1 Go |
| « Analyse poussée » | un scan difficile | environ 15 secondes, jusqu'à 40 pour un grand tableau | 1,4 Go |

Pour ouvrir la fenêtre « Relire le tableau » :

* sur un tableau que PurePDF a trouvé, choisissez « Relire le tableau… » dans le menu de son icône verte, ou par un
  clic droit sur le tableau ;
* sinon, cliquez sur « Relire un tableau » dans la tâche « Corriger », puis sur un des tableaux encadrés, ou tracez un
  cadre autour du vôtre. « Toute la page » prend la page entière, sans la souris. Avec l'analyse poussée installée,
  PurePDF cherche lui-même les tableaux d'une page où il n'en connaît aucun.

La fenêtre montre l'image du document d'un côté et le tableau lu de l'autre. La case choisie est encadrée en rouge sur
l'image. Les valeurs douteuses sont surlignées, avec un triangle ; « Valeur suivante » va de l'une à l'autre.
**Une valeur non surlignée peut aussi être fausse** : après une lecture rapide, relisez tout le tableau.

* Corriger une case : cliquez dessus, écrivez, puis Entrée. Échap abandonne la correction. Entrée sur une valeur
  surlignée et juste la valide telle quelle. Au clavier, les flèches passent d'une case à l'autre, Entrée ou F2 ouvre
  la case, et une lettre remplace son contenu.
* Changer de lecture : les deux boutons du haut. Chaque lecture garde son tableau et vos corrections tant que la
  fenêtre est ouverte. Une lecture absente propose de s'installer.
* « Changer le cadre » ferme la fenêtre et vous laisse choisir un autre endroit de la page.
* « Copier » et « Enregistrer en CSV » prennent le tableau corrigé, sans aucune formule.
* « Écrire dans le PDF » corrige le texte caché du scan, celui que lisent la recherche et la copie. L'image de la page
  ne change pas, et Ctrl+Z annule l'écriture. Si le texte de la page n'a jamais été reconnu, PurePDF le reconnaît en
  même temps, en quelques secondes. Une page qui contient déjà du vrai texte à cet endroit est refusée.
* « Fermer » ne garde rien ; si vous aviez corrigé des cases, PurePDF demande d'abord.

#### Quand préférer « Corriger le scan »

Pour changer un seul mot en gardant l'allure exacte du scan, « Corriger le scan » est le plus fidèle : le mot est
repeint dans l'image, le reste de la page ne bouge pas. « Rendre le texte modifiable » convient pour retoucher des
lignes et des paragraphes entiers, au prix d'une police de remplacement.

Si vous cliquez avec un outil de texte sur une page scannée, l'Éditeur vous propose les deux voies : « Cette page
est un scan. Rendre son texte modifiable ? », ou « Corriger le scan » pour un seul mot.

### Structure et protection

La tâche « Structure » du rail montre, dans cet ordre :

* « Métadonnées » : titre, auteur, sujet, mots-clés, application et producteur, modifiables, puis
  « Appliquer les métadonnées » ; les dates de création et de modification se lisent seulement.
* « Protection » : si le document est protégé, par quelle méthode, et si ses mots de passe sont connus, en lecture
  seule. Aucun mot de passe n'est jamais affiché. Poser, changer ou retirer une protection se fait dans la tâche
  « Protection » du rail (voir plus bas).
* « Caviardages en attente » : les zones à masquer posées et pas encore appliquées, page par page.
  « Appliquer » (ou « Tout appliquer ») efface le contenu sous ces zones, après confirmation ; l'effacement devient
  définitif à l'enregistrement. « Retirer » (ou « Tout retirer ») ôte les zones sans rien effacer.
  Un champ que touche une zone appliquée perd sa valeur partout où il s'affiche.
* « Signets », « Polices » et « Objets » : la table des signets, les polices du document et un relevé de son
  contenu (version, nombre de pages, d'images, d'annotations, pièces jointes, chiffrement, signature numérique), en
  lecture seule.

### Protection

La tâche « Protection » du rail, sous un cadenas, règle en une fois le mot de passe, les actions permises et le
filigrane du PDF ouvert, puis écrit le résultat dans un fichier. Elle montre, dans cet ordre :

* « État actuel » : protégé ou non, la méthode de chiffrement, si les mots de passe sont connus de l'application,
  et les actions que le fichier permet.
* « Mot de passe des droits actuel » : dès que le PDF est protégé (par un mot de passe d'ouverture, ou par des
  restrictions seules), même si l'application connaît déjà ce mot de passe. Pour changer ou retirer sa protection, saisissez ici son mot de passe des droits actuel, ou son mot de passe unique s'il n'en a qu'un : l'application le vérifie une seule fois sur le fichier, à l'enregistrement, et refuse s'il manque ou s'il est faux, sans rien écrire. Un PDF non protégé ne le demande pas.
* « Mot de passe » : le mot de passe d'ouverture, celui qu'on tape pour lire le PDF. « Aucun » écrit un fichier
  qu'on ouvre sans mot de passe ; « Garder l'actuel » (proposé quand l'application le connaît) garde celui du
  fichier ; « Nouveau » en pose un, tapé deux fois, de 1 à 40 caractères (lettres sans accent, chiffres, espaces ou
  signes du clavier).
* « Actions permises » : « Imprimer », « Copier le texte », « Modifier » et « Annoter et remplir les formulaires ».
  Une case décochée retire cette action à quiconque ouvre le PDF dans une visionneuse qui respecte les
  autorisations (Edge, Acrobat) ; elle demande alors un « Mot de passe des droits », tapé deux fois, distinct du
  mot de passe d'ouverture : lui seul lèvera plus tard ces restrictions.
* « Filigrane » : « Ajouter un filigrane » pose un texte au centre des pages, avec son « Corps du texte (points) » (8 à 200),
  sa « Teinte », son « Opacité (%) » (5 à 100) et son « Angle (degrés) » (de -180 à 180). « Toutes » le pose sur chaque page ;
  « Ces pages : » sur une liste comme « 1, 3-5 », remplie d'avance par les pages choisies dans les vignettes. Le filigrane fait partie du contenu de la page : cette tâche ne peut plus le retirer ensuite. Après un
  enregistrement réussi, la case se décoche et ses réglages reviennent à leurs valeurs de départ : un
  enregistrement suivant ne pose un filigrane que si on la coche de nouveau.

« Enregistrer avec ces réglages… » demande où écrire le fichier (le fichier ouvert, ou un autre), puis l'écrit
d'abord dans un fichier temporaire qui remplace la cible seulement une fois complet. Le document ouvert devient ce
fichier. La tâche demande un document enregistré et refuse un PDF signé numériquement, dont la signature ne
survivrait pas. Les enregistrements suivants (« Enregistrer » et « Enregistrer sous ») gardent le mot de passe
d'ouverture, le mot de passe des droits et les actions permises, quel que soit le mot de passe tapé à l'ouverture :
seule cette tâche les change.

Un mot de passe perdu ne se retrouve pas avec l'application : elle ne casse aucun mot de passe, et sans lui un
PDF protégé ne s'ouvre plus. Notez-le ailleurs avant d'enregistrer.

### Le JavaScript d'un PDF

Certains formulaires calculent eux-mêmes un total, un produit ou un pourcentage. PurePDF lit ces
calculs à l'ouverture, sans les exécuter, et les range en quatre familles : les calculs automatiques, ce qui
agit sur l'affichage (un message, une impression, une page suivante), ce qui peut faire sortir des données du
fichier (envoi du formulaire, adresse web, mail, lancement d'un programme, fichier joint extrait, autre document)
et ce qui est suspect (un code masqué, un formulaire XFA, ou un appel que la lecture ne reconnaît pas).

* Le bandeau en haut du document dit ce qu'il a trouvé, par exemple « Ce PDF contient 9 calculs automatiques,
  rien qui sorte du fichier. », avec trois boutons : « Activer les calculs », « Détails » et « Laisser bloqué ».
  Un message rappelle que le JavaScript reste bloqué tant que vous ne l'activez pas. Le bandeau
  dit aussi où retrouver le détail une fois fermé : dans « Formulaire », section « Calculs », ou
  dans « Protection », section « JavaScript », pour les autres scripts.
* Un PDF qui peut faire sortir des données, ou dont un calcul est suspect, ouvre un bandeau rouge, sans
  « Activer les calculs » : ouvrez « Détails » pour lire chaque calcul avant de choisir « Activer quand même ».
* « Détails » liste chaque calcul : sa famille, ce qui le déclenche (ouverture, calcul, format, frappe,
  validation, clic), le champ et la page, la raison de sa famille en une phrase, et ses premières lignes.
  Un script rangé dans une action qui ne se dit pas JavaScript est rangé parmi les suspects, avec ce qui le
  déclenche : c'est une façon de cacher du code.
  Un tel PDF ne peut pas activer son JavaScript, même par « Activer quand même », qui n'est alors pas proposé :
  les calculs usuels se font quand même.
* Un clic sur un script de « Détails » amène sa page à l'écran et encadre l'endroit où il agit : le champ
  qui porte le calcul, le format, la frappe ou la validation, ou le bouton et le lien qui portent l'action.
  Un script qui n'agit à aucun endroit d'une page (ouverture du document, ouverture d'une page) le dit dans
  « Détails ». Le cadre part au clic suivant ou quand vous fermez « Détails », et ne change rien au PDF.
* Activés, les calculs se font à chaque champ rempli, dans l'ordre que prévoit le PDF, et la page montre les
  valeurs calculées. « Enregistrer » les écrit dans le fichier, visibles dans tout lecteur de PDF. Un message
  du PDF s'affiche dans un bandeau en haut de la page.
* Le cadenas de la tâche « Protection », section « JavaScript », dit « JavaScript bloqué » ou « JavaScript
  autorisé » pour le document affiché ; un clic change ce choix.
  Pour un PDF au bandeau rouge, le clic ouvre les détails, d'où vous pouvez l'autoriser.
  Sous le cadenas, « Détails du JavaScript » rouvre les détails à tout moment, bandeau fermé, JavaScript
  autorisé ou bloqué. Comme le cadenas, il n'apparaît que pour un PDF qui contient du JavaScript.
  Quand le PDF a des calculs, « Voir les calculs » mène à leur section, décrite ci-dessous.
* Le choix reste attaché au fichier tant que son contenu ne change pas : un fichier autorisé l'est encore à
  sa prochaine ouverture, et un fichier changé par un autre programme rouvre le bandeau.
  Un JavaScript autorisé que des pages insérées avec leurs propres scripts font bloquer est dit « de nouveau
  bloqué » dans son bandeau et dans un message, même s'il était autorisé dès l'ouverture.
* Les champs d'un calcul sont encadrés, JavaScript bloqué ou autorisé : un cadre bleu pointillé sur les
  champs qu'un calcul lit, un cadre vert avec un petit « fx » sur ceux qu'il remplit. Un clic sur un champ
  au cadre vert éclaire en vert pâle les champs qu'il lit, un second clic les éteint. Ces cadres ne sont
  qu'un affichage : ni l'enregistrement ni l'impression ne les portent. « Options », rubrique « Sur la page »,
  ligne « Encadrer les champs de calcul », les retire ou les remet ; le choix est gardé d'un lancement à l'autre.
  Le même réglage se trouve sous la liste de la section « Calculs ».
* « Options », rubrique « Sécurité et mises à jour », ligne « JavaScript des PDF », règle le choix d'un PDF ouvert pour la première fois :
  « Bloqué » au premier lancement. « Autorisé » n'active jamais seul un PDF au bandeau rouge.

Toujours bloqué, même autorisé : l'envoi du formulaire, une adresse web, un mail, le lancement d'un
programme, un fichier joint extrait, l'ouverture d'un autre document et l'impression demandée par le PDF. Le
message « Action du PDF refusée » le dit ; rien ne sort jamais du fichier. Les actions d'ouverture du document
ou d'une page, et celles des boutons et des liens, ne s'exécutent pas.

Bloqué, PurePDF fait lui-même les calculs les plus courants, sans exécuter le code du PDF : somme,
produit, moyenne, minimum et maximum de plusieurs champs, et les opérations simples entre champs (a*b, a-b, a/b).

### Lire les calculs d'un PDF

Quand un PDF a des calculs, la tâche « Formulaire », partie « Remplir », commence par la section « Calculs ». Sans
calcul, cette section n'apparaît pas.

* La première ligne donne leur nombre et leur état : « actifs », « bloqués », « faits par PurePDF » (le code du PDF
  reste bloqué, et PurePDF fait lui-même ces calculs usuels) ou « en partie bloqués ». Le bouton à côté change cet
  état, comme le cadenas de « Protection » : « Activer » ou « Bloquer ». Pour un PDF au bandeau rouge, il s'appelle
  « Détails » et ouvre les détails, à lire avant de choisir.
* Chaque calcul est écrit en français, par exemple « Total = Prix × Quantité » ou « TVA = Total × 20 % ». PurePDF
  ne l'écrit ainsi que s'il en est sûr ; sinon la ligne dit « calcul personnalisé ». La flèche au bout de la ligne
  déplie le code écrit dans le PDF.
* Un clic sur un calcul amène son champ à l'écran et éclaire les champs qu'il lit, même quand les cadres sont
  coupés ou les aides visuelles masquées. Un second clic les éteint.
* « Encadrer les champs de calcul » est le même réglage que dans « Options », rubrique « Sur la page » : changé
  d'un côté, il l'est de l'autre.

### Remplir et préparer un formulaire

Le panneau « Formulaire » s'ouvre sur un sélecteur à deux parties, « Remplir » et « Préparer ». « Remplir » est
choisi à chaque ouverture d'un document, et quand vous revenez d'une autre tâche du rail.

* « Remplir » remplit les champs existants, comme décrit plus haut. Sur un PDF sans champ, le panneau le dit et
  propose « Créer des champs », qui ouvre « Préparer ».
* « Préparer » crée et modifie les champs eux-mêmes. Les contrôles de remplissage quittent la page ; chaque champ de
  la page, champ du PDF compris, apparaît en pointillés avec son nom.
* Choisissez un type dans la barre : « Texte », « Case à cocher », « Bouton radio », « Liste déroulante »,
  « Liste », « Date » ou « Signature ». Cliquez sur la page pour poser un champ de taille par défaut, ou glissez
  pour tracer son rectangle. Le type est lâché après chaque champ posé ; Échap le lâche aussi. Le champ reçoit un
  nom libre, par exemple « Texte2 » quand « Texte1 » existe déjà. Un outil d'« Ajouter » resté actif est quitté
  quand vous ouvrez « Préparer ».
* « Date » pose un champ de texte au format jj/mm/aaaa. « Signature » pose un champ vide que « Remplir » montre
  avec « Signer ici » : un clic ouvre la fenêtre « Signature », et la signature se place dans le cadre du champ.
* « Détecter les champs » cherche sur la page les lignes soulignées, les cadres vides et les petits carrés d'un PDF
  sans champ. Chaque proposition apparaît en pointillés verts avec son nom, tiré du libellé voisin, écrit dans son
  coin : coupé à la largeur d'une petite case, il s'affiche en entier au survol. Une zone que recouvre déjà un champ,
  même tracé après la détection, n'est plus proposée ; le panneau compte les propositions de chaque page. Cliquez sur une proposition pour créer son champ, ou sur « Tout créer »
  pour créer celles de la page. Un nom déjà pris reçoit un numéro. Échap ou un second clic sur le bouton retire les
  propositions. Une page scannée ou vide n'a pas de proposition, et le panneau en donne la raison.
* Cliquez sur un champ pour le choisir. Glissez-le pour le déplacer, ou tirez une de ses poignées pour le
  redimensionner ; il garde au moins 6 points de côté et reste dans la page. Les flèches le déplacent d'un point,
  Maj+flèche de dix points ; Suppr le supprime ; Échap le désélectionne.
* Maj+clic ajoute un champ à la sélection, ou l'en retire. Glissez sur une partie vide de la page pour tracer un
  cadre : il choisit les champs qu'il touche, et Maj ajoute ces champs à la sélection. Glisser, les flèches et
  Suppr agissent alors sur tous les champs choisis.
* Ctrl+glisser copie les champs choisis : leur contour suit la souris, et les copies se posent où vous lâchez.
  « Créer des copies » du panneau pose de 1 à 50 copies vers le bas ou vers la droite. Le pas va d'un bord du champ
  au même bord de la copie suivante ; il vaut d'abord la hauteur (ou la largeur) du champ, pour des copies bord à
  bord. Quand les copies ne tiennent pas dans la page, le message dit combien y tiennent.
* Avec plusieurs champs choisis, le panneau propose « Aligner » (à gauche, au centre, à droite, en haut, au
  milieu, en bas) sur le premier champ choisi, encadré d'un trait plein. À partir de trois champs, « Répartir »
  les espace de façon égale, à l'horizontale ou à la verticale. Sur une page tournée, gauche et haut sont ceux de
  l'écran.
* « Ordre de tabulation » numérote les champs sur la page et les liste dans le panneau. « Monter » et
  « Descendre » changent la place d'un champ ; « Trier par position » range les champs par lignes de l'écran, de
  haut en bas puis de gauche à droite. En « Remplir », la touche Tab suit cet ordre, aussitôt et après
  l'enregistrement.
* Le panneau montre les propriétés du champ choisi. « Général » : nom, info-bulle, obligatoire, lecture seule.
  « Apparence » : police (Helvetica, Times ou Courier), taille en points ou « Automatique », couleur du texte,
  bordure, épaisseur, fond. Un texte ajoute plusieurs lignes, longueur maximale et valeur par défaut ; une case ou
  un bouton radio, sa valeur exportée, son état par défaut et son groupe ; une liste, ses choix (ajouter, renommer,
  monter, descendre, supprimer), son choix par défaut et, pour une liste déroulante, la saisie libre. Une
  signature n'a que son nom, son info-bulle, sa bordure, son épaisseur et son fond.
* « Format » d'un champ de texte : « Aucun », « Nombre » (avec 0 à 4 décimales), « Date (jj/mm/aaaa) » ou
  « Code postal (cinq chiffres) ». En « Remplir », une valeur qui n'a pas cette forme est refusée : le message
  donne la forme attendue, avec un exemple, et le champ garde sa valeur d'avant. Un nombre accepté s'écrit au
  format choisi, par exemple 1234,5 devient 1 234,50. Dans un champ de la forme 1 234,50, un point tapé seul
  vaut la virgule (0.125 devient 0,13, 1.250 devient 1,25) ; il ne sépare les milliers qu'avec une virgule dans la
  même saisie (1.234,56) ou en plusieurs groupes (1.234.567). Un champ reçu d'un autre logiciel garde la forme de son
  format tant que « Format » n'est pas changé : dans un champ de la forme 1,234.50, un nombre se tape dans cette
  forme, la virgule y sépare les milliers (1,500 vaut mille cinq cents) et le point marque les décimales.
* Un nouveau bouton radio rejoint le groupe du bouton radio choisi ; sinon il ouvre un groupe neuf. Un groupe n'a qu'un bouton coché à la fois.
* Un champ présent sur deux pages a deux apparences : un déplacement ne touche que celle choisie, une propriété vaut
  pour les deux, et le panneau le rappelle. Une signature ou un bouton poussoir se déplace, se redimensionne ou se
  supprime ; ses autres propriétés restent celles du PDF.
* Toute action est une étape de l'historique : Ctrl+Z l'annule, Ctrl+Y le rétablit, et le champ reste choisi.
  Revenez à « Remplir » pour remplir aussitôt les champs créés ; « Enregistrer » les écrit dans le PDF.
* Un formulaire XFA, ou un PDF dont la protection interdit de modifier le formulaire, ne se prépare pas : le panneau
  en donne la raison.

### Cocher une case dessinée

Pour un formulaire fait pour être imprimé, dont les cases ne sont que dessinées (aucun champ à remplir) :

* « Cocher » (tâche « Ajouter ») arme l'outil ; la pastille du haut de la page porte ses commandes :
  « Dans un carré », le nombre de marques posées, « Écrire les marques », « Fermer » et « Quitter ». Dans une fenêtre étroite,
  leurs libellés se raccourcissent d'abord (« Écrire » au lieu de « Écrire les marques »), puis la consigne
  s'efface, puis le nom de l'outil et le nombre de marques, pour garder une seule ligne ; seulement dans une
  fenêtre très étroite, ces commandes passent sur plusieurs lignes, à l'intérieur de la pastille.
* Cliquez sur une case, ou juste à côté (à environ 5 mm près) : l'éditeur cherche le rond ou le carré dessiné le
  plus proche et montre la marque centrée dessus. Un rond reçoit un point plein ; un carré une coche, ou une croix
  si vous la choisissez dans « Dans un carré ». La marque prend la taille de la case. Sans case près du clic, la
  marque est posée au point cliqué, à une taille fixe ; un message dit ce qui a été trouvé.
* Cliquez sur autant de cases que voulu. Avant d'écrire, déplacez chaque marque à la souris ou aux flèches du
  clavier (Maj pour aller plus vite), et retirez-la par sa petite croix ou par la touche Suppr.
* « Écrire les marques » les écrit toutes dans la page, comme un dessin : aucun champ ni commentaire n'est ajouté, la
  marque s'imprime avec la page. Un seul Ctrl+Z les retire toutes. « Fermer » ou Échap ferme l'outil et retire les
  marques non écrites ; changer de page les retire aussi.

## Nouveautés de la version 1.27

### Reprendre le travail : l'accueil, les fichiers récents et le titre

#### L'accueil

Quand aucun document n'est ouvert, la fenêtre montre l'accueil : les boutons « Ouvrir un PDF » et « Nouvelle page vierge », puis la liste des derniers PDF ouverts ou enregistrés, le plus récent en haut. Chaque ligne donne le nom du fichier, son dossier et la date (« aujourd'hui », « hier », ou le jour). Un clic sur la ligne, ou la touche Entrée, rouvre le fichier : dans son onglet s'il est déjà ouvert, sinon dans l'onglet vide, sinon dans un nouvel onglet. La liste garde vingt fichiers.

Un PDF protégé par un mot de passe le demande à nouveau : PurePDF ne garde aucun mot de passe.

Un fichier déplacé, renommé ou supprimé reste dans la liste avec la mention « introuvable » ; un fichier d'un partage réseau ou d'un disque qui ne répond pas porte la mention « injoignable ». Un clic sur une telle ligne dit pourquoi le fichier ne s'ouvre pas, sans faire attendre la fenêtre. Si le fichier revient, la même ligne l'ouvre de nouveau.

Au lancement, un partage réseau peut mettre quelques secondes à répondre : ses lignes affichent « connexion au réseau… » et l'accueil les vérifie toutes les 5 secondes, pendant 30 secondes au plus. Le bouton « Actualiser », en tête de la liste, vérifie de nouveau toutes les lignes.

#### Épingler, retirer, effacer

* « Épingler » garde un fichier en tête de la liste, dans le groupe « Épinglés ». Les fichiers épinglés s'ajoutent aux vingt récents. Un second clic (« Épinglé ») le remet parmi les récents, à sa date d'ouverture ; s'il y en avait déjà vingt, le plus ancien des autres sort de la liste, et l'accueil dit lequel. Cent fichiers au plus s'épinglent.
* « Retirer », ou la touche Suppr sur la ligne, ôte un fichier de la liste. Le fichier lui-même n'est pas touché.
* « Effacer la liste » vide la liste des récents, après une question. Les fichiers épinglés restent : chacun ne part que par son propre bouton « Retirer ».

#### Rouvrir la dernière session

Si la fenêtre a été fermée avec des documents ouverts, l'accueil propose « Rouvrir les onglets de la dernière session ». Le clic rouvre chaque document dans son onglet, dans l'ordre où ils étaient, et nomme ceux qui sont introuvables. Rien ne se rouvre sans ce clic. La session est notée à chaque ouverture, fermeture ou « Enregistrer sous » d'un onglet : elle survit aussi à « Fermer de force » et à un arrêt imprévu. Une fenêtre fermée sans aucun document ouvert ne propose rien au lancement suivant.

#### Ne plus garder les fichiers récents

Le bouton « Ne plus garder les fichiers récents », sous la liste, efface la liste, les fichiers épinglés et la dernière session, après une question. Ensuite plus rien n'est noté, même après un relancement. L'accueil le dit (« Les fichiers récents ne sont pas gardés. ») et propose « Garder les fichiers récents » pour revenir sur ce choix. Si un autre programme (antivirus, sauvegarde) tient alors la liste ouverte, l'accueil dit qu'elle n'a pas pu être effacée : plus rien n'est noté, la liste s'efface d'elle-même dès que ce programme la lâche, et le bouton « Réessayer d'effacer la liste » relance l'effacement. Une fois la liste effacée, l'accueil dit « La liste des fichiers récents est maintenant effacée. » et y place le clavier : une touche Entrée pressée à ce moment ne remet pas la liste en route.

La liste vit dans le fichier `recents.json`, à côté des préférences (`%APPDATA%\EditeurPDF`). Elle ne contient que des chemins, des dates et les épingles ; le choix de ne plus la garder est un fichier vide `recents.off` au même endroit.

Si un autre programme tient `recents.json` ouvert (antivirus, sauvegarde), l'accueil le dit (« La liste des fichiers récents n'a pas pu être lue ») et rien n'est changé : réessayez un instant plus tard. Un fichier `recents.json` abîmé est mis de côté sous le nom `recents.unreadable.json` avant que la liste reparte vide ; « Ne plus garder les fichiers récents » l'efface aussi.

#### Le titre de la fenêtre

Le titre de la fenêtre porte le nom du document de l'onglet montré, puis « (modifié) » tant qu'il n'est pas enregistré, puis « PurePDF » et la version, par exemple « rapport.pdf (modifié) : PurePDF v1.26 ». Il suit le changement d'onglet, l'enregistrement et la fermeture ; sans document, il redevient « PurePDF » et la version.

### Signature gardée, mentions, style retenu et image

#### Où vivent les fichiers gardés

Tout ce que l'éditeur garde d'un lancement à l'autre reste sur ce PC, dans le dossier de vos préférences :
`%APPDATA%\EditeurPDF` (collez ce chemin dans la barre d'adresse de l'Explorateur de fichiers). Rien de ces
fichiers ne part sur Internet, et une mise à jour de PurePDF les garde tous.

| Fichier | Ce qu'il garde | Comment l'effacer |
| --- | --- | --- |
| `signature_gardee.json` et `signature_gardee.png` (ou `.jpg`) | votre première signature gardée, son nom et sa dernière taille sur la page | « Oublier cette signature », dans la fenêtre « Signature » |
| `signatures_gardees.json`, et une image `signatures_gardees-….png` (ou `.jpg`) par signature | vos autres signatures gardées, leur nom et leur dernière taille | « Oublier cette signature », dans la même fenêtre ; pour toutes à la fois, « Oublier la signature » dans « Options » |
| `date_manuscrite.json` et `date_manuscrite.png` | votre date écrite à la main, le jour où vous l'avez écrite et sa dernière taille | « Oublier la date », dans la fenêtre « Signature », ou « Oublier la signature » dans « Options » |
| `mentions.json` | vos mentions et le lieu de « Fait à …, le … » | « Supprimer » à côté de chaque mention ; effacer le lieu dans son champ |
| `style_texte.json` | la police, la taille et la couleur du dernier texte validé | « Réinitialiser le style », sous « Texte » |

Un de ces fichiers absent, vide ou abîmé ne bloque rien : l'éditeur fait comme s'il n'y avait rien de gardé,
et le récrit au prochain enregistrement. Effacer l'un ne touche jamais les autres.

#### Garder sa signature

1. Ouvrez un PDF, puis la tâche « Ajouter » et la commande « Signature ».
2. Faites votre signature : dessinée, tapée, ou une image.
3. Cochez « Garder cette signature pour les prochaines fois ». La case est toujours décochée au départ : sans
   elle, rien n'est gardé.
4. Cliquez sur « Poser la signature seule » (ou « Poser les deux »), placez la signature sur la page, puis cliquez sur « Valider » du
   bloc. C'est à ce moment seulement qu'elle est gardée, à la taille où vous l'avez posée.

Vous pouvez en garder jusqu'à 30 (votre signature, vos initiales, celle de votre entreprise) : recommencez ces
quatre étapes pour chacune. Une nouvelle signature s'ajoute, sans remplacer les autres.

Aux ouvertures suivantes de « Signature », même après avoir fermé l'éditeur, vos signatures gardées sont
proposées dans le cadre « Ma signature », chacune avec son nom. La dernière utilisée vient en premier, déjà choisie,
sauf si vous en avez choisi une autre depuis.
Pour en prendre une autre, cliquez dessus, ou utilisez les flèches du clavier. Ensuite :

* « Poser la signature seule » la pose sur la page à sa dernière taille ; déplacez-la puis cliquez sur
  « Valider » du bloc. Rien n'est écrit avant ce « Valider ».
* « Poser les deux » fait de même, avec votre date manuscrite dans un second bloc.
* « Nouvelle » montre les trois onglets, pour faire une autre signature.
* « Renommer » ouvre un champ à la place du nom, de 40 caractères au plus. Entrée enregistre le nom, Échap
  laisse l'ancien.
* « Oublier cette signature » supprime ses fichiers de ce PC. Les autres restent. Si vous en gardez plusieurs,
  une question vous donne d'abord le nom de celle qui va disparaître.

Une signature gardée par une version précédente de l'éditeur devient la première de la liste. Si vous revenez à
cette version, elle la retrouve ; les autres restent sur ce PC, sans y être montrées.

##### Signer pour quelqu'un d'autre

Quand une signature est gardée, cliquez sur « Nouvelle » pour en faire une autre. Quelle que soit la façon de la
faire (un trait, un nom tapé, une image), elle n'est jamais gardée d'elle-même. Pour la garder aussi, cochez la
case : elle s'ajoute aux vôtres.

#### Garder sa date manuscrite

1. Dans la fenêtre « Signature », écrivez la date dans le cadre « Ma date manuscrite ». « Encre » propose les trois
   mêmes couleurs que la signature.
2. Cochez « Garder cette date pour les prochaines fois », puis posez-la et cliquez sur « Valider » de son bloc.

PurePDF garde une seule date, à part de vos signatures, et retient le jour où vous l'avez écrite. Un autre jour, la
fenêtre le dit : « Gardée le 18/12/2026 : elle n'est plus du jour. » Cliquez alors sur « Récrire la date » et écrivez
la nouvelle. La case est déjà cochée, et la nouvelle remplace l'ancienne à « Valider ». Vous pouvez aussi poser
l'ancienne telle quelle.

« Oublier la date » supprime ses fichiers de ce PC, sans toucher à vos signatures.

#### Signer un champ « Signer ici »

Dans un formulaire, cliquez sur le bouton « Signer ici » du champ. La même fenêtre « Signature » s'ouvre, avec
vos signatures gardées. Choisissez-en une, puis cliquez sur « Poser la signature seule » : elle se place dans le
cadre du champ. Avec « Poser les deux », la date se place à côté du champ.
Cliquez ensuite sur « Valider » du bloc. Rien n'est signé sans ces deux clics.

#### Signer et dater

Sous « Signature », dans la tâche « Ajouter », le bouton « Signer et dater » pose d'un clic votre signature gardée et
votre date manuscrite gardée, dans deux blocs séparés. Placez chacun, puis cliquez sur « Valider » sous chacun.

Si vous gardez plusieurs signatures, le bouton pose celle que la fenêtre « Signature » montre choisie :
celle sur laquelle vous avez cliqué, sinon la dernière utilisée. L'info-bulle du bouton dit laquelle.

Quand il manque la signature ou la date, ou quand la date gardée n'est plus du jour, le bouton ouvre la fenêtre
« Signature » et dit pourquoi. Pour une date tapée par l'ordinateur, prenez « Date du jour » dans « Mes mentions ».

#### Mes mentions

Les mentions sont des textes courts que vous posez souvent : « Lu et approuvé », votre nom, votre adresse, un
SIRET, un IBAN.

1. Dans la tâche « Ajouter », sous « Texte », cliquez sur « Mes mentions ». Le tiroir s'ouvre dans le panneau.
2. Saisissez une mention dans « Nouvelle mention », puis « Ajouter ».
3. Pour la poser : cliquez sur la mention, puis sur la page, à l'endroit voulu. Elle arrive comme un texte
   tapé : vous pouvez la déplacer par sa poignée, la modifier, puis cliquer sur « Valider ». Échap la relâche
   sans rien poser.

Chaque mention a ses boutons « Modifier », « Supprimer », « Monter » et « Descendre ».

Deux entrées sont toujours là :

* « Date du jour », calculée au moment où vous la posez ;
* « Fait à …, le … » : indiquez une fois votre ville dans le champ « Lieu », sous la liste.

Le contenu d'une mention n'est jamais écrit dans un journal ni dans un message de l'éditeur.

#### Style retenu de l'outil « Texte »

Un nouveau texte reprend la police, la taille et la couleur du dernier texte validé, même après avoir fermé
l'éditeur. Quand ce texte mélangeait plusieurs styles, c'est le style de son premier mot qui est repris.
Pendant la session, le gras, l'italique, le souligné, l'alignement et l'interligne suivent aussi ce premier
mot ; le barré et le surlignage ne se reportent pas.

« Réinitialiser le style », sous « Texte », revient à Helvetica 12, noir, et supprime `style_texte.json`.

#### Poser une image

La commande « Image » de la tâche « Ajouter » pose une image PNG ou JPEG (un logo, un tampon, une photo) sans
passer par la fenêtre « Signature ». Choisissez le fichier, placez et redimensionnez le bloc, puis cliquez sur
« Valider ». Un fichier qui n'est pas une image, ou une image de plus de 20 Mo, est refusé avec un message.
Une image posée ainsi n'est jamais gardée comme signature.

### Surligner, raturer et commenter

La tâche « Annoter » du rail ouvre le volet « Commentaires ». Trois outils y servent à lire un PDF la plume à la
main : « Surligner », « Raturer » et « Nouveau commentaire ». Ce qu'ils posent reste dans le PDF comme une annotation
ordinaire : un autre lecteur la montre, et vous la retirez quand vous voulez, sans toucher au texte. Pour changer
l'apparence d'un texte que vous écrivez vous-même, voyez plutôt « Barrer et surligner un texte ».

#### Surligner et raturer

* Sélectionnez un passage, puis choisissez « Surligner » ou « Raturer ». Le clic droit sur le passage propose les
  mêmes gestes, avec les quatre couleurs.
* Ou choisissez d'abord l'outil : chaque passage sélectionné ensuite, à la souris ou au doigt, est marqué dès que vous
  relâchez. Les pastilles du haut changent la couleur ; Échap ou « Quitter » range l'outil.
* Les mêmes outils sont dans la barre du bas, après le numéro de la page ; la petite flèche à côté du surligneur
  choisit sa couleur.
* Au clavier : **Ctrl+Maj+H** surligne, **Ctrl+Maj+X** rature, **Ctrl+Maj+M** commente. Sans passage choisi, le premier
  mot visible est sélectionné ; les flèches passent d'un mot à l'autre, **Maj** avec une flèche étend le passage et
  **Entrée** le marque.
* Un clic sur un passage marqué ouvre son menu : autre couleur, commentaire, suppression. Annuler et Rétablir valent
  pour chaque changement.

Le jaune veut dire « À retenir », le vert « Définition », le rose « À revoir » ; le bleu n'a pas de sens particulier.
Changez ces noms en bas du volet, sous « Couleurs et auteur ». Les surlignages faits par d'autres logiciels
apparaissent aussi dans la liste du volet.

#### Commenter

* Vous posez un commentaire sur un passage sélectionné, qui prend votre couleur, ou sur un point de la page, marqué
  d'une bulle.
* Le volet montre chaque commentaire avec sa page, son auteur et sa date, y compris ceux des autres logiciels. Un clic
  dessus mène à sa place ; « modifier » et « supprimer » sont à droite.
* L'auteur est d'abord le nom de votre session Windows. Changez-le, ou laissez-le vide, sous « Couleurs et auteur ».

#### Les commentaires à côté de la page

« Afficher les commentaires », dans la barre du bas, montre chaque commentaire dans un bloc à côté de la page, relié à
son endroit par un trait. La page rétrécit pour leur faire de la place et reprend son zoom quand vous les cachez.
PurePDF retient votre choix d'une ouverture à l'autre. Il vaut pour l'éditeur, pour la présentation et pour tous les
onglets.

Chaque personne a sa couleur : le bloc, le trait, la bulle et le passage la prennent, avec son nom et son initiale. Elle
est écrite dans le PDF, pour que chacun voie la même.

| Pour | Faites |
| --- | --- |
| Lire un commentaire en entier et voir son endroit | un clic sur son bloc |
| Le modifier | un double-clic sur son bloc, ou F2 ; Ctrl+Entrée valide, Échap annule |
| Dire son importance : « Réglé », « À revoir » ou « Important » | clic droit, puis une pastille d'« Importance » |
| Changer la couleur d'une personne | clic droit, puis une pastille de « Couleur de » ; tous ses commentaires du document la prennent |
| Déplacer le bloc | glissez-le vers le haut, le bas ou l'autre marge ; Alt et une flèche au clavier |
| Le remettre où il était | clic droit, « Remettre à sa place » |
| Le supprimer | clic droit, « Supprimer », ou Suppr |

* Le clic droit marche aussi sur la bulle et sur le passage. Au clavier, Maj+F10 ouvre le même menu.
* Les autres blocs s'écartent de celui que vous déplacez. Sa place est gardée dans le PDF ; Annuler la rend.
* Dans une fenêtre étroite, les blocs se rangent tous à droite de la page.
* Une note privée reste grise, avec un cadenas : elle n'a ni nom ni couleur.

#### Note privée

Cochez « Note privée » en écrivant un commentaire et choisissez un mot de passe d'au moins huit caractères : le texte
est chiffré dans le PDF. Un autre lecteur, ou PurePDF sans le mot de passe, montre seulement « Note privée PurePDF ».
« Ouvrir les notes privées » les affiche ; « Verrouiller les notes privées », ou la fermeture du document, les cache à
nouveau.

Ce qu'il faut savoir avant de s'en servir :

* **Un mot de passe perdu ne se retrouve pas**, et le texte de la note est perdu avec lui.
* La note n'est pas invisible : son icône, sa page et sa date se voient. Toute personne qui peut modifier le PDF peut
  aussi la supprimer.
* Seul le texte de la note est chiffré, pas le passage ni le reste du document. Pour protéger tout le PDF, voyez
  « Protection ».
* Son texte n'est lisible que dans PurePDF, et il ne s'imprime jamais.

#### Imprimer

Les surlignages et les ratures s'impriment. Les commentaires ne s'impriment que si « Annotations » vaut « Avec les
commentaires, à la fin » dans la fenêtre « Imprimer » : un numéro marque alors leur place, et leur texte suit sur une
page à la fin. Cocher « Imprimer les commentaires » dans le volet règle ce choix d'avance.

Un PDF dont l'auteur interdit les annotations les refuse, et PurePDF le dit. Sur un PDF signé, l'enregistrement
prévient que la signature ne sera plus valable, comme pour toute autre modification.

### Fiche de révision

Dans la tâche « Annoter », la commande « Fiche de révision » ouvre le volet « Fiche » : tout ce que vous avez
surligné, prêt à relire ou à copier. Les surlignages faits dans un autre logiciel y sont aussi. La fiche suit le document : un passage
surligné, changé de couleur ou effacé s'y voit aussitôt.

* « Par titre » range les passages sous les titres du document : ses signets s'il en a, sinon les titres reconnus à la
  taille de leurs lettres. Sans titre reconnu, ils sont rangés par page. « Par couleur » les range par sens :
  À retenir, Définition, À revoir, ou les noms que vous avez choisis sous « Couleurs et auteur ».
* Le texte est remis au propre : les mots coupés en fin de ligne sont recollés, et un passage à cheval sur deux
  colonnes ou deux pages reste un seul passage. Le commentaire posé sur un passage s'affiche dessous. Une note privée
  ne figure jamais dans la fiche.
* Un clic sur un passage mène à sa place dans la page.
* Pour changer l'ordre, glissez la poignée à droite du passage, ou choisissez-la au clavier puis pressez les flèches
  Haut et Bas. Un passage se déplace dans son groupe.
* La croix écarte un passage de la fiche ; son surlignage reste dans le document. « Rétablir l'ordre » remet l'ordre
  du document et les passages écartés. Ces choix durent tant que le document est ouvert.

« Copier la fiche » met dans le presse-papiers un texte mis en forme, avec ses titres, ses puces et ses pages, et sa
version en texte simple. Collez-la dans Word, ou dans l'IA de votre choix pour lui demander un résumé ou des
questions : PurePDF n'envoie rien lui-même. « Exporter » écrit la fiche en Markdown, en Word ou en PDF, à l'endroit
que vous choisissez, et demande avant de remplacer un fichier.

Sans surlignage, le volet propose de prendre le surligneur. Sur un scan, il propose d'abord de reconnaître le texte.
« Commentaires », en haut du volet, revient à la liste des commentaires.

### Chercher dans le document et lancer une commande

Le champ **Rechercher** se trouve à droite de la barre du haut. Il cherche à la fois dans le document et parmi les commandes de PurePDF. Dans une fenêtre étroite, une loupe le remplace : un clic dessus l'ouvre.

#### Chercher un mot (Ctrl+F)

* **Ctrl+F**, ou un clic dans le champ, y place le curseur. Un texte sélectionné sur la page y est repris.
* Saisissez un mot ou plusieurs : la recherche parcourt tout le document. Sous le champ, une liste montre chaque passage trouvé avec sa page, puis les commandes du même nom.
* Un clic sur un passage mène à lui. Au clavier, les **flèches** haut et bas passent d'un passage à l'autre puis aux commandes, et **Entrée** mène au passage choisi ou lance la commande choisie. La liste se referme alors.
* Liste fermée, **Entrée** passe au résultat suivant et **Maj+Entrée** au précédent ; après le dernier, on revient au premier. Les deux flèches du champ font de même.
* La recherche ne tient compte ni des majuscules ni des accents (« resume » trouve « Résumé »). Cochez **Respecter la casse**, au bas de la liste, pour distinguer majuscules et minuscules ; les accents restent ignorés.
* Un mot coupé en fin de ligne par un trait d'union est trouvé entier : « document » trouve « docu- » suivi de « ment » à la ligne suivante.
* Chaque résultat est surligné sur sa page, le résultat courant d'une couleur plus vive, et la page défile pour le montrer.
* Le compteur dit « 3 sur 17 », suivi de points de suspension tant que la recherche parcourt encore le document, ou « Aucun résultat ».
* Une page scannée déjà reconnue est cherchée comme les autres. Les pages sans aucun texte ne le sont pas : la liste dit combien il y en a, et le bouton **Reconnaître le texte** les rend cherchables. La recherche se refait ensuite d'elle-même.
* Quand un passage est trouvé, la commande **Chercher et masquer** est proposée avec le même mot, pour le retirer du document.
* Les surlignages suivent le zoom, la rotation et l'affichage de deux pages côte à côte ; après une modification du document, la recherche se refait seule. Ils ne sont jamais écrits dans le PDF et ne le marquent pas « modifié ».
* Un clic sur la page ferme la liste et garde la recherche. **Échap**, ou la croix du champ, termine la recherche et rend le curseur là où il était ; le prochain Ctrl+F reprend le dernier mot cherché.

#### Lancer une commande (Ctrl+K)

* **Ctrl+K** ouvre le même champ pour les commandes seules et les montre toutes. Saisissez quelques lettres du nom d'une commande (« sig » montre « Signature ») ; majuscules et accents sont ignorés.
* Les **flèches** haut et bas choisissent, **Entrée** lance la commande comme un clic sur son bouton, **Échap** ferme la liste et remet la recherche en cours.
* Une commande indisponible (par exemple « Enregistrer » sans document ouvert) est grisée : Entrée ne la lance pas.
* Un nombre seul propose **Aller à la page N** ; si le document n'a pas cette page, la liste le dit. Les fichiers récents dont le nom contient ce nombre (« 2024 » pour « 2024.pdf ») sont proposés aussi.
* Quand la liste des fichiers récents existe, un nom de fichier récent propose de l'ouvrir.
* La dernière ligne propose de chercher le texte saisi dans le document.

#### Quand ces touches ne répondent pas

Ctrl+F et Ctrl+K laissent la main à une saisie de texte en cours (une case de « Texte », le texte que l'on corrige) et ne font rien quand une fenêtre est déjà ouverte.

### Partager le document

Le bouton **Partager**, tout à droite de la barre du haut, ouvre un menu. PurePDF prépare une copie du document avec les modifications en cours et la remet à Windows ou à l'autre logiciel. Votre fichier ne change pas, et PurePDF n'envoie rien lui-même : c'est vous qui choisissez le destinataire et qui envoyez.

| Choix | Ce qu'il fait |
| --- | --- |
| **Avec une application…** | ouvre le panneau de partage de Windows, avec les applications de ce PC qui acceptent un fichier (WhatsApp, le nouvel Outlook) et le Partage de proximité |
| **Envoyer par mail** | ouvre un nouveau message de votre messagerie, le PDF en pièce jointe |
| **Copier le fichier** | met le fichier dans le presse-papiers : collez-le (Ctrl+V) dans un message, une conversation ou un dossier |
| **Ouvrir dans Word** | convertit les pages en fichier Word et l'ouvre ; un document long dit son étape, sa page et son avancement, et « Annuler » arrête aussitôt |
| **Tableaux vers Excel** | réunit les tableaux des pages dans un classeur Excel, un par feuille, et l'ouvre ; les pages scannées sont lues aussi, ce qui prend quelques secondes par page ; un message dit les tableaux et les cases qui n'ont pas pu être lus |
| **Afficher dans le dossier** | montre le fichier dans l'Explorateur, prêt à être glissé ailleurs |

Deux réglages, au bas du menu, valent pour le fichier partagé :

* **Pages** : tout le document, la page courante, les pages choisies dans les vignettes, ou une plage (« 3, 2-5 »).
* **Copie** : telle quelle ; allégée, où les images sont réduites pour que le fichier pèse moins ; avec un mot de passe, saisi deux fois, que le destinataire devra donner pour l'ouvrir ; ou biffée, où les données personnelles sont remplacées (voir « Biffer un document »). Une copie biffée reste un PDF : elle ne va ni vers Word ni vers Excel. Les fichiers Word et Excel n'ont pas de mot de passe.

À savoir :

* **Quand un choix est impossible sur ce PC**, sa ligne le dit, et un clic l'explique et propose « Copier le fichier ». « Envoyer par mail » demande une messagerie qui accepte un fichier venu d'un autre logiciel, comme l'Outlook classique : le nouvel Outlook et les messageries ouvertes dans un navigateur ne le permettent pas. Le nouvel Outlook se trouve dans « Avec une application… ».
* **Telegram** n'apparaît dans le panneau de Windows que si sa version installée le permet. Sinon, « Copier le fichier » puis Ctrl+V dans la conversation fait la même chose.
* **La copie est temporaire** : PurePDF l'efface à un prochain démarrage. Un fichier ouvert dans Word ou Excel s'enregistre donc dans un de vos dossiers pour être gardé.
* **Une signature numérique** ne vaut plus sur une copie dont les pages ou le contenu ont changé ; un message le dit.

### Biffer un document

Biffer, c'est produire une copie où les données personnelles sont remplacées par des valeurs inventées, avant de la montrer ou de l'envoyer. Votre document ne change pas : la copie est toujours un nouveau fichier.

Trois chemins ouvrent la même fenêtre : « Enregistrer une copie biffée… » dans le menu « Enregistrer », « Biffer le document » dans « Structure », section « Caviardages en attente », et la copie « Biffée » du menu « Partager ».

1. PurePDF lit les pages, y compris les scans et les images. Un document long prend du temps : « Annuler » arrête la lecture.
2. À gauche, cochez les genres à remplacer : noms, comptes et RIB, adresses (avec courriels et téléphones), dates de naissance, conseillers, logos et signatures, montants. Les montants sont décochés au départ. Le nombre de parts et les unités de compte restent lisibles.
3. À droite, relisez la liste. Décochez une ligne pour garder la valeur, ou modifiez son remplacement. Une même valeur reçoit partout le même remplacement. Un nom coché est remplacé partout, même dans une adresse de courriel dont la ligne est décochée.
4. « + Ajouter une valeur » remplace un mot que la liste a manqué : saisissez-le tel qu'il est écrit dans le document.
   Choisissez des remplacements courts : un texte bien plus long que la vraie valeur est écrit en très petit, et la fin le signale.
5. « Créer la copie biffée » demande où l'enregistrer. Le nom proposé ne contient aucune des valeurs remplacées.

#### L'index ou l'aléatoire

| Choix | Ce qu'il fait |
| --- | --- |
| **Index** | garde la correspondance entre les vraies valeurs et leurs remplacements. Tous les documents biffés avec le même index portent les mêmes remplacements : créez un index par dossier. |
| **Aléatoire** | tire des remplacements au hasard et n'en garde rien |

Les remplacements que vous avez saisis vous suivent quand vous choisissez un index. Si l'index en a déjà un pour la même valeur, il garde le sien, et un message le dit.

« Renommer… » change le nom de l'index. « Supprimer… » l'efface pour de bon : la correspondance est perdue, mais les copies déjà créées ne changent pas.

L'index reste dans les données de PurePDF sur ce PC, jamais à côté du document. Il est chiffré pour votre session Windows : une autre session ou un autre PC ne peut pas le lire. Vous pouvez lui donner un mot de passe à sa création. Un mot de passe perdu ne se retrouve pas, et l'index devient illisible. Le nom de l'index, lui, s'affiche dans la liste sans mot de passe.

#### Ce que PurePDF vérifie

La copie est écrite en entier, sans les versions anciennes du document. Les valeurs sont retirées du texte, des scans, des champs, des commentaires, des signets et des liens. Les pièces jointes, les scripts et les métadonnées ne sont pas repris. PurePDF relit ensuite la copie, avec la reconnaissance de texte. Un nom ou une adresse se cherche aussi mot par mot. Une initiale au milieu d'un nom (« Jean P. Martin ») est retirée ou remplacée avec lui. Si une valeur remplacée s'y lit encore, même en partie, la copie n'est pas livrée et un message dit la page. Une page qui cache du texte ou qui ne se corrige pas sûrement est convertie en image.

#### Les noms d'un autre alphabet

Un nom écrit en cyrillique, en grec, en arabe, en hébreu ou en chinois est remplacé en entier, initiales comprises, par un nom en lettres latines. S'il n'est pas dans la liste, ajoutez-le. Une forme qui peut désigner une autre personne, comme le féminin d'un nom russe coché au masculin, devient « [nom] », et « Retour à l'original » la laisse ainsi. Un remplacement que PurePDF ne sait pas écrire dans une page (arabe, hébreu, chinois) reste en lettres latines, et un message le dit.

**Dans un scan ou une image**, PurePDF ne lit que les lettres latines. Il reconnaît un nom cyrillique ou grec au dessin de ses lettres, dans les polices courantes : une police rare ou un scan très abîmé peut lui échapper. Il ne reconnaît jamais un nom arabe, hébreu ou chinois. La fin donne les pages à regarder : masquez ce qui reste avec « Zone à masquer ».

#### Ce qu'il ne peut pas garantir

**Relisez toujours les pages avant d'envoyer le fichier** : aucune détection ne trouve tout.

* Une valeur que la liste ne montre pas reste dans la copie.
* L'écriture à la main, les visages et les codes à scanner ne se lisent pas. Masquez-les avec « Zone à masquer ».
* Une page où aucun texte n'a été lu, ou une image restée en place, est signalée à la fin.
* Quand une valeur remplacée est peut-être encore lisible, collée à un autre mot ou à un autre nombre, la fin donne la page : regardez-la. Elle signale de même un scan où un texte est barré ou traverse des lignes, où des lignes se touchent, ou dont une partie n'a pas été lue.
* Un texte minuscule ou très pâle dans un scan peut échapper à la reconnaissance de texte, et un logo fait de plusieurs images peut ne pas être proposé.
* Les montants, les dates ou les lieux qui restent peuvent suffire à reconnaître quelqu'un.
* Une signature numérique ne vaut plus sur la copie.

### Retour à l'original d'un document biffé

Vous avez donné une copie biffée à une IA, et sa réponse parle de « Mme Alvane Modèle » et du compte 100001. « Retour à l'original » remet les vraies valeurs à leur place, avec l'index qui a servi à biffer. La réponse peut être un PDF, un scan, une image ou un simple texte. Une image (PNG, JPEG) devient d'abord un PDF avec « Images vers PDF », dans « Convertir ». Le document ouvert et l'index ne changent pas.

Deux chemins ouvrent la même fenêtre : « Retour à l'original… » dans le menu « Enregistrer », et « Retour à l'original » dans « Structure », section « Caviardages en attente ». Sans document ouvert, passez par la recherche de commandes (Ctrl+K).

1. Choisissez ce que vous convertissez. « Document ouvert » lit les pages, y compris les scans, les images et les graphiques. « Texte collé » attend le texte que vous collez.
2. Vérifiez l'index. PurePDF choisit celui dont il reconnaît les remplacements. S'il n'en reconnaît aucun, choisissez l'index du dossier. Un index protégé demande son mot de passe.
3. Relisez la liste : la valeur trouvée, la vraie valeur, et combien de fois elle est là. Décochez une ligne pour garder la valeur d'exemple.
4. « Créer la copie » demande où enregistrer un nouveau PDF. « Convertir le texte » affiche le résultat, et « Copier » le met dans le presse-papiers.

**Le résultat contient de vraies données** : ne le donnez pas à une IA.

#### Les lignes « À vérifier »

PurePDF ne convertit seul que ce qu'il reconnaît en entier : 100001 ne change pas dans 1000012. Une ligne « À vérifier » reste décochée. Comparez avec l'original, puis cochez-la si la vraie valeur est la bonne.

| Remarque | Ce qu'elle veut dire |
| --- | --- |
| **Lu dans une image, à un caractère près** | la lecture d'un scan a peut-être confondu un chiffre ou une lettre |
| **Peut être un mot ordinaire** | un nom inventé, écrit seul, est aussi un mot courant (« Modèle ») |
| **Correspond à plusieurs vraies valeurs** | une ligne par valeur possible : cochez la bonne |
| **Mélange deux noms de l'index** | un prénom et un nom inventés viennent de deux personnes |
| **Écrit autrement que dans l'index** | la valeur est coupée ou présentée d'une autre façon |
| **L'initiale est peut-être celle d'une autre personne** | « A. Modèle » peut désigner Alvane Modèle, ou un proche absent de l'index |
| **Peut être un nombre de titres** | le nombre est sous un titre comme « Nombre de titres » |
| **Vient peut-être d'un autre index** | rien ne prouve que le document a été biffé avec cet index |

#### Ce que le retour ne peut pas garantir

* **Une lecture fausse mais plausible** : dans un scan ou une image, 100001 lu 100002 donne la valeur d'un autre compte. Relisez les nombres d'une image.
* **Une valeur que l'IA a reformulée**, abrégée ou traduite n'est pas retrouvée : elle reste telle quelle.
* **Un calcul de l'IA sur des montants d'exemple** reste faux : PurePDF remet les montants d'origine, pas le total.
* **Un biffage aléatoire** ne garde aucune correspondance : il n'y a pas de retour possible.
* **Un index supprimé**, ou dont le mot de passe est perdu, ne permet plus le retour.
* **Les index se ressemblent** : chacun commence ses comptes à 100001. Un document sans nom d'exemple ne dit pas de quel index il vient : vérifiez que vous avez choisi celui du bon dossier.
* **Un nom arabe, hébreu ou chinois** ne s'écrit pas dans une page : sa ligne le dit et reste décochée. « Texte collé » le redonne.
* **Un nom russe ou grec** revient dans sa forme de base, sans la terminaison qu'il avait dans la phrase.
* **Une page lue comme une image** reste une image dans la copie.
* **Les notes et les pièces jointes** du document ne sont pas reprises dans la copie, et rien n'est écrit sous une zone à masquer en attente.

### Champs obligatoires et « Tout créer » sur le document

#### Les champs obligatoires dans « Remplir »

Un champ obligatoire porte le réglage « Obligatoire » dans « Préparer », ou le drapeau du même nom posé par le logiciel qui a créé le PDF.

* Tant qu'il est vide, le champ porte une barre rouge sur son côté droit, sur la page et dans la liste du panneau « Formulaire ». Un lecteur d'écran annonce « Champ obligatoire, encore vide. ». Cette barre ne se confond pas avec le contour orange du champ visé.
* La barre disparaît dès la première saisie dans le champ, avant même de le quitter. Une case à cocher obligatoire reste marquée tant qu'elle n'est pas cochée ; un groupe de boutons radio obligatoire, tant qu'aucun bouton n'est choisi. Un champ en lecture seule ne compte jamais.
* Au-dessus de la liste, le panneau dit combien de champs obligatoires restent à remplir. Le bouton « Champ obligatoire suivant » mène au prochain, sur toutes les pages : la page défile jusqu'à lui et le curseur s'y place.
* La marque ne change rien au document : ni la valeur, ni l'ordre de la touche Tab, ni l'état « modifié », ni l'historique.

#### Le rappel à l'enregistrement

À « Enregistrer », à « Enregistrer sous » ou à l'enregistrement demandé en fermant la fenêtre, s'il reste des champs obligatoires vides, une fenêtre dit combien et propose deux choix :

* « Voir le premier » : rien n'est enregistré, le nom et l'emplacement du document restent ceux d'avant, et le curseur va au premier champ obligatoire vide.
* « Enregistrer quand même » : le document s'enregistre, sans que la question revienne pour cet enregistrement.

La touche Échap ferme le rappel sans enregistrer et sans déplacer le curseur. L'enregistrement n'est jamais empêché : le rappel n'apparaît pas pour un document sans champ obligatoire, ni quand tous sont remplis.

#### « Tout créer » sur tout le document

Dans « Préparer », après « Détecter les champs », deux boutons créent les champs proposés :

* « Tout créer » crée les propositions de la page montrée, comme avant.
* « Tout créer sur le document » détecte de nouveau chaque page, une à une. La fenêtre reste utilisable, et le panneau affiche la progression, par exemple « Détection : page 12 sur 27 », avec un bouton « Arrêter ». Vous pouvez passer à une autre tâche (« Pages », par exemple) pendant la détection : elle continue, et en revenant à « Formulaire » vous retrouvez « Préparer » avec sa progression ; les champs se créent à la fin, même si vous n'êtes pas revenu.

La détection s'arrête sans rien créer si vous cliquez sur « Arrêter », appuyez sur Échap, cliquez de nouveau sur « Détecter les champs » ou passez à « Remplir », ou si le document est fermé ou remplacé, ou si ses pages changent. Un message le dit chaque fois : « Détection arrêtée : aucun champ n'a été créé. », avec la raison quand elle n'est pas l'un de vos gestes d'arrêt.

À la fin de la détection, tous les champs sont créés en une seule opération : un seul « Annuler » (Ctrl+Z) les retire tous. Les noms restent uniques sur tout le document, y compris face aux champs déjà présents. Une proposition qu'un champ recouvre déjà n'est pas créée. Un message fait le bilan, par exemple « 214 champs créés sur 25 pages, 2 pages sans champ. » : une page sans proposition ou illisible y est comptée sans empêcher les autres. Une page qui porte déjà ses champs (créés avant par « Tout créer » sur cette page, par exemple) n'est pas dite « sans champ » : le bilan la compte à part, « 1 page déjà remplie ».

Si le document change pendant la détection (une autre opération, un « Annuler »), rien n'est créé et un message invite à recommencer. Si l'écriture des champs est refusée, un message en donne la raison et précise qu'aucun champ n'a été créé.

## Nouveautés de la version 1.28

### Masquer une zone, chercher et masquer, métadonnées à l'enregistrement

Ce texte rejoindra le guide de PurePDF ; il décrit les ajouts de l'étape 51.

#### Masquer une zone tracée à la souris

1. Ouvrez la tâche « Structure », section « Caviardages en attente ».
2. Cliquez sur « Zone à masquer » : la pastille de l'outil s'affiche en haut de la page.
3. Tracez un rectangle sur la page, bouton gauche enfoncé. Relâché, il devient une zone à masquer, encadrée de rouge. Vous pouvez en tracer plusieurs, sur plusieurs pages, y compris sur une page scannée.
4. Échap abandonne le rectangle en cours de tracé ; un second Échap, ou « Quitter », ferme l'outil.

Tant qu'elle n'est pas appliquée, une zone à masquer reste modifiable :

* un clic la choisit : faites-la glisser pour la déplacer, ou tirez l'une de ses quatre poignées pour la redimensionner ;
* la touche Suppr, ou le bouton « Supprimer la zone », la retire sans toucher au contenu de la page ;
* Ctrl+Z annule chaque étape : la pose, le déplacement, le redimensionnement ou la suppression.

La zone suit le zoom, la rotation de la page et l'affichage de deux pages côte à côte.

#### Appliquer les zones

Rien n'est effacé tant que vous n'avez pas cliqué sur « Appliquer » (une page) ou « Tout appliquer » dans « Caviardages en attente ». L'application retire pour de bon le texte, la partie d'image et les annotations qui se trouvent sous chaque zone, et laisse un rectangle noir. Après l'enregistrement, ce contenu n'est plus dans le fichier : ni à la copie du texte, ni dans les objets du PDF.

Après l'application, l'éditeur relit le texte sous chaque zone. Si un mot y reste lisible (un texte peint par un motif de remplissage ou par un masque, que l'éditeur ne sait pas effacer), rien n'est appliqué : le message « Rien n'a été appliqué : le texte sous les zones de caviardage reste lisible dans le fichier. Les zones restent en attente. » s'affiche, et le document reste tel qu'il était. Rien n'est appliqué non plus quand un motif de remplissage, un masque ou une police dessinée (Type3) d'une page à caviarder contient autre chose que des traits, des formes et des couleurs : une image, du texte, ou un contenu que l'éditeur ne sait pas lire. L'éditeur ne sait pas effacer ce contenu ni dire où il se peint, alors il refuse une telle page, même si ce contenu se trouve loin des zones, et le message « Rien n'a été appliqué : la page 2 dessine une image ou un texte par un motif, un masque ou une police que le caviardage ne sait pas effacer, et ce contenu resterait dans le fichier. Les zones restent en attente. » s'affiche, avec le numéro de la page refusée. Le caviardage n'efface pas non plus les dégradés, même les plus simples : tout dégradé d'une page à caviarder fait refuser la page, où qu'il se trouve, avec le message « Rien n'a été appliqué : la page 2 dessine un dégradé que le caviardage ne sait pas effacer, et ce dégradé resterait dans le fichier. Les zones restent en attente. » En résumé, quand une page porte un contenu que l'éditeur ne sait pas effacer sûrement (un dégradé, un motif, une police dessinée), il refuse de caviarder cette page et n'efface rien.

Le caviardage ne touche que les pages. Quand la dernière zone est appliquée et que le document contient encore des métadonnées (titre, auteur), des signets ou des pièces jointes, l'éditeur les nomme et propose de les retirer, car le texte effacé peut s'y lire. Si vous acceptez, Ctrl+Z annule ce retrait. Si vous refusez, ils restent dans le document et un message le rappelle : vérifiez-les avant de le partager.

#### Chercher et masquer

1. Dans « Caviardages en attente », cliquez sur « Chercher et masquer ».
2. Cochez les motifs à chercher : IBAN, numéro de sécurité sociale, adresse de courriel, numéro de téléphone. Vous pouvez aussi saisir un mot ou une expression ; la recherche ne tient pas compte des majuscules.
3. Cliquez sur « Chercher ». Les occurrences s'affichent page par page, chacune avec un extrait et une case cochée.
4. Décochez ce qui ne doit pas être masqué, puis cliquez sur « Marquer la sélection » : une zone à masquer est posée sur chaque occurrence cochée. Rien n'est encore appliqué : relisez les zones sur la page, retirez celles que vous ne voulez pas, puis appliquez-les par le bouton « Appliquer ».

Un IBAN ou un numéro de sécurité sociale n'est proposé que si sa clé de contrôle est juste ; les espaces et un retour à la ligne au milieu du numéro n'empêchent pas de le trouver. Une page sans texte (un scan dont le texte n'a pas été reconnu) n'est pas lue : la recherche donne leur nombre et leurs numéros. Passez d'abord par « Reconnaissance Textuelle du document (OCR) » pour y chercher.

Les valeurs trouvées ne sont écrites dans aucun journal et ne quittent pas votre ordinateur.

Tout ce qui ferme « Chercher et masquer » après une recherche (Ctrl+Z, une autre page, un autre outil, un clic sur une autre tâche de la barre des tâches) le dit par un message : ses résultats ne valent plus, il faut relancer la recherche.

#### Métadonnées saisies puis enregistrement

Si vous avez modifié des métadonnées dans « Structure » sans cliquer sur « Appliquer les métadonnées », « Enregistrer » et « Enregistrer sous » les appliquent d'abord, puis écrivent le fichier. Cela vaut même si le panneau « Structure » n'est plus affiché. Ctrl+Z annule cette application comme si vous aviez cliqué sur le bouton.

### Copie de secours, « Enregistrer une copie », journal (étape 52)

#### La copie de secours

Un document modifié et pas encore enregistré est copié toutes les 30 secondes au plus, tant qu'il change, dans le dossier `secours` du dossier des préférences (`%APPDATA%\EditeurPDF\secours`). La copie ne va jamais à côté du PDF. Si le dossier des préférences est sur un partage réseau, aucune copie n'est écrite.

La copie ne change rien au document : il reste « modifié », son historique d'annulation reste entier, et le fichier d'origine n'est pas touché. Un PDF protégé par mot de passe est copié chiffré comme son fichier, et le mot de passe n'est écrit nulle part. La copie ne garde ni l'historique d'annulation ni le texte en cours de saisie dans une case de « Texte ».

« Enregistrer », « Fermer le document » accepté et la fermeture normale de la fenêtre retirent la copie : après un usage sans incident, le dossier `secours` est vide.

Après un arrêt brutal (fenêtre tuée, panne de courant, « Fermer de force »), le lancement suivant propose chaque copie restée, avec le nom du document et l'heure de la copie :

* « Reprendre » ouvre la copie comme document modifié, rattaché au fichier d'origine : « Enregistrer » écrira dans ce fichier, et rien n'y est écrit avant. Un PDF protégé demande son mot de passe, comme à l'ouverture. La copie reprise devient aussitôt la copie de secours de cette fenêtre : un nouvel arrêt brutal juste après la propose encore. Une reprise refusée (mot de passe annulé, question des modifications non enregistrées refusée) laisse la copie en place.
* Avec plusieurs copies, la proposition reste ouverte après une reprise. « Reprendre » une autre copie alors que le document repris est modifié pose d'abord une question qui nomme ce document et la copie à reprendre, et dit que ses modifications seront perdues. « Annuler » garde le document ouvert et modifié ; « Fermer » rend alors la page pour l'enregistrer, et les autres copies sont proposées au lancement suivant.
* « Jeter » supprime la copie, après confirmation ; le document déjà repris n'est pas touché.
* « Fermer » laisse les copies pour le lancement suivant.

Chaque onglet a ses propres copies : un onglet ne voit pas la copie d'un autre onglet encore ouvert. Une copie illisible se propose comme « Copie illisible », avec « Jeter » seulement.

#### Le menu « Enregistrer »

Depuis le 2026-12-10, la barre n'a plus qu'un bouton « Enregistrer », marqué d'une flèche vers le bas. Il ouvre un menu de deux choix : « Enregistrer » (Ctrl+S), qui écrit le document dans son fichier, et « Enregistrer sous… » (Ctrl+Maj+S), qui demande un autre emplacement. Les raccourcis restent directs, sans passer par le menu. Au clavier, Entrée ou Flèche bas ouvre le menu, les flèches passent d'un choix à l'autre, Échap le ferme. Le point bleu des modifications non enregistrées reste sur le bouton. Le bouton « Enregistrer une copie » a quitté la barre ce jour-là.

#### Le nom proposé

Pour « Enregistrer sous », un document sans nom reçoit un nom fait de la date du jour et de son titre, par exemple `2026-11-29 Rapport annuel.pdf`. Un document est sans nom quand il n'a pas de fichier et porte le nom que l'application donne par défaut : la page vierge « Sans titre.pdf », un PDF déposé dans le navigateur sous le nom « document.pdf », une copie de secours reprise sans fichier d'origine. Le titre vient de la métadonnée du PDF, sinon de la première ligne de texte de ses trois premières pages ; il perd les caractères que Windows refuse dans un nom (`< > : " / \ | ? *` et les caractères de contrôle), il est coupé à 60 caractères au plus sur une fin de mot (un seul mot plus long est coupé à 60), puis perd ses points et espaces finaux. Un titre qui se réduit à un nom réservé de Windows (CON, PRN, AUX, NUL, COM1 à COM9, LPT1 à LPT9, même suivi d'une extension) ne compte pas. Sans titre lisible (page vierge vide, scan sans texte), le nom proposé est « Sans titre.pdf », sans date. Un document qui a déjà un nom de fichier garde le sien.

#### Le journal

Une erreur inattendue (une opération ou un enregistrement qui échoue de façon imprévue) laisse une ligne datée dans `journal.txt` du dossier des préférences. Une ligne porte la date et l'heure, le type de l'erreur, l'action demandée et l'endroit du code. Elle ne porte jamais le contenu d'un PDF, la valeur d'un champ ni un mot de passe. Le journal pèse 1 Mo au plus : au-delà de 512 Ko, `journal.txt` devient `journal.1.txt` et un nouveau journal commence.

Dans « À propos », section « Confidentialité » :

* « Ouvrir le journal » l'ouvre dans le Bloc-notes ; s'il n'existe pas encore, un journal vide est créé puis ouvert.
* « Effacer le journal » supprime ses deux fichiers, après confirmation.

#### Les fichiers temporaires oubliés

Un enregistrement interrompu peut laisser à côté du PDF un fichier caché `.~xxxx.tmp`. À l'ouverture d'un PDF par son chemin et à chaque enregistrement réussi, ces fichiers du même dossier vieux de plus d'un jour sont retirés. Un fichier plus récent, d'un autre nom, tenu ouvert par un autre programme, un dossier ou un lien reste en place, et rien n'empêche l'ouverture ni l'enregistrement.

#### Un PDF tronqué

Un PDF coupé avant sa fin est reconstruit à la lecture. À son ouverture, un avertissement s'affiche une fois : des pages peuvent manquer, et « Enregistrer » remplacerait l'original par la version reconstruite. Un PDF sain n'en montre aucun.

### Plages de pages et tampons (étape 53)

Texte destiné au guide de l'utilisateur, à reprendre dans `docs/guide.md` lors de la fusion.

#### Choisir les pages

« Imprimer », « PDF vers Word » et « Numéros et tampons » proposent les mêmes portées :

| Portée | Pages prises |
| --- | --- |
| « Tout le document » | toutes les pages, choix proposé d'office |
| « Page courante » | la page affichée |
| « Pages choisies » | les vignettes sélectionnées (clic, Ctrl+clic, Maj+clic), proposé quand elles diffèrent de la seule page courante |
| « Plage » | les pages écrites dans le champ « Plage de pages » |

Une plage s'écrit comme dans une fenêtre d'impression : `3`, `2-5`, `1,4,7-9`, avec des espaces si l'on veut. Les pages se comptent à partir de 1 ; une page citée deux fois ne compte qu'une fois, et les pages sont toujours prises dans l'ordre du document. Le champ reprend d'office les pages choisies dans les vignettes. Une plage à l'envers (`5-2`), un 0, une page au-delà du document ou un texte illisible sont refusés avec un message qui dit quoi corriger, par exemple « La page 14 n'existe pas : ce document en a 12. » ; rien n'est alors préparé.

#### Imprimer

Ctrl+P ou le bouton « Imprimer » ouvre la fenêtre « Imprimer ». Les choix sont à gauche ; à droite, l'aperçu montre chaque feuille telle qu'elle sortira. Ctrl+P puis Entrée imprime tout le document sur l'imprimante par défaut. Échap ferme la fenêtre sans rien imprimer. À chaque ouverture, la fenêtre repart des réglages de l'imprimante, avec une seule copie. Seule la qualité choisie est gardée.

| Partie | Ce que vous y réglez |
| --- | --- |
| Imprimante | l'imprimante et son état, le nombre de copies, le noir et blanc, l'économie d'encre (plus clair) ; « Propriétés » ouvre les réglages propres à l'imprimante |
| Pages | tout le document, la page courante, les pages choisies ou une plage ; les pages paires ou impaires seulement ; la dernière feuille en premier |
| Mise en page, « Taille » | réduire les pages trop grandes, ajuster à la feuille, garder la taille réelle ou choisir une échelle |
| Mise en page, « Multiple » | 2 à 16 pages par feuille, ou votre propre grille, leur ordre et leur bord |
| Mise en page, « Livret » | deux pages par face, dans l'ordre de lecture une fois les feuilles pliées ensemble au milieu |
| Mise en page, « Affiche » | une page agrandie sur plusieurs feuilles, avec un recouvrement, des repères de coupe et le rang de chaque feuille |
| Papier | le format, le bac, l'orientation, le recto verso, la qualité et les annotations ; « Selon la page du PDF » choisit pour chaque page le papier de sa taille |

Le cadre pointillé de l'aperçu est la zone que l'imprimante atteint. Si un texte ou une image en sort, la fenêtre le signale : « Ajuster à la feuille » imprime alors la page en entier. Sous l'aperçu figurent la taille du papier, celle de la page, l'échelle et le nombre de feuilles.

Pendant l'impression, « Annuler » ou Échap arrête l'envoi ; les feuilles déjà envoyées peuvent encore sortir. Fermer PurePDF ou l'onglet à ce moment demande d'abord s'il faut arrêter l'impression. « Microsoft Print to PDF » demande où écrire son fichier. Un fichier qui porte déjà ce nom n'est remplacé qu'une fois le nouveau complet.

Sur une imprimante qui n'imprime que d'un côté, un livret se fait en deux fois : « Rectos seulement », puis « Versos seulement » après avoir remis les feuilles dans le bac.

« Fenêtre de Windows » ouvre l'impression de Windows pour les pages choisies. Sur un Mac, ou sans imprimante installée, la fenêtre « Imprimer » ne demande que les pages, puis celle du système s'ouvre.

Quand « Choisir les pages à imprimer » est coupé dans « Options », Ctrl+P et le bouton « Imprimer » passent tout le document à la fenêtre du système sans poser de question ; le bouton « Imprimer une plage » apparaît alors dans « Pages » et ouvre la fenêtre « Imprimer ».

#### PDF vers Word

« PDF vers Word » demande d'abord ses pages, puis le nom du fichier. Le fichier Word ne contient que les pages demandées, dans l'ordre du document. Les questions et refus d'avant valent aussi pour une plage : la question d'un PDF qui interdit la copie, le refus d'un dossier qui n'existe pas ou d'une écriture impossible, et une page sans texte, convertie comme dans le document entier.

#### Numéros et tampons

L'outil « Numéros et tampons » (tâche « Ajouter ») pose un même texte sur les pages choisies :

* « Numéro de page », sous la forme « 3 », « 3 / 12 » ou « Page 3 sur 12 », à partir du « Premier numéro » choisi. Chaque page de la portée reçoit le numéro suivant dans l'ordre du document ; le total affiché est le dernier numéro posé (premier numéro plus le nombre de pages de la portée, moins un). Une page sautée parce que trop petite garde son rang.
* « En-tête ou pied de page » ou « Texte libre » : le texte écrit dans « Texte », sur une ligne, 200 caractères au plus.
* « Copie », ou « Reçu le » suivi de la date du jour (par exemple « Reçu le 29 novembre 2026 »).

Choisissez la place parmi six (en haut ou en bas ; à gauche, au centre, à droite), avec une marge de 0 à 144 points depuis le bord de la page telle qu'elle s'affiche, une police (Helvetica, Times, Courier), une taille de 6 à 72 points et une couleur. Le tampon suit la rotation et le format de chaque page : il est toujours à l'endroit. L'aperçu montre la page courante avec le tampon, mis à jour quand un réglage change, sans rien modifier au document. « Valider » pose le tampon ; une page trop petite pour le texte et sa marge est laissée sans tampon et nommée dans les messages, les autres sont posées. Le texte posé est du vrai texte, qu'on peut sélectionner et chercher ; les champs de formulaire, les liens et les signets ne sont pas touchés.

#### Annuler

Toute la pose est une seule étape : un seul « Annuler » (Ctrl+Z) retire le tampon de toutes les pages. Le document ouvert est modifié mais le fichier d'origine ne change qu'à « Enregistrer ».

### Depuis l'Explorateur : assembler, rendre cherchable, les fichiers récents de l'icône

Texte destiné au guide de PurePDF (étape 54).

#### Assembler des PDF depuis l'Explorateur

Dans l'Explorateur de Windows, sélectionnez plusieurs PDF, faites un clic droit, puis choisissez « Assembler avec PurePDF ». Sous Windows 11, l'entrée se trouve sous « Afficher d'autres options ». PurePDF crée un seul nouveau document, « Sans titre.pdf », qui réunit les pages de tous les fichiers choisis. Si PurePDF est déjà ouvert, le document arrive dans un nouvel onglet ; sinon une fenêtre s'ouvre.

Les fichiers sont pris dans l'ordre de leur nom, sans tenir compte des majuscules, et les numéros sont lus comme des nombres : « page 2.pdf » vient avant « page 10.pdf ». L'ordre de la sélection dans l'Explorateur n'est pas suivi, car Windows ne le transmet pas de façon sûre. Pour un autre ordre, réorganisez les pages ensuite, ou renommez les fichiers avant l'assemblage.

Le nouveau document n'est pas enregistré : « Enregistrer » demande où le ranger. Aucun des fichiers choisis n'est modifié.

Un fichier qui ne peut pas entrer dans l'assemblage est laissé de côté, et PurePDF le nomme avec la raison : protégé par un mot de passe, n'est pas un PDF, introuvable ou illisible. Les autres fichiers sont assemblés. Si aucun fichier ne peut l'être, rien ne s'ouvre et le message les nomme tous. Pour assembler un PDF protégé, ouvrez-le d'abord avec son mot de passe, enregistrez-en une copie sans protection, puis assemblez cette copie.

Un seul PDF choisi s'ouvre simplement, comme par un double clic.

Si le document de l'onglet montré a des modifications non enregistrées et que PurePDF ne peut pas ouvrir d'onglet, rien n'est remplacé : un message demande d'enregistrer ou de fermer ce document, puis de recommencer.

#### Rendre un PDF cherchable

Un clic droit sur un seul PDF propose « Rendre cherchable avec PurePDF ». PurePDF ouvre le fichier, dans son onglet s'il y est déjà, puis lance la reconnaissance du texte, comme un clic sur le bouton « Reconnaissance Textuelle du document (OCR) ». Le message de progression, puis le résultat, s'affichent comme d'habitude. Le texte reconnu reste à enregistrer : le fichier n'est pas modifié tant que vous n'avez pas choisi « Enregistrer ».

Si l'OCR ne trouve aucun texte qui manque, PurePDF le dit (« Aucun texte nouveau trouvé ») et ne change rien. Un PDF protégé demande son mot de passe avant la reconnaissance.

#### Une commande refusée

Ces deux entrées passent des options à PurePDF (`--assembler` et `--cherchable`). Une option inconnue, un fichier introuvable ou une commande sans fichier est refusée : un message de Windows dit pourquoi, et aucune fenêtre ne s'ouvre.

#### Les fichiers récents sur l'icône

Un clic droit sur l'icône de PurePDF dans la barre des tâches, ou sur son raccourci épinglé, montre la catégorie « Fichiers récents ». Elle reprend la liste de l'accueil : les fichiers épinglés d'abord, puis les derniers ouverts, dix au plus. Un clic ouvre le fichier dans la fenêtre déjà ouverte, ou dans une nouvelle fenêtre.

Cette liste suit celle de l'accueil : une ouverture, une épingle, « Retirer », « Effacer la liste » et « Ne plus garder les fichiers récents » la mettent à jour aussitôt. Elle ne contient que des chemins de fichiers, jamais un mot de passe. Si Windows refuse la liste (par exemple quand « Afficher les éléments récemment ouverts » est désactivé dans Paramètres, Personnalisation, Démarrer), PurePDF continue sans rien dire, et la liste de l'icône reste vide.

#### Limites

* Windows ne montre l'entrée « Assembler avec PurePDF » que pour une sélection d'environ quinze fichiers au plus. Pour davantage, ouvrez le premier fichier puis ajoutez les autres par « Insérer un PDF ».
* PurePDF attend environ une seconde après le dernier fichier transmis par l'Explorateur avant d'assembler : le nouveau document apparaît donc avec un court délai. Cent fichiers au plus s'assemblent en une fois.
* « Rendre cherchable » prend un fichier à la fois, jamais plusieurs.
* Un raccourci de PurePDF épinglé à la barre des tâches avant cette version peut montrer sa propre icône à côté de la fenêtre. Désépinglez-le, puis épinglez de nouveau la fenêtre ouverte.
* Pour la copie Python (installée par `installer.cmd`), les fichiers de la liste de l'icône s'ouvrent par `pythonw.exe`. La première ouverture peut prendre quelques secondes de plus qu'avec l'exécutable.
* Les deux entrées du menu sont posées pour l'utilisateur courant seulement, et la désinstallation les retire. Le double clic et « Ouvrir avec » restent inchangés.

### La fenêtre « Options »

Le bouton « Options », la roue crantée en bas de la colonne de droite, ouvre une fenêtre au centre de PurePDF. Les six rubriques sont à gauche, les réglages de la rubrique choisie à droite, chacun avec son nom, une courte explication et son contrôle. La touche Échap, la croix ou un clic hors de la fenêtre la ferment.

Chaque changement s'applique aussitôt, sans bouton « Appliquer », dans tous les onglets ouverts, et reste gardé pour les lancements suivants. La fenêtre rouvre sur la dernière rubrique vue. Un message, par exemple un refus d'écriture, s'affiche en bas de la fenêtre tant qu'elle est ouverte.

Au clavier : les flèches haut et bas changent de rubrique, Tab passe aux réglages, la barre d'espace bascule un interrupteur, et les flèches choisissent dans une liste ou une rangée de pastilles.

#### Apparence

* **Thème** : « Clair » ou « Sombre », le même réglage que le bouton soleil et lune.
* **Couleur d'accent** : la couleur qui met en valeur l'outil actif, le bouton principal et l'onglet courant, dans les deux thèmes. Huit choix : Bleu électrique (par défaut), Cobalt, Glacier, Indigo, Rose, Orange, Rouge framboise, Ambre. La pastille choisie porte un anneau, et son nom s'écrit dessous.
* **Fond** : les teintes de l'interface. Le thème sombre en propose quatre (Graphite par défaut, Nuit bleutée, Noir profond, Ardoise) et le thème clair cinq (Papier par défaut, Gris neutre, Blanc pur, Brume bleutée, Lin). La rangée montre les fonds du thème en cours, et chaque thème garde le sien.
* **Fond de la présentation** : la couleur autour des pages en plein écran (F5), « Couleur du thème » (par défaut) ou « Noir ».

Les avertissements restent ambre quel que soit l'accent, et les couleurs posées sur la page du PDF ne changent pas.

#### Ouverture des documents

* **Zoom à l'ouverture** : « Largeur de la page », « Page entière » ou « 100 % » (par défaut). Il vaut pour les documents ouverts ensuite, jamais pour celui qui est affiché. Avec « 100 % », un zoom changé à la main reste gardé pour le document ouvert ensuite dans le même onglet.
* **Affichage** : « Une page » ou « Deux pages côte à côte ». Un document d'une seule page reste en vue simple.
* **Rouvrir la dernière session** : coupé, l'accueil ne propose plus de rouvrir les onglets de la dernière session.
* **Garder les fichiers récents** : le même réglage que « Ne plus garder » de l'accueil. Le couper pose la même question et efface la liste.

#### Sur la page

* **Aides visuelles** : les icônes des tableaux à copier, les cadres des champs de calcul et la teinte des champs de formulaire. Coupées, elles ne s'affichent plus et leur bouton quitte la barre du zoom.
* **Encadrer les champs de calcul** : un cadre bleu pointillé sur les champs qu'un calcul lit, un cadre vert marqué « fx » sur ceux qu'il remplit.

Ces repères ne changent ni le PDF, ni l'enregistrement, ni l'impression.

#### Enregistrement et impression

* **Copie de secours** : « Jamais », « 30 s » (par défaut), « 1 min », « 2 min » ou « 5 min ». « Jamais » coupe la copie après une question et efface les copies restées sur ce PC ; une durée la remet à cet intervalle.
* **Rappel des champs obligatoires** : coupé, l'enregistrement ne demande plus rien pour les champs obligatoires vides ; ils restent marqués et leur compte reste affiché.
* **Choisir les pages à imprimer** : coupé, « Imprimer » et Ctrl+P impriment tout le document, et « Imprimer une plage » apparaît dans « Pages ». « PDF vers Word » suit la même règle.

#### Sécurité et mises à jour

* **JavaScript des PDF** : le choix pour un PDF ouvert pour la première fois, « Bloqué » au premier lancement. « Autorisé » n'active jamais seul un PDF qui a un script suspect ou un script qui cherche à sortir du fichier.
* **Rechercher les mises à jour chaque jour** : une fois par jour, PurePDF lit sur GitHub si une version plus récente existe. Aucune donnée des documents n'est envoyée. Coupée, la recherche se fait à la demande, dans « À propos », où le même réglage se trouve aussi. Cette ligne n'existe que dans la version installée sur Windows.
* **Lecture des scans par IA** : « Lecture rapide » et « Analyse poussée », chacune avec son bouton « Installer » (voir « Relire un tableau par IA »). Rien n'est téléchargé avant ce clic. Les fichiers viennent de la page GitHub de PurePDF, et PurePDF contrôle leur signature avant de s'en servir. « Annuler » arrête l'installation. Un téléchargement interrompu garde les fichiers déjà reçus en entier pour l'essai suivant. « Désinstaller » supprime les fichiers de cette lecture, et désinstaller PurePDF les supprime aussi.

#### Gardé sur ce PC

Trois lignes disent ce que PurePDF retient, sans montrer l'image ni le texte : **Signature**, **Mentions** et **Style du texte**. Chaque bouton « Oublier » efface après une question. Celui de la signature efface toutes vos signatures gardées et votre date manuscrite ; la question dit ce qui va disparaître. Oublier les mentions garde le lieu « Fait à ». Un bouton « Oublier » sans rien à oublier est grisé et entouré de pointillés.

#### Réinitialiser les options

Le lien en bas à gauche remet l'accent, les deux fonds, le fond de la présentation, les fichiers récents et les réglages des rubriques « Ouverture des documents », « Sur la page » et « Enregistrement et impression » à leurs valeurs par défaut, après une question qui dit ce qui change. Le thème, le choix du JavaScript et la recherche des mises à jour restent les vôtres, et rien n'est effacé. Si le dossier des préférences refuse l'écriture, la fenêtre le dit et montre les réglages restés en place.

Ces choix sont gardés dans le fichier `options.json`, à côté de `preferences.json`, dans le dossier des préférences de PurePDF sur ce PC.

## Nouveautés de la version 1.29

### Finitions, premier lot

#### Fichiers récents (accueil)

* Quand une autre fenêtre de l'éditeur tient un instant la liste des fichiers récents, l'accueil le dit : « La liste des fichiers récents est momentanément indisponible ; elle sera relue dans un instant. » Il la relit de lui-même toutes les deux secondes environ, sans rien faire de votre part ; une liste déjà affichée reste visible pendant ce temps.
* « Réessayer d'effacer la liste » ne lance qu'un essai à la fois : cliquer plusieurs fois de suite n'en empile pas d'autres.
* Une liste des récents réenregistrée en UTF-16 par un éditeur de texte est lue comme les autres.
* Quand la liste est abîmée plusieurs fois, chaque copie mise de côté est gardée (`recents.unreadable.json`, puis `recents.unreadable.2.json`, et ainsi de suite) ; « Ne plus garder les fichiers récents » les efface toutes.
* Une ligne de la liste qui porte un nom de fichier impossible (caractère de contrôle, caractère incomplet) est écartée ; les autres fichiers restent dans la liste.

#### Commandes (Ctrl+K)

* Après **Échap**, le curseur revient sur le bouton qui l'avait, même si l'accueil a redessiné ce bouton pendant que la liste des commandes était ouverte.
* **Aller à la page N** n'est proposé que pour un nombre entier écrit en chiffres. Un très grand nombre s'affiche tel qu'il a été tapé, grisé, avec le nombre de pages du document ; « 1e3 », « 2.5 » ou « -3 » ne proposent aucune page.

#### Rechercher (Ctrl+F)

* Une recherche lancée avec une page de départ qui n'existe pas est refusée sans interrompre la recherche en cours.

#### Formulaires

* Un nom de champ qui n'affiche rien (fait seulement de caractères invisibles ou de remplissage) est refusé au renommage d'un champ avec le message « Donnez un nom au champ. ». La détection des champs ne propose plus de tels noms. À la création, un nom laissé vide, ou fait seulement d'espaces, reçoit toujours le nom par défaut (Texte1, Case1…).
* À petit zoom (25 %), un clic au centre d'une case à cocher collée à une voisine coche bien cette case, et non sa voisine.

### Les réglages de PurePDF

La section « La fenêtre Options » décrit tous les réglages.

## Nouveautés de la version 1.30

### Exporter en texte, Markdown ou HTML

Texte destiné au guide de PurePDF, à reprendre dans `docs/guide.md` par la session qui publie.

#### Exporter le document

Dans la tâche « Convertir », le bouton « Exporter » écrit le contenu du document dans un autre format. Il exporte le document tel qu'il est affiché, modifications non enregistrées comprises ; le PDF lui-même ne change pas.

1. Choisissez les pages, comme pour « PDF vers Word » : tout le document, la page courante, les pages choisies ou une plage (« 1,4,7-9 »). Échap ferme la fenêtre sans rien écrire. Si « Choisir les pages à imprimer » est coupé dans « Options », tout le document est exporté sans question.
2. Choisissez le format, puis le nom du fichier. Le nom proposé est celui du PDF avec la nouvelle extension. Windows demande avant de remplacer un fichier qui existe déjà.

Les trois formats :

* « Texte (.txt) » : le texte seul, dans l'ordre de lecture (une page à deux colonnes est lue colonne après colonne), avec une ligne « --- Page 3 --- » au début de chaque page.
* « Markdown (.md) » : les titres, le gras, l'italique, les listes à puces et numérotées, et les tableaux. Un en-tête ou un pied de page identique sur toutes les pages n'est écrit qu'une fois. Les images vont dans un dossier voisin du fichier, nommé comme lui suivi de « _images » (par exemple « rapport_images » pour « rapport.md ») ; sans image, aucun dossier n'est créé. Un mot coupé en fin de ligne par un trait d'union est recollé, en Markdown comme en HTML ; un mot composé, comme « peut-être », garde le sien.
* « HTML (.html) » : une seule page à ouvrir dans un navigateur, avec les mêmes titres, listes et tableaux, et les images incluses dans le fichier lui-même. Elle ne contient aucun script et ne charge rien depuis Internet.

Les accents, les guillemets français et les ligatures (« fi », « fl ») sortent tels qu'à l'écran.

#### Pages scannées

Une page scannée dont le texte a déjà été reconnu (« Reconnaissance Textuelle du document (OCR) » ou « Rendre le texte modifiable ») s'exporte par ce texte. Une page sans aucun texte est signalée dans le fichier par une ligne « [Page 3 : aucun texte, page scannée] », et le message de fin dit combien de pages sont dans ce cas. L'export ne lance pas la reconnaissance du texte de lui-même : lancez « Reconnaissance Textuelle du document (OCR) », puis exportez de nouveau.

#### Un long document

Pendant l'export d'un long document, une fenêtre montre l'avancement, page par page. « Annuler » (ou Échap) arrête l'export sans laisser de fichier. À la fin, un message nomme le fichier écrit. Un PDF qui interdit la copie de son contenu demande d'abord votre accord ; si vous refusez, rien n'est écrit.

### Données du formulaire

Le bouton « Données du formulaire », dans la tâche « Convertir », juste après « Exporter », écrit les valeurs des
champs d'un formulaire dans un fichier JSON, ou remplit le formulaire ouvert depuis un tel fichier. Il ouvre une
petite fenêtre à deux choix : « Exporter en JSON » et « Importer un JSON ». « Annuler » ou Échap la ferme sans rien
faire.

#### Exporter en JSON

La fenêtre d'enregistrement de Windows propose le nom du PDF suivi de `_donnees.json`. Le fichier contient le nom
du PDF, la date, puis la liste `champs` : pour chaque champ son nom, son type (texte, case, bouton radio, liste,
liste déroulante, signature), sa valeur, sa page et, pour une liste ou un groupe de boutons radio, ses choix
possibles. Les valeurs sont celles affichées, y compris celles que vous n'avez pas encore enregistrées. Une case
cochée vaut `true`, décochée `false`. Un champ fait de plusieurs cases aux valeurs différentes (par exemple
« Homme » et « Femme ») vaut, comme un groupe de boutons radio, la valeur de la case cochée (`null` si aucune),
avec ses choix possibles. Un champ de signature dit seulement s'il est signé ou non, jamais l'image de
la signature. Un PDF protégé peut toujours être exporté.

#### Importer un JSON

Choisissez un fichier `.json` : chaque champ du fichier remplit le champ du même nom. Le message final compte les
champs remplis et nomme les champs sautés avec leur raison :

* absent du document : aucun champ ne porte ce nom ;
* en lecture seule : le PDF interdit de modifier ce champ ;
* choix inexistant : la liste, le groupe de boutons radio ou le champ à plusieurs cases ne propose pas cette valeur ;
* texte plus long que la limite du champ ;
* type différent du champ, ou valeur d'un autre type (par exemple du texte pour une case simple) ;
* case à plusieurs valeurs : la valeur doit nommer la case cochée, `true` seul ne dit pas laquelle ;
* champ de signature : l'import ne signe jamais.

Le PDF n'est pas enregistré : relisez-le, puis « Enregistrer ». Ctrl+Z annule tout l'import d'un coup. Un fichier
qui n'est pas du JSON, qui n'a pas de liste `champs`, ou qui dépasse 5 Mo est refusé sans rien changer. Un PDF
dont la protection interdit de remplir le formulaire refuse l'import : retirez la protection dans « Protection »
avec le mot de passe des droits, puis recommencez.

#### PDF sans formulaire

Un PDF sans aucun champ le dit, à l'export comme à l'import, sans ouvrir de fenêtre de fichier ni écrire de
fichier.

## Ce qu'on ne peut pas faire

* Compresser un PDF.
* Poser une signature électronique certifiée : la signature posée (image, tracé ou nom tapé) reste une image sur
  la page, sans certificat.
* Remplir un formulaire XFA (formulaire Adobe dynamique) : seuls les formulaires AcroForm se remplissent.
* Remettre en page le texte d'origine (reflux d'un paragraphe, déplacement de blocs) : la correction vise un mot,
  une ligne, un montant.
* Reconnaître d'autres langues que le français et l'anglais.
* Envoyer quoi que ce soit en ligne, créer un compte, synchroniser ou partager en ligne (« Partager » remet le fichier à Windows,
  et c'est vous qui l'envoyez) ; utiliser l'outil sous Linux, ou sur
  un Mac à processeur Intel (PyMuPDF, le moteur, n'existe pas pour lui dans la version de l'éditeur).
* Ouvrir un PDF protégé sans son mot de passe : l'application ne casse aucun mot de passe.
* Écraser le fichier d'origine sans « Enregistrer » explicite.

## Licences

PurePDF est un **logiciel libre**, sous licence GNU AGPL 3.0 (fichier `LICENSE.txt`, livré avec lui), fourni sans aucune
garantie. Vous pouvez l'utiliser, le modifier et le redistribuer. Son code source est sur
https://github.com/nerolave/PurePDF.

PyMuPDF embarque MuPDF d'Artifex, sous licence GNU AGPL 3.0 ou sous licence commerciale d'Artifex. Distribuer PurePDF,
modifié ou non, demande donc d'en fournir le code source sous la même licence.

Licences lues dans les métadonnées installées (`importlib.metadata`), nom, version et licence déclarée :

* `pdf2docx 0.5.13 : MIT` (convertisseur Word)
* `pymupdf 2.1 : Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License`
* `pywebview 6.2.1 : BSD 3-Clause License`
* `pyinstaller 6.22.3 : GPLv2-or-later with a special exception which allows to use PyInstaller to build and distribute non-free programs (including commercial ones)`
  (PyInstaller sert à construire ; l'exception permet de distribuer le programme construit sous sa propre licence)

Hors métadonnées Python : les données de langue de Tesseract (`fra.traineddata`, `eng.traineddata`, projet
tesseract-ocr/tessdata) sont sous licence Apache 2.0 ; l'interpréteur Python embarqué est sous licence PSF.

Le fichier `LICENCES.txt` du dossier de l'exécutable donne la licence de chaque composant embarqué, lue dans ses
métadonnées au moment de la construction.
