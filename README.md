<p align="center">
  <img src="assets/purepdf_banner_logo.png" alt="Logo PurePDF" width="140">
</p>

<h1 align="center">PurePDF</h1>

<p align="center">
  <strong>Lecteur et éditeur PDF pour Windows : gratuit, léger, sobre et sans publicité.</strong>
</p>

<p align="center">
  <a href="https://github.com/nerolave/PurePDF/releases/latest">
    <img src="https://img.shields.io/github/v/release/nerolave/PurePDF?label=T%C3%A9l%C3%A9charger&color=FF5500&style=for-the-badge" alt="Dernière version">
  </a>
</p>

---

## Pourquoi PurePDF ?
PurePDF est né d'un constat simple : la majorité des outils PDF modernes sont lourds, lents, remplis de publicités ou bloqués derrière des abonnements. **PurePDF** va à l'essentiel :

* **100 % sans publicité ni traçage** : aucune bannière, aucun pop-up, aucune télémétrie.
* **Ultra-léger et rapide** : démarrage quasi instantané et faible empreinte mémoire.
* **Lecture et édition réunies** : consultation fluide, annotations, signature, fusion, découpage et rotation de pages.
* **Interface sobre** : thème sombre reposant qui laisse toute la place au document.

## Téléchargement et installation (Windows)
1. Rendez-vous sur la page des **[dernières versions](https://github.com/nerolave/PurePDF/releases/latest)** (version actuelle : **1.55**, publiée le **28/12/2026**).
2. Téléchargez **`PurePDF-Setup_v1.55.exe`**.
3. *Note Windows SmartScreen* : le logiciel étant développé de manière indépendante sans certificat commercial payant, Windows peut afficher un avertissement au premier lancement. Cliquez sur **« Informations complémentaires »** puis **« Exécuter quand même »**.

Le mode d'emploi complet est dans [`docs/guide.md`](docs/guide.md).

## Signaler un bug ou proposer une amélioration
Utilisez l'onglet **[Issues](https://github.com/nerolave/PurePDF/issues)** de ce dépôt en précisant la version de PurePDF et de Windows utilisée. Ne joignez jamais un PDF confidentiel : tout ce qui est déposé ici est public.

## Soutenir PurePDF
PurePDF est gratuit et développé par un particulier. Si l'envie vous en prend, un don l'aide à continuer : il n'ouvre droit à aucun reçu fiscal et ne change rien au logiciel.

* [Ko-fi](https://ko-fi.com/nerolave)
* [Buy Me a Coffee](https://buymeacoffee.com/nerolave)
* [PayPal](https://paypal.me/nerolave)

## Code source
Ce dépôt contient le code source complet de la version 1.55. L'interface est en français ; le code et ses commentaires sont surtout en anglais.

| Dossier | Contenu |
| --- | --- |
| `app/engine/` | les opérations sur les PDF, sans interface |
| `app/routes/` | le serveur local, qui n'écoute que `127.0.0.1` |
| `app/static/` | la page affichée dans la fenêtre |
| `packaging/` | la construction de l'exécutable et de l'installeur |
| `tests/` | les tests automatiques |
| `docs/` | le guide et les notes de construction |

### Lancer PurePDF depuis le code
Il faut Windows et Python 3.12, puis, depuis la racine du dépôt :

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m app
```

La reconnaissance de texte des PDF scannés demande en plus un dossier `tessdata` à la racine, avec `fra.traineddata` et `eng.traineddata`, à prendre dans [tesseract-ocr/tessdata_best](https://github.com/tesseract-ocr/tessdata_best).

### Construire l'installeur
Il faut le dossier `tessdata` ci-dessus et [Inno Setup](https://jrsoftware.org/isinfo.php) 7, puis :

```powershell
.venv\Scripts\python.exe packaging\build.py
```

Les détails sont dans [`docs/installation.md`](docs/installation.md).

### Lancer les tests
```powershell
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m pytest tests
```

La suite entière dure environ deux heures et ouvre de vraies fenêtres. Les tests qui lisent des documents personnels de l'auteur, absents de ce dépôt, sont ignorés.

## Licence
Copyright (C) 2026 Nerolave

PurePDF est un logiciel libre : vous pouvez l'utiliser, l'étudier, le modifier et le redistribuer selon les termes de la **licence publique générale GNU Affero, version 3** (AGPL 3.0). Si vous distribuez PurePDF ou une version modifiée, vous devez fournir son code source sous la même licence. Le logiciel est fourni sans aucune garantie. Le texte complet est dans [`LICENSE.txt`](LICENSE.txt).

Cette licence remplace les conditions « freeware » publiées avec les versions 1.39 et 1.42, ainsi que la mention « usage personnel » encore affichée dans le volet « À Propos » de la 1.42.

PurePDF repose sur [PyMuPDF](https://github.com/pymupdf/PyMuPDF) et MuPDF, d'Artifex Software, sous licence AGPL 3.0. Les autres composants et leurs licences sont listés dans le fichier `LICENCES.txt` installé avec le logiciel.
