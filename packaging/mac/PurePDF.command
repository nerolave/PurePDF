#!/bin/bash
# PurePDF for macOS (step 37 of editeur-pdf), opened by a double click in the Finder.
#
# The first launch unpacks the portable Python of support/python and installs the wheels of
# support/wheels with pip --no-index --no-deps, into support/runtime/ of this folder: no network,
# no account, no administrator password. Every later launch starts the editor at once.
# Its output goes to the Terminal window and to journaux/editeur.log.
set -u
# The system tools first (a test puts its stand-ins before them).
PATH="${EDITEUR_PDF_KIT_PATH:+$EDITEUR_PDF_KIT_PATH:}/usr/bin:/bin:/usr/sbin:/sbin"
export PATH

KIT="$(cd "$(dirname "$0")" && pwd)"
SUPPORT="$KIT/support"
LOGS="$KIT/journaux"
mkdir -p "$LOGS"
exec > >(tee -a "$LOGS/editeur.log") 2>&1

say() { printf '%s\n' "$*"; }
stop() {
    say ""
    say "$1"
    osascript -e "display alert \"PurePDF\" message \"$1\"" >/dev/null 2>&1
    exit 1
}

say "=== $(date '+%Y-%m-%d %H:%M:%S') PurePDF $(cat "$SUPPORT/version.txt" 2>/dev/null)"
say "macOS $(sw_vers -productVersion 2>/dev/null), processeur $(uname -m)"

ARCH="$(uname -m)"
# A Terminal running under Rosetta says x86_64 on an Apple processor.
if [ "$ARCH" = "x86_64" ] && [ "$(sysctl -in sysctl.proc_translated 2>/dev/null)" = "1" ]; then
    ARCH="arm64"
fi
if [ "$ARCH" != "arm64" ]; then
    stop "Ce Mac a un processeur Intel. Cette version de PurePDF demande un Mac à processeur Apple (M1 ou plus récent)."
fi
MAJOR="$(sw_vers -productVersion 2>/dev/null | cut -d. -f1)"
if [ -n "$MAJOR" ] && [ "$MAJOR" -lt 13 ] 2>/dev/null; then
    stop "Ce Mac a macOS $(sw_vers -productVersion). PurePDF demande macOS 13 (Ventura) ou plus récent."
fi

# The files of this folder came from the Internet: macOS marks them, and would ask again for
# each program of the kit. This folder is the user's own: the mark is removed from it only.
xattr -dr com.apple.quarantine "$KIT" 2>/dev/null || true

RUNTIME="$SUPPORT/runtime/$ARCH"
PY="$RUNTIME/python/bin/python3"
export PYTHONNOUSERSITE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1
export PYTHONPYCACHEPREFIX="$RUNTIME/pycache"

if [ ! -f "$RUNTIME/pret.txt" ]; then
    say ""
    say "Premier lancement : installation dans ce dossier, une à deux minutes. Rien ne sort du dossier."
    rm -rf "$RUNTIME"
    mkdir -p "$RUNTIME" || stop "Impossible d'écrire dans le dossier $KIT."
    ARCHIVE="$(ls "$SUPPORT"/python/cpython-*-aarch64-apple-darwin-install_only.tar.gz 2>/dev/null | head -n 1)"
    [ -n "$ARCHIVE" ] || stop "Le kit est incomplet : support/python est vide. Décompressez à nouveau le fichier zip."
    tar -xzf "$ARCHIVE" -C "$RUNTIME" || stop "Python n'a pas pu être décompressé (voir journaux/editeur.log)."
    # Into the Python of the kit itself (its own copy, in this folder): the window and its child
    # find the packages without PYTHONPATH, which a ":" in the name of a folder would cut (B20).
    "$PY" -s -m pip install --no-index --no-deps --find-links "$SUPPORT/wheels" \
        -r "$SUPPORT/requirements.txt" \
        || stop "L'installation des paquets a échoué (voir journaux/editeur.log)."
    date '+%Y-%m-%d %H:%M:%S' > "$RUNTIME/pret.txt"
    say "Installation terminée."
fi

# The window finds the editor by lancer.py, and its child by the folder the window gives it.
unset PYTHONPATH
say "Démarrage de l'éditeur. Laissez cette fenêtre de Terminal ouverte ; fermez-la après l'éditeur."
# ${1+"$@"}: the bash 3.2 of macOS calls "$@" unbound under set -u when there is no argument.
"$PY" -s "$SUPPORT/lancer.py" ${1+"$@"}
CODE=$?
if [ "$CODE" -ne 0 ]; then
    MESSAGE="L'éditeur s'est arrêté sur une erreur (code $CODE). Double-cliquez sur « Relevé pour le développeur.command » et envoyez le relevé au développeur."
    say ""
    say "$MESSAGE"
    osascript -e "display alert \"PurePDF\" message \"$MESSAGE\"" >/dev/null 2>&1
fi
say "=== $(date '+%Y-%m-%d %H:%M:%S') fin (code $CODE)"
exit $CODE
