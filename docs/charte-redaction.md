# Charte de rédaction de PurePDF

Cette charte fixe la façon d'écrire tout texte français que PurePDF affiche : libellés des boutons et des
menus, infobulles, messages, questions de confirmation, textes lus par un lecteur d'écran (dans
`app/static/index.html` et les scripts de `app/static/`), et le guide (`docs/guide.md`). Le moteur Python
(`app/engine/`, `app/routes/`) écrit ses messages en anglais (convention 1 du `CLAUDE.md` du dépôt) et n'entre pas
dans son champ.

Écrite le 2026-12-01 par l'étape 60, sur la méthode de la charte de un autre projet et sur
le relevé de l'interface et du guide fait ce jour-là par `tools/style_fr.py` (1 595 textes de l'interface, 486 du
guide). La compétence `.claude/skills/redaction/SKILL.md` dit comment s'en servir.

État : table des termes choisie le 2026-12-03, échantillon validé le 2026-12-02 (section 6). L'étape 61 a
réécrit l'interface et le guide ; les doublons de la section 4 restent à trancher.

## 1. Le lecteur

Une personne francophone qui modifie ses propres PDF sur son PC, sous Windows : un contrat à signer, un formulaire
à remplir, un scan à corriger, des pages à remettre dans l'ordre. Elle n'est pas informaticienne : elle ne connaît
ni le moteur, ni le serveur local, ni la structure interne d'un PDF. Elle lit un bouton ou un message en une
seconde, souvent au milieu d'un geste (la souris sur la page, un texte à moitié tapé), et veut savoir tout de suite
ce qui s'est passé et quoi faire.

Le guide s'adresse à la même personne, qui le lit plus posément ; ses chapitres d'installation peuvent nommer
PowerShell, Python ou un dossier du dépôt, parce qu'elle doit y agir.

## 2. Les règles

| # | Règle | Exemple |
| --- | --- | --- |
| R1 | Un seul mot par notion, celui de la table des termes (section 4), partout : boutons, messages, guide | « Enregistrer dans un nouveau PDF », jamais tantôt « Sauvegarder », tantôt « Enregistrer » |
| R2 | Phrase courte et active, sujet concret ; une phrase porte une idée | « Le document ne répond plus. » |
| R3 | Verbe d'abord sur un bouton, à l'infinitif : le bouton dit ce qu'il fait | « Fermer le document », « Ajouter une page » |
| R4 | Vouvoiement, impératif pour une consigne (cliquez, choisissez, saisissez, ouvrez) | « Saisissez le mot de passe du document. » |
| R5 | Un message d'erreur dit ce qui s'est passé, puis quoi faire ; il n'ajoute pas que rien n'a été fait, le refus le dit déjà. Quand une partie a abouti, il dit laquelle | « Ce fichier est introuvable. » ; « La liste n'a pas pu être lue : réessayez dans un instant. » |
| R6 | Une réussite tient en un participe ou une phrase courte | « Caviardages appliqués. » |
| R7 | Une question de confirmation nomme l'action et sa conséquence, et se termine par « ? » ; jamais « Êtes-vous sûr » | « Jeter la copie de secours de « X » ? Ses modifications seront perdues. » |
| R8 | Un libellé cité (bouton, menu, onglet, case) s'écrit tel que l'écran l'affiche, entre guillemets français « » avec espaces | « Cliquez sur « Appliquer ». » |
| R9 | Casse de phrase : seul le premier mot prend une capitale, hors noms propres (PurePDF, Windows, Word) ; jamais de casse de titre anglaise | « À propos », pas « À Propos » |
| R10 | Le trait d'union des mots composés est obligatoire (ci-dessous, c'est-à-dire, peut-être, vous-même, déposez-le) ; ce n'est pas un tiret de ponctuation | « déposez-le ici » |
| R11 | Aucun tiret de ponctuation (ni tiret long, ni tiret moyen, ni trait d'union isolé entre deux espaces) : deux-points, virgule, parenthèses ou deux phrases | « Ouvrir, puis fermer. » |
| R12 | Nombres et unités à la française : virgule décimale, unités françaises (Ko, Mo, points, pouce), « environ » plutôt que « ~ », « fois » plutôt que « × » dans une phrase, points de suspension « … » en un seul signe | « 4 Mo », « 150 points par pouce » |
| R13 | Espace insécable (U+00A0) avant « : », « ; », « ? », « ! » et « % », jamais d'espace simple qui laisserait le signe seul en début de ligne | « Zoom à 100 % » écrit `100 %` dans un script |
| R14 | Pas de mot de développeur ni de mécanique interne : ni « moteur », « serveur », « requête », « geste », « script » au sens du code, « valeur invalide » ; dire ce que le lecteur voit et fait | « Le document termine une opération » plutôt que « occupé par un calcul » |
| R15 | Une phrase réécrite est plus courte que celle qu'elle remplace, ou de même longueur ; jamais plus longue sans raison écrite, et son sens ne change pas. Chaque marqueur (`${n}`, `VAR`), balise, entité et échappement de l'ancienne phrase reste | voir les exemples de la section 3 |

Trois règles du dépôt s'y ajoutent : un texte affiché qui promet un comportement se vérifie dans l'application
avant de l'écrire ; les libellés de la section 5 ne changent pas sans l'accord de l'humain ; un test qui cite une
phrase change avec elle (`tools/reecrire_textes.py` le fait).

**Écrire l'espace insécable (R13).** Dans un script, l'échappement `\u00a0` dans le littéral (même forme dans un
test Python qui cite la phrase, ce qui garde la citation exacte) ; dans `index.html`, l'entité `&nbsp;` ; dans le
guide, le caractère lui-même, posé par l'outil Edit et vérifié par `od -c` (règle du `CLAUDE.md` global sur les
caractères invisibles).

## 3. Les familles de tics

Dix familles. Les six premières reprennent celles de la charte d'un autre projet (F1 à F6), adaptées à cette
application ; F7 à F10 sont propres à PurePDF. `tools/style_fr.py` les relève par motif ; F5 et le ton
restent aussi au jugement du relecteur. Un constat se juge contre les exemples de sa famille, pas contre sa seule
règle. Une citation entre guillemets français (« … ») est le texte d'un autre écran : F2, F3, F4, F5, F6 et F9 ne
la lisent pas, sa faute se corrige là où elle s'affiche.

Les chiffres de chaque famille sont ceux du relevé du 2026-12-01 (interface, puis guide). Les exemples citent le
fichier et la ligne de ce jour ; l'avant est relu dans la source.

### F1 Trait d'union

**Règle (R10).** Un mot composé garde son trait d'union : ci-dessous, au-delà, c'est-à-dire, vis-à-vis,
entre-temps, celui-ci, vous-même, quelques-uns, copier-coller, glisser-déposer, peut-être (adverbe), a-t-il,
vingt-quatre, et l'impératif suivi de son pronom (déposez-le, enregistrez-les, dites-le-nous).

Sans trait d'union, et correct : « choisissez le fichier » (article), « il peut être fermé » (verbe), « vous pouvez
le déposer » (sujet avant le verbe), « en dessous », « tout à fait ».

**Relevé : 0 dans l'interface, 0 dans le guide.** Les étapes précédentes ont déjà rétabli ces traits d'union ; la
famille reste pour mémoire, et l'outil la garde pour les textes à venir. Formes déjà justes, à imiter :

| Où | Texte affiché |
| --- | --- |
| `app/static/index.html:149` | Ouvrez un PDF avec le bouton « Ouvrir » ou déposez-le ici depuis l'Explorateur de fichiers. |
| `app/static/core.js:221` | Ce fichier ne peut pas être lu : il est peut-être ouvert dans un autre programme, ou l'accès est refusé. |
| `app/static/onglets.js:584` | Un nouvel onglet n'a pas pu être ouvert. Fermez des onglets, ou fermez PurePDF puis relancez-le. |

### F2 Formules bannies

**Règle (R5, R7).** Ces formules n'apportent rien au lecteur :

| Formule | Que faire |
| --- | --- |
| « Rien n'a été fait / changé / appliqué / converti », « rien n'a changé », « rien n'y a été changé » | la retirer ; si une partie a abouti, dire laquelle |
| « Veuillez … » | l'impératif : « Saisissez » |
| « avec succès » | le participe seul : « Enregistré. » |
| « Une erreur est survenue », « Une erreur s'est produite » | dire ce qui a échoué et quoi faire |
| « Êtes-vous sûr … ? » | la question nomme l'action (R7) |
| « n'hésitez pas », « pour information », « il convient de », « afin de pouvoir », « veuillez noter » | dire le fait |

« Rien n'est écrit sur le disque avant le premier enregistrement » (au présent, `docs/guide.md:311`) décrit un
comportement et reste : seule la
formule au passé, qui clôt un refus, est visée.

**Relevé : 9 dans l'interface, 0 dans le guide.**

| Où | Avant | Après |
| --- | --- | --- |
| `app/static/recents.js:135` | La liste des fichiers récents n'a pas pu être lue : un autre programme la tient peut-être ouverte. Rien n'a été changé ; réessayez dans un instant. | La liste des fichiers récents n'a pas pu être lue : un autre programme la tient peut-être ouverte. Réessayez dans un instant. |
| `app/static/mentions.js:53` | Un autre onglet enregistre vos mentions en ce moment : rien n'a changé, réessayez. | Un autre onglet enregistre vos mentions en ce moment. Réessayez. |
| `app/static/scanedit.js:331` | Le document a changé pendant la conversion : rien n'a été converti. Relancez-la. | Le document a changé pendant la conversion. Relancez-la. |

### F3 Terme hors table

**Règle (R1).** Une notion porte le terme proposé de la table (section 4), et aucun autre. L'outil relève chaque
forme de la colonne `Variantes` ; une forme de la colonne `Exceptions` ne protège que sa propre occurrence.

**Relevé : 29 dans l'interface, 16 dans le guide** (avec la table de la section 4, telle que proposée).

| Où | Avant | Après |
| --- | --- | --- |
| `app/static/pages.js:491` | Sauvegarder dans un nouveau PDF | Enregistrer dans un nouveau PDF |
| `app/static/structure.js:37` | Ce PDF a été ouvert avec son mot de passe d'ouverture : seul son mot de passe propriétaire permet de changer sa protection. Rouvrez-le avec celui-ci. | Ce PDF a été ouvert avec son mot de passe d'ouverture. Pour changer sa protection, rouvrez-le avec son mot de passe des droits. |
| `app/static/ocr.js:36` | Cette page porte une zone de caviardage pas encore appliquée : la correction l'appliquerait aussi. Appliquez-la ou retirez-la d'abord. | Cette page porte une zone à masquer non appliquée : la correction l'appliquerait aussi. Appliquez-la ou retirez-la d'abord. |

### F4 Deux-points en série

**Règle (R2).** Un deux-points au plus par phrase. L'outil compte les deux-points qui suivent un mot, un chiffre,
« ) » ou « » » ; jamais une heure (13:30), une adresse, ni un deux-points cité parmi des signes (« les caractères
< > : " | ? * »). Une suite de « libellé : valeur » devient deux phrases.

**Relevé : 0 dans l'interface, 1 dans le guide.** La famille reste pour mémoire ; son seul cas :

| Où | Avant | Après |
| --- | --- | --- |
| `docs/guide.md:698` | « Corriger le scan » : après la reconnaissance, cliquez sur un mot de l'image, saisissez le nouveau texte, puis « Remplacer » : le mot est effacé de l'image, le fond relevé autour de lui, et le nouveau texte écrit à sa place. | « Corriger le scan » : après la reconnaissance, cliquez sur un mot de l'image, saisissez le nouveau texte, puis « Remplacer ». Le mot est effacé de l'image, le fond relevé autour de lui, et le nouveau texte écrit à sa place. |

### F5 Mot de développeur et périphrase

**Règle (R14).** Écrire ce que le lecteur voit et fait. L'outil relève : « moteur », « serveur », « requête »,
« timeout », « bug », « crash », « planté », « API », « JSON », « HTTP », « xref », « null » ; « geste » (sauf
l'expression « d'un geste ») ; « valeur invalide » et ses proches ; la tournure pronominale qui énonce une règle
(« se calcule », « se lit », « se règle », « se pose », « se coche », « se retire »). Les noms des composants
(PyMuPDF, pywebview) appartiennent aux mentions de licence et ne sont pas relevés. Une périphrase de la mécanique
(« occupé par un calcul », « le suivi de la conversion a été perdu ») reste au jugement.

Dans le guide, un chapitre d'installation ou de confidentialité peut nommer le serveur local ou Python : le
lecteur y agit ou y vérifie une promesse. Le relevé les compte comme fausses alertes lues.

**Relevé : 3 dans l'interface, 21 dans le guide.**

| Où | Avant | Après |
| --- | --- | --- |
| `app/static/index.html:132` | Le document ne répond plus : le moteur de PurePDF s'est arrêté. | Le document ne répond plus : son traitement s'est arrêté. |
| `app/static/formprep.js:101` | Le document a changé entre-temps : refaites ce geste. | Le document a changé entre-temps : recommencez. |
| `app/static/core.js:2214` | Le document est occupé par un calcul : il se fermera dès que ce calcul sera fini. | Le document termine une opération : il se fermera ensuite. |

### F6 Nombres, unités et symboles

**Règle (R12).** Pas de symbole maison dans une phrase (« ~ », « × », flèche), pas d'unité anglaise (KB, MB), pas
de pourcentage collé (« 50% »), pas de trois points à la place de « … ».

**Relevé : 0 dans l'interface, 0 dans le guide.** Le compteur « ×5 » d'un message répété est un choix d'affichage,
cité tel quel par le guide (`docs/guide.md:448`) ; la famille reste pour mémoire. Formes déjà justes :

| Où | Texte affiché |
| --- | --- |
| `app/static/overlay.js:120` | Le dessin dépasse 4 Mo : effacez-le et tracez une signature plus simple. |
| `app/static/pages.js:127` | 72 points par pouce |
| `app/static/formprep.js:1076` | Un nombre s'écrit avec une espace entre les milliers et une virgule : 1 234,50 pour deux décimales. |

### F7 Tiret de ponctuation (famille propre à PurePDF)

**Règle (R11).** Ni tiret long, ni tiret moyen, ni trait d'union isolé entre deux espaces dans une phrase ; une
plage de pages garde son trait d'union collé (« 1-3, 5 »).

**Relevé : 0 dans l'interface, 0 dans le guide.** Pour mémoire.

### F8 Espace avant la ponctuation double (famille propre à PurePDF)

**Règle (R13).** Une espace insécable avant « : », « ; », « ? », « ! » et « % ». Deux motifs : `sans_espace` (le
signe collé au mot, « Erreur: ») et `espace_simple` (une espace ordinaire, qui laisse le signe partir seul à la
ligne suivante quand le texte se replie).

**Relevé : 335 dans l'interface, 441 dans le guide, tous `espace_simple`.** Toute l'application écrit aujourd'hui
une espace ordinaire. Le changement est mécanique mais touche presque chaque message et les tests qui les citent :
l'étape 61 le fait en une passe à part, après l'accord de l'humain.

| Où | Avant | Après |
| --- | --- | --- |
| `app/static/index.html:117` | Ce PDF est signé numériquement : toute modification invalidera la signature. | Ce PDF est signé numériquement&nbsp;: toute modification invalidera la signature. |
| `app/static/index.html:242` | Le document a des modifications non enregistrées. Les enregistrer avant de fermer ? | Le document a des modifications non enregistrées. Les enregistrer avant de fermer&nbsp;? |
| `app/static/options.js:41` | L'apparence n'a pas pu être enregistrée : le dossier des préférences ne peut pas être écrit. | L'apparence n'a pas pu être enregistrée : le dossier des préférences ne peut pas être écrit. |

La colonne « Après » montre la phrase telle qu'elle s'écrira dans la source : `&nbsp;` dans le HTML, `\u00a0` dans
un script. L'écran affiche une espace, qui ne se sépare plus du signe.

### F9 Casse de titre anglaise (famille propre à PurePDF)

**Règle (R9).** Un libellé court dont chaque mot prend une capitale (« Enregistrer Sous ») suit l'anglais ; le
français met une capitale au premier mot seulement. Les noms propres et les touches (Ctrl, Maj, Échap, Entrée)
gardent la leur.

**Relevé : 4 dans l'interface, 0 dans le guide.** Trois sont le même libellé, le bouton « À Propos »
(`app/static/index.html:197`, infobulle et texte pour lecteur d'écran, et `app/static/apropos.js:106`) : ce libellé
a été demandé par l'humain sous cette forme (section 5), il ne change qu'avec son accord. Le quatrième est le texte
pour lecteur d'écran « Outil Cocher » (`app/static/cocher.js:248`), où « Cocher » est le nom de l'outil : une
fausse alerte probable, que l'étape 61 juge.

| Où | Avant | Après |
| --- | --- | --- |
| `app/static/index.html:197` | À Propos | À propos |

### F10 Guillemets droits autour d'un libellé cité (famille propre à PurePDF)

**Règle (R8).** Un libellé cité prend les guillemets français « », jamais les guillemets droits "…".

**Relevé : 0 dans l'interface, 0 dans le guide.** Pour mémoire : l'interface cite déjà chaque libellé entre
guillemets français.

## 4. Table des termes

Une notion, un mot. Le relevé du 2026-12-01 (`style_fr.py --termes`) a compté chaque forme dans l'interface et le
guide ; quand deux mots servent la même notion, la table propose celui à garder et dit pourquoi. **Le choix reste à
l'humain** : tant qu'il n'a pas tranché, la colonne `Statut` dit « proposé ».

**Format lu par `tools/style_fr.py`** : le tableau entre les marques `termes:debut` et `termes:fin`. Colonnes
« Terme proposé » et « Variantes » obligatoires, « Exceptions » facultative, les autres lues par les personnes
seulement. Formes séparées par ` ; `, cherchées en mot entier, sans tenir compte de la casse ; `aucune` pour une
liste vide.

<!-- termes:debut -->
| Notion | Terme proposé | Variantes | Exceptions | Statut | Raison |
| --- | --- | --- | --- | --- | --- |
| zone de droite de la fenêtre, qui montre la tâche choisie et les messages | panneau | aucune | aucune | choisi | « Panneau » est le mot de l'interface (« Fermer le panneau », 67 emplois). « Volet » reste au volet de navigation, à gauche ; le guide l'emploie seul pour ce volet (« Tirez le bord droit du volet ») et pour la vue « À Propos » du panneau : un motif sur « volet » toucherait des phrases saines, d'où la ligne de cette vue dans la table des doublons ci-dessous |
| colonne de gauche, avec les vignettes et les signets | volet de navigation | aucune | aucune | choisi | libellé des boutons « Afficher le volet de navigation » et « Masquer le volet de navigation » |
| image réduite d'une page, dans le volet de navigation | vignette | miniature ; miniatures | aucune | choisi | seul mot employé (interface et guide) ; « miniature » est celui d'Acrobat, à ne pas laisser entrer |
| barre verticale des tâches, à droite | rail | barre de droite | aucune | choisi | « rail » est le mot du guide (18 emplois) ; « barre de droite » (1 emploi, `structure.js:313`) se confond avec le panneau. Le lecteur ne connaît aucun des deux : l'humain peut préférer « barre des tâches de droite » |
| case de l'outil « Texte » où l'on tape un texte | zone de texte | case de texte ; cases de texte | aucune | choisi | « case » sert aussi aux cases à cocher et aux cases dessinées d'un formulaire ; « zone de texte » est le mot de Word. Relevé : « zone de texte » 2 emplois, « case(s) de texte » 6 ; le guide dit aussi « case » seul pour cette case, que l'étape 61 reprend au jugement |
| case qu'on coche dans un formulaire | case à cocher | aucune | aucune | choisi | mot des formulaires ; « case » seul reste pour une case dessinée sur un formulaire à imprimer |
| rectangle posé sur la page, dont le contenu sera effacé | zone à masquer | zone de caviardage ; zones de caviardage | aucune | choisi | libellé de l'outil (« Zone à masquer ») ; le verbe « masquer » se comprend sans connaître « caviarder ». « Caviardage » reste le nom de l'effacement appliqué (« Caviardages en attente ») |
| écrire le document sur le disque | enregistrer | sauvegarder ; sauvegardez | aucune | choisi | « Enregistrer », « Enregistrer sous » : mot de la barre du haut et de Windows ; « Sauvegarder dans un nouveau PDF » (menu des vignettes) le double |
| écrire au clavier dans un champ | saisir | tapez ; taper | aucune | choisi | « saisir » 16 fois, « tapez » ou « taper » 9 fois dans l'interface (toutes formes) ; « saisir » est le mot des logiciels français. « Écrivez » reste quand l'outil écrit sur la page (« écrivez les marques ») |
| deuxième mot de passe d'un PDF, qui règle ses actions permises | mot de passe des droits | mot de passe propriétaire ; mot de passe du propriétaire | aucune | choisi | mot du menu « Protection » ; « propriétaire » (calque d'« owner password ») revient dans `structure.js:36`, `structure.js:37` et `formprep.js:81` |
| page sans contenu | page vierge | page blanche ; pages blanches | aucune | choisi | libellé du bouton « Nouvelle page vierge » ; « page blanche » dans 2 phrases du guide |
| lecture du texte d'une image par l'application | reconnaissance du texte | OCR | aucune | choisi | libellé « Reconnaître le texte » ; « OCR » est un sigle de spécialiste (1 emploi, `recherche.js:248`) |
| fenêtre qui pose une question ou demande une valeur | fenêtre | boîte de dialogue ; dialogue | aucune | choisi | « fenêtre » 75 emplois ; « dialogue » 3, tous dans le guide (dont « le dialogue d'impression de Windows ») |
| durée d'utilisation entre un lancement et la fermeture | session | séance | aucune | choisi | « dernière session » (`recents.js`) ; « séance » 2 fois (`mentions.js:252` et le guide qui le cite) |
| touche de majuscule | Maj | Shift | aucune | choisi | mot du clavier français et de toute l'interface |
| message affiché en bas du panneau | message | notification ; notifications | aucune | choisi | libellé « Dernier message » ; « notification » n'est pas employé |
| police de caractères | police | fonte ; fontes | aucune | choisi | seul mot employé |
| liste des documents ouverts récemment | fichiers récents | documents récents | aucune | choisi | libellé « Garder les fichiers récents » |
| copie gardée d'un document non enregistré après un arrêt | copie de secours | sauvegarde automatique ; copie de sauvegarde | aucune | choisi | libellé « Copies de secours » (11 emplois) ; les variantes ne sont pas employées, la ligne les écarte d'avance |
<!-- termes:fin -->

### Doublons à trancher, que l'outil ne relève pas

Ces mots servent la même notion dans certaines phrases et une autre ailleurs : un motif toucherait des phrases
saines. L'humain choisit ; l'étape 61 les reprend au jugement.

| Notion | Formes employées (interface, guide) | Proposition | Raison |
| --- | --- | --- | --- |
| enlever un élément posé (zone, champ, marque, case) | supprimer (28, 22), retirer (44, 38), effacer (24, 32), toutes formes du verbe | « supprimer » pour un élément posé par vous, « retirer » pour une protection ou un caractère, « effacer » pour du contenu du PDF | trois verbes, trois sens : les garder distincts plutôt que les fondre |
| la pièce que l'on modifie | document (113, 132), fichier (104, 128) | « document » pour ce qui est ouvert, « fichier » pour ce qui est sur le disque | déjà l'usage majoritaire ; quelques phrases les mêlent |
| la vue « À Propos » | volet (6 phrases du guide, lignes 404 à 432), vue, panneau | « la vue « À Propos » du panneau » | le mot « volet » vient de la demande de l'humain (étape 15) ; à lui de dire s'il le garde |

## 5. Ce qui ne se réécrit pas sans l'accord de l'humain

| Objet | Où | Pourquoi |
| --- | --- | --- |
| le nom de l'application, « PurePDF » | partout | nom choisi par l'humain |
| le nom du créateur affiché dans « À Propos » | `app/static/apropos.js` | demande de l'humain (étape 15) |
| les libellés dictés ou validés mot pour mot : « À Propos » (étape 15), « Protection », « Formulaire », « Remplir » et « Préparer » (29), « Sélectionner » et « Copier tout le texte du document » (33), « Rendre le texte modifiable » (35), « Deux pages côte à côte » (36), « Réinitialiser le zoom » (33, point Z1), « Options » et « Bleu électrique » (56), « 100 % » du zoom à l'ouverture (gardé par le pilote le 2026-12-01, fiche de l'étape 57) | interface et guide | demandés sous cette forme dans les fiches du chantier (`.claude/conv/editeur-pdf/cadre_initial.md` et `etapes/`) ; l'échantillon peut proposer un changement, qui attend un oui explicite |
| le texte des licences et des mentions techniques (PyMuPDF sous AGPL, pywebview, WebView2, Tesseract) | volet « À Propos », chapitre « Licences » du guide | texte juridique |

## 6. Validation de l'humain

| Objet | État |
| --- | --- |
| Table des termes (section 4) | les 19 termes choisis par l'humain le 2026-12-03 (« Valider toute la table ») ; les doublons restent à trancher |
| Échantillon de quarante phrases de l'interface et dix du guide | validé par l'humain le 2026-12-02, n° 31 (« À propos ») compris ; appliqué par l'étape 61 |

Les lignes datées de chaque accord s'écrivent ici, avec leur date.

## 7. Sources

| Source | Ce qui en est repris |
| --- | --- |
| Charte de rédaction d'un autre projet, sections 1 à 7 (même fichier) | la méthode : lecteur nommé, règles, familles F1 à F6 avec exemples avant et après, table d'un terme par notion, relevé par motif, réécriture partout où la phrase vit |
| Sa compétence `redaction` et ses outils `style_fr.py`, `reecrire_textes.py` | les motifs de F1 et F2, la lecture d'une table de termes, le refus d'une phrase qui perd un marqueur ; récrits pour des phrases écrites en dur dans le HTML, les scripts et le guide |
| Relevé du 2026-12-01 de l'interface et du guide (`tools/style_fr.py`) | les chiffres et les exemples de chaque famille, les doublons de la section 4 |
| Fiches du chantier `.claude/conv/editeur-pdf/` | les libellés de la section 5 |
| `CLAUDE.md` global de l'humain | aucun tiret de ponctuation, trait d'union obligatoire des mots composés |
