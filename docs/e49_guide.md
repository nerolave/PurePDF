# Chercher dans le document et lancer une commande au clavier

Texte du guide pour l'étape 49, à reporter dans `docs/guide.md` par la session qui publie la version.

## Chercher un mot (Ctrl+F)

* **Ctrl+F** ouvre la barre « Rechercher » en haut à droite de la page, le curseur dans le champ. Un texte sélectionné sur la page y est repris.
* Tapez un mot ou plusieurs : la recherche parcourt tout le document. Elle ne tient compte ni des majuscules ni des accents (« resume » trouve « Résumé »). Cochez **Respecter la casse** pour distinguer majuscules et minuscules ; les accents restent ignorés.
* Un mot coupé en fin de ligne par un trait d'union est trouvé entier : « document » trouve « docu- » suivi de « ment » à la ligne suivante.
* Chaque résultat est surligné sur sa page, le résultat courant d'une couleur plus vive. **Entrée** passe au suivant, **Maj+Entrée** au précédent ; après le dernier on revient au premier, et la page défile pour montrer le résultat.
* Le compteur dit « 3 sur 17 », suivi de points de suspension tant que la recherche parcourt encore le document, ou « Aucun résultat ».
* Une page scannée déjà reconnue (couche de texte écrite par la reconnaissance du texte) est cherchée comme les autres. Les pages sans aucun texte ne le sont pas : la barre dit combien il y en a, sans lancer de reconnaissance d'elle-même.
* Les surlignages suivent le zoom, la rotation et l'affichage de deux pages côte à côte ; après une modification du document, la recherche se refait seule. Ils ne sont jamais écrits dans le PDF et ne le marquent pas « modifié ».
* **Échap** ferme la barre et rend le curseur là où il était.

## Lancer une commande (Ctrl+K)

* **Ctrl+K** ouvre la palette de commandes. Tapez quelques lettres du nom d'une commande (« sig » montre « Signature ») ; majuscules et accents sont ignorés.
* Les **flèches** haut et bas choisissent, **Entrée** lance la commande comme un clic sur son bouton, **Échap** ferme la palette.
* Une commande indisponible (par exemple « Enregistrer » sans document ouvert) est grisée : Entrée ne la lance pas.
* Un nombre seul propose **Aller à la page N** ; si le document n'a pas cette page, la palette le dit. Les fichiers récents dont le nom contient ce nombre (« 2024 » pour « 2024.pdf ») sont proposés aussi.
* Quand la liste des fichiers récents existe, un nom de fichier récent propose de l'ouvrir.

## Quand ces touches ne répondent pas

Ctrl+F et Ctrl+K laissent la main à une saisie de texte en cours (une case de « Texte », le texte que l'on corrige) et ne s'ouvrent pas quand une fenêtre de dialogue est déjà ouverte.
