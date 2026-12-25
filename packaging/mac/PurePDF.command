#!/bin/bash
# PurePDF for macOS (step 37 of editeur-pdf), opened by a double click in the Finder.
#
# The first launch unpacks the portable Python of support/python and installs the wheels of
# support/wheels with pip --no-index --no-deps, into support/runtime/ of this folder: no network,
# no account, no administrator password. Every later launch starts the editor at once.
# Its output goes to the Terminal window and to journaux/editeur.log.
#
# The update asked in « À propos »: once the editor ended, lancer.py checks and unpacks the new kit
# into mise-a-jour/ of this folder; « poser » puts it in place and starts it in this same window. The
# version before stays in mise-a-jour/precedent until the new one has run: if it cannot be installed
# or stops at once, « revenir » puts the former one back. If it froze, or was stopped by the user,
# nothing says it is bad: the next start asks (mise-a-jour/essai: started once, never ended well).
# An exchange stopped in the middle (Mac cut, Terminal closed) is ended by the next start.
set -u
# The system tools first (a test puts its stand-ins before them).
PATH="${EDITEUR_PDF_KIT_PATH:+$EDITEUR_PDF_KIT_PATH:}/usr/bin:/bin:/usr/sbin:/sbin"
export PATH

KIT="$(cd "$(dirname "$0")" && pwd)"
SUPPORT="$KIT/support"
LOGS="$KIT/journaux"
MAJ="$KIT/mise-a-jour"
FINIE="$KIT/mise-a-jour.finie"
GARDES="$KIT/Fichiers gardés"
VERROU="$LOGS/.echange"
mkdir -p "$LOGS"
# After an update this same Terminal window goes on: its output already goes to the log.
if [ -z "${PUREPDF_SUITE:-}" ]; then
    exec > >(tee -a "$LOGS/editeur.log") 2>&1
fi
unset PUREPDF_SUITE

say() { printf '%s\n' "$*"; }

# One exchange of files at a time, for every launch of this kit: the file $VERROU holds the number of
# the launch that has it. 1: not obtained in a minute, or cannot be written: no exchange this time.
verrouiller() {
    local n=0
    [ -z "${SANS_VERROU:-}" ] && [ -w "$LOGS" ] || return 1
    { echo $$ > "$VERROU.place"; } 2>/dev/null || return 1   # the disk is full
    while [ "$n" -lt 300 ]; do
        (set -C; echo $$ > "$VERROU") 2>/dev/null && return 0
        [ "$(cat "$VERROU" 2>/dev/null)" = "$$" ] && return 0   # its own, that could not be erased
        n=$((n + 1))
        if perime "$VERROU" "$n"; then
            # Left by a launch that was stopped. One launch only takes it away, and looks again first:
            # another one may have taken it over since.
            if (set -C; echo $$ > "$VERROU.reprise") 2>/dev/null; then
                perime "$VERROU" "$n" && rm -f "$VERROU"
                rm -f "$VERROU.reprise"
                if perime "$VERROU" "$n"; then   # it cannot be erased: not tried again by this launch
                    SANS_VERROU=1
                    return 1
                fi
                continue
            fi
            perime "$VERROU.reprise" "$n" && rm -f "$VERROU.reprise"
        fi
        sleep 0.2
    done
    return 1
}
# Whether the lock $1 belongs to no launch any more, after $2 waits: its launch ended, it stays
# empty, or its number is now the one of another program.
perime() {
    local pid
    [ -e "$1" ] || return 1
    pid="$(cat "$1" 2>/dev/null)"
    if [ -z "$pid" ]; then
        [ "$2" -ge 10 ]
        return
    fi
    kill -0 "$pid" 2>/dev/null || return 0
    [ "$2" -ge 50 ] || return 1
    case "$(ps -ww -p "$pid" -o command= 2>/dev/null)" in *PurePDF.command*) return 1 ;; esac
    return 0
}
deverrouiller() { rm -f "$VERROU"; }

# ps may write the accents of a folder in its own way: with accents, any kit counts.
case "$(printf %s "$SUPPORT" | LC_ALL=C tr -d '\040-\176')" in
    "") VU="$SUPPORT" ;;
    *) VU="/support" ;;
esac
# Another window of this kit, or its installation: the files stay in place until it is closed.
autre_fenetre() {
    case "$(ps -axwwo command= 2>/dev/null)" in
        *"$VU/lancer.py"* | *"$VU/requirements.txt"* | *"$VU/python/cpython-"*) return 0 ;;
    esac
    return 1
}
# The engine of a window just closed ends its last writing by itself, in ten seconds at most.
moteur_fini() {
    local n=0
    while [ "$n" -lt 15 ]; do
        case "$(ps -axwwo command= 2>/dev/null)" in *"$VU --serve "*) ;; *) return 0 ;; esac
        sleep 1
        n=$((n + 1))
    done
    return 1
}

# Whether the version $1 comes after $2 (1.48.2 after 1.48).
plus_recente() {
    local IFS=. i x y a b
    a=($1)
    b=($2)
    for i in 0 1 2 3; do
        x="${a[$i]:-0}"
        y="${b[$i]:-0}"
        case "$x$y" in *[!0-9]*) return 0 ;; esac
        [ "$x" -gt "$y" ] && return 0
        [ "$x" -lt "$y" ] && return 1
    done
    return 1
}

# The files of the folder $1 that are not support: to the kit, the ones they replace kept in $2.
# Each one is replaced in one move: at any stop, the kit has its PurePDF.command.
racine() {
    local f nom
    for f in "$1"/*; do
        [ -f "$f" ] || continue
        nom="${f##*/}"
        [ -d "$KIT/$nom" ] && continue
        # the sheet filled by the user is never replaced
        [ "$nom" = "Fiche d'essai.txt" ] && [ -f "$KIT/$nom" ] && continue
        if [ -f "$KIT/$nom" ] && [ ! -e "$2/$nom" ]; then
            ln "$KIT/$nom" "$2/$nom" 2>/dev/null \
                || { cp -p "$KIT/$nom" "$2/$nom.part" && mv -f "$2/$nom.part" "$2/$nom"; } \
                || { say "« $nom » n'a pas pu être remplacé."; continue; }
        fi
        mv -f "$f" "$KIT/$nom" || say "« $nom » n'a pas pu être remplacé."
    done
}

# What the folder $1 still holds was put there by the user: to « Fichiers gardés » of the kit.
garder() {
    [ -d "$1" ] || return 0
    (cd "$1" && find . \( -path ./runtime -o -name __pycache__ \) -prune \
        -o ! -type d ! -name .DS_Store ! -path ./fichiers.txt -print0) | while IFS= read -r -d '' f; do
        nom="${f##*/}"
        cible="$GARDES/$nom"
        n=1
        while [ -e "$cible" ] || [ -L "$cible" ]; do
            n=$((n + 1))
            cible="$GARDES/$n $nom"
        done
        mkdir -p "$GARDES" && mv "$1/$f" "$cible" || exit 1
        say "« $nom » ne vient pas de PurePDF : il est gardé dans « Fichiers gardés »."
    done
}

# A version that goes: the files of its kit (support/fichiers.txt) are erased, the others are kept.
# $1: its support, $2: its files of the root.
trier() {
    local nom liste=()
    [ -f "$1/fichiers.txt" ] || return 0
    while IFS= read -r nom; do
        case "$nom" in
            support/fichiers.txt | "") ;;
            support/*) liste+=("$1/${nom#support/}") ;;
            *) liste+=("$2/$nom") ;;
        esac
    done < "$1/fichiers.txt"
    [ "${#liste[@]}" -eq 0 ] || rm -f "${liste[@]}"
    garder "$1" && garder "$2"
}

# The version kept in mise-a-jour goes. First under another name, in one move: at any stop, a
# version half erased is never taken for one to put back.
jeter() {
    vider || return 1
    [ ! -d "$MAJ" ] || mv "$MAJ" "$FINIE" || return 1
    vider
}
vider() {
    [ -d "$FINIE" ] || return 0
    trier "$FINIE/precedent" "$FINIE/precedent-racine" && trier "$FINIE/refuse" "$FINIE/refuse-racine" \
        && rm -rf "$FINIE"
}

# mise-a-jour/en-cours: the exchange that began, « poser » or « revenir ». Every step of « avancer »
# and « reculer » looks at what is already done: after a stop, the next start takes them up again.
marquer() { printf '%s\n' "$1" > "$MAJ/en-cours.part" && mv -f "$MAJ/en-cours.part" "$MAJ/en-cours"; }
abandonner() { rm -f "$MAJ/en-cours"; return 1; }

avancer() {
    if [ -d "$MAJ/nouveau/support" ]; then
        if [ -d "$SUPPORT" ] && [ ! -e "$MAJ/precedent" ]; then
            mv "$SUPPORT" "$MAJ/precedent" || { abandonner; return 1; }
        fi
        [ ! -e "$SUPPORT" ] || { abandonner; return 1; }
        if ! mv "$MAJ/nouveau/support" "$SUPPORT"; then
            mv "$MAJ/precedent" "$SUPPORT"
            abandonner
            return 1
        fi
    fi
    # The same Python and the same packages: the ones already installed serve again.
    if [ -d "$MAJ/precedent/runtime" ] && [ ! -e "$SUPPORT/runtime" ] \
        && cmp -s "$SUPPORT/requirements.txt" "$MAJ/precedent/requirements.txt" \
        && [ "$(ls "$SUPPORT/python")" = "$(ls "$MAJ/precedent/python")" ]; then
        touch "$MAJ/runtime-repris" && mv "$MAJ/precedent/runtime" "$SUPPORT/runtime"
    fi
    [ -f "$MAJ/runtime-repris" ] && rm -rf "$SUPPORT"/runtime/*/pycache
    racine "$MAJ/nouveau" "$MAJ/precedent-racine"
    rm -rf "$MAJ/nouveau"
    rm -f "$MAJ/pret"
    rm -f "$MAJ/en-cours"
}

# The files of the root that only the refused version has go with it.
retirer() {
    local nom
    [ -f "$MAJ/refuse/fichiers.txt" ] && [ -f "$SUPPORT/fichiers.txt" ] || return 0
    while IFS= read -r nom; do
        case "$nom" in support/* | "" | "Fiche d'essai.txt") continue ;; esac
        [ -f "$KIT/$nom" ] && [ ! -e "$MAJ/precedent-racine/$nom" ] && [ ! -e "$MAJ/refuse-racine/$nom" ] || continue
        grep -Fxq -- "$nom" "$SUPPORT/fichiers.txt" || mv "$KIT/$nom" "$MAJ/refuse-racine/$nom"
    done < "$MAJ/refuse/fichiers.txt"
}

reculer() {
    if [ -d "$MAJ/precedent" ]; then
        if [ -d "$SUPPORT" ] && [ ! -e "$MAJ/refuse" ]; then
            mv "$SUPPORT" "$MAJ/refuse" || { abandonner; return 1; }
        fi
        [ ! -e "$SUPPORT" ] || { abandonner; return 1; }
        if ! mv "$MAJ/precedent" "$SUPPORT"; then
            mv "$MAJ/refuse" "$SUPPORT"
            abandonner
            return 1
        fi
    fi
    if [ -f "$MAJ/runtime-repris" ] && [ ! -e "$SUPPORT/runtime" ] && [ -d "$MAJ/refuse/runtime" ]; then
        mv "$MAJ/refuse/runtime" "$SUPPORT/runtime"
    fi
    retirer
    racine "$MAJ/precedent-racine" "$MAJ/refuse-racine"
    rm -f "$MAJ/en-cours"
    jeter   # stopped here, « terminer » sees mise-a-jour/refuse
    return 0
}

# What a stop left in the middle is ended; 0 when the version in place may have changed.
terminer() {
    local fait=1 quoi
    [ -e "$FINIE" ] || [ -f "$MAJ/en-cours" ] || [ -d "$MAJ/refuse" ] || [ ! -d "$SUPPORT" ] || return 1
    verrouiller || return 1
    vider
    quoi="$(cat "$MAJ/en-cours" 2>/dev/null)"
    if [ -f "$MAJ/en-cours" ] && [ -z "$quoi" ]; then   # its word was lost with the power
        quoi=poser
        [ -d "$MAJ/refuse-racine" ] && quoi=revenir
    fi
    case "$quoi" in
        poser) avancer && fait=0 ;;
        revenir) reculer && fait=0 ;;
        *)
            [ ! -d "$SUPPORT" ] && [ -d "$MAJ/precedent" ] && mv "$MAJ/precedent" "$SUPPORT"
            [ -d "$MAJ/refuse" ] && [ ! -d "$MAJ/precedent" ] && [ -f "$SUPPORT/lancer.py" ] && jeter
            ;;
    esac
    [ -f "$MAJ/en-cours" ] && fait=1   # it cannot be ended: never again and again
    deverrouiller
    return $fait
}

# Puts the kit unpacked in mise-a-jour/ in place; 0 when it is done.
poser() {
    local version fait=1
    [ -f "$MAJ/pret" ] && [ -d "$MAJ/nouveau/support" ] && [ -f "$SUPPORT/lancer.py" ] || return 1
    if autre_fenetre || ! moteur_fini; then
        say "La mise à jour sera installée quand toutes les fenêtres de PurePDF seront fermées."
        return 1
    fi
    verrouiller || return 1
    if [ -f "$MAJ/pret" ] && [ ! -f "$MAJ/en-cours" ] && ! autre_fenetre; then
        version="$(cat "$MAJ/pret")"
        if plus_recente "$version" "$(cat "$SUPPORT/version.txt" 2>/dev/null)"; then
            say ""
            say "Installation de PurePDF ${version}…"
            trier "$MAJ/precedent" "$MAJ/precedent-racine" \
                && rm -rf "$MAJ/precedent" "$MAJ/precedent-racine" \
                && mkdir -p "$MAJ/precedent-racine" && marquer poser && avancer && fait=0
        else
            say "La mise à jour $version n'est pas plus récente que la version en place : elle est ignorée."
            rm -f "$MAJ/pret"
            rm -rf "$MAJ/nouveau"
        fi
    fi
    deverrouiller
    return $fait
}

# Puts the version before back; 0 when there was one, and no other window. $1: what is said.
revenir() {
    local fait=1
    [ -d "$MAJ/precedent" ] && ! autre_fenetre || return 1
    moteur_fini
    verrouiller || return 1
    if [ -d "$MAJ/precedent" ] && [ ! -f "$MAJ/en-cours" ] && ! autre_fenetre; then
        rm -rf "$MAJ/refuse" "$MAJ/refuse-racine"
        mkdir -p "$MAJ/refuse-racine" && marquer revenir && reculer && fait=0
    fi
    deverrouiller
    [ "$fait" -eq 0 ] || return 1
    say ""
    if [ $# -gt 0 ]; then
        say "$1"
    else
        say "La mise à jour n'a pas démarré : la version précédente est remise en place."
        # behind the editor, which starts again without waiting for the answer
        osascript -e "display alert \"PurePDF\" message \"La mise à jour n'a pas démarré : la version précédente est remise en place.\"" >/dev/null 2>&1 &
    fi
    return 0
}

# After a new version that did not end well: prints « Revenir » when the user wants the former one.
demander() {
    osascript -e "button returned of (display dialog \"La nouvelle version de PurePDF ne s'est pas fermée normalement la dernière fois. Voulez-vous revenir à la version précédente ?\" with title \"PurePDF\" buttons {\"Revenir\", \"Garder la nouvelle\"} default button 2)" 2>/dev/null
}

relancer() {
    export PUREPDF_SUITE=1
    exec /bin/bash "$KIT/PurePDF.command" ${1+"$@"}
}

stop() {
    say ""
    say "$1"
    revenir && relancer
    osascript -e "display alert \"PurePDF\" message \"$1\"" >/dev/null 2>&1
    exit 1
}

terminer && relancer ${1+"$@"}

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

# An update unpacked while another window was open, or before a stop of the Mac.
poser && relancer ${1+"$@"}
terminer && relancer ${1+"$@"}   # the exchange of another launch, stopped meanwhile

# Nothing is made in the place of a version that is away: it would be taken for that version.
if [ ! -f "$SUPPORT/lancer.py" ]; then
    if [ -d "$MAJ/precedent" ]; then
        stop "La mise à jour n'a pas pu être terminée. Fermez les autres fenêtres de PurePDF, puis ouvrez à nouveau PurePDF.command."
    fi
    stop "Le kit est incomplet : support/lancer.py manque. Décompressez à nouveau le fichier zip."
fi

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
if [ -d "$MAJ/precedent" ]; then
    if [ -f "$MAJ/essai" ] && ! autre_fenetre; then
        CHOIX="$(demander)"
        if [ "$CHOIX" = "Revenir" ]; then
            revenir "La version précédente est remise en place, à votre demande." && relancer ${1+"$@"}
        fi
    fi
    touch "$MAJ/essai"
fi
DEBUT=$SECONDS
"$PY" -s "$SUPPORT/lancer.py" ${1+"$@"}
CODE=$?
if [ "$CODE" -ne 0 ] && [ -d "$MAJ/precedent" ] && [ $((SECONDS - DEBUT)) -lt 60 ]; then
    case "$CODE" in
        129 | 130 | 137 | 143) ;;   # stopped from outside (« Forcer à quitter », Ctrl+C): no failure
        *) revenir && relancer ${1+"$@"} ;;
    esac
fi
if [ "$CODE" -eq 0 ]; then
    # the new version ran, and ended well: the former one goes
    if [ -d "$MAJ/precedent" ] && [ -f "$MAJ/essai" ] && verrouiller; then
        jeter
        deverrouiller
    fi
    "$PY" -s "$SUPPORT/lancer.py" --poser-mise-a-jour
    poser && relancer
fi
if [ "$CODE" -ne 0 ]; then
    MESSAGE="L'éditeur s'est arrêté sur une erreur (code $CODE). Double-cliquez sur « Relevé pour le développeur.command » et envoyez le relevé au développeur."
    say ""
    say "$MESSAGE"
    osascript -e "display alert \"PurePDF\" message \"$MESSAGE\"" >/dev/null 2>&1
fi
say "=== $(date '+%Y-%m-%d %H:%M:%S') fin (code $CODE)"
exit $CODE
