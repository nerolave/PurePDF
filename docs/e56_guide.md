# Options : l'apparence de l'Éditeur PDF

Depuis l'étape 59, la vue a une forme condensée, décrite dans `docs/e59_guide.md` : ce guide garde le sens de chaque réglage d'apparence, la forme a changé (pastilles, une seule rangée de fonds, plus de bouton « Réinitialiser l'apparence »).

Le bouton « Options », la roue crantée en bas de la colonne de droite, entre le bouton du thème et celui du panneau, ouvre la vue « Options » dans le panneau. Un second clic sur la roue, ou la touche Échap, la referme.

La section « Apparence » réunit quatre réglages, appliqués aussitôt, sans bouton « Appliquer » :

* **Thème** : clair ou sombre, le même réglage que le bouton soleil et lune.
* **Accent** : la couleur qui met en valeur l'outil actif, le bouton principal, l'onglet courant et le focus, dans les deux thèmes. Chaque accent a sa nuance pour le mode clair et sa nuance pour le mode sombre ; l'aperçu de chaque choix montre celle du thème en cours. Huit choix : Bleu électrique (par défaut), Cobalt, Glacier, Indigo, Rose, Orange, Rouge framboise, Ambre (la couleur des versions précédentes).
* **Fond du mode sombre** : le jeu de gris de l'interface en mode sombre. Quatre choix : Graphite (par défaut), Nuit bleutée, Noir profond, Ardoise.
* **Fond du mode clair** : le jeu de teintes de l'interface en mode clair. Cinq choix : Papier (par défaut, les teintes des versions précédentes), Gris neutre, Blanc pur, Brume bleutée, Lin.

Les deux fonds sont deux réglages séparés : changer celui d'un mode ne change pas celui de l'autre.

Le choix vaut pour tous les onglets ouverts et reste gardé au lancement suivant. « Réinitialiser l'apparence » revient au bleu électrique, sur graphite en mode sombre et sur papier en mode clair, sans changer de thème.

Les avertissements restent ambre quel que soit l'accent, et les couleurs posées sur la page du PDF ne changent pas.

Ces choix sont gardés dans le fichier `options.json`, à côté de `preferences.json`, dans le dossier des préférences de l'Éditeur PDF sur ce PC.
