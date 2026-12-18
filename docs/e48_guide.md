# Signature gardée, mentions, style retenu et image

Ce texte décrit les gestes ajoutés à l'étape 48. Il sera repris dans le guide de l'éditeur.

## Où vivent les fichiers gardés

Tout ce que l'éditeur garde d'un lancement à l'autre reste sur ce PC, dans le dossier de vos préférences :
`%APPDATA%\EditeurPDF` (collez ce chemin dans la barre d'adresse de l'Explorateur de fichiers). Rien ne part
sur Internet.

| Fichier | Ce qu'il garde | Comment l'effacer |
| --- | --- | --- |
| `signature_gardee.json` et `signature_gardee.png` (ou `.jpg`) | votre signature gardée et sa dernière taille sur la page | « Oublier cette signature », dans la fenêtre « Signature » |
| `mentions.json` | vos mentions et le lieu de « Fait à …, le … » | « Supprimer » à côté de chaque mention ; effacer le lieu dans son champ |
| `style_texte.json` | la police, la taille et la couleur du dernier texte validé | « Réinitialiser le style », sous « Texte » |

Un de ces fichiers absent, vide ou abîmé ne bloque rien : l'éditeur fait comme s'il n'y avait rien de gardé,
et le récrit au prochain enregistrement. Effacer l'un ne touche jamais les autres.

## Garder sa signature

1. Ouvrez un PDF, puis la tâche « Ajouter » et la commande « Signature ».
2. Faites votre signature : dessinée, tapée, ou une image.
3. Cochez « Garder cette signature pour les prochaines fois ». La case est décochée la première fois : sans
   elle, rien n'est gardé.
4. Cliquez sur « Valider » dans la fenêtre, placez la signature sur la page, puis cliquez sur « Valider » du
   bloc. C'est à ce moment seulement qu'elle est gardée, à la taille où vous l'avez posée.

Aux ouvertures suivantes de « Signature », même après avoir fermé l'éditeur, votre signature gardée est
proposée en haut de la fenêtre :

* « Utiliser cette signature » la pose sur la page à sa dernière taille ; déplacez-la puis cliquez sur
  « Valider » du bloc. Rien n'est écrit avant ce « Valider ».
* « Oublier cette signature » supprime aussitôt ses fichiers de ce PC.

### Signer pour quelqu'un d'autre

Quand une signature est gardée, la case « Garder cette signature » apparaît cochée à côté d'elle : cette coche
vaut pour votre signature gardée seulement. Une autre signature, quelle que soit la façon de la faire (un trait,
un nom tapé, une police ou une couleur choisie, une image par « Choisir une image » ou par « Valider »), ne
remplace jamais la vôtre, et la case se décoche dès que vous la commencez. Pour garder la nouvelle à la place
de l'ancienne, cochez vous-même la case, puis validez.

## Signer un champ « Signer ici »

Dans un formulaire, cliquez sur le bouton « Signer ici » du champ. La même fenêtre « Signature » s'ouvre, votre
signature gardée en premier. Cliquez sur « Utiliser cette signature » : elle se place dans le cadre du champ.
Cliquez ensuite sur « Valider » du bloc. Rien n'est signé sans ces deux clics.

## Signer et dater

Sous « Signature », dans la tâche « Ajouter », le bouton « Signer et dater » pose votre signature gardée et,
juste dessous, la date du jour (sous la forme 29/11/2026, prise à l'instant du clic), dans un seul bloc.
Déplacez ou agrandissez le bloc, puis cliquez sur « Valider ». Un seul Ctrl+Z retire la signature et la date
ensemble.

Sans signature gardée, le bouton ne pose rien et vous dit comment en garder une.

## Mes mentions

Les mentions sont des textes courts que vous posez souvent : « Lu et approuvé », votre nom, votre adresse, un
SIRET, un IBAN.

1. Dans la tâche « Ajouter », sous « Texte », cliquez sur « Mes mentions ». Le tiroir s'ouvre dans le panneau.
2. Tapez une mention dans « Nouvelle mention », puis cliquez sur « Ajouter ».
3. Pour la poser : cliquez sur la mention, puis sur la page, à l'endroit voulu. Elle arrive comme un texte
   tapé : vous pouvez la déplacer par sa poignée, la modifier, puis cliquer sur « Valider ». Échap la relâche
   sans rien poser.

Chaque mention a ses boutons « Modifier », « Supprimer », « Monter » et « Descendre ».

Deux entrées sont toujours là :

* « Date du jour », calculée au moment où vous la posez ;
* « Fait à …, le … » : indiquez une fois votre ville dans le champ « Lieu », sous la liste.

Le contenu d'une mention n'est jamais écrit dans un journal ni dans un message de l'éditeur.

## Style retenu de l'outil « Texte »

Un nouveau texte reprend la police, la taille et la couleur du dernier texte validé, même après avoir fermé
l'éditeur. Quand ce texte mélangeait plusieurs styles, c'est le style de son premier mot qui est repris.
Pendant la séance, le gras, l'italique, le souligné, l'alignement et l'interligne suivent aussi ce premier
mot ; le barré et le surlignage ne se reportent pas.

« Réinitialiser le style », sous « Texte », revient à Helvetica 12, noir, et supprime `style_texte.json`.

## Poser une image

La commande « Image » de la tâche « Ajouter » pose une image PNG ou JPEG (un logo, un tampon, une photo) sans
passer par la fenêtre « Signature ». Choisissez le fichier, placez et redimensionnez le bloc, puis cliquez sur
« Valider ». Un fichier qui n'est pas une image, ou une image de plus de 20 Mo, est refusé avec un message.
Une image posée ainsi n'est jamais gardée comme signature.
