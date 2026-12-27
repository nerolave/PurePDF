"""History of the versions and texts of the panel « À Propos » (step 15).

``app.__version__`` (app/__init__.py) stays the single source of the current version.
This module only keeps its history and the texts the panel shows, served by
``GET /api/apropos`` (app/routes/apropos.py); the page keeps no copy of them.

To the pilot: every time ``__version__`` is bumped, add an entry at the TOP of
``HISTORY`` in the same commit, ``{"version": <the new __version__>, "date":
"YYYY-MM-DD", "changes": [<French sentences>]}``. A test
(tests/test_e15_apropos.py) fails while the first entry is not the current version.

Nothing here is looked up on the Internet: « Mises à jour » is this local history
(convention 3, no outgoing call).
"""

from __future__ import annotations

CREATOR = "Nerolave"

# Most recent first. Dates are those of the commit that set the version (YYYY-MM-DD).
HISTORY = (
    {
        "version": "1.55",
        "date": "2026-12-27",
        "changes": [
            "Pendant une présentation, le mode « Modifier » a un outil de plus, « Corriger » (touche T) : un clic sur un paragraphe l'ouvre sur la page, Ctrl+Entrée valide la correction, Échap l'annule et Ctrl+Z revient en arrière.",
            "Une page scannée se corrige toujours dans l'éditeur, et un texte ajouté avec « Remplir » se modifie avec « Remplir » : la présentation le dit quand vous cliquez dessus.",
            "« Soutenir PurePDF », dans « À propos », ouvre une nouvelle fenêtre : offrez un café avec Ko-fi, ou choisissez PayPal, Buy Me a Coffee, Bitcoin ou Ethereum.",
        ],
    },
    {
        "version": "1.54",
        "date": "2026-12-27",
        "changes": [
            "À l'ouverture d'un PDF scanné, un encart annonce « Le PDF est en mode image » et propose deux gestes : « Identifier le texte », pour rechercher et copier, et « Indexer tout le contenu », pour modifier le texte.",
            "« Présentation » a deux modes : « Présenter », où rien ne modifie le document, et « Modifier », pour remplir, surligner, raturer et commenter. Les commentaires affichés dans l'éditeur le sont aussi en présentation, et inversement.",
            "La reconnaissance du texte s'arrête avec le bouton « Annuler », et elle demande moins de mémoire sur les très grandes pages.",
            "Après un caviardage, PurePDF signale les métadonnées, les signets et les pièces jointes où le texte effacé peut encore se lire, et propose de les retirer.",
            "Un code caché dans un PDF piégé ne pourrait pas s'exécuter dans PurePDF. L'historique d'annulation d'un gros PDF occupe aussi moins de mémoire.",
        ],
    },
    {
        "version": "1.53",
        "date": "2026-12-27",
        "changes": [
            "« Rendre le texte modifiable » lit mieux les scans : un texte écrit de bas en haut dans la marge ne gêne plus les lignes voisines, et un code dont les zéros et les lettres O se confondent reste dans l'image au lieu d'être mal écrit.",
            "Si la conversion d'un scan ne vous convient pas, le panneau « Corriger » propose « Annuler la conversion », qui rend le scan comme avant, et « Essayer une IA locale… », qui le relit autrement.",
            "Les deux lectures par IA facultatives, « Lecture rapide » et « Analyse poussée », relisent maintenant une page entière à rendre modifiable, et plus seulement un tableau. Tout se passe sur votre PC, aucun document n'est envoyé.",
            "« Corriger » présente ces deux lectures par IA, dit à quoi chacune sert et mène à leur installation dans « Options ».",
        ],
    },
    {
        "version": "1.52",
        "date": "2026-12-26",
        "changes": [
            "Nouvelle fenêtre « Imprimer » (Ctrl+P) : tous les réglages à gauche, et à droite l'aperçu de chaque feuille telle qu'elle sortira.",
            "Vous y choisissez l'imprimante, les copies, le noir et blanc, le format, le bac, le recto verso, la qualité et les pages à imprimer. « Propriétés » ouvre les réglages propres à l'imprimante.",
            "Mise en page : ajuster à la feuille ou garder la taille réelle, 2 à 16 pages par feuille, un livret à plier, ou une affiche sur plusieurs feuilles.",
            "La fenêtre prévient quand un texte ou une image sort de la zone que l'imprimante atteint, et donne le nombre de feuilles avant d'imprimer.",
            "Un fichier « Microsoft Print to PDF » n'en remplace un autre qu'une fois complet, et fermer PurePDF pendant une impression demande d'abord s'il faut l'arrêter.",
        ],
    },
    {
        "version": "1.51",
        "date": "2026-12-26",
        "changes": [
            "En plein écran, amenez la souris ou le doigt tout en haut de l'écran : des boutons permettent de réduire la fenêtre, de quitter le plein écran ou de fermer PurePDF.",
            "Fermer PurePDF pendant une présentation ne le fait plus rouvrir en plein écran.",
            "Corrigé : dans un formulaire qui calcule, un nombre tapé avec une espace (« 1 200 ») est bien compté. Le total était faux quand le JavaScript du document était autorisé.",
            "« Remplir » dans « Présentation » : une case déjà marquée d'un X est reconnue, un champ verrouillé le dit, et les petites cases collées d'un code postal ou d'une date s'écrivent.",
            "Mise à jour : un installeur abîmé est refusé avant que la fenêtre se ferme, et les anciens installeurs téléchargés sont effacés.",
            "Clavier : la touche Menu ou Maj+F10 ouvre le menu de la page, et Échap ferme « À propos ».",
            "Les polices portent leur nom courant (« Times New Roman »), et le point d'un document modifié se voit mieux.",
            "À la fin d'une conversion de scan, le message dit avec quel outil corriger un mot.",
        ],
    },
    {
        "version": "1.50",
        "date": "2026-12-25",
        "changes": [
            "Chaque personne qui commente a sa couleur, avec son nom et son initiale sur chaque commentaire.",
            "Clic droit sur un commentaire : le modifier, le supprimer, lui donner une importance (« Réglé », « À revoir », « Important ») ou changer la couleur de son auteur.",
            "Les commentaires se déplacent à la souris, au doigt ou au clavier, en hauteur et d'une marge à l'autre. Leur trait suit, et leur place est gardée dans le PDF.",
            "La barre du bas de l'éditeur a les mêmes boutons que « Présentation » : surligner, raturer, commenter, afficher les commentaires à côté de la page.",
            "Nouveau dans « Présentation » : « Remplir » (E) complète les champs, coche les cases et écrit sur la page. Ce qui est rempli reste dans le document quand vous répondez « Non » à « Garder les annotations ? ».",
            "Corrigé : un texte en cours de modification est gardé quand vous enregistrez, fermez le document ou lancez la présentation.",
        ],
    },
    {
        "version": "1.49",
        "date": "2026-12-25",
        "changes": [
            "Nouveau, facultatif et en version d'essai : relire un tableau scanné par IA. « Lecture rapide » pour les tableaux nets, « Analyse poussée » pour les scans difficiles. Tout se passe sur votre PC, aucun document n'est envoyé.",
            "Chaque lecture par IA s'installe d'un clic dans « Options », rubrique « Sécurité et mises à jour », et se désinstalle de même.",
            "La fenêtre « Relire le tableau » montre l'image et le tableau lu côte à côte. Les valeurs douteuses sont signalées, et chaque case se corrige.",
            "Le tableau corrigé se copie, s'enregistre en CSV, ou s'écrit dans le PDF pour la recherche et la copie, sans changer l'image de la page.",
            "Sur Mac, PurePDF se met à jour lui-même : il propose la nouvelle version dans « À propos ».",
            "Corrigé : le menu « Enregistrer », ouvert juste après un document, ne se referme plus tout seul.",
        ],
    },
    {
        "version": "1.48",
        "date": "2026-12-24",
        "changes": [
            "Le biffage d'un scan est plus sûr : plus de morceau de lettre laissé à côté d'un remplacement, et l'initiale au milieu d'un nom part avec lui. Une page douteuse est signalée.",
            "Le biffage d'un scan est plus rapide, d'un tiers environ sur une page nette, et masque aussi les noms cyrilliques et grecs écrits dans une police courante.",
            "Dans un scan biffé, le remplacement prend l'aspect de la ligne : police, taille et couleur proches.",
            "La reconnaissance de texte lit les tableaux à traits case par case.",
            "En présentation, vos commentaires s'affichent dans les marges de la page.",
            "Un tableau copié ou exporté en CSV ne contient plus de formule : Excel n'exécute rien qui vienne d'un PDF.",
            "Les textes des boutons sont mieux contrastés, et « Annuler » nomme ce qu'il annule.",
            "Un texte fermé avec Échap se retrouve avec « Annuler ».",
            "Le volet « Annoter » s'ouvre bien plus vite dans un document qui porte beaucoup d'annotations.",
            "En Markdown et en HTML, un mot coupé en fin de ligne est recollé.",
            "Corrigé : enregistrer dans un dossier protégé répond tout de suite au lieu de rester bloqué.",
        ],
    },
    {
        "version": "1.47",
        "date": "2026-12-24",
        "changes": [
            "« Biffer le document » crée une copie où les noms, comptes, adresses et autres données personnelles sont remplacés par des exemples. Un index chiffré, gardé sur ce PC, retient les correspondances du dossier.",
            "« Retour à l'original » remet les vraies valeurs dans un document biffé, dans un texte collé ou dans une image. Une lecture douteuse est signalée et reste à vérifier.",
            "« Partager » propose aussi une copie biffée.",
            "Les tableaux des documents scannés et des photos s'exportent vers Excel, case par case. Une case illisible est signalée.",
            "Les tableaux d'un PDF de logiciel sortent plus complets : moins de cases vides ou regroupées.",
            "« À propos » permet de soutenir PurePDF par un don, si l'envie vous en prend.",
        ],
    },
    {
        "version": "1.46",
        "date": "2026-12-23",
        "changes": [
            "Nouvelle tâche « Annoter » : surligner en quatre couleurs, raturer et commenter un passage. Un volet liste vos commentaires et vos surlignages.",
            "Des notes privées, protégées par un mot de passe et cachées dès la fermeture du document.",
            "Une « Fiche de révision » réunit vos passages surlignés, par titre ou par couleur : copiez-la, ou exportez-la en Word, en PDF ou en Markdown.",
            "« Présentation » (F5) a sa barre : zoom, une ou deux pages, surligneur, commentaire et pointeur laser. En sortant, vous gardez ou retirez les annotations faites.",
            "Ouvrir un document dans Word est bien plus rapide : l'étape et le pourcentage s'affichent, et « Annuler » arrête aussitôt.",
            "Le menu « Enregistrer » propose une copie allégée et une copie protégée par un mot de passe.",
            "« Suggérez une amélioration » est toujours visible à droite, et l'adresse mail à utiliser se copie d'un clic.",
            "Les messages s'affichent seulement en haut du document : l'encadré du bas du panneau disparaît.",
            "Corrigé : fermer PurePDF pendant la lecture d'un long document scanné ne demande plus d'enregistrer un document que vous n'avez pas modifié.",
            "Corrigé : corriger un mot d'un document scanné ne fige plus PurePDF.",
        ],
    },
    {
        "version": "1.45",
        "date": "2026-12-23",
        "changes": [
            "Un champ « Rechercher » reste visible en haut : il montre les passages trouvés avec leur page, et les commandes de PurePDF.",
            "Nouveau menu « Partager » : envoyer le document à une autre application, le copier, l'ouvrir dans Word, porter ses tableaux dans Excel. Vous choisissez les pages, et une copie allégée ou protégée par mot de passe.",
            "Les messages s'affichent dans un bandeau en haut du document ; une erreur y reste jusqu'à sa fermeture.",
            "Vous gardez une signature et une date écrite à la main, posées ensemble ou séparément.",
            "Les réglages sont réunis dans une fenêtre « Options », rangée par rubriques.",
            "Un document scanné propose de reconnaître son texte dès l'ouverture, et son avancement reste visible.",
            "Un bouton « Une page » ramène à une seule page, et le compteur nomme toutes les pages affichées.",
            "Les calculs d'un formulaire ont leur propre section, « Calculs ».",
            "« À propos » permet d'envoyer une remarque, par mail ou sur GitHub.",
            "Corrigé : supprimer, déplacer ou extraire des pages ne fait plus perdre les champs d'un formulaire.",
        ],
    },
    {
        "version": "1.44",
        "date": "2026-12-18",
        "changes": [
            "Version d'essai de la mise à jour automatique : rien ne change dans le logiciel, seul son numéro de version passe à 1.44.",
        ],
    },
    {
        "version": "1.43",
        "date": "2026-12-18",
        "changes": [
            "PurePDF se met à jour tout seul : il cherche une nouvelle version sur GitHub, la télécharge, vérifie sa signature, puis l'installe quand vous le décidez. « À propos » montre l'état de la recherche.",
            "Vous gardez plusieurs signatures et choisissez celle à poser, par exemple une signature datée puis votre signature personnelle.",
            "Nouveau mode « Présentation » : F5 montre le document seul, en plein écran sur fond noir, en lecture seule.",
            "Un bouton de la barre du zoom affiche ou masque les aides posées sur la page, et PurePDF retient ce choix.",
            "La reconnaissance du texte d'un document scanné affiche son avancement en pourcentage : « 40 %, 2 pages sur 5 ».",
            "PurePDF est un logiciel libre sous licence AGPL 3.0 : son code source est publié sur GitHub.",
        ],
    },
    {
        "version": "1.42",
        "date": "2026-12-17",
        "changes": [
            "Le logiciel s'appelle désormais PurePDF : son installeur remplace l'Éditeur PDF et garde vos réglages, vos fichiers récents et votre signature.",
            "Nouveau logo et nouvelles icônes, nets à toutes les tailles, pour le logiciel, les fichiers PDF et l'installeur.",
            "Une fenêtre de démarrage s'affiche pendant le chargement du logiciel.",
            "Un long PDF scanné s'ouvre sans attendre : la recherche des pages scannées se fait en arrière-plan, quand vous choisissez « Corriger ».",
        ],
    },
    {
        "version": "1.41",
        "date": "2026-12-17",
        "changes": [
            "Avec l'outil « Sélectionner », une icône signale chaque tableau : son menu copie le tableau entier, avec ou sans mise en forme, ou l'enregistre pour Excel (.xlsx) ou en CSV.",
            "Un tableau qui continue sur les pages suivantes se copie et s'enregistre comme un seul, son en-tête de colonnes gardé une fois.",
            "Un tableau posé comme une image dans une page de texte est lu lui aussi : relisez ses chiffres avant de vous en servir.",
            "Enregistrer un tableau en CSV sous un nom tapé sans extension demande désormais avant de remplacer un fichier existant.",
        ],
    },
    {
        "version": "1.40",
        "date": "2026-12-17",
        "changes": [
            "Au lancement, un fichier récent d'un partage réseau lent à répondre affiche « connexion au réseau… » au lieu d'« introuvable » : l'accueil le vérifie toutes les 5 secondes, pendant 30 secondes au plus, et la ligne revient d'elle-même.",
            "Un bouton « Actualiser », en tête des fichiers récents, vérifie de nouveau toutes les lignes.",
        ],
    },
    {
        "version": "1.39",
        "date": "2026-12-12",
        "changes": [
            "Sur un écran tactile, pincer ou écarter deux doigts sur la page zoome et dézoome, autour du point entre les doigts, de 10 % à 800 %, comme Ctrl et la molette.",
            "Un deuxième doigt posé pendant un geste à un doigt l'arrête sans rien changer au document : rien n'est créé, déplacé, mis en forme ni sélectionné.",
            "« Reconnaître le texte » devient « Reconnaissance Textuelle du document (OCR) » : la reconnaissance lit chaque page, même une page dont les lettres sont dessinées (un PDF fait par « Microsoft Print to PDF »), et n'ajoute que le texte encore absent.",
        ],
    },
    {
        "version": "1.38",
        "date": "2026-12-11",
        "changes": [
            "Sur un écran tactile, le doigt fait les gestes glissés de la souris sur la page : déplacer ou redimensionner un cadre, sélectionner du texte, tracer une zone à masquer, préparer un formulaire, et faire défiler avec l'outil « Main ».",
            "Dans le volet « Pages », un appui long sur une vignette puis un glissé change l'ordre des pages ; un glissé court fait toujours défiler le volet.",
            "Sans outil qui prend le geste, un glissé du doigt fait défiler la page, et un double appui sur un mot le sélectionne, comme un double clic.",
        ],
    },
    {
        "version": "1.37",
        "date": "2026-12-11",
        "changes": [
            "Les calculs JavaScript d'un formulaire ne tournent qu'une fois, par l'éditeur, après chaque saisie : le moteur PDF ne les refait plus de son côté.",
            "La liste des calculs et la recherche des scripts cachés se font une fois par version du document : la saisie reste rapide sur un gros formulaire, et des pages insérées qui apportent un script sont toujours repérées.",
            "Dans le détail du JavaScript, la phrase qui dit qu'un script n'a pas d'endroit sur une page est annoncée au lecteur d'écran.",
        ],
    },
    {
        "version": "1.36",
        "date": "2026-12-11",
        "changes": [
            "Le détail du JavaScript d'un formulaire se rouvre à tout moment par « Protection », « Détails du JavaScript », même après la fermeture du bandeau.",
            "Cliquer sur un script dans ce détail amène sa page à l'écran et met en surbrillance le champ, le bouton ou le lien où il agit.",
            "Les champs d'un calcul sont encadrés : en bleu pointillé ceux qu'il lit, en vert ceux qu'il remplit, marqués « fx » ; cliquer sur un résultat teinte ses champs d'entrée. L'option « Encadrer les champs de calcul » de « Options » les masque.",
            "Un script caché dans une action qui ne se déclare pas JavaScript est repéré : le fichier garde son JavaScript bloqué. Des pages insérées dans un formulaire dont le JavaScript est autorisé n'exécutent plus leurs scripts à l'insertion.",
            "Des calculs enchaînés comptent comme calculs, les nombres du détail ont leurs espaces de milliers, et un JavaScript bloqué de nouveau le dit.",
            "Choisir quelques mots dans un encart ou une case de tableau copie ces seuls mots, et non plus l'encart entier.",
            "L'alerte « Le document ne répond plus » n'apparaît plus à tort quand plusieurs onglets sont ouverts et le volet de gauche replié.",
            "Ouvrir un PDF depuis l'Explorateur dans la fenêtre déjà ouverte la laisse agrandie ou en plein écran.",
        ],
    },
    {
        "version": "1.35",
        "date": "2026-12-11",
        "changes": [
            "Les calculs JavaScript d'un formulaire PDF se font : à l'ouverture, l'éditeur analyse chaque script et dit ce qu'il ferait, puis un bandeau propose d'activer les calculs ; un script qui écrirait au-dehors ou dont le rôle est douteux les laisse bloqués.",
            "Un cadenas du menu « Protection » bloque ou débloque le JavaScript du document, et le choix est retenu pour ce fichier tant que son contenu ne change pas ; le réglage par défaut se choisit dans « Options ».",
            "Sans JavaScript, les calculs usuels d'un formulaire (somme, produit, moyenne, minimum, maximum) se font quand même.",
        ],
    },
    {
        "version": "1.34",
        "date": "2026-12-10",
        "changes": [
            "F11 met la fenêtre en plein écran, et F11 encore la ramène à sa taille ; une fenêtre fermée en plein écran s'y rouvre au lancement suivant.",
        ],
    },
    {
        "version": "1.33",
        "date": "2026-12-10",
        "changes": [
            "Un seul bouton « Enregistrer » dans la barre du haut ouvre un menu avec « Enregistrer » et « Enregistrer sous… » ; Ctrl+S et Ctrl+Maj+S restent directs.",
            "Chaque volet se replie contre son bord par une flèche en haut à droite, et se rouvre par la languette qui reste au bord de la page.",
            "Nouvel outil « Main » après « Sélectionner » : appuyer sur la page puis glisser fait défiler le document.",
            "La fenêtre se rouvre à la place, à la taille et dans l'état où on l'a laissée, et les volets repliés le restent.",
            "Un PDF s'ouvre toujours sur les vignettes « Pages », même s'il a des signets.",
        ],
    },
    {
        "version": "1.32",
        "date": "2026-12-07",
        "changes": [
            "Imprimer depuis un deuxième onglet : les feuilles portent en en-tête le nom de ce document, et non plus celui du premier onglet.",
        ],
    },
    {
        "version": "1.31",
        "date": "2026-12-06",
        "changes": [
            "Corriger le texte : le paragraphe placé au-dessus d'une liste à cases (formulaire Cerfa) se modifie de nouveau ; il était refusé avec la liste.",
        ],
    },
    {
        "version": "1.30",
        "date": "2026-12-03",
        "changes": [
            "« Exporter », dans « Convertir » : le document en texte, Markdown ou HTML, pour tout le document ou les pages choisies.",
            "« Données du formulaire », dans « Convertir » : les valeurs des champs exportées dans un fichier JSON, ou reprises depuis un tel fichier.",
            "Textes de l'interface et du guide réécrits, plus courts et plus clairs ; espace insécable avant « : ; ? ! ».",
            "Une liste déroulante modifiable montre le libellé de chaque choix (« Cristalliance Avenir ») et non plus son code (« 1 »).",
            "Durcissement : caviardages, historique d'annulation, barre de recherche, police inconnue refusée dans les mentions et la signature tapée, finitions diverses.",
        ],
    },
    {
        "version": "1.29",
        "date": "2026-12-01",
        "changes": [
            "Menu « Options » condensé : tout tient sur une seule page, en quatre groupes, les accents et les fonds en pastilles, un réglage par ligne.",
            "Nouveaux réglages dans « Options » : zoom et affichage à l'ouverture, fichiers récents, intervalle de la copie de secours, rappel des champs obligatoires, question des pages à imprimer (sinon « Imprimer une plage » dans « Pages »), oubli de la signature et des mentions, « Réinitialiser les options » qui garde le thème.",
            "Finitions des fichiers récents de l'accueil, de la palette de commandes (Ctrl+K), de la recherche (Ctrl+F) et des formulaires.",
        ],
    },
    {
        "version": "1.28",
        "date": "2026-12-01",
        "changes": [
            "Menu « Options » (roue crantée en bas de la colonne de droite) : couleur d'accent au choix parmi huit, bleu électrique par défaut à la place de l'ambre, quatre fonds pour le mode sombre et cinq pour le mode clair.",
            "Masquer une zone tracée à la souris, « Chercher et masquer » un mot dans tout le document ; « Enregistrer » applique d'abord les métadonnées modifiées.",
            "Copie de secours du document en cours, proposée au lancement après un arrêt brutal ; « Enregistrer une copie » ; journal local, à ouvrir ou effacer depuis « À Propos ».",
            "« Imprimer », « PDF vers Word » et « Numéros et tampons » sur une plage de pages (« 1,4,7-9 ») ; « Numéros et tampons » pose un même texte sur les pages choisies, en une seule étape annulable.",
            "Depuis l'Explorateur de Windows : « Assembler avec l'Éditeur PDF », « Rendre cherchable », et les fichiers récents dans le menu de l'icône.",
        ],
    },
    {
        "version": "1.27",
        "date": "2026-11-30",
        "changes": [
            "Chercher dans le document (Ctrl+F) : occurrences surlignées, compteur, suivante et précédente, scans cherchables ; palette de commandes (Ctrl+K) avec « Aller à la page N » et les fichiers récents.",
            "L'accueil liste les fichiers récents et épinglés et propose de rouvrir les onglets de la dernière session ; le titre de la fenêtre porte le nom du document et la marque « modifié ».",
            "Signature gardée et proposée en premier, « Signer et dater », tiroir « Mes mentions », style du dernier texte retenu, entrée « Image » dans « Ajouter ».",
            "Formulaires : les champs obligatoires encore vides sont marqués sur la page et dans le volet, comptés, et rappelés à l'enregistrement ; « Tout créer sur le document » crée en une fois les champs détectés sur toutes les pages, avec progression, arrêt et une seule annulation.",
        ],
    },
    {
        "version": "1.26",
        "date": "2026-11-29",
        "changes": [
            "« Insérer un PDF » accepte plusieurs fichiers en un seul geste : ils sont insérés dans l'ordre choisi, en une seule opération annulable.",
            "Maj+clic sur une vignette sélectionne toutes les pages, de la page affichée à la vignette cliquée.",
            "Ctrl et +, Ctrl et - (clavier principal et pavé numérique) agrandissent et réduisent la page, comme les boutons du zoom.",
            "Le compteur « Page n / N » de la barre du zoom permet d'aller à une page : cliquez dessus, saisissez son numéro, puis Entrée.",
            "Une signature en cours de pose et les coches pas encore écrites restent sur leur page quand on fait défiler le document ou qu'on change de page.",
            "Le texte en cours de saisie dans un champ de formulaire est écrit avant la fermeture du document ou de la fenêtre, au lieu d'être perdu.",
            "« Enregistrer sous » d'un PDF signé que vous n'avez pas modifié en fait une copie exacte : sa signature reste valide.",
            "« Reconnaître le texte » garde les pages lues quand une page ne peut pas l'être de façon fiable, et la signale.",
            "Créer ou copier un grand nombre de champs de formulaire est beaucoup plus rapide.",
            "Un signet, un lien, Pg Suiv ou Pg Préc demandent avant d'abandonner un texte en cours de modification ; un double clic sur « Valider » ou « Supprimer » n'agit qu'une fois.",
        ],
    },
    {
        "version": "1.25",
        "date": "2026-11-29",
        "changes": [
            "Les champs d'un formulaire s'affichent sur toutes les pages visibles à l'écran, y compris la page de droite quand deux pages sont côte à côte : chaque champ se remplit au premier clic, et un champ choisi dans le panneau Formulaire est mis en évidence sur sa page, qui défile jusqu'à lui s'il le faut.",
        ],
    },
    {
        "version": "1.24",
        "date": "2026-11-29",
        "changes": [
            "Annuler et Rétablir ne redessinent plus toutes les pages des documents exportés d'un traitement de texte : seule la page touchée est recalculée, même quand les autres portent des images à fond transparent.",
            "Pendant la saisie d'un texte, Ctrl+Z et Ctrl+Y pressés sur un bouton du panneau Mise en forme (palette des teintes ouverte, bouton Gras) annulent ou rétablissent dans le texte en cours, et ne touchent plus à ce qui est déjà écrit dans le PDF.",
        ],
    },
    {
        "version": "1.23",
        "date": "2026-11-28",
        "changes": [
            "Les pages se rangent côte à côte quand la largeur le permet, et un bouton de la barre de zoom en met deux d'un geste.",
            "Une opération sur une page ne redessine plus les autres pages ni leurs vignettes, et les pages déjà vues se réaffichent sans attente au retour d'un défilement.",
            "L'historique d'annulation de chaque document est plafonné à 512 Mo, les cinq dernières opérations restant toujours annulables ; un message prévient quand une opération ancienne ne peut plus être annulée.",
            "Au repos, la recherche des tableaux et la lecture des scans s'arrêtent d'elles-mêmes et repartent à la demande : l'éditeur occupe moins de mémoire.",
            "Le dossier de l'exécutable pèse 37 Mo de moins.",
        ],
    },
    {
        "version": "1.22",
        "date": "2026-11-28",
        "changes": [
            "Le texte se barre et se surligne, en jaune, vert, rose ou bleu, dans les cases de l'outil Texte comme dans Modifier la ligne et Modifier le paragraphe.",
            "Formulaire : le champ visé est mis en valeur sur la page et dans le volet ; chaque champ de signature a sa ligne dans le volet, avec son état signé ou à signer.",
            "L'outil en usage se voit sur son bouton de la barre du haut, « Sélectionner » ou « Corriger ».",
            "Corriger : dans un tableau tracé, chaque cellule forme un paragraphe à part, un paragraphe ne traverse plus un filet, et le texte d'une cellule d'une ligne utilise la largeur libre avant de rétrécir.",
            "Scans : après une opération, seule la page dont l'image a changé est relue, et une page n'est plus laissée sans texte sélectionnable pour un mot collé à son voisin.",
            "Formulaires : les champs se redessinent une seule fois, la page s'affiche plus vite à l'ouverture et après chaque opération.",
            "Préparer : une flèche, un glisser ou une poignée faits juste après « Annuler » ne remettent plus le déplacement annulé, et les propositions de « Détecter les champs » disparaissent quand une page est supprimée ou déplacée.",
        ],
    },
    {
        "version": "1.21",
        "date": "2026-11-27",
        "changes": [
            "Les liens d'un PDF se suivent comme dans un lecteur : une page, une destination, un autre PDF dans un nouvel onglet, une adresse internet après confirmation ; un volet de navigation à gauche, « Pages » et « Signets », et « Précédent » (Alt+Gauche) pour revenir.",
            "L'éditeur ne relit plus que le panneau affiché après chaque opération, et « Modifier la ligne » comme la recherche des pages scannées répondent bien plus vite, sans rien changer à l'écran.",
            "Signature dessinée : elle est enregistrée quatre fois plus finement et reste nette une fois posée, agrandie ou imprimée ; la couleur et l'épaisseur choisies s'appliquent tout de suite au tracé déjà fait.",
        ],
    },
    {
        "version": "1.20",
        "date": "2026-11-26",
        "changes": [
            "L'Éditeur PDF existe aussi pour Mac à puce Apple (M1 ou plus récent, macOS 13 ou plus) : un kit à décompresser, qui s'ouvre d'un double clic sans compte ni connexion à Internet. Sur Mac, les raccourcis utilisent la touche ⌘, et les bulles d'aide l'écrivent ainsi.",
        ],
    },
    {
        "version": "1.19",
        "date": "2026-11-26",
        "changes": [
            "Plusieurs PDF ouverts dans la même fenêtre, chacun dans son onglet : dès deux documents, une barre d'onglets paraît en haut, avec le nom de chaque fichier, un point tant qu'il a des modifications non enregistrées et une croix pour le fermer.",
            "« Ouvrir », un PDF déposé sur la fenêtre, « Nouvelle page vierge » et « Images vers PDF » ouvrent un nouvel onglet quand un document est déjà ouvert ; un PDF ouvert depuis l'Explorateur pendant que la fenêtre est ouverte arrive dans un nouvel onglet de cette fenêtre.",
            "Chaque onglet garde sa page, son zoom, son outil, ses cases de texte et son historique d'annulation ; Ctrl+Tab, Ctrl+Maj+Tab et Ctrl+1 à Ctrl+9 passent d'un onglet à l'autre.",
            "Chaque onglet a son propre programme de traitement : un document qui ne répond plus ne bloque que son onglet, et « Fermer de force » ne ferme que lui.",
            "Nouveau bouton « Corriger », un crayon à droite de « Sélectionner » : un clic lance « Modifier le paragraphe » sans passer par le panneau ; un second clic en sort. À l'ouverture d'un PDF, l'outil reste « Sélectionner ».",
            "Avec « Sélectionner », la souris prend la forme d'un I sur toute la page, comme dans Word, et non plus d'une croix entre les mots.",
            "Nouvelles icônes : l'application prend deux feuillets sur fond ambre, et un fichier PDF ouvert par défaut avec l'Éditeur PDF prend sa propre icône, une page marquée « PDF ».",
        ],
    },
    {
        "version": "1.18",
        "date": "2026-11-25",
        "changes": [
            "Nouvel outil « Sélectionner », actif dès l'ouverture d'un document : glissez la souris sur la page pour sélectionner du texte, puis Ctrl+C pour le copier. Ctrl+A sélectionne tout le texte de la page affichée.",
            "Un clic droit sur la page propose « Copier », « Copier le tableau », « Enregistrer le tableau en CSV… », « Copier l'image », « Enregistrer l'image sous… » et « Copier tout le texte du document ». Un tableau se colle comme un vrai tableau dans Word, Excel ou LibreOffice.",
            "Le texte d'une page scannée se lit tout seul en arrière-plan dès l'ouverture, sans rien changer au PDF : il devient sélectionnable quelques secondes plus tard.",
            "Nouveau bouton « Réinitialiser le zoom » dans la barre du zoom (raccourci Ctrl+0) : il remet la page à 100 %.",
            "Un PDF scanné est repéré dès l'ouverture : le panneau « Corriger » propose « Rendre le texte modifiable », qui change le texte de l'image en vrai texte, au même endroit, pour le retoucher ligne par ligne ou paragraphe par paragraphe. Photos, signatures et tampons restent intacts ; « Corriger le scan » reste là pour changer un seul mot en gardant l'allure exacte du scan.",
        ],
    },
    {
        "version": "1.17",
        "date": "2026-11-25",
        "changes": [
            "Un Ctrl+Z ou un Ctrl+Y pressé pendant qu'une modification se prépare attend qu'elle finisse : il ne part plus en même temps qu'elle.",
        ],
    },
    {
        "version": "1.16",
        "date": "2026-11-25",
        "changes": [
            "L'éditeur démarre plus vite : après le lancement, la page s'affiche environ huit dixièmes de seconde plus tôt qu'avant.",
            "Au défilement et après un changement de zoom, les images de page arrivent environ deux fois plus vite, surtout sur les PDF scannés.",
        ],
    },
    {
        "version": "1.15",
        "date": "2026-11-24",
        "changes": [
            "Un document qui ne répond plus ne fige plus l'éditeur : après 5 secondes, un bandeau propose « Attendre » ou « Fermer de force », qui ferme ce document et revient à l'écran d'accueil en quelques secondes. Les modifications non enregistrées de ce document sont perdues, et le bandeau le dit avant le clic.",
            "Si le moteur s'arrête de lui-même, par exemple sur un PDF abîmé, le même bandeau propose « Relancer » au lieu de laisser l'éditeur sans réponse.",
        ],
    },
    {
        "version": "1.14",
        "date": "2026-11-24",
        "changes": [
            "Un formulaire de plusieurs centaines de champs s'ouvre en une seconde environ, au lieu de figer l'éditeur de longues secondes à chaque geste.",
            "Nouveau bouton « Fermer le document », la croix à droite de « Imprimer » (raccourci Ctrl+W) : il revient à l'écran d'accueil, après avoir demandé quoi faire des modifications non enregistrées.",
            "La fenêtre se ferme même quand un document est occupé par un long calcul.",
        ],
    },
    {
        "version": "1.13",
        "date": "2026-11-21",
        "changes": [
            "Un PDF placé sur un NAS ou dans un dossier partagé s'ouvre et s'enregistre à sa place : plus besoin de le copier sur ce PC. Il en va de même pour « Insérer », « Fusionner » et les images ajoutées.",
        ],
    },
    {
        "version": "1.12",
        "date": "2026-11-21",
        "changes": [
            "« Préparer » détecte les champs d'un PDF sans formulaire : soulignés, cadres vides et cases à cocher sont proposés en pointillés, nommés d'après leur libellé, et se créent d'un clic ou tous à la fois.",
            "Deux nouveaux types de champ, Date et Signature, et des formats pour les champs texte : nombre, date jj/mm/aaaa et code postal, appliqués en « Remplir ».",
            "Un champ se copie par Ctrl+glisser ou en plusieurs exemplaires à la suite ; plusieurs champs se sélectionnent par Maj+clic ou au lasso, puis s'alignent et se répartissent.",
            "L'ordre de tabulation des champs se voit sur la page et se change dans le panneau, et la touche Tab le suit en « Remplir ».",
        ],
    },
    {
        "version": "1.11",
        "date": "2026-11-20",
        "changes": [
            "Le menu « Formulaire » se partage en deux : « Remplir », comme avant, et « Préparer », qui crée, déplace, redimensionne, modifie et supprime les champs d'un formulaire, ceux déjà présents dans le PDF compris.",
            "Un texte qui sortirait de la page est refusé avec un message qui dit de le réduire ou de le déplacer, au lieu d'une erreur ou d'un texte coupé au bord.",
            "Un texte tapé sur une sélection garde la mise en forme de cette sélection, comme dans Word, dans « Corriger » comme dans une case de texte.",
        ],
    },
    {
        "version": "1.10",
        "date": "2026-11-20",
        "changes": [
            "Une case de l'outil « Texte » se met en forme mot par mot, comme dans Word : chaque mot peut avoir sa police, sa taille, sa couleur ou son gras, et le texte garde ces mises en forme à l'enregistrement comme à la réouverture.",
            "Le pinceau « Reproduire la mise en forme » arrive dans le panneau d'une case de texte (raccourcis Ctrl+Maj+C puis Ctrl+Maj+V). Une même copie sert à « Corriger » comme à « Texte ».",
            "Nouveau logo du pinceau : un A et un petit pinceau, sur le bouton comme sur le curseur.",
        ],
    },
    {
        "version": "1.09",
        "date": "2026-11-20",
        "changes": [
            "Nouvelle touche Suppr pour l'outil « Texte » : un clic sur le cadre d'une case la sélectionne, et Suppr la supprime, qu'elle soit en attente ou rouverte depuis un texte validé. Ctrl+Z la rétablit, Ctrl+Y la supprime de nouveau.",
            "Pendant qu'on écrit dans une case, ou dans tout autre champ, Suppr efface un caractère comme d'habitude et ne supprime aucune case.",
            "La ligne d'aide du panneau d'une case rappelle le geste, et « À Propos » liste le raccourci.",
        ],
    },
    {
        "version": "1.08",
        "date": "2026-11-19",
        "changes": [
            "Nouveau pinceau « Reproduire la mise en forme » dans « Modifier la ligne » et « Modifier le paragraphe » : il copie la police, la taille, la couleur, le gras, l'italique, le souligné, l'alignement et l'interligne d'un texte pour les appliquer à un autre, même sur une autre page (raccourcis Ctrl+Maj+C puis Ctrl+Maj+V).",
            "Caviarder une zone qui couvre un champ de formulaire efface sa valeur partout : sur tous ses emplacements, sur toutes les pages, et dans le fichier enregistré.",
            "Un PDF placé dans un dossier réseau ne s'ouvre plus : l'éditeur le refuse avec un message, sans toucher au réseau. « PDF vers Word » et « PDF vers images » d'un PDF dont la copie est interdite posent d'abord la même question qu'« Enregistrer ».",
            "Sur une fenêtre étroite, la barre de « Cocher » raccourcit ses libellés et tient sur une ligne. Plus de cent autres défauts corrigés, dans l'ouverture, le texte, la reconnaissance du texte, les formulaires et les conversions.",
        ],
    },
    {
        "version": "1.07",
        "date": "2026-11-18",
        "changes": [
            "Nouveau bouton « Nouvelle page vierge », en haut à gauche et sur l'écran d'accueil (raccourci Ctrl+N) : il crée une page blanche au format A4, même sans PDF ouvert. Si un PDF est ouvert, l'éditeur demande d'abord quoi faire de ses modifications.",
        ],
    },
    {
        "version": "1.06",
        "date": "2026-11-18",
        "changes": [
            "Sur un PDF imprimé depuis un navigateur (Chrome, Edge), un texte validé prend bien son cadre bleu et se rouvre d'un clic pour être retouché.",
        ],
    },
    {
        "version": "1.05",
        "date": "2026-11-18",
        "changes": [
            "Avec un seul texte en attente, la question « Appliquer les textes en attente ? » parle au singulier : « Oui » le valide, « Non » l'abandonne.",
        ],
    },
    {
        "version": "1.04",
        "date": "2026-11-18",
        "changes": [
            "Outil « Texte » : vous pouvez ouvrir plusieurs cases à la fois, sur une ou plusieurs pages, sans valider chacune. Une case en attente a un cadre orange, un texte validé un cadre bleu, et un clic sur un texte bleu le rouvre.",
            "Les cases en attente restent ouvertes quand vous changez de page, et suivent leur page quand vous la tournez ou la déplacez.",
            "Enregistrer, fermer la fenêtre ou ouvrir un autre document demande « Appliquer les textes en attente ? » : Oui les valide, Non n'abandonne qu'eux, et les textes validés sont toujours gardés.",
            "Une case de formulaire que le PDF ne permet pas de cocher le dit au clic et indique comment y poser une coche.",
            "Les textes de l'application ont été relus pour être plus clairs, dont l'interrupteur « Tourner toutes les pages ».",
        ],
    },
    {
        "version": "1.03",
        "date": "2026-11-18",
        "changes": [
            "Une saisie en cours (texte tapé, case de formulaire, mot corrigé) n'est plus perdue sans prévenir. Changer d'outil ou de page, annuler, rétablir ou fermer pose d'abord la question de quoi en faire.",
            "Mots de passe : les champs se vident une fois le mot de passe utilisé. L'extraction de pages et la conversion en Word gardent la protection du PDF d'origine.",
            "Le filigrane ne touche plus que les pages choisies, une retouche de texte laisse le fichier propre, et chaque refus est expliqué par un message clair en français.",
            "Clavier et affichage : Tab et Maj+Tab dans un bloc de texte, Entrée sur le menu d'une vignette, page qui garde sa place au défilement, thème choisi conservé.",
            "Les fichiers livrés portent la version dans leur nom, et une installation par Python lance l'outil sur un PC où Windows bloque l'exécutable.",
        ],
    },
    {
        "version": "1.02",
        "date": "2026-11-17",
        "changes": [
            "Texte ajouté : vous pouvez le retoucher (contenu, police, mise en forme), le glisser ailleurs ou le supprimer, même après l'enregistrement et à la réouverture du fichier.",
            "Chaque texte ajouté suit sa page quand vous la tournez, la déplacez ou la supprimez. Il s'imprime avec elle, et vous pouvez annuler chaque modification une à une.",
            "Fermer la fenêtre avec des changements non enregistrés propose « Enregistrer », « Ne pas enregistrer » ou « Annuler ».",
        ],
    },
    {
        "version": "1.01",
        "date": "2026-11-17",
        "changes": [
            "Impression : Ctrl+P ou le bouton « Imprimer » ouvrent le dialogue d'impression de Windows, sur le document tel qu'affiché.",
            "Nouveau volet « À Propos » : version, historique daté, raccourcis clavier, confidentialité et licences.",
            "« Enregistrer » garde désormais la protection d'origine du PDF (mots de passe et droits), ou refuse sans toucher au fichier.",
            "Installeur à double-cliquer pour installer l'Éditeur PDF sur un autre PC Windows, sans connexion Internet.",
        ],
    },
    {
        "version": "1.00",
        "date": "2026-11-16",
        "changes": [
            "Pages : tourner, supprimer, déplacer par glisser, extraire, insérer et fusionner des PDF.",
            "Ajouter par-dessus la page : texte, image, signature dessinée ou importée, cases cochées.",
            "Corriger le texte existant d'un PDF de logiciel, mot par mot ou par paragraphe, avec sa mise en forme.",
            "PDF scannés : reconnaissance du texte (OCR, français et anglais) puis correction des mots reconnus.",
            "Formulaires : remplir les champs sur la page, les cases et les listes, puis enregistrer.",
            "Structure : métadonnées modifiables, signets, polices, relevé du contenu et caviardage définitif.",
            "Protection : mot de passe d'ouverture, actions permises et filigrane.",
            "Conversion : PDF vers images, images vers PDF, PDF vers Word.",
            "Pages en défilement continu, thème clair ou sombre, annulation de chaque opération.",
        ],
    },
)

# The sections of the panel after « Version » and « Créateur », in their order.
PRIVACY = [
    "Tout reste sur ce PC : les PDF ne quittent l'ordinateur que vers le dossier partagé ou le NAS où vous les ouvrez ou les enregistrez vous-même.",
    "L'interface passe par un serveur local, joignable seulement depuis ce PC (adresse 127.0.0.1).",
    "Aucune donnée n'est envoyée sur Internet.",
    "Recherche de mise à jour : une fois par jour, ou à la demande, PurePDF lit sur github.com/nerolave/PurePDF si une version plus récente existe ; aucune donnée des documents n'est envoyée. La case « Rechercher les mises à jour chaque jour », ci-dessus, la coupe.",
]

# The last line of PRIVACY exists only where the update exists (app.mise_a_jour.update_available());
# elsewhere it is replaced by this one, the line of before step 77.
NO_UPDATE_PRIVACY = "Aucune recherche de mise à jour en ligne : l'historique ci-dessus est local."

# Last, on Windows only: the optional readers of tables (step 99, app/engine/ia_pieces.py).
AI_PRIVACY = "Lecture des scans par IA, facultative : ses fichiers se téléchargent depuis github.com/nerolave/PurePDF après un clic sur « Installer ». La lecture se fait sur ce PC : aucun document n'est envoyé."

SHORTCUTS = [
    {"keys": "Ctrl+O", "action": "Ouvrir un PDF"},
    {"keys": "Ctrl+N", "action": "Nouvelle page vierge"},
    {"keys": "Ctrl+S", "action": "Enregistrer"},
    {"keys": "Ctrl+Maj+S", "action": "Enregistrer sous"},
    {"keys": "Ctrl+P", "action": "Imprimer"},
    {"keys": "Ctrl+W", "action": "Fermer le document"},
    {"keys": "Ctrl+F", "action": "Chercher dans le document"},
    {"keys": "Ctrl+K", "action": "Palette de commandes"},
    {"keys": "Ctrl+Z", "action": "Annuler"},
    {"keys": "Ctrl+Y", "action": "Rétablir (Ctrl+Maj+Z aussi)"},
    {"keys": "Ctrl+C", "action": "Copier le texte sélectionné sur la page (outil « Sélectionner »)"},
    {"keys": "Ctrl+A", "action": "Sélectionner tout le texte de la page affichée"},
    {"keys": "Ctrl+0", "action": "Remettre le zoom à 100 %"},
    {"keys": "Ctrl et +, Ctrl et -", "action": "Agrandir ou réduire la page d'un cran (pavé numérique aussi)"},
    {"keys": "Maj+clic", "action": "Sur les vignettes, choisir toutes les pages de la page affichée à la vignette cliquée"},
    {"keys": "Ctrl+Tab", "action": "Passer à l'onglet suivant (Ctrl+Maj+Tab : le précédent)"},
    {"keys": "Ctrl+1 à Ctrl+9", "action": "Passer au premier onglet, au deuxième... ; Ctrl+9 : le dernier"},
    {"keys": "Ctrl+clic", "action": "Décocher une case ou un bouton radio choisi ; sur les vignettes, choisir plusieurs pages"},
    {"keys": "Molette", "action": "Faire défiler les pages en continu"},
    {"keys": "Ctrl+molette", "action": "Zoomer sur la page, sous la souris"},
    {"keys": "F11", "action": "Passer en plein écran, ou en sortir"},
    {"keys": "F5", "action": "Montrer le document seul, en plein écran (« Présentation »)"},
    {"keys": "Ctrl+Maj+C", "action": "Copier la mise en forme du texte au curseur, dans un bloc ouvert de « Modifier la ligne » ou « Modifier le paragraphe » ou dans une case de l'outil « Texte »"},
    {"keys": "Ctrl+Maj+V", "action": "Appliquer la mise en forme copiée à la sélection, ou au mot sous le curseur, du bloc ouvert ou de la case"},
    {"keys": "Ctrl+Maj+H", "action": "Surligner le passage sélectionné"},
    {"keys": "Ctrl+Maj+X", "action": "Raturer le passage sélectionné"},
    {"keys": "Ctrl+Maj+M", "action": "Commenter le passage sélectionné"},
    {"keys": "Échap", "action": "Quitter l'outil en cours ; dans « Formulaire », partie « Préparer », lâcher le type de champ choisi, sinon désélectionner les champs, sinon retirer les propositions de « Détecter les champs »"},
    {"keys": "Suppr", "action": "Supprimer la case de texte sélectionnée par un clic sur son cadre, hors de la saisie ; dans « Formulaire », partie « Préparer », supprimer les champs choisis ; Ctrl+Z les rétablit"},
    {"keys": "Flèches", "action": "Dans « Formulaire », partie « Préparer », déplacer les champs choisis d'un point"},
    {"keys": "Maj+flèches", "action": "Dans « Formulaire », partie « Préparer », déplacer les champs choisis de dix points"},
    {"keys": "Maj+clic", "action": "Dans « Formulaire », partie « Préparer », ajouter un champ à la sélection ou l'en retirer ; un cadre tracé sur la page en choisit plusieurs"},
    {"keys": "Ctrl+glisser", "action": "Dans « Formulaire », partie « Préparer », copier les champs choisis à l'endroit où vous lâchez la souris"},
]

LICENSES = [
    "PurePDF est un logiciel libre, sous licence GNU AGPL 3.0, fourni sans aucune garantie : son code source est sur github.com/nerolave/PurePDF.",
    "PyMuPDF (MuPDF d'Artifex) lit et modifie les PDF, sous licence AGPL 3.0.",
    "pywebview affiche l'interface dans une fenêtre Windows, par Microsoft Edge WebView2.",
    "Tesseract reconnaît le texte des scans (licence Apache 2.0), avec les langues fra et eng.",
    "Serveur local FastAPI et Uvicorn.",
]


def about() -> dict:
    """The data of the panel, as GET /api/apropos returns it."""
    import sys

    from app import __version__

    # The daily search is named only where it exists (defect B14 of step 77). Not frozen and
    # app.mise_a_jour not loaded, no test replaced its source: update_available() is false, and
    # the route does not load the network modules that app.mise_a_jour imports.
    if getattr(sys, "frozen", False) or "app.mise_a_jour" in sys.modules:
        from app import mise_a_jour

        available = mise_a_jour.update_available()
    else:
        available = False
    privacy = list(PRIVACY) if available else PRIVACY[:-1] + [NO_UPDATE_PRIVACY]
    if sys.platform == "win32":   # ia_pieces.reason() would load the network modules
        privacy.append(AI_PRIVACY)

    return {
        "version": __version__,
        "history": [dict(entry, changes=list(entry["changes"])) for entry in HISTORY],
        "creator": CREATOR,
        "privacy": privacy,
        "shortcuts": [dict(s) for s in SHORTCUTS],
        "licenses": list(LICENSES),
    }
