"""Licence file of the executable, read from the installed metadata of each embedded distribution.

``write(folder, names)`` is called by EditeurPDF.spec with the names of every
module, binary and data file PyInstaller put in the bundle; a distribution is
listed when one of its top level packages is among them. The text is French
(it is read by the user, next to PurePDF_v<version>.exe).
"""

from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

FILE_NAME = "LICENCES.txt"

HEADER = """PurePDF : licences des composants embarqués

Ce dossier contient PurePDF et les composants dont il a besoin pour
fonctionner sans Python installé. Chaque licence ci-dessous est lue dans les
métadonnées installées du composant au moment de la construction, sauf mention
contraire.

PurePDF est un logiciel libre, Copyright (C) 2026 Valérian L'HEUDE, sous
licence GNU AGPL 3.0, fourni sans aucune garantie. Le texte de la licence est
dans le fichier LICENSE.txt, à côté de celui-ci. Le code source de PurePDF est
sur https://github.com/nerolave/PurePDF.

PyMuPDF embarque MuPDF d'Artifex, sous licence GNU AGPL 3.0 ou sous licence
commerciale d'Artifex. Distribuer PurePDF, modifié ou non, demande donc d'en
fournir le code source sous la même licence.

Composants hors métadonnées Python :
  * Python 3 (interpréteur embarqué) : licence PSF-2.0.
  * Données de langue de Tesseract (tessdata, fra et eng) : licence Apache 2.0,
    projet tesseract-ocr/tessdata ; non lue dans des métadonnées.
  * Bibliothèques WebView2 de Microsoft fournies par pywebview : licence du SDK
    WebView2 de Microsoft ; non lue dans des métadonnées. Le moteur WebView2
    lui-même fait partie de Windows et n'est pas embarqué.

Composants Python embarqués (nom, version, licence) :
"""


def summary(dist: metadata.Distribution) -> str:
    """Licence of a distribution: License-Expression, else License, else its classifiers."""
    md = dist.metadata
    expression = (md.get("License-Expression") or "").strip()
    if expression:
        return expression
    text = (md.get("License") or "").strip()
    if text and text.upper() != "UNKNOWN":
        first = text.splitlines()[0].strip()
        return first if len(first) <= 200 else first[:200] + "…"
    classifiers = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or []
                   if c.startswith("License ::")]
    return ", ".join(classifiers) or "non déclarée dans les métadonnées"


def _top_name(name: str) -> str:
    first = re.split(r"[\\/.]", name.replace("\\", "/"), maxsplit=1)[0]
    return first


def embedded(names: list[str]) -> list[metadata.Distribution]:
    """Distributions whose top level packages appear among the bundled names."""
    tops = {_top_name(n) for n in names}
    owners = metadata.packages_distributions()
    found: dict[str, metadata.Distribution] = {}
    for top in tops:
        for dist_name in owners.get(top, []):
            dist = metadata.distribution(dist_name)
            found[dist.metadata["Name"].lower()] = dist
    return [found[k] for k in sorted(found)]


def write(folder: Path, names: list[str]) -> Path:
    lines = [HEADER]
    for dist in embedded(names):
        lines.append(f"  * {dist.metadata['Name']} {dist.version} : {summary(dist)}")
    path = Path(folder) / FILE_NAME
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
