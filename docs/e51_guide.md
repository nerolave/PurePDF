# Masquer une zone, chercher et masquer, métadonnées à l'enregistrement

Ce texte rejoindra le guide de l'Éditeur PDF ; il décrit les ajouts de l'étape 51.

## Masquer une zone tracée à la souris

1. Ouvrez la tâche « Structure », section « Caviardages en attente ».
2. Cliquez sur « Zone à masquer » : la pastille de l'outil s'affiche en haut de la page.
3. Tracez un rectangle sur la page, bouton gauche enfoncé. Relâché, il devient une zone à masquer, encadrée de rouge. Vous pouvez en tracer plusieurs, sur plusieurs pages, y compris sur une page scannée.
4. Échap abandonne le rectangle en cours de tracé ; un second Échap, ou « Quitter », ferme l'outil.

Tant qu'elle n'est pas appliquée, une zone à masquer reste modifiable :

* un clic la choisit : faites-la glisser pour la déplacer, ou tirez l'une de ses quatre poignées pour la redimensionner ;
* la touche Suppr, ou le bouton « Supprimer la zone », la retire sans toucher au contenu de la page ;
* Ctrl+Z annule chaque geste : la pose, le déplacement, le redimensionnement ou la suppression.

La zone suit le zoom, la rotation de la page et l'affichage de deux pages côte à côte.

## Appliquer les zones

Rien n'est effacé tant que vous n'avez pas cliqué sur « Appliquer » (une page) ou « Tout appliquer » dans « Caviardages en attente ». L'application retire pour de bon le texte, la partie d'image et les annotations qui se trouvent sous chaque zone, et laisse un rectangle noir. Après l'enregistrement, ce contenu n'est plus dans le fichier : ni à la copie du texte, ni dans les objets du PDF.

Après l'application, l'éditeur relit le texte sous chaque zone. Si un mot y reste lisible (un texte peint par un motif de remplissage ou par un masque, que l'éditeur ne sait pas effacer), rien n'est appliqué : le message « Rien n'a été appliqué : le texte sous les zones de caviardage reste lisible dans le fichier. Les zones restent en attente. » s'affiche, et le document reste tel qu'il était. Rien n'est appliqué non plus quand un motif de remplissage, un masque ou une police dessinée (Type3) d'une page à caviarder contient autre chose que des traits, des formes et des couleurs : une image, du texte, ou un contenu que l'éditeur ne sait pas lire. L'éditeur ne sait pas effacer ce contenu ni dire où il se peint, alors il refuse une telle page, même si ce contenu se trouve loin des zones, et le message « Rien n'a été appliqué : la page 2 dessine une image ou un texte par un motif, un masque ou une police que le caviardage ne sait pas effacer, et ce contenu resterait dans le fichier. Les zones restent en attente. » s'affiche, avec le numéro de la page refusée. Le caviardage n'efface pas non plus les dégradés, même les plus simples : tout dégradé d'une page à caviarder fait refuser la page, où qu'il se trouve, avec le message « Rien n'a été appliqué : la page 2 dessine un dégradé que le caviardage ne sait pas effacer, et ce dégradé resterait dans le fichier. Les zones restent en attente. » En résumé, quand une page porte un contenu que l'éditeur ne sait pas effacer sûrement (un dégradé, un motif, une police dessinée), il refuse de caviarder cette page et n'efface rien.

## Chercher et masquer

1. Dans « Caviardages en attente », cliquez sur « Chercher et masquer ».
2. Cochez les motifs à chercher : IBAN, numéro de sécurité sociale, adresse de courriel, numéro de téléphone. Vous pouvez aussi saisir un mot ou une expression ; la recherche ne tient pas compte des majuscules.
3. Cliquez sur « Chercher ». Les occurrences s'affichent page par page, chacune avec un extrait et une case cochée.
4. Décochez ce qui ne doit pas être masqué, puis cliquez sur « Marquer la sélection » : une zone à masquer est posée sur chaque occurrence cochée. Rien n'est encore appliqué : relisez les zones sur la page, retirez celles que vous ne voulez pas, puis appliquez-les par le bouton « Appliquer ».

Un IBAN ou un numéro de sécurité sociale n'est proposé que si sa clé de contrôle est juste ; les espaces et un retour à la ligne au milieu du numéro n'empêchent pas de le trouver. Une page sans texte (un scan dont le texte n'a pas été reconnu) n'est pas lue : la recherche donne leur nombre et leurs numéros. Passez d'abord par « Reconnaître le texte » pour y chercher.

Les valeurs trouvées ne sont écrites dans aucun journal et ne quittent pas votre ordinateur.

## Métadonnées saisies puis enregistrement

Si vous avez modifié des métadonnées dans « Structure » sans cliquer sur « Appliquer les métadonnées », « Enregistrer » et « Enregistrer sous » les appliquent d'abord, puis écrivent le fichier. Cela vaut même si le panneau « Structure » n'est plus affiché. Ctrl+Z annule cette application comme si vous aviez cliqué sur le bouton.
