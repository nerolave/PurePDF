# Copie de secours, « Enregistrer une copie », journal (étape 52)

## La copie de secours

Un document modifié et pas encore enregistré est copié toutes les 30 secondes au plus, tant qu'il change, dans le dossier `secours` du dossier des préférences (`%APPDATA%\EditeurPDF\secours`). La copie ne va jamais à côté du PDF. Si le dossier des préférences est sur un partage réseau, aucune copie n'est écrite.

La copie ne change rien au document : il reste « modifié », son historique d'annulation reste entier, et le fichier d'origine n'est pas touché. Un PDF protégé par mot de passe est copié chiffré comme son fichier, et le mot de passe n'est écrit nulle part. La copie ne garde ni l'historique d'annulation ni le texte en cours de saisie dans une case de « Texte ».

« Enregistrer », « Fermer le document » accepté et la fermeture normale de la fenêtre retirent la copie : après un usage sans incident, le dossier `secours` est vide.

Après un arrêt brutal (fenêtre tuée, panne de courant, « Fermer de force »), le lancement suivant propose chaque copie restée, avec le nom du document et l'heure de la copie :

* « Reprendre » ouvre la copie comme document modifié, rattaché au fichier d'origine : « Enregistrer » écrira dans ce fichier, et rien n'y est écrit avant. Un PDF protégé demande son mot de passe, comme à l'ouverture. La copie reprise devient aussitôt la copie de secours de cette fenêtre : un nouvel arrêt brutal juste après la propose encore. Une reprise refusée (mot de passe annulé, question des modifications non enregistrées refusée) laisse la copie en place.
* Avec plusieurs copies, la proposition reste ouverte après une reprise. « Reprendre » une autre copie alors que le document repris est modifié pose d'abord une question qui nomme ce document et la copie à reprendre, et dit que ses modifications seront perdues. « Annuler » garde le document ouvert et modifié ; « Fermer » rend alors la page pour l'enregistrer, et les autres copies sont proposées au lancement suivant.
* « Jeter » supprime la copie, après confirmation ; le document déjà repris n'est pas touché.
* « Fermer » laisse les copies pour le lancement suivant.

Chaque onglet a ses propres copies : un onglet ne voit pas la copie d'un autre onglet encore ouvert. Une copie illisible se propose comme « Copie illisible », avec « Jeter » seulement.

## Le menu « Enregistrer »

Depuis le 2026-12-10, la barre n'a plus qu'un bouton « Enregistrer », marqué d'une flèche vers le bas. Il ouvre un menu de deux choix : « Enregistrer » (Ctrl+S), qui écrit le document dans son fichier, et « Enregistrer sous… » (Ctrl+Maj+S), qui demande un autre emplacement. Les raccourcis restent directs, sans passer par le menu. Au clavier, Entrée ou Flèche bas ouvre le menu, les flèches passent d'un choix à l'autre, Échap le ferme. Le point bleu des modifications non enregistrées reste sur le bouton. Le bouton « Enregistrer une copie » a quitté la barre ce jour-là.

## Le nom proposé

Pour « Enregistrer sous », un document sans nom reçoit un nom fait de la date du jour et de son titre, par exemple `2026-11-29 Rapport annuel.pdf`. Un document est sans nom quand il n'a pas de fichier et porte le nom que l'application donne par défaut : la page vierge « Sans titre.pdf », un PDF déposé dans le navigateur sous le nom « document.pdf », une copie de secours reprise sans fichier d'origine. Le titre vient de la métadonnée du PDF, sinon de la première ligne de texte de ses trois premières pages ; il perd les caractères que Windows refuse dans un nom (`< > : " / \ | ? *` et les caractères de contrôle), il est coupé à 60 caractères au plus sur une fin de mot (un seul mot plus long est coupé à 60), puis perd ses points et espaces finaux. Un titre qui se réduit à un nom réservé de Windows (CON, PRN, AUX, NUL, COM1 à COM9, LPT1 à LPT9, même suivi d'une extension) ne compte pas. Sans titre lisible (page vierge vide, scan sans texte), le nom proposé est « Sans titre.pdf », sans date. Un document qui a déjà un nom de fichier garde le sien.

## Le journal

Une erreur inattendue (une réponse 500 du serveur, une opération ou un enregistrement qui échoue de façon imprévue) laisse une ligne datée dans `journal.txt` du dossier des préférences. Une ligne porte la date et l'heure, le type de l'erreur, l'action demandée et l'endroit du code. Elle ne porte jamais le contenu d'un PDF, la valeur d'un champ ni un mot de passe. Le journal pèse 1 Mo au plus : au-delà de 512 Ko, `journal.txt` devient `journal.1.txt` et un nouveau journal commence.

Dans « À Propos », section « Confidentialité » :

* « Ouvrir le journal » l'ouvre dans le Bloc-notes ; s'il n'existe pas encore, un journal vide est créé puis ouvert.
* « Effacer le journal » supprime ses deux fichiers, après confirmation.

## Les fichiers temporaires oubliés

Un enregistrement interrompu peut laisser à côté du PDF un fichier caché `.~xxxx.tmp`. À l'ouverture d'un PDF par son chemin et à chaque enregistrement réussi, ces fichiers du même dossier vieux de plus d'un jour sont retirés. Un fichier plus récent, d'un autre nom, tenu ouvert par un autre programme, un dossier ou un lien reste en place, et rien n'empêche l'ouverture ni l'enregistrement.

## Un PDF tronqué

Un PDF coupé avant sa fin est reconstruit à la lecture. À son ouverture, un avertissement s'affiche une fois : des pages peuvent manquer, et « Enregistrer » remplacerait l'original par la version reconstruite. Un PDF sain n'en montre aucun.
