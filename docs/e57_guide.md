# Étape 57 : finitions, second lot

## Mes mentions

Supprimer une mention laisse dans le tiroir le message « Mention supprimée. » avec un bouton « Annuler », qui remet la mention à sa place ; le message s'efface au geste suivant du tiroir, choisir une mention compris, ou quand on quitte le tiroir. Au clavier, le focus va sur « Annuler ».

Le champ « Nouvelle mention » se vide dès « Ajouter » : la mention suivante peut se taper pendant l'enregistrement de la précédente, et un refus rend le texte au champ s'il est resté vide.

Quand le fichier `mentions.json` ne peut pas être écrit (dossier des préférences inaccessible), le message le dit, au lieu de parler d'une mention trop longue.

Au clavier, le tiroir prend le focus sur sa première entrée à l'ouverture ; choisir une mention par Entrée, puis la relâcher par Échap, laisse le focus sur elle, et « Retour » le rend au bouton « Mes mentions ».

## Plusieurs onglets

Une signature oubliée dans un onglet n'est plus proposée par la fenêtre « Signature » des autres onglets : la fenêtre relit la signature gardée à chaque ouverture.

Un style oublié dans un onglet (« Réinitialiser le style », ou « Oublier le style » des options) est aussi oublié par l'outil « Texte » des autres onglets, qui reprend Helvetica 12, noir, la prochaine fois qu'on le choisit. Un style gardé par un autre onglet ne change pas celui de l'onglet ouvert : seul l'oubli se transmet.

## Annuler pendant la pose d'une signature

« Annuler » (le bouton ou Ctrl+Z) pendant qu'une signature, une image ou un bloc « Signer et dater » attend encore sa validation retire ce bloc seulement : l'opération validée avant reste, et le message le dit. Un second « Annuler » annule cette opération.

## Masquer une zone

En thème sombre, le bouton « Supprimer la zone » d'une zone choisie porte son propre fond et se lit sur la page blanche.

Poser, déplacer, redimensionner ou supprimer une zone à masquer à la souris laisse un message court dans la zone des messages.

Une zone posée sur une occurrence coupée par un retour à la ligne couvre plusieurs lignes : elle ne se déplace pas et ne se redimensionne pas. Son info-bulle le dit, et un message le rappelle quand on essaie de la glisser ; pour la changer, la supprimer puis tracer une autre zone.

Un geste qui ferme « Chercher et masquer » après une recherche (Ctrl+Z, une autre page, un clic sur une autre tâche de la barre des tâches) le dit par un message : ses résultats ne valent plus, il faut relancer la recherche.

Après un refus d'« Appliquer les caviardages », le geste suivant du panneau (« Appliquer » d'une autre page, « Retirer ») se fait dès le premier clic, sans le message « Le document a changé entre-temps ».

## Rechercher dans le document

Le curseur dans la barre de recherche, Ctrl+plus, Ctrl+moins et Ctrl+0 zooment la page comme les boutons du zoom ; le texte tapé reste dans la barre, et le curseur aussi.

## Barre du haut

Dans une fenêtre étroite (moins de 1024 pixels de large), la barre retire l'icône du document et resserre ses marges ; sous 960 pixels, ses boutons ne montrent plus que leur icône, leur nom restant dans l'info-bulle. Dans une fenêtre plus large, la barre fait de même, dans cet ordre (le nombre de pages, puis l'icône et les marges, puis le nom des boutons), tant que le nom du document ne tient pas en entier : élargir la fenêtre ne raccourcit jamais ce nom. Le nom du document reste ainsi lisible à côté de « modifié », jusque dans une moitié d'écran de 768 pixels.

## Imprimer

Ctrl+P pressé aussitôt après Échap dans « Imprimer » rouvre la fenêtre au lieu d'être ignoré.

Une virgule en trop dans la plage de pages (« 1,3, » ou « 1,,3 ») est refusée par un message qui la nomme : « Une virgule est en trop : retirez-la, ou écrivez un numéro de page de chaque côté, par exemple 1,3. »

## Numéros et tampons

Dans une fenêtre assez large, l'aperçu se place à droite des réglages : il se voit en entier sans faire défiler, pendant qu'on change la place ou la taille.

Après un refus de « Valider », le curseur reste dans la fenêtre : sur le champ à corriger (le texte vide, une marge ou une taille hors bornes), sinon sur « Valider ».

Le message d'un refus de « Valider » (par exemple « Le document a changé entre-temps ») reste affiché sous l'aperçu jusqu'au réglage suivant, même quand l'aperçu se redessine.

## Assembler et rendre cherchable depuis l'Explorateur

« Rendre cherchable » choisi pendant qu'une reconnaissance du texte tourne déjà sur ce document le dit dans un message, et la première reconnaissance continue.

Quand aucun des fichiers choisis pour « Assembler » ne peut l'être, le message les nomme dans l'onglet affiché, et aucun nouvel onglet ne s'ouvre.

Un PDF qui ne demande pas de mot de passe pour s'ouvrir mais porte des restrictions (impression seule, copie interdite) entre dans l'assemblage ; un message le nomme et dit que ses restrictions ne sont pas reprises dans le nouveau document.

Avec la copie Python, les fichiers donnés à `--assembler` ou à `--cherchable` se cherchent dans le dossier où la commande est tapée, chemin relatif compris ; un nom qui commence par un tiret reste un nom de fichier.

## Annuler juste après « Valider »

Ctrl+Z pressé juste après « Valider » d'un texte annule ce texte, même pendant que l'Éditeur garde son style sur le PC.

## Propriétés d'un champ de formulaire

Quand le panneau des propriétés se redessine (par exemple après l'enregistrement d'une info-bulle), la case où l'on tape garde son texte sélectionné et son curseur : une valeur tapée à cet instant remplace bien la sélection.
