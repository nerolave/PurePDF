# Construire l'installeur, signer l'exécutable et l'installer sur un autre PC

L'éditeur s'exporte vers un autre PC Windows par l'installeur `PurePDF-Setup_v<version>.exe`, qui s'installe hors ligne par double clic. Joignez-y toujours l'installation par Python, `PurePDF-Python_v<version>.zip`, pour un PC où le Contrôle intelligent des applications bloque l'exe, et selon le PC cible le fichier `.cer` du certificat ou le programme d'installation de WebView2 (partie « Exporter vers un autre PC »). L'exécutable de l'installeur peut être signé avec un certificat auto-signé de signature de code, créé une fois sur ce PC (parties sur le certificat, plus bas). Les commandes de ce PC (construire, signer, exporter) se lancent depuis la racine du dépôt, sur ce PC. Celles du PC cible (installer le certificat, vérifier la signature, retirer le certificat) se lancent sur le PC cible, sans dépôt : il suffit d'y avoir copié l'installeur et le fichier `.cer`.

L'exécutable et l'installeur portent la version dans leur nom, lue dans `app/__init__.py` au moment de la construction : pour la version 1.02, `PurePDF_v1.02.exe` dans le dossier `PurePDF` et `PurePDF-Setup_v1.02.exe` à côté. Dans la suite, `<version>` désigne ce numéro.

## Livrer une version : les trois constructions, puis l'archive

Une livraison (nouvelle valeur de `__version__` dans `app/__init__.py`) se fait en trois commandes, depuis la racine du dépôt :

```powershell
.venv\Scripts\python.exe packaging\build.py
.venv\Scripts\python.exe packaging\build_client.py
.venv\Scripts\python.exe packaging\archive_versions.py
```

La dernière range les trois livrables de la version dans `versions\` à la racine du dépôt, ignoré par git, un dossier par sorte. Les versions précédentes y restent :

| Dossier | Fichier | Ce que c'est |
| --- | --- | --- |
| `versions\executable\` | `PurePDF_v<version>.zip` | le dossier portable de l'exe (l'exe seul ne tourne pas sans son dossier `_internal`) |
| `versions\installeur\` | `PurePDF-Setup_v<version>.exe` | l'installeur Inno Setup |
| `versions\python\` | `PurePDF-Python_v<version>.zip` | l'installation par Python, pour un PC où le Contrôle intelligent est actif |

Chaque dossier tient un `SHA256SUMS.txt` des empreintes de toutes ses versions. Une version déjà archivée n'est jamais remplacée, sauf avec `--remplacer`. S'il manque un des trois livrables, rien n'est écrit et le message dit quelle construction lancer.

## Construire l'installeur

```powershell
.venv\Scripts\python.exe packaging\build.py
```

La construction dure environ une minute et demie (mesuré : 80 secondes sur ce PC, installeur compris). Dans l'ordre, elle construit le dossier `packaging\dist\PurePDF\` (PyInstaller, puis les langues de l'OCR dans `tessdata`), signe `PurePDF_v<version>.exe` quand le certificat existe, compile l'installeur par Inno Setup, puis seulement lance une fois l'exe pour vérifier que Windows le laisse démarrer. Elle écrit à côté du dossier, ignorés par git :

* `packaging\dist\PurePDF-Setup_v<version>.exe`, l'installeur, dont elle affiche le chemin et l'empreinte SHA-256 ;
* `packaging\dist\PurePDF-Setup-manifest.txt`, la liste des fichiers que l'installeur contient.

Avant de construire, elle retire de `packaging\dist` l'installeur d'une autre version, ou sans version (avant 1.02) ; le dossier `PurePDF` est remplacé en entier, son ancien exe avec lui. Elle finit par afficher les chemins des deux fichiers produits (lignes `final exe:` et `final installer:`).

Quand le Contrôle intelligent des applications bloque l'exe, comme sur ce PC jusqu'au 16 novembre 2026, la construction finit avec le code de sortie 3, mais l'installeur est produit quand même, et le message le dit avec son chemin. Le 17 novembre 2026, une construction non signée sur ce PC a fini avec le code 0 : Windows y a laissé démarrer l'exe, pour une raison non confirmée.

`SOURCE-FINGERPRINT.txt`, écrit dans le dossier après le contrôle de démarrage, n'est pas dans l'installeur : il ne sert qu'à dire, sur ce PC, de quel code vient le dossier.

Si la compilation de l'installeur échoue, la construction s'arrête et le dit (code de sortie 2) ; l'installeur d'une construction précédente n'est remplacé que par un installeur complet. L'option `--no-installer` construit le dossier seul, comme avant l'installeur. Quand la construction n'écrit pas d'installeur (`--no-installer`, ou Inno Setup absent, partie suivante), un `PurePDF-Setup_v<version>.exe` resté dans `packaging\dist` est celui d'un build précédent : la construction le dit, et la ligne `final installer:` le marque « build précédent ». Ne l'exportez pas comme celui du code actuel.

## Les icônes

Deux fichiers d'icône sont livrés : `app\EditeurPDF.ico`, celle de l'application (exécutable, raccourcis), et `app\EditeurPDF-document.ico`, celle d'un fichier PDF. Tous deux sortent de `packaging\make_icons.py`, qui dessine chaque taille de 16 à 40 pixels sur sa propre grille de pixels, parce qu'une image réduite y serait floue, et réduit l'image en haute définition à partir de 48 pixels. Il fait aussi l'icône de l'installeur, `packaging\marque\installeur.ico`. Après une retouche, relancez-le, puis construisez :

```powershell
.venv\Scripts\python.exe packaging\make_icons.py
```

Il récrit les trois fichiers `.ico`. Le logo de la page, le fond de la fenêtre de démarrage et les images de l'installeur sortent de `packaging\make_brand.py`. Un test échoue tant que les trois `.ico` ne sont pas ceux que `make_icons.py` dessine ; aucun ne compare les images de `make_brand.py` : relancez ce script après toute retouche de ses sources.

## Ce qu'il faut sur ce PC : Inno Setup 7

L'installeur se compile par Inno Setup 7, installé sur ce PC : son compilateur est `C:\Program Files\Inno Setup 7\ISCC.exe`. La construction le cherche dans cet ordre : la variable `EDITEUR_PDF_ISCC`, ce chemin, les dossiers d'installation d'Inno Setup 7 puis 6 (Program Files, Program Files (x86), `%LOCALAPPDATA%\Programs`), puis le PATH. Une variable `EDITEUR_PDF_ISCC` qui désigne un fichier absent arrête la construction avant tout travail.

S'il manque, la construction fait le dossier (et le signe), puis s'arrête avec le code de sortie 4 et dit où elle a cherché ; elle ne télécharge rien et n'écrit pas d'installeur. Installez alors Inno Setup 7 vous-même, ou désignez son `ISCC.exe` par la variable `EDITEUR_PDF_ISCC`, puis relancez la construction.

## Exporter vers un autre PC

Copiez `packaging\dist\PurePDF-Setup_v<version>.exe` sur une clé USB ou un partage réseau ; les parties qui suivent disent quand y joindre un autre fichier (WebView2, installation par Python, certificat). Sur le PC cible, lancez-le par double clic : il s'installe sans réseau, sans droit d'administrateur, pour l'utilisateur qui le lance, avec un assistant en français. Une nouvelle version installée de la même façon remplace l'ancienne : elle retire l'exe de l'ancienne version, et les deux raccourcis comme l'entrée « Ouvrir avec » désignent le nouvel exe.

L'installeur pose :

* l'application dans `%LOCALAPPDATA%\Programs\PurePDF`, langues de l'OCR comprises, si bien que la reconnaissance du texte marche sans réseau ;
* un raccourci « PurePDF » dans le menu Démarrer et sur le bureau de l'utilisateur ;
* l'entrée « Ouvrir avec » des fichiers `.pdf`, sous `HKCU\Software\Classes` seulement (`EditeurPDF.Document` et `.pdf\OpenWithProgids`). L'application par défaut des PDF ne change pas ; si vous choisissez vous-même PurePDF comme application par défaut, vos fichiers PDF prennent son icône de document, distincte de celle de l'application ;
* le désinstalleur, inscrit dans Paramètres, Applications installées, sous le nom « PurePDF ».

À la fin, une case propose de lancer l'application.

### Par-dessus l'ancien « Éditeur PDF »

Jusqu'à la version 1.41, le logiciel s'appelait « Éditeur PDF ». L'installeur de PurePDF le remplace : il reste un seul logiciel dans Applications installées, les raccourcis et l'exécutable de l'ancien nom sont retirés, et PurePDF garde le dossier de l'ancienne installation (`%LOCALAPPDATA%\Programs\EditeurPDF`), les réglages, les fichiers récents, la signature et l'ouverture des `.pdf`. Le dossier des préférences reste `%APPDATA%\EditeurPDF`.

Le désinstalleur (Applications installées, « PurePDF », Désinstaller) retire le dossier de l'application, les deux raccourcis, l'entrée « Ouvrir avec » et les modèles d'IA facultatifs (`%LOCALAPPDATA%\EditeurPDF\ia`, jusqu'à 1,4 Go), rien d'autre. Une mise à jour les garde. Il garde les préférences de l'utilisateur, `%APPDATA%\EditeurPDF\preferences.json`, écrites par l'application, et bien sûr les PDF.

### Pas sur le PC du lanceur Python

Sur ce PC, n'installez pas l'installeur si vous y gardez le lanceur Python posé par `packaging\installer.ps1` (`docs/guide.md`) : les deux écrivent la même clé `EditeurPDF.Document` de l'entrée « Ouvrir avec » et le même raccourci « PurePDF » du bureau. L'installeur remplace donc ceux du lanceur, et son désinstalleur efface la clé entière, si bien que le lanceur perd son entrée « Ouvrir avec ». Depuis le 17 novembre 2026, l'exe démarre sur ce PC : le risque est réel. N'en gardez qu'un. Si l'installeur y a déjà servi, désinstallez-le, puis relancez `packaging\installer.ps1` pour reposer le lanceur.

### Un dossier sans accent

La reconnaissance du texte des PDF scannés échoue quand le chemin du dossier de l'application contient un accent. L'installeur refuse donc un tel dossier, le dit et propose `C:\PurePDF` à la place (ou un autre dossier de votre choix, sans accent). Ce cas se présente d'emblée quand le nom de l'utilisateur Windows porte un accent, puisque le dossier proposé par défaut est sous son profil.

Le refus joue aussi en installation silencieuse (`/SILENT` ou `/VERYSILENT`), qui ne montre pas la page du dossier : l'installation s'arrête avant de copier le moindre fichier, et le message dit pourquoi. Relancez-la avec un dossier sans accent, par exemple `PurePDF-Setup_v<version>.exe /SILENT /DIR="C:\PurePDF"`.

### WebView2 sur le PC cible

L'application affiche sa fenêtre par le moteur Microsoft Edge WebView2, présent par défaut sur Windows 11. L'installeur ne l'embarque pas et ne le télécharge pas : il lit sa présence dans le registre et, s'il manque, le dit à la fin de l'installation, sans la bloquer. Pour vérifier sur le PC cible : Paramètres, Applications installées, chercher « Microsoft Edge WebView2 Runtime ».

S'il manque, sur un PC cible sans réseau : téléchargez sur un PC connecté le programme d'installation autonome de WebView2 Runtime, « Evergreen Standalone Installer » en x64, sur la page Microsoft Edge WebView2 du site de Microsoft (https://developer.microsoft.com/microsoft-edge/webview2/), puis copiez-le avec l'installeur sur le PC cible et lancez-le par double clic. Il s'installe sans réseau ; la fenêtre de PurePDF s'ouvre ensuite.

### Un installeur non signé

L'installeur n'est pas signé : seul `PurePDF_v<version>.exe` qu'il contient l'est, quand le certificat existe. Sur le PC cible, le Contrôle intelligent des applications ou SmartScreen peuvent l'avertir ou le bloquer. Passer outre est votre geste, sur le PC cible, s'il vous est proposé ; ni l'installeur ni la construction ne désactivent ni ne contournent jamais ces protections.

* SmartScreen avertit par la fenêtre bleue « Windows a protégé votre ordinateur » : cliquez sur « Informations complémentaires », puis sur le bouton « Exécuter quand même » qui apparaît. L'installation démarre ensuite normalement.
* Le Contrôle intelligent des applications bloque sans proposer de passer outre (message « Une partie de cette application a été bloquée » ou « Une stratégie de contrôle d'application a bloqué ce fichier ») : l'exe ne démarrera pas non plus sur ce PC, même installé. Utilisez alors l'installation par Python, `PurePDF-Python_v<version>.zip`, décrite à la fin de ce document, faite pour un tel PC.

Donnez ces deux consignes au destinataire avec l'installeur, et joignez-y `PurePDF-Python_v<version>.zip` (dossier `versions\python\`) : sans lui, un PC où le Contrôle intelligent bloque n'a pas d'issue.

## Signer : le certificat

L'exécutable se signe avec un certificat auto-signé de signature de code, créé une fois sur ce PC. Signé, il est reconnu sur le PC cible où vous avez installé la partie publique du certificat.

## Créer le certificat (une fois)

```powershell
.venv\Scripts\python.exe packaging\sign.py create
```

La commande crée le certificat (RSA 3072 bits, SHA-256, valable 20 ans, usage signature de code seul) et affiche son empreinte. Elle refuse d'en créer un second tant qu'un certificat valide existe.

Où vit la clé : avec sa clé privée, dans votre magasin personnel `Cert:\CurrentUser\My` (Gestionnaire de certificats, `certmgr.msc`, dossier Personnel). Elle n'est exportée nulle part par défaut : rien n'est écrit dans le dépôt, ni dans les magasins de confiance de ce PC.

## Construire signé

```powershell
.venv\Scripts\python.exe packaging\build.py
```

Quand le certificat existe, `build.py` le trouve seul et signe `PurePDF_v<version>.exe` juste après sa production, avant le contrôle de démarrage. Il affiche l'empreinte SHA-256 de l'exe non signé, le signataire, puis l'empreinte de l'exe signé. Sur ce PC, le Contrôle intelligent des applications bloque encore l'exe (code de sortie 3) : l'exe du dossier est pourtant signé.

* `--unsigned` construit sans signer, comme avant.
* `EDITEUR_PDF_SIGN_CERT` désigne un autre certificat de `Cert:\CurrentUser\My` par son empreinte. Une empreinte introuvable, ou d'un certificat sans clé privée, arrête le build.

Relire la signature d'un exe :

```powershell
.venv\Scripts\python.exe packaging\sign.py verify (Resolve-Path packaging\dist\PurePDF\PurePDF_v*.exe)
```

Sur ce PC, le statut relu est `UnknownError` avec la chaîne `UntrustedRoot` : la chaîne finit sur une racine que ce PC n'approuve pas, ce qui est attendu tant que le certificat n'y est pas installé.

## Exporter la partie publique

```powershell
.venv\Scripts\python.exe packaging\sign.py export C:\Users\Public\EditeurPDF.cer
```

Le fichier `.cer` ne porte que la partie publique, sans clé privée. Écrivez-le hors du dépôt (le `.gitignore` ignore de toute façon `*.cer`, `*.pfx`, `*.p12`, `*.crt`, `*.key` et `*.pvk`). Copiez-le sur le PC cible avec l'installeur `packaging\dist\PurePDF-Setup_v<version>.exe`.

## Installer le certificat sur le PC cible

Ce geste est le vôtre, sur le PC cible. Sur le PC cible, posez le fichier à `C:\Users\Public\EditeurPDF.cer`, ou remplacez ce chemin dans les commandes ci-dessous par celui où vous l'avez copié. Ouvrez PowerShell en administrateur, puis :

```powershell
Import-Certificate -FilePath C:\Users\Public\EditeurPDF.cer -CertStoreLocation Cert:\LocalMachine\TrustedPublisher
Import-Certificate -FilePath C:\Users\Public\EditeurPDF.cer -CertStoreLocation Cert:\LocalMachine\Root
```

Pourquoi les deux magasins :

* « Autorités de certification racines de confiance » (`Root`) : elle rend la chaîne du certificat valide. Sans elle, le statut est `UnknownError` avec la chaîne `UntrustedRoot`, observé sur ce PC ; avec elle, `Valid` est attendu sur le PC cible.
* « Éditeurs approuvés » (`TrustedPublisher`) : à notre connaissance, il fait de l'éditeur un éditeur approuvé pour la stratégie Authenticode de Windows, qui régit les scripts PowerShell signés, l'installation de pilotes, les macros Office et ClickOnce. L'effet de ces deux magasins sur un avertissement au lancement de l'exe est non confirmé sur ce poste.

Ce que cela permet : sur ce PC cible, tout code signé par cette clé est approuvé, quel qu'il soit (exe, DLL, scripts PowerShell, installeurs), et pour tous les comptes du PC. Gardez donc la clé pour vous seul. Relu sur un certificat d'essai créé comme celui de `sign.py create` : aucune extension « contraintes de base », et un usage de clé limité à la signature numérique, sans signature de certificats. Il ne devrait donc pas pouvoir émettre d'autres certificats que ce PC approuverait ; ce point est non confirmé sur ce poste.

Vérifier, sur le PC cible, dans le dossier choisi à l'installation. Pour le dossier proposé par défaut :

```powershell
Get-AuthenticodeSignature $env:LOCALAPPDATA\Programs\PurePDF\PurePDF_v*.exe
```

Si PurePDF a remplacé l'ancien « Éditeur PDF », il en a gardé le dossier :

```powershell
Get-AuthenticodeSignature $env:LOCALAPPDATA\Programs\EditeurPDF\PurePDF_v*.exe
```

Pour `C:\PurePDF`, proposé quand le nom de l'utilisateur porte un accent (partie « Un dossier sans accent ») :

```powershell
Get-AuthenticodeSignature C:\PurePDF\PurePDF_v*.exe
```

Pour un autre dossier, remplacez le début du chemin par le sien.

Le statut attendu est `Valid`.

Retirer le certificat du PC cible (PowerShell en administrateur). L'empreinte est celle qu'affichent `sign.py create` et `sign.py export` sur ce PC ; sur le PC cible, cette commande la relit dans le fichier `.cer` :

```powershell
(Get-PfxCertificate -FilePath C:\Users\Public\EditeurPDF.cer).Thumbprint
```

Puis, avec cette empreinte :

```powershell
Remove-Item Cert:\LocalMachine\TrustedPublisher\<empreinte>
Remove-Item Cert:\LocalMachine\Root\<empreinte>
```

## Garder la clé

La clé ne va jamais dans git. La sauvegarder est facultatif : un fichier `.pfx` protégé par mot de passe, écrit hors du dépôt, par exemple sur une clé USB.

```powershell
$mdp = Read-Host -AsSecureString "Mot de passe du .pfx"
Export-PfxCertificate -Cert Cert:\CurrentUser\My\<empreinte> -FilePath E:\EditeurPDF.pfx -Password $mdp
```

Sans cette sauvegarde, une clé perdue (PC réinstallé) oblige à créer un nouveau certificat et à le réinstaller sur chaque PC cible.

## Ce que la signature ne lève pas

Le Contrôle intelligent des applications n'approuve que les signatures de certificats émis par les autorités du programme de Microsoft : un certificat auto-signé ne le lève pas, même installé dans les deux magasins. Mesuré le 17 novembre 2026 sur ce PC, contrôle actif et certificat installé : `EditeurPDF_v1.02.exe`, dont la signature se relit `Valid`, est bloqué (erreur 4551). Pour un tel PC, il y a l'installation par Python, ci-dessous.

## Pour un PC où le Contrôle intelligent est actif : l'installation par Python

L'éditeur y tourne par un Python signé par la Python Software Foundation, que ce contrôle accepte. Mesuré le même jour, contrôle actif : l'installation, l'OCR, la conversion Word et la fenêtre marchent. Le contrôle bloque une vingtaine de modules annexes des paquets (tests de numpy, vidéo d'OpenCV, `_tgif.pyd` de PyMuPDF), dont l'éditeur ne se sert pas. Son verdict dépend de la réputation de chaque fichier chez Microsoft et a varié d'un essai à l'autre : le diagnostic de l'installation le vérifie sur chaque PC.

Construire la trousse, depuis la racine du dépôt (la première fois, elle télécharge Python sur NuGet et les paquets sur PyPI) :

```powershell
.venv\Scripts\python.exe packaging\build_client.py
```

Elle écrit `packaging\dist\PurePDF-Python_v<version>\` et son archive `PurePDF-Python_v<version>.zip` (environ 180 Mo) :

| Contenu | Rôle |
| --- | --- |
| `python\` | Python 3.12.10 x64 du paquet NuGet officiel, pip compris, vérifié par son empreinte SHA-256 |
| `roues\`, `requirements.txt` | les paquets de l'éditeur aux versions figées de `requirements/`, installés sans Internet |
| `app\`, `tessdata\` | le code de l'éditeur et les langues de l'OCR |
| `installer.cmd`, `desinstaller.cmd`, `diagnostic.py`, `LISEZMOI.txt` | les scripts de `packaging\client\` |
| `LICENSE.txt` | la licence de PurePDF (GNU AGPL 3.0), copiée aussi dans le dossier installé |

Sur le PC cible, sans droit d'administrateur et sans Internet : décompresser l'archive, puis double cliquer sur `installer.cmd`. Il copie l'éditeur et son Python dans `%LOCALAPPDATA%\Programs\EditeurPDF-Python`, installe les paquets, lance le diagnostic (import des paquets, OCR, conversion Word), qui écrit `rapport-diagnostic.txt` dans ce dossier, puis pose le raccourci « PurePDF (Python) » sur le bureau et dans le menu Démarrer. Ce raccourci lance `python\pythonw.exe -E -s -m app` : `-E` et `-s` écartent les réglages Python propres au PC. Une nouvelle archive réinstalle par-dessus et garde les préférences (`%APPDATA%\EditeurPDF`). `desinstaller.cmd`, dans le dossier installé, retire le dossier et les deux raccourcis.
