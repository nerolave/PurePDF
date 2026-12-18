# Plages de pages et tampons (étape 53)

Texte destiné au guide de l'utilisateur, à reprendre dans `docs/guide.md` lors de la fusion.

## Choisir les pages

« Imprimer », « PDF vers Word » et « Numéros et tampons » proposent les mêmes portées :

| Portée | Pages prises |
| --- | --- |
| « Tout le document » | toutes les pages, choix proposé d'office |
| « Page courante » | la page affichée |
| « Pages choisies » | les vignettes sélectionnées (clic, Ctrl+clic, Maj+clic), proposé quand elles diffèrent de la seule page courante |
| « Plage » | les pages écrites dans le champ « Plage de pages » |

Une plage s'écrit comme dans une fenêtre d'impression : `3`, `2-5`, `1,4,7-9`, avec des espaces si l'on veut. Les pages se comptent à partir de 1 ; une page citée deux fois ne compte qu'une fois, et les pages sont toujours prises dans l'ordre du document. Le champ reprend d'office les pages choisies dans les vignettes. Une plage à l'envers (`5-2`), un 0, une page au-delà du document ou un texte illisible sont refusés avec un message qui dit quoi corriger, par exemple « La page 14 n'existe pas : ce document en a 12. » ; rien n'est alors préparé.

## Imprimer

Ctrl+P (Cmd+P sur un Mac) ou le bouton « Imprimer » ouvre la fenêtre « Imprimer ». « Tout le document » y est coché et le bouton « Imprimer » a le focus : Ctrl+P puis Entrée imprime tout le document, comme avant. Échap ferme la fenêtre sans rien préparer. Seules les pages de la portée sont préparées puis envoyées à la fenêtre d'impression de Windows : imprimer trois pages d'un document de 300 pages ne prépare que ces trois pages.

## PDF vers Word

« PDF vers Word » demande d'abord ses pages, puis le nom du fichier. Le fichier Word ne contient que les pages demandées, dans l'ordre du document. Les questions et refus d'avant valent aussi pour une plage : la question d'un PDF qui interdit la copie, le refus d'un dossier qui n'existe pas ou d'une écriture impossible, et une page sans texte, convertie comme dans le document entier.

## Numéros et tampons

L'outil « Numéros et tampons » (tâche « Ajouter ») pose un même texte sur les pages choisies :

* « Numéro de page », sous la forme « 3 », « 3 / 12 » ou « Page 3 sur 12 », à partir du « Premier numéro » choisi. Chaque page de la portée reçoit le numéro suivant dans l'ordre du document ; le total affiché est le dernier numéro posé (premier numéro plus le nombre de pages de la portée, moins un). Une page sautée parce que trop petite garde son rang.
* « En-tête ou pied de page » ou « Texte libre » : le texte écrit dans « Texte », sur une ligne, 200 caractères au plus.
* « Copie », ou « Reçu le » suivi de la date du jour (par exemple « Reçu le 29 novembre 2026 »).

La place se choisit parmi six (en haut ou en bas ; à gauche, au centre, à droite), avec une marge de 0 à 144 points depuis le bord de la page telle qu'elle s'affiche, une police (Helvetica, Times, Courier), une taille de 6 à 72 points et une couleur. Le tampon suit la rotation et le format de chaque page : il se lit toujours à l'endroit. L'aperçu montre la page courante avec le tampon, mis à jour quand un réglage change, sans rien modifier au document. « Valider » pose le tampon ; une page trop petite pour le texte et sa marge est laissée sans tampon et nommée dans les messages, les autres sont posées. Le texte posé est du vrai texte, qu'on peut sélectionner et chercher ; les champs de formulaire, les liens et les signets ne sont pas touchés.

## Annuler

Toute la pose est une seule étape : un seul « Annuler » (Ctrl+Z) retire le tampon de toutes les pages. Le document ouvert est modifié mais le fichier d'origine ne change qu'à « Enregistrer ».
