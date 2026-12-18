#!/bin/bash
# Collect what the developer needs after a test on a Mac (step 37 of editeur-pdf), opened by a
# double click: the logs of the kit, the version of macOS, the processor, the filled test sheet
# and the crash reports of Python. Never a PDF: every file named *.pdf is left out, and nothing
# is read outside this folder but the crash reports of Python. The zip lands in this folder,
# shown in the Finder; nothing is sent anywhere.
set -u
# The system tools first (a test puts its stand-ins before them).
PATH="${EDITEUR_PDF_KIT_PATH:+$EDITEUR_PDF_KIT_PATH:}/usr/bin:/bin:/usr/sbin:/sbin"
export PATH

KIT="$(cd "$(dirname "$0")" && pwd)"
STAMP="$(date '+%Y-%m-%d_%H%M%S')"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/releve-editeurpdf.XXXXXX")" || exit 1
OUT="$WORK/Releve-PurePDF_$STAMP"
mkdir -p "$OUT/journaux" "$OUT/plantages"

{
    echo "Relevé du $(date '+%Y-%m-%d %H:%M:%S')"
    echo "Kit : $(cat "$KIT/support/version.txt" 2>/dev/null)"
    sw_vers 2>/dev/null
    echo "Processeur (uname -m) : $(uname -m)"
    echo "Rosetta : $(sysctl -in sysctl.proc_translated 2>/dev/null)"
    echo "Puce : $(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
    echo "Modèle : $(sysctl -n hw.model 2>/dev/null)"
    echo "Mémoire (octets) : $(sysctl -n hw.memsize 2>/dev/null)"
    echo "Installation : $(cat "$KIT/support/runtime/arm64/pret.txt" 2>/dev/null || echo 'non faite')"
    echo "Dossier du kit : $KIT"
} > "$OUT/systeme.txt"

if [ -d "$KIT/journaux" ]; then
    find "$KIT/journaux" -type f ! -iname '*.pdf' -exec cp {} "$OUT/journaux/" \;
fi
[ -f "$KIT/Fiche d'essai.txt" ] && cp "$KIT/Fiche d'essai.txt" "$OUT/"
# The crash reports of Python of the last three days (no PDF in them, only the program state).
find "$HOME/Library/Logs/DiagnosticReports" -maxdepth 1 -type f -iname '*python*' -mtime -3 \
    ! -iname '*.pdf' -exec cp {} "$OUT/plantages/" \; 2>/dev/null

ZIP="$KIT/Releve-PurePDF_$STAMP.zip"
ditto -c -k --keepParent "$OUT" "$ZIP"
rm -rf "$WORK"
echo "Relevé écrit : $ZIP"
echo "Envoyez ce fichier au développeur. Il ne contient aucun de vos PDF."
open -R "$ZIP" 2>/dev/null
