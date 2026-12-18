# Guide de l'étape 62 : exporter en texte, Markdown ou HTML

Texte destiné au guide de l'Éditeur PDF, à reprendre dans `docs/guide.md` par la session qui publie.

## Exporter le document

Dans la tâche « Convertir », le bouton « Exporter » écrit le contenu du document dans un autre format. Il exporte le document tel qu'il est affiché, modifications non enregistrées comprises ; le PDF lui-même ne change pas.

1. Choisissez les pages, comme pour « PDF vers Word » : tout le document, la page courante, les pages choisies ou une plage (« 1,4,7-9 »). Échap ferme la fenêtre sans rien écrire. Si « Demander quelles pages imprimer » est décoché dans « Options », tout le document est exporté sans question.
2. Choisissez le format, puis le nom du fichier. Le nom proposé est celui du PDF avec la nouvelle extension. Windows demande avant de remplacer un fichier qui existe déjà.

Les trois formats :

* « Texte (.txt) » : le texte seul, dans l'ordre de lecture (une page à deux colonnes se lit colonne après colonne), avec une ligne « --- Page 3 --- » au début de chaque page.
* « Markdown (.md) » : les titres, le gras, l'italique, les listes à puces et numérotées, et les tableaux. Un en-tête ou un pied de page identique sur toutes les pages n'est écrit qu'une fois. Les images vont dans un dossier voisin du fichier, nommé comme lui suivi de « _images » (par exemple « rapport_images » pour « rapport.md ») ; sans image, aucun dossier n'est créé.
* « HTML (.html) » : une seule page à ouvrir dans un navigateur, avec les mêmes titres, listes et tableaux, et les images incluses dans le fichier lui-même. Elle ne contient aucun script et ne charge rien depuis Internet.

Les accents, les guillemets français et les ligatures (« fi », « fl ») sortent tels qu'à l'écran.

## Pages scannées

Une page scannée dont le texte a déjà été reconnu (« Reconnaître le texte » ou « Rendre le texte modifiable ») s'exporte par ce texte. Une page sans aucun texte est signalée dans le fichier par une ligne « [Page 3 : aucun texte, page scannée] », et le message de fin dit combien de pages sont dans ce cas. L'export ne lance pas la reconnaissance du texte de lui-même : lancez « Reconnaître le texte », puis exportez de nouveau.

## Un long document

Pendant l'export d'un long document, une fenêtre montre l'avancement, page par page. « Annuler » (ou Échap) arrête l'export sans laisser de fichier. À la fin, un message nomme le fichier écrit. Un PDF qui interdit la copie de son contenu demande d'abord votre accord ; si vous refusez, rien n'est écrit.
