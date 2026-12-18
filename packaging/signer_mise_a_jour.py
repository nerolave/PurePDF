"""Signing of ``latest.json`` for the update of PurePDF (step 77).

The application reads ``latest.json`` and ``latest.json.sig`` on GitHub and installs nothing
unless the signature is valid for the public key written in ``app/mise_a_jour.py``. Whoever took
the GitHub account could change ``latest.json`` and its SHA-256 together, never the signature:
the private key stays on the PC of the human, outside the repository.

Usage (Python of the project, from Git Bash or PowerShell):

* ``python packaging/signer_mise_a_jour.py cle``: makes the pair of keys (RSA 3072, PKCS#1
  v1.5, SHA-256), writes the private key to ``%APPDATA%\\PurePDF-signature\\cle_privee.json``,
  prints the public key to paste into ``PUBLIC_KEY`` of ``app/mise_a_jour.py``, and says where
  the private key is and how to keep a copy of it. An existing key is never replaced.
* ``python packaging/signer_mise_a_jour.py signer <latest.json>``: writes ``<latest.json>.sig``
  (the signature of the exact bytes of the file, in base64, one line), then checks it with the
  public key of the application.
* ``python packaging/signer_mise_a_jour.py publique``: prints the public key again.

``--dossier <folder>`` replaces the folder of the private key; a folder inside the repository,
``tmp/``, ``packaging/dist``, ``versions/`` or the folder of the executable is refused, so that the
key never reaches git, a build or a release. Nothing here prints the private key, nor writes it to
a log. Standard library only: no package to install.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY_BITS = 3072
EXPONENT = 65537
KEY_FILE = "cle_privee.json"
FOLDER_NAME = "PurePDF-signature"
# DigestInfo of SHA-256 (RFC 8017, section 9.2, note 1)
SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
_SMALL_PRIMES = [p for p in range(3, 2000, 2) if all(p % d for d in range(3, int(p ** 0.5) + 1, 2))]


class Refused(Exception):
    """A gesture refused, said to the human in French."""


# ---- RSA, standard library only ---------------------------------------------------------------

def _probably_prime(n: int, rounds: int = 48) -> bool:
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int) -> int:
    while True:
        candidate = secrets.randbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if math.gcd(candidate - 1, EXPONENT) == 1 and _probably_prime(candidate):
            return candidate


def make_key(bits: int = KEY_BITS) -> dict:
    """A new private key: ``{"n", "e", "d", "p", "q"}`` as integers (``n`` of exactly ``bits``)."""
    while True:
        p, q = _prime(bits // 2), _prime(bits - bits // 2)
        n = p * q
        if p == q or n.bit_length() != bits:
            continue
        phi = (p - 1) * (q - 1)
        if math.gcd(EXPONENT, phi) != 1:
            continue
        return {"n": n, "e": EXPONENT, "d": pow(EXPONENT, -1, phi), "p": p, "q": q}


def encoded(message: bytes, size: int) -> bytes:
    """EMSA-PKCS1-v1_5 of ``message`` (SHA-256) on ``size`` bytes."""
    digest = SHA256_PREFIX + hashlib.sha256(message).digest()
    return b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest


def sign(message: bytes, key: dict) -> bytes:
    """The signature RSASSA-PKCS1-v1_5 SHA-256 of ``message`` (as many bytes as the modulus)."""
    n, d = key["n"], key["d"]
    size = (n.bit_length() + 7) // 8
    m = int.from_bytes(encoded(message, size), "big")
    s = pow(m, d, n)
    if pow(s, key["e"], n) != m:   # a wrong key never gives a signature
        raise Refused("La clé privée est abîmée : la signature ne se vérifie pas.")
    return s.to_bytes(size, "big")


def public_text(key: dict) -> str:
    """The lines to paste into ``app/mise_a_jour.py``."""
    hexa = format(key["n"], "x")
    lines = [hexa[i:i + 64] for i in range(0, len(hexa), 64)]
    body = "\n".join(f'    "{line}"' for line in lines)
    return f'PUBLIC_KEY = (int(\n{body},\n    16), {key["e"]})'


# ---- where the private key lives -------------------------------------------------------------

def default_folder() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / FOLDER_NAME


def _inside(path: Path, folder: Path) -> bool:
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False


def _repositories(path: Path) -> list[Path]:
    """Every folder above ``path`` that holds a git repository (``.git``, a folder or a file)."""
    return [p for p in [path, *path.parents] if (p / ".git").exists()]


def check_folder(folder: Path) -> Path:
    """The folder of the private key, refused inside this repository, any git repository,
    ``tmp/``, ``packaging/dist``, ``versions/`` or the folder of the executable."""
    folder = Path(os.path.abspath(folder))
    # the path as typed and the path where the file really lands (junctions and links followed,
    # the existing part only for a folder not made yet), both judged against both forms of ROOT
    real = Path(os.path.realpath(folder))
    roots = {Path(os.path.abspath(ROOT)), Path(os.path.realpath(ROOT))}
    forbidden = [p for root in roots for p in (root, root / "tmp", root / "packaging" / "dist",
                                               root / "versions")]
    if getattr(sys, "frozen", False):
        exe = os.path.dirname(sys.executable)
        forbidden += [Path(os.path.abspath(exe)), Path(os.path.realpath(exe))]
    forbidden = [Path(os.path.normcase(str(p))) for p in forbidden]
    for seen in {Path(os.path.normcase(str(folder))), Path(os.path.normcase(str(real)))}:
        if any(_inside(seen, place) for place in forbidden):
            raise Refused(f"Le dossier « {folder} » est dans le dépôt ou dans un dossier livré : "
                          "la clé privée n'y va jamais. Choisissez un dossier hors du dépôt.")
    if _repositories(folder) or _repositories(real):
        raise Refused(f"Le dossier « {folder} » est dans un dépôt git : la clé privée n'y va jamais.")
    return folder


def key_path(folder: Path | None = None) -> Path:
    return check_folder(folder or default_folder()) / KEY_FILE


def read_key(folder: Path | None = None) -> dict:
    path = key_path(folder)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        key = {name: int(data[name], 16) for name in ("n", "e", "d", "p", "q")}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Refused(f"La clé privée n'a pas pu être lue dans « {path} » ({type(error).__name__}). "
                      "Restaurez-la depuis sa sauvegarde, ou créez une paire par « cle ».") from None
    if key["p"] * key["q"] != key["n"]:
        raise Refused(f"La clé privée de « {path} » est abîmée. Restaurez-la depuis sa sauvegarde.")
    return key


def write_key(key: dict, folder: Path | None = None) -> Path:
    path = key_path(folder)
    if path.exists():
        raise Refused(f"Une clé privée existe déjà dans « {path} » : elle n'est jamais remplacée, "
                      "sinon les versions déjà installées refuseraient toute mise à jour.")
    path.parent.mkdir(parents=True, exist_ok=True)
    check_folder(path.parent)   # judged again once made: a link may have appeared on the way
    text = json.dumps({name: format(key[name], "x") for name in ("n", "e", "d", "p", "q")})
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(text.encode("ascii"))
        handle.flush()
        os.fsync(handle.fileno())
    return path


SAVE_ADVICE = (
    "Copiez ce fichier maintenant hors de ce PC, sur une clé USB ou un disque "
    "externe que vous rangez à part (pas dans un dossier synchronisé avec le dépôt). Perdue, la clé "
    "ne se recrée pas : plus aucune mise à jour ne serait acceptée par les versions installées. "
    "Ne la mettez jamais dans le dépôt, dans tmp/, dans versions/ ni à côté de l'exécutable.")


# ---- commands ----------------------------------------------------------------------------------

def command_key(folder: Path | None, say=print) -> int:
    path = key_path(folder)
    if path.exists():
        raise Refused(f"Une clé privée existe déjà dans « {path} » : elle n'est jamais remplacée.")
    say("Création de la paire de clés RSA 3072, quelques secondes…")
    key = make_key()
    written = write_key(key, folder)
    say(f"Clé privée écrite dans : {written}")
    say(SAVE_ADVICE)
    say("Clé publique à coller dans app/mise_a_jour.py, à la place de PUBLIC_KEY :")
    say(public_text(key))
    return 0


def command_public(folder: Path | None, say=print) -> int:
    say(public_text(read_key(folder)))
    return 0


def command_sign(manifest: Path, folder: Path | None, say=print) -> int:
    key = read_key(folder)
    try:
        data = manifest.read_bytes()
    except OSError as error:
        raise Refused(f"« {manifest} » n'a pas pu être lu ({type(error).__name__}).") from None
    try:
        json.loads(data.decode("utf-8"))
    except ValueError:
        raise Refused(f"« {manifest} » n'est pas un JSON en UTF-8 : rien n'est signé.") from None
    signature = sign(data, key)
    sys.path.insert(0, str(ROOT))
    try:
        from app import mise_a_jour
    finally:
        sys.path.pop(0)
    target = manifest.with_name(manifest.name + ".sig")
    target.write_bytes(base64.b64encode(signature) + b"\n")
    if not mise_a_jour.signature_valid(data, target.read_bytes()):
        say(f"Signature écrite dans : {target}")
        raise Refused("Attention : cette signature ne correspond pas à la clé publique de "
                      "app/mise_a_jour.py. Les versions installées la refuseraient.")
    say(f"Signature écrite dans : {target}")
    say("Elle se vérifie avec la clé publique de app/mise_a_jour.py.")
    return 0


def main(argv: list[str] | None = None, say=print) -> int:
    parser = argparse.ArgumentParser(description="Signature de latest.json (mise à jour de PurePDF).")
    parser.add_argument("--dossier", type=Path, default=None,
                        help="dossier de la clé privée (par défaut %%APPDATA%%\\PurePDF-signature)")
    sub = parser.add_subparsers(dest="commande", required=True)
    sub.add_parser("cle", help="créer la paire de clés")
    sub.add_parser("publique", help="afficher la clé publique")
    signer = sub.add_parser("signer", help="signer un latest.json")
    signer.add_argument("manifeste", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.commande == "cle":
            return command_key(args.dossier, say)
        if args.commande == "publique":
            return command_public(args.dossier, say)
        return command_sign(args.manifeste, args.dossier, say)
    except Refused as refusal:
        say(f"Refusé : {refusal}")
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
