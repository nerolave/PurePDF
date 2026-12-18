# Guide de l'étape 50 : champs obligatoires et « Tout créer » sur le document

Texte destiné au guide de l'Éditeur PDF, à reprendre dans `docs/guide.md` par la session qui publie.

## Les champs obligatoires dans « Remplir »

Un champ obligatoire porte le réglage « Obligatoire » dans « Préparer », ou le drapeau du même nom posé par le logiciel qui a créé le PDF.

* Tant qu'il est vide, le champ porte une barre rouge sur son côté droit, sur la page et dans la liste du panneau « Formulaire ». Un lecteur d'écran annonce « Champ obligatoire, encore vide. ». Cette barre ne se confond pas avec le contour orange du champ visé.
* La barre disparaît dès que vous tapez dans le champ, avant même de le quitter. Une case à cocher obligatoire reste marquée tant qu'elle n'est pas cochée ; un groupe de boutons radio obligatoire, tant qu'aucun bouton n'est choisi. Un champ en lecture seule ne compte jamais.
* Au-dessus de la liste, le panneau dit combien de champs obligatoires restent à remplir. Le bouton « Champ obligatoire suivant » mène au prochain, sur toutes les pages : la page défile jusqu'à lui et le curseur s'y place.
* La marque ne change rien au document : ni la valeur, ni l'ordre de la touche Tab, ni l'état « modifié », ni l'historique.

## Le rappel à l'enregistrement

À « Enregistrer », à « Enregistrer sous » ou à l'enregistrement demandé en fermant la fenêtre, s'il reste des champs obligatoires vides, une fenêtre dit combien et propose deux choix :

* « Voir le premier » : rien n'est enregistré, le nom et l'emplacement du document restent ceux d'avant, et le curseur va au premier champ obligatoire vide.
* « Enregistrer quand même » : le document s'enregistre, sans que la question revienne pour cet enregistrement.

La touche Échap ferme le rappel sans enregistrer et sans déplacer le curseur. L'enregistrement n'est jamais empêché : le rappel n'apparaît pas pour un document sans champ obligatoire, ni quand tous sont remplis.

## « Tout créer » sur tout le document

Dans « Préparer », après « Détecter les champs », deux boutons créent les champs proposés :

* « Tout créer » crée les propositions de la page montrée, comme avant.
* « Tout créer sur le document » détecte de nouveau chaque page, une à une. La fenêtre reste utilisable, et le panneau affiche la progression, par exemple « Détection : page 12 sur 27 », avec un bouton « Arrêter ». Vous pouvez passer à une autre tâche (« Pages », par exemple) pendant la détection : elle continue, et en revenant à « Formulaire » vous retrouvez « Préparer » avec sa progression ; les champs se créent à la fin, même si vous n'êtes pas revenu.

La détection s'arrête sans rien créer si vous cliquez sur « Arrêter », appuyez sur Échap, cliquez de nouveau sur « Détecter les champs » ou passez à « Remplir », ou si le document est fermé ou remplacé, ou si ses pages changent. Un message le dit chaque fois : « Détection arrêtée : aucun champ n'a été créé. », avec la raison quand elle n'est pas l'un de vos gestes d'arrêt.

À la fin de la détection, tous les champs sont créés en une seule opération : un seul « Annuler » (Ctrl+Z) les retire tous. Les noms restent uniques sur tout le document, y compris face aux champs déjà présents. Une proposition qu'un champ recouvre déjà n'est pas créée. Un message fait le bilan, par exemple « 214 champs créés sur 25 pages, 2 pages sans champ. » : une page sans proposition ou illisible y est comptée sans empêcher les autres. Une page qui porte déjà ses champs (créés avant par « Tout créer » sur cette page, par exemple) n'est pas dite « sans champ » : le bilan la compte à part, « 1 page déjà remplie ».

Si le document change pendant la détection (une autre opération, un « Annuler »), rien n'est créé et un message invite à recommencer. Si l'écriture des champs est refusée, un message en donne la raison et précise qu'aucun champ n'a été créé.
