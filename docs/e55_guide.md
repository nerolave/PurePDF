# Finitions, premier lot

Texte du guide pour l'étape 55, à reporter dans `docs/guide.md` par la session qui publie la version. Chaque point complète la section du guide qu'il cite.

## Fichiers récents (accueil)

* Quand une autre fenêtre de l'éditeur tient un instant la liste des fichiers récents, l'accueil le dit : « La liste des fichiers récents est momentanément indisponible ; elle sera relue dans un instant. » Il la relit de lui-même toutes les deux secondes environ, sans rien faire de votre part ; une liste déjà affichée reste visible pendant ce temps.
* « Réessayer d'effacer la liste » ne lance qu'un essai à la fois : cliquer plusieurs fois de suite n'en empile pas d'autres.
* Une liste des récents réenregistrée en UTF-16 par un éditeur de texte est lue comme les autres.
* Quand la liste est abîmée plusieurs fois, chaque copie mise de côté est gardée (`recents.unreadable.json`, puis `recents.unreadable.2.json`, et ainsi de suite) ; « Ne plus garder les fichiers récents » les efface toutes.
* Une ligne de la liste qui porte un nom de fichier impossible (caractère de contrôle, caractère incomplet) est écartée ; les autres fichiers restent dans la liste.

## Palette de commandes (Ctrl+K)

* Après **Échap**, le curseur revient sur le bouton qui l'avait, même si l'accueil a redessiné ce bouton pendant que la palette était ouverte.
* **Aller à la page N** n'est proposé que pour un nombre entier écrit en chiffres. Un très grand nombre s'affiche tel qu'il a été tapé, grisé, avec le nombre de pages du document ; « 1e3 », « 2.5 » ou « -3 » ne proposent aucune page.

## Rechercher (Ctrl+F)

* La barre de recherche, descendue pour laisser la place à un panneau, remonte d'elle-même dès que la place revient, par exemple quand on ferme le panneau.
* Une recherche lancée avec une page de départ qui n'existe pas est refusée sans interrompre la recherche en cours.

## Formulaires

* Un nom de champ qui n'affiche rien (fait seulement de caractères invisibles ou de remplissage) est refusé au renommage d'un champ avec le message « Donnez un nom au champ. ». La détection des champs ne propose plus de tels noms. À la création, un nom laissé vide, ou fait seulement d'espaces, reçoit toujours le nom par défaut (Texte1, Case1…).
* À petit zoom (25 %), un clic au centre d'une case à cocher collée à une voisine coche bien cette case, et non sa voisine.
