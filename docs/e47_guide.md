# Reprendre le travail : l'accueil, les fichiers récents et le titre

Texte destiné au guide de l'Éditeur PDF (étape 47).

## L'accueil

Quand aucun document n'est ouvert, la fenêtre montre l'accueil : les boutons « Ouvrir un PDF » et « Nouvelle page vierge », puis la liste des derniers PDF ouverts ou enregistrés, le plus récent en haut. Chaque ligne donne le nom du fichier, son dossier et la date (« aujourd'hui », « hier », ou le jour). Un clic sur la ligne, ou la touche Entrée, rouvre le fichier : dans son onglet s'il est déjà ouvert, sinon dans l'onglet vide, sinon dans un nouvel onglet. La liste garde vingt fichiers.

Un PDF protégé par un mot de passe le demande à nouveau : l'Éditeur PDF ne garde aucun mot de passe.

Un fichier déplacé, renommé ou supprimé reste dans la liste avec la mention « introuvable » ; un fichier d'un partage réseau ou d'un disque qui ne répond pas porte la mention « injoignable ». Un clic sur une telle ligne dit pourquoi le fichier ne s'ouvre pas, sans faire attendre la fenêtre. Si le fichier revient, la même ligne l'ouvre de nouveau.

## Épingler, retirer, effacer

* « Épingler » garde un fichier en tête de la liste, dans le groupe « Épinglés ». Les fichiers épinglés s'ajoutent aux vingt récents. Un second clic (« Épinglé ») le remet parmi les récents, à sa date d'ouverture ; s'il y en avait déjà vingt, le plus ancien des autres sort de la liste, et l'accueil dit lequel. Cent fichiers au plus s'épinglent.
* « Retirer », ou la touche Suppr sur la ligne, ôte un fichier de la liste. Le fichier lui-même n'est pas touché.
* « Effacer la liste » vide la liste des récents, après une question. Les fichiers épinglés restent : chacun ne part que par son propre bouton « Retirer ».

## Rouvrir la dernière session

Si la fenêtre a été fermée avec des documents ouverts, l'accueil propose « Rouvrir les onglets de la dernière session ». Le clic rouvre chaque document dans son onglet, dans l'ordre où ils étaient, et nomme ceux qui sont introuvables. Rien ne se rouvre sans ce clic. La session est notée à chaque ouverture, fermeture ou « Enregistrer sous » d'un onglet : elle survit aussi à « Fermer de force » et à un arrêt imprévu. Une fenêtre fermée sans aucun document ouvert ne propose rien au lancement suivant.

## Ne plus garder les fichiers récents

Le bouton « Ne plus garder les fichiers récents », sous la liste, efface la liste, les fichiers épinglés et la dernière session, après une question. Ensuite plus rien n'est noté, même après un relancement. L'accueil le dit (« Les fichiers récents ne sont pas gardés. ») et propose « Garder les fichiers récents » pour revenir sur ce choix. Si un autre programme (antivirus, sauvegarde) tient alors la liste ouverte, l'accueil dit qu'elle n'a pas pu être effacée : plus rien n'est noté, la liste s'efface d'elle-même dès que ce programme la lâche, et le bouton « Réessayer d'effacer la liste » relance l'effacement. Une fois la liste effacée, l'accueil dit « La liste des fichiers récents est maintenant effacée. » et y place le clavier : une touche Entrée pressée à ce moment ne remet pas la liste en route.

La liste vit dans le fichier `recents.json`, à côté des préférences (`%APPDATA%\EditeurPDF`). Elle ne contient que des chemins, des dates et les épingles ; le choix de ne plus la garder est un fichier vide `recents.off` au même endroit.

Si un autre programme tient `recents.json` ouvert (antivirus, sauvegarde), l'accueil le dit (« La liste des fichiers récents n'a pas pu être lue ») et rien n'est changé : réessayez un instant plus tard. Un fichier `recents.json` abîmé est mis de côté sous le nom `recents.unreadable.json` avant que la liste reparte vide ; « Ne plus garder les fichiers récents » l'efface aussi.

## Le titre de la fenêtre

Le titre de la fenêtre porte le nom du document de l'onglet montré, puis « (modifié) » tant qu'il n'est pas enregistré, puis « Éditeur PDF » et la version, par exemple « rapport.pdf (modifié) : Éditeur PDF v1.26 ». Il suit le changement d'onglet, l'enregistrement et la fermeture ; sans document, il redevient « Éditeur PDF » et la version.
