# Depuis l'Explorateur : assembler, rendre cherchable, les fichiers récents de l'icône

Texte destiné au guide de l'Éditeur PDF (étape 54).

## Assembler des PDF depuis l'Explorateur

Dans l'Explorateur de Windows, sélectionnez plusieurs PDF, faites un clic droit, puis choisissez « Assembler avec l'Éditeur PDF ». Sous Windows 11, l'entrée se trouve sous « Afficher d'autres options ». L'Éditeur PDF crée un seul nouveau document, « Sans titre.pdf », qui réunit les pages de tous les fichiers choisis. Si l'Éditeur PDF est déjà ouvert, le document arrive dans un nouvel onglet ; sinon une fenêtre s'ouvre.

Les fichiers sont pris dans l'ordre de leur nom, sans tenir compte des majuscules, et les numéros sont lus comme des nombres : « page 2.pdf » vient avant « page 10.pdf ». L'ordre de la sélection dans l'Explorateur n'est pas suivi, car Windows ne le transmet pas de façon sûre. Pour un autre ordre, réorganisez les pages ensuite, ou renommez les fichiers avant l'assemblage.

Le nouveau document n'est pas enregistré : « Enregistrer » demande où le ranger. Aucun des fichiers choisis n'est modifié.

Un fichier qui ne peut pas entrer dans l'assemblage est laissé de côté, et l'Éditeur PDF le nomme avec la raison : protégé par un mot de passe, n'est pas un PDF, introuvable ou illisible. Les autres fichiers sont assemblés. Si aucun fichier ne peut l'être, rien ne s'ouvre et le message les nomme tous. Pour assembler un PDF protégé, ouvrez-le d'abord avec son mot de passe, enregistrez-en une copie sans protection, puis assemblez cette copie.

Un seul PDF choisi s'ouvre simplement, comme par un double clic.

Si le document de l'onglet montré a des modifications non enregistrées et que l'Éditeur PDF ne peut pas ouvrir d'onglet, rien n'est remplacé : un message demande d'enregistrer ou de fermer ce document, puis de recommencer.

## Rendre un PDF cherchable

Un clic droit sur un seul PDF propose « Rendre cherchable avec l'Éditeur PDF ». L'Éditeur PDF ouvre le fichier, dans son onglet s'il y est déjà, puis lance la reconnaissance du texte, comme un clic sur le bouton « Reconnaître le texte ». Le message de progression, puis le résultat, s'affichent comme d'habitude. Le texte reconnu reste à enregistrer : le fichier n'est pas modifié tant que vous n'avez pas choisi « Enregistrer ».

Si le PDF a déjà du texte sur chaque page, l'Éditeur PDF le dit (« Aucune page à reconnaître ») et ne change rien. Un PDF protégé demande son mot de passe avant la reconnaissance.

## Une commande refusée

Ces deux entrées passent des options à l'Éditeur PDF (`--assembler` et `--cherchable`). Une option inconnue, un fichier introuvable ou une commande sans fichier est refusée : un message de Windows dit pourquoi, et aucune fenêtre ne s'ouvre.

## Les fichiers récents sur l'icône

Un clic droit sur l'icône de l'Éditeur PDF dans la barre des tâches, ou sur son raccourci épinglé, montre la catégorie « Fichiers récents ». Elle reprend la liste de l'accueil : les fichiers épinglés d'abord, puis les derniers ouverts, dix au plus. Un clic ouvre le fichier dans la fenêtre déjà ouverte, ou dans une nouvelle fenêtre.

Cette liste suit celle de l'accueil : une ouverture, une épingle, « Retirer », « Effacer la liste » et « Ne plus garder les fichiers récents » la mettent à jour aussitôt. Elle ne contient que des chemins de fichiers, jamais un mot de passe. Si Windows refuse la liste (par exemple quand « Afficher les éléments récemment ouverts » est désactivé dans Paramètres, Personnalisation, Démarrer), l'Éditeur PDF continue sans rien dire, et la liste de l'icône reste vide.

## Limites

* Windows ne montre l'entrée « Assembler avec l'Éditeur PDF » que pour une sélection d'environ quinze fichiers au plus. Pour davantage, ouvrez le premier fichier puis ajoutez les autres par « Insérer un PDF ».
* L'Éditeur PDF attend environ une seconde après le dernier fichier transmis par l'Explorateur avant d'assembler : le nouveau document apparaît donc avec un court délai. Cent fichiers au plus s'assemblent en une fois.
* « Rendre cherchable » prend un fichier à la fois, jamais plusieurs.
* Un raccourci de l'Éditeur PDF épinglé à la barre des tâches avant cette version peut montrer sa propre icône à côté de la fenêtre. Désépinglez-le, puis épinglez de nouveau la fenêtre ouverte.
* Pour la copie Python (installée par `installer.cmd`), les fichiers de la liste de l'icône s'ouvrent par `pythonw.exe`. La première ouverture peut prendre quelques secondes de plus qu'avec l'exécutable.
* Les deux entrées du menu sont posées pour l'utilisateur courant seulement, et la désinstallation les retire. Le double clic et « Ouvrir avec » restent inchangés.
