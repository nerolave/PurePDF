# Données du formulaire

Le bouton « Données du formulaire », dans la tâche « Convertir », juste après « Exporter », écrit les valeurs des
champs d'un formulaire dans un fichier JSON, ou remplit le formulaire ouvert depuis un tel fichier. Il ouvre une
petite fenêtre à deux choix : « Exporter en JSON » et « Importer un JSON ». « Annuler » ou Échap la ferme sans rien
faire.

## Exporter en JSON

La fenêtre d'enregistrement de Windows propose le nom du PDF suivi de `_donnees.json`. Le fichier contient le nom
du PDF, la date, puis la liste `champs` : pour chaque champ son nom, son type (texte, case, bouton radio, liste,
liste déroulante, signature), sa valeur, sa page et, pour une liste ou un groupe de boutons radio, ses choix
possibles. Les valeurs sont celles affichées, y compris celles que vous n'avez pas encore enregistrées. Une case
cochée vaut `true`, décochée `false`. Un champ fait de plusieurs cases aux valeurs différentes (par exemple
« Homme » et « Femme ») vaut, comme un groupe de boutons radio, la valeur de la case cochée (`null` si aucune),
avec ses choix possibles. Un champ de signature dit seulement s'il est signé ou non, jamais l'image de
la signature. Un PDF protégé peut toujours être exporté.

## Importer un JSON

Choisissez un fichier `.json` : chaque champ du fichier remplit le champ du même nom. Le message final compte les
champs remplis et nomme les champs sautés avec leur raison :

* absent du document : aucun champ ne porte ce nom ;
* en lecture seule : le PDF interdit de modifier ce champ ;
* choix inexistant : la liste, le groupe de boutons radio ou le champ à plusieurs cases ne propose pas cette valeur ;
* texte plus long que la limite du champ ;
* type différent du champ, ou valeur d'un autre type (par exemple du texte pour une case simple) ;
* case à plusieurs valeurs : la valeur doit nommer la case cochée, `true` seul ne dit pas laquelle ;
* champ de signature : l'import ne signe jamais.

Le PDF n'est pas enregistré : relisez-le, puis « Enregistrer ». Ctrl+Z annule tout l'import d'un coup. Un fichier
qui n'est pas du JSON, qui n'a pas de liste `champs`, ou qui dépasse 5 Mo est refusé sans rien changer. Un PDF
dont la protection interdit de remplir le formulaire refuse l'import : retirez la protection dans « Protection »
avec le mot de passe du propriétaire, puis recommencez.

## PDF sans formulaire

Un PDF sans aucun champ le dit, à l'export comme à l'import, sans ouvrir de fenêtre de fichier ni écrire de
fichier.
