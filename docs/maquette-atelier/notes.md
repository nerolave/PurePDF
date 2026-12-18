# Refonte de l'interface de l'Éditeur PDF : notes des maquettes

Deux directions, A « Ruban clair » et B « Atelier ». Ce sont des maquettes : aucun fichier de l'application n'a
changé. Tout est dans `tmp/design/fable/`, ignoré par git.

## Ce que contient le dossier

| Fichier | Contenu |
| --- | --- |
| `A-principal.html`, `B-principal.html` | Maquettes autonomes (un seul fichier chacune, aucun appel réseau). L'état se choisit par l'ancre : `#principal`, `#edition`, `#formulaire`, `#signature`, `#menu`, `#mot`, et `#structure` pour B. Options : `&z=0.8` (zoom), `&tab=corriger` (A), `&mode=convertir` (B), `&theme=clair` (B). Les onglets de A, le rail de B, le volet et le thème se cliquent. |
| `A-principal.png`, `A-edition.png`, `A-formulaire.png` | Les trois états demandés de A, en 1440 x 900. |
| `B-principal.png`, `B-edition.png`, `B-formulaire.png` | Les trois états demandés de B, en 1440 x 900, thème sombre. |
| `A-signature.png`, `B-signature.png` | Fenêtre Signature ouverte sur « Dessiner ». |
| `A-menu-vignette.png`, `B-menu-vignette.png` | Clic droit sur une vignette, deux pages sélectionnées. |
| `A-correction.png`, `B-correction.png` | « Corriger le texte » : un montant choisi et son panneau. |
| `B-structure.png` | Panneau Structure de B (A le montre dans `A-principal.png`). |
| `B-clair.png`, `B-clair-edition.png` | B en thème clair. |
| `A-1024.png`, `A-1024-edition.png`, `B-1024.png`, `B-1024-edition.png` | Fenêtre de 1024 x 720 : rien ne déborde (débordement horizontal mesuré à 0 px par `capturer.py`). |
| `actuel/` | Captures de l'interface d'aujourd'hui, pour comparer (`actuel-1024.png` montre la barre qui déborde). |
| `src/`, `construire.py`, `capturer.py` | Sources des maquettes (icônes, pages figurées, script commun), assemblage et captures par Playwright avec le Chromium du `.venv`. `capturer.py` refuse et signale toute requête qui n'est pas le fichier local : aucune n'a été faite. |

Le PDF figuré est un dossier d'inscription fictif de six pages, dessiné en HTML et CSS : la page 1 (courrier, liste,
tableau) sert aux états principal et édition, la page 3 (bulletin à champs) à l'état formulaire. Les vignettes 1 et 3
sont de vraies réductions de ces pages.

## Inventaire relevé dans le code

Les libellés sont ceux de `app/static/index.html`, `core.js` et des scripts d'outils. Les deux maquettes les logent
tous, sans en renommer un seul.

| Fonction | Libellés exacts | Où dans le code |
| --- | --- | --- |
| Fichier et historique | Ouvrir, Enregistrer, Enregistrer sous, Annuler, Rétablir | `index.html`, `core.js` |
| Zoom | Zoom arrière, facteur de zoom, Zoom avant, Ajuster à la largeur, Ctrl+molette | `index.html`, `finition.js` |
| Pages | Tourner à gauche, Tourner à droite, case « Tourner toutes les pages », Supprimer, Insérer un PDF | `pages.js`, groupe `Pages` |
| Vignettes | glisser pour déplacer, Ctrl+clic, menu du clic droit : Tourner à gauche, Tourner à droite, Supprimer, Enregistrer dans un nouveau PDF, Insérer un PDF après cette page | `pages.js` |
| Convertir | Images vers PDF, PDF vers images, PDF vers Word | `pages.js`, groupe `Convertir` |
| Ajouter | Texte, Signature (Image, Dessiner, Saisir son nom), Cocher | `overlay.js`, `cocher.js`, groupe `ajouter` |
| Mise en forme | Police, Taille, Gras, Italique, Souligné, Couleur, Aligner à gauche, Centrer, Aligner à droite, Justifier, Interligne, Valider, Annuler | `richtext.js`, repris par `overlay.js` |
| Corriger le texte | Corriger le texte (un mot), Modifier la ligne, Modifier le paragraphe | `textedit.js`, `richtext.js`, groupe `texte` |
| Scans | Reconnaissance Textuelle du document (OCR), Corriger le scan | `ocr.js`, groupe `scan` |
| Formulaire | panneau « Formulaire », champs remplis sur la page, « Signer ici » | `overlay.js`, `formulaire.js` |
| Structure | Métadonnées, Protection, Caviardages en attente, Signets, Polices, Objets | `structure.js` |
| Messages | quatre niveaux : info, succès, avertissement, erreur | `core.js` (`Editor.notify`) |

Deux précisions. Le « mode Édition du document » de la demande correspond, dans le code d'aujourd'hui, aux deux
boutons « Modifier le paragraphe » et « Modifier la ligne » (étape 07). Le caviardage n'a pas d'outil pour poser une
zone : l'interface ne fait qu'appliquer ou retirer les zones déjà présentes dans le PDF, depuis la section
« Caviardages en attente » du panneau Structure. Les maquettes ne lui inventent donc pas de bouton.

## Direction A : « Ruban clair »

**Intention.** Retrouver les repères de Word : un onglet par tâche, et sous l'onglet des commandes qui portent toutes
une icône et leur nom.

### Parti pris

| Sujet | Choix |
| --- | --- |
| Palette | Fond gris bleuté très clair `#edf0f5`, surfaces blanches en cartes arrondies de 12 px, texte `#1a2233`, texte secondaire `#5b6577`, un seul accent bleu `#2b5fd9` (sélection, onglet actif, bouton principal), ambre réservé à « modifié », rouge réservé à la corbeille. |
| Typographie | Segoe UI Variable à 13 px (repli Segoe UI), titres de groupe en petites capitales de 10,5 px, nom du document en demi-gras. |
| Organisation | Rang 1 de 48 px : accès rapide en icônes (Ouvrir, Enregistrer, Annuler, Rétablir), cinq onglets (Fichier, Pages, Ajouter, Corriger, Convertir), nom du document. Rang 2 de 68 px : le ruban de l'onglet, en groupes nommés, avec une astuce à droite quand la fenêtre est large. Au centre, trois cartes : vignettes, page, volet. En bas, une barre d'état de 40 px : page courante, rappel des touches de l'outil en cours, zoom. |
| Icônes | 59 icônes au trait de 24 x 24, dessinées pour la maquette, toujours accompagnées du libellé sauf dans l'accès rapide et le zoom (infobulle et nom accessible). |

### Où va chaque fonction

| Fonction | Emplacement dans A |
| --- | --- |
| Ouvrir, Enregistrer | Accès rapide (icônes, pastille ambre sur Enregistrer quand le document est modifié) et onglet Fichier, avec leur nom |
| Enregistrer sous | Onglet Fichier |
| Annuler, Rétablir | Accès rapide |
| Zoom, Ajuster à la largeur | Barre d'état, à droite |
| Tourner, Tourner toutes les pages, Supprimer, Insérer un PDF | Onglet Pages : groupes « Pages sélectionnées » et « Document » ; la case devient un interrupteur |
| Vignettes | Carte de gauche ; un bouton « … » au survol ouvre le même menu que le clic droit |
| Texte, Signature, Cocher | Onglet Ajouter |
| Mise en forme | Mini barre flottante au-dessus du bloc, sur un rang : type du bloc, police, taille, G I S, couleur, quatre alignements, interligne, Annuler, Valider |
| Corriger le texte, Modifier la ligne, Modifier le paragraphe | Onglet Corriger, groupe « PDF de logiciel » |
| Reconnaissance Textuelle du document (OCR), Corriger le scan | Onglet Corriger, groupe « PDF scanné » |
| Panneaux « Corriger le texte » et « Corriger le scan » | Carte bleutée en tête du volet, tant qu'un mot est choisi (`A-correction.png`) |
| Signature | Une fenêtre à trois onglets : Image, Dessiner, Saisir son nom |
| Formulaire | Sur la page (champs bleu clair, gris en lecture seule) et volet de droite, onglet Formulaire ; le champ en cours est repéré dans les deux |
| Structure, caviardage, protection, polices | Volet de droite, onglet Structure, en sections repliables ; pastille du nombre de caviardages en attente |
| Images vers PDF, PDF vers images, PDF vers Word | Onglet Convertir |
| Messages | Bulles en bas à droite de la page |

### Ce que la refonte demanderait dans le code

| Fichier | Travail |
| --- | --- |
| `app/static/app.css` | Récriture complète (couleurs en variables, cartes, ruban, barre d'état, volet, bulles, fenêtres). |
| `app/static/index.html` | À toucher : la barre devient accès rapide, onglets et ruban ; le groupe du zoom descend dans une barre d'état ; ajout du jeu d'icônes en SVG dans la page. Les identifiants (`btn-open`, `btn-save`, `zoom-factor`, `doc-name`…) restent. |
| `app/static/core.js` | À toucher : `registerTool` range chaque groupe dans un onglet (`Pages` vers Pages, `ajouter` vers Ajouter, `texte` et `scan` vers Corriger, `Convertir` vers Convertir, tout groupe inconnu vers un onglet « Outils » créé à la demande) et pose l'icône d'après l'identifiant de l'outil ; `registerPanel` range les panneaux dans le volet. Le contrat `{id, label, group, onClick}` ne change pas. |
| Scripts d'outils | Aucun pour l'ossature. Leurs styles propres ont des couleurs en dur (`richtext.js`, `overlay.js`, `cocher.js`, `formulaire.js`, `textedit.js`, `pages.js`) : les passer aux variables, quelques lignes par script. Deux retouches plus franches : les flèches d'alignement de `richtext.js` remplacées par des icônes, et la fenêtre Signature à trois onglets dans `overlay.js` (aujourd'hui un menu puis une fenêtre par façon de signer). Sans cette seconde retouche, le menu actuel reste et seul son habillage change. |
| Tests | Une commande d'un onglet fermé n'est plus cliquable. Sur les 120 fichiers de `tests/e2e/`, 56 cliquent par son nom une commande rangée dans un onglet (« Enregistrer sous » compris) : il leur faut une aide commune qui ouvre l'onglet d'abord. Si le volet garde ses deux onglets Formulaire et Structure, le compte monte à 77 ; il reste à 56 si les deux panneaux sont empilés et repliables comme aujourd'hui. |

### Risques

* **Les onglets cachent des commandes.** C'est le prix des libellés visibles : il faut un clic pour changer de tâche,
  et les tests de bout en bout doivent ouvrir l'onglet (voir le tableau ci-dessus).
* **Deux boutons du même nom.** Ouvrir et Enregistrer figurent dans l'accès rapide et dans l'onglet Fichier. Dans
  l'application il ne doit en rester qu'un à la fois à l'écran (l'accès rapide se retire quand l'onglet Fichier est
  ouvert), sinon les tests qui cherchent le bouton « Ouvrir » en trouvent deux.
* **La mini barre recouvre le texte au-dessus du bloc**, comme aujourd'hui, et hérite des défauts déjà rencontrés
  (barre hors de la vue en haut de page ou à fort zoom). À 1024 px elle passe sur deux rangs et cache davantage
  (`A-1024-edition.png`).
* **Hauteur prise par l'interface** : 116 px en haut et 40 px en bas, contre 48 px en tout dans B. En 1440 x 900,
  la zone de la page mesure 736 px de haut dans A et 852 px dans B.
* **L'astuce du ruban disparaît sous 1280 px**, faute de place ; le rappel de la barre d'état reste.

## Direction B : « Atelier »

**Intention.** Laisser la place au document : une seule barre fine en haut, les tâches dans un rail à droite, et un
panneau qui explique chaque commande au lieu de seulement la nommer.

### Parti pris

| Sujet | Choix |
| --- | --- |
| Palette | Thème sombre par défaut : graphite `#1c1d21`, fond de travail `#121316`, texte `#eceef2`, texte secondaire `#a6abb6`, accent ambre `#f2a93b` avec texte foncé dessus. Thème clair fourni (`B-clair.png`) : papier chaud `#f8f6f1`, fond `#e6e3dc`, même ambre. La page reste blanche dans les deux thèmes ; les marques posées dessus (cadre du bloc, sélection, champs) sont ambre. |
| Typographie | Segoe UI Variable à 13 px ; chiffres techniques (zoom, numéro de page, touches) en Cascadia Mono avec repli sur Consolas ; intertitres en petites capitales espacées. |
| Organisation | Barre de 48 px : Ouvrir, Enregistrer, Enregistrer sous avec leur nom, Annuler, Rétablir, nom du document. À gauche les vignettes. À droite un rail de six tâches (Pages, Ajouter, Corriger, Formulaire, Structure, Convertir) et, contre lui, le panneau de la tâche choisie : chaque commande y est une ligne avec icône, nom et une phrase d'explication. Le zoom flotte en bas de la page. L'outil en cours s'annonce dans une pastille en haut de la page, avec « Quitter ». |
| Formes | Bords francs, filets fins, rayons de 6 et 10 px, ombres réservées à ce qui flotte. |

### Où va chaque fonction

| Fonction | Emplacement dans B |
| --- | --- |
| Ouvrir, Enregistrer, Enregistrer sous | Barre du haut, toujours visibles avec leur nom ; point ambre sur Enregistrer quand le document est modifié |
| Annuler, Rétablir | Barre du haut |
| Zoom, Ajuster à la largeur | Pastille flottante en bas de la page, avec « Page 1 / 6 » |
| Tourner, Tourner toutes les pages, Supprimer, Insérer un PDF | Rail « Pages » ; le panneau rappelle le glisser et le clic droit |
| Vignettes | Colonne de gauche ; bouton « … » au survol, même menu que le clic droit |
| Texte, Signature, Cocher | Rail « Ajouter » ; les trois façons de signer sont visibles d'emblée sous Signature |
| Mise en forme | Le panneau devient « Mise en forme » : police, taille, couleur, style, alignement, interligne, puis Annuler et Valider en pied. Rien ne flotte sur le texte ; le bloc garde son cadre et son étiquette |
| Corriger le texte, Modifier la ligne, Modifier le paragraphe, Reconnaissance Textuelle du document (OCR), Corriger le scan | Rail « Corriger », en deux sections « PDF de logiciel » et « PDF scanné » |
| Panneaux « Corriger le texte » et « Corriger le scan » | Le panneau Corriger passe sur le mot choisi, avec retour par « Corriger » (`B-correction.png`) |
| Signature | Fenêtre à trois onglets, cadre de dessin blanc |
| Formulaire | Sur la page (champs ambre clair) et rail « Formulaire », avec le nombre de champs en pastille |
| Structure, caviardage, protection, polices | Rail « Structure », sections repliables ; pastille du nombre de caviardages en attente |
| Images vers PDF, PDF vers images, PDF vers Word | Rail « Convertir » |
| Messages | Bulles en bas à droite de la page, au-dessus du zoom |

### Ce que la refonte demanderait dans le code

| Fichier | Travail |
| --- | --- |
| `app/static/app.css` | Récriture complète, deux jeux de variables (sombre, clair). |
| `app/static/index.html` | À toucher : barre réduite au fichier, à l'historique et au titre ; rail ; le conteneur des outils passe dans le panneau ; le groupe du zoom passe dans la zone de la page. Identifiants conservés. |
| `app/static/core.js` | À toucher : `registerTool` fabrique une ligne de commande (icône, nom, explication) dans la section de son groupe ; `registerPanel` branche Formulaire et Structure sur le rail ; bascule du thème. L'explication de chaque commande n'existe pas dans le contrat : soit une table par identifiant dans `core.js` (aucun script d'outil touché), soit un champ facultatif `hint` ajouté au contrat. |
| `richtext.js`, `overlay.js` | À toucher pour la mise en forme dans le panneau : la barre est aujourd'hui créée près du bloc ; il faut la monter dans un emplacement donné par le socle (une dizaine de lignes par script). Variante sans toucher les scripts : la fixer par CSS sur le panneau, plus fragile. |
| Autres scripts d'outils | Couleurs en dur à passer aux variables, comme pour A. La fenêtre Signature à trois onglets demande la même retouche d'`overlay.js` que dans A. |
| Tests | Deux façons de faire. Si le panneau ne garde qu'une section à la fois, comme dans les captures, 78 fichiers sur 120 doivent d'abord cliquer le rail. Si le panneau garde toutes les sections l'une sous l'autre et que le rail ne fait que défiler jusqu'à la bonne, les commandes restent dans la page et se cliquent sans passer par le rail. Cette variante n'est pas conseillée d'emblée : elle redonne un long panneau à faire défiler, ce que B veut justement éviter, et elle n'a été ni maquettée ni essayée contre les tests. Mieux vaut adapter les fichiers une fois, par une aide commune qui ouvre la tâche avant le clic ; la variante reste un repli si cette adaptation coûte trop. |

### Risques

* **Le sombre peut déplaire** : il n'a pas été demandé. Le thème clair est prêt et peut devenir le défaut ; garder
  les deux double les vérifications visuelles.
* **Champs de formulaire ambre** au lieu du bleu clair habituel des lecteurs de PDF : cohérent avec la palette, mais
  c'est un changement d'habitude ; le bleu peut être gardé pour les seuls champs.
* **Nom accessible des commandes.** La phrase d'explication ne doit pas entrer dans le nom du bouton, sinon les tests
  qui cherchent « Tourner à gauche » exactement ne le trouvent plus : nom par `aria-label`, explication par
  `aria-describedby`.
* **Le panneau prend 320 px** (284 px sous 1280 px). À 1024 px la page tient à 80 % ; le bouton du bas du rail
  ferme le panneau pour rendre la largeur.
* **Les pastilles flottent sur la page** : celle du zoom couvre une ligne en bas, celle de l'outil la marge du haut.
  La page défile dessous ; à vérifier sur un PDF sans marge.
* **Déplacer la barre de mise en forme** touche `richtext.js` et `overlay.js`, et leurs tests de position de barre
  sont à revoir (ils deviennent plus simples : la barre ne peut plus sortir de la vue).
* **Cascadia Mono** est présente sur ce poste (Chromium l'emploie dans les captures), mais aucun fichier de ce nom
  n'est dans `C:\Windows\Fonts` : elle vient sans doute avec le Terminal de Windows et n'est pas garantie sur un
  autre PC. La pile retombe alors sur Consolas, sans autre effet que la forme des chiffres.

## Communs aux deux directions

* **Ce que les captures ne montrent pas, et où cela irait.** L'écran vide (un grand bouton « Ouvrir un PDF » et la
  phrase sur le dépôt de fichier, au centre) ; le bandeau du PDF signé (pleine largeur sous la barre du haut, ambre) ;
  la fenêtre du mot de passe et celle de « PDF vers images » (même habillage que la fenêtre Signature) ; la barre de
  l'outil Cocher (dans A une mini barre comme celle de la mise en forme, dans B la pastille du haut avec « Dans un
  carré », le compte des marques, « Écrire les marques » et « Fermer ») ; le bloc de « Texte » (même mise en forme que
  le paragraphe, poignée « Déplacer » en plus).
* **Cibles et contraste.** Les cibles ont été mesurées dans le navigateur sur 22 états des deux maquettes (boutons,
  onglets, entrées de menu, champs, pastilles de couleur) : aucune sous 32 px. Le contraste a été calculé pour 22
  couples de texte et de fond : le plus bas vaut 5,04 pour 1 (texte secondaire sur une ligne survolée, thème clair de
  B), au-dessus du seuil de 4,5. Les états désactivés ne sont pas comptés.
* **Polices.** Segoe UI Variable n'existe que sous Windows 11 ; sous Windows 10 la pile retombe sur Segoe UI.
* **Icônes.** 59 dessins faits pour la maquette, à relire à 100 % et à 125 % d'échelle d'écran avant de les figer.
* **Aucun appel réseau** : ni police, ni image, ni script externes ; `construire.py` échoue si une adresse externe
  apparaît dans une maquette.

## Comparaison et recommandation

| Critère | A « Ruban clair » | B « Atelier » |
| --- | --- | --- |
| Familiarité | Très forte (Word, Explorateur) | Moyenne (Edge, Acrobat récent) |
| Aide à l'usage | Nom et icône, astuce par onglet | Nom, icône et une phrase par commande |
| Place laissée à la page en 1440 x 900 | 736 px de haut | 852 px de haut |
| Mise en forme | Flotte sur la page, peut cacher le texte | Dans le panneau, ne cache rien |
| Fenêtre de 1024 px | Tient ; la mini barre passe sur deux rangs | Tient sans repli |
| Effort de code | `index.html` et `core.js`, scripts peu touchés | `index.html`, `core.js`, plus `richtext.js` et `overlay.js` |
| Tests de bout en bout | 56 à 77 fichiers à adapter | 78 fichiers à adapter, telle que capturée |

**Recommandation : B « Atelier », en thème clair par défaut** (`B-clair.png`), le sombre restant en option. Raison
du choix de B : c'est la direction qui répond le mieux à « facile à utiliser », parce que chaque commande s'explique
et que la mise en forme ne recouvre jamais le texte, tout en donnant le plus de place à la page et en tenant sans
repli à 1024 px. Raison du thème clair : le sombre n'a pas été demandé, et la page reste blanche dans les deux cas ;
un cadre clair évite le fort contraste entre une feuille blanche et un fond noir pendant un long travail. Le prix de
B est plus élevé que celui de A : 78 fichiers de tests à adapter contre 56, et deux scripts d'outils à toucher. A
est le bon choix si l'humain veut avant tout retrouver Word et limiter la refonte au socle.
