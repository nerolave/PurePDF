"""Self-signed code signing certificate of the editor and Authenticode signing (step 18).

Usage, with the Python of the project's ``.venv``::

    .venv\\Scripts\\python.exe packaging\\sign.py create
    .venv\\Scripts\\python.exe packaging\\sign.py export <file.cer>
    .venv\\Scripts\\python.exe packaging\\sign.py verify <file.exe>

The certificate (subject ``SUBJECT``, code signing only, RSA 3072, SHA-256, 20 years)
lives with its private key in ``Cert:\\CurrentUser\\My`` only: nothing is ever written
to ``Root`` nor ``TrustedPublisher``. ``build.py`` signs ``PurePDF_v<version>.exe`` with it
(``find_certificate``). Everything goes through PowerShell (``New-SelfSignedCertificate``,
``Set-AuthenticodeSignature``, ``Get-AuthenticodeSignature``): no Windows SDK tool, no time
stamp server, no network address. Paths and thumbprints reach PowerShell through
environment variables of the child process, never pasted into the script text.
See ``docs/installation.md``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SUBJECT = "CN=EditeurPDF personal code signing"
ENV_CERT = "EDITEUR_PDF_SIGN_CERT"
CODE_SIGNING = "1.3.6.1.5.5.7.3.3"
_TIMEOUT = 120
_PREFIX = "$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [Text.Encoding]::UTF8;\n"

# Every certificate of My whose subject or thumbprint is the one given.
_DESCRIBE = r"""
$now = Get-Date
$found = @(Get-ChildItem Cert:\CurrentUser\My | Where-Object {
    ($env:EPDF_SUBJECT -and $_.Subject -eq $env:EPDF_SUBJECT) -or
    ($env:EPDF_THUMBPRINT -and $_.Thumbprint -eq $env:EPDF_THUMBPRINT) } | ForEach-Object {
    [pscustomobject]@{
        thumbprint = $_.Thumbprint; subject = $_.Subject; has_key = $_.HasPrivateKey
        not_after = $_.NotAfter.ToUniversalTime().Ticks
        valid_now = ($_.NotBefore -le $now -and $_.NotAfter -ge $now)
        code_signing = [bool]($_.EnhancedKeyUsageList | Where-Object { $_.ObjectId -eq '1.3.6.1.5.5.7.3.3' })
    } })
ConvertTo-Json -Compress -InputObject $found
"""

# New-SelfSignedCertificate also leaves a copy in CurrentUser\CA: removed, the certificate stays in My only.
_CREATE = r"""
$c = New-SelfSignedCertificate -Type CodeSigningCert -Subject $env:EPDF_SUBJECT `
    -CertStoreLocation Cert:\CurrentUser\My -KeyAlgorithm RSA -KeyLength 3072 `
    -HashAlgorithm SHA256 -NotAfter (Get-Date).AddYears(20)
$copy = Join-Path Cert:\CurrentUser\CA $c.Thumbprint
if (Test-Path -LiteralPath $copy) { Remove-Item -LiteralPath $copy }
ConvertTo-Json -Compress -InputObject $c.Thumbprint
"""

_EXPORT = r"""
$c = Get-Item -LiteralPath (Join-Path Cert:\CurrentUser\My $env:EPDF_THUMBPRINT)
Export-Certificate -Type CERT -Cert $c -FilePath $env:EPDF_FILE | Out-Null
ConvertTo-Json -Compress -InputObject $env:EPDF_FILE
"""

_SIGN = r"""
$c = Get-Item -LiteralPath (Join-Path Cert:\CurrentUser\My $env:EPDF_THUMBPRINT)
$r = Set-AuthenticodeSignature -LiteralPath $env:EPDF_FILE -Certificate $c -HashAlgorithm SHA256
ConvertTo-Json -Compress -InputObject ([string]$r.Status)
"""

_VERIFY = r"""
$s = Get-AuthenticodeSignature -LiteralPath $env:EPDF_FILE
$chain = ''
if ($s.SignerCertificate) {
    $ch = New-Object Security.Cryptography.X509Certificates.X509Chain
    $ch.ChainPolicy.RevocationMode = 'NoCheck'
    [void]$ch.Build($s.SignerCertificate)
    $chain = (@($ch.ChainStatus | ForEach-Object { [string]$_.Status }) -join ',')
}
ConvertTo-Json -Compress -InputObject ([pscustomobject]@{
    status = [string]$s.Status; message = $s.StatusMessage; chain = $chain
    signer = $(if ($s.SignerCertificate) { $s.SignerCertificate.Thumbprint } else { $null })
    subject = $(if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { $null }) })
"""


class SigningError(Exception):
    pass


# Get-AuthenticodeSignature's StatusMessage is meant for PowerShell scripts (an unsigned exe is
# told it "cannot run this script" and sent to about_Execution_Policies): each status is said
# in French instead, the chain line of verify telling the details.
STATUS_TEXT = {
    "Valid": "la signature est valide",
    "NotSigned": "le fichier n'est pas signé",
    "UnknownError": "la signature n'est pas approuvée sur ce PC, la chaîne dit pourquoi",
    "NotTrusted": "le signataire n'est pas approuvé sur ce PC",
    "HashMismatch": "le fichier a changé depuis sa signature",
    "NotSupportedFileFormat": "ce type de fichier ne porte pas de signature",
    "Incompatible": "la signature est d'un format que ce PC ne relit pas",
}

# The text argparse adds (its gettext msgids, Python 3.12), said in French by _parse().
ARGPARSE_TEXT = {
    "usage: ": "utilisation : ",
    "%(heading)s:": "%(heading)s :",
    "positional arguments": "arguments",
    "options": "options",
    "show this help message and exit": "afficher cette aide",
    "%(prog)s: error: %(message)s\n": "%(prog)s : erreur : %(message)s\n",
    "argument %(argument_name)s: %(message)s": "argument %(argument_name)s : %(message)s",
    "the following arguments are required: %s": "argument manquant : %s",
    "invalid choice: %(value)r (choose from %(choices)s)":
        "choix inconnu : %(value)r (au choix : %(choices)s)",
    "unrecognized arguments: %s": "arguments en trop : %s",
    "expected one argument": "une valeur attendue",
    "ambiguous option: %(option)s could match %(matches)s":
        "option ambiguë : %(option)s peut désigner %(matches)s",
}


def _file(path: Path) -> str:
    """``path`` resolved; SigningError said plainly when it is not an existing file."""
    if not Path(path).is_file():
        raise SigningError(f"fichier {path} introuvable")
    return str(Path(path).resolve())


def _in_folder(path: Path) -> str:
    """``path`` resolved; SigningError said plainly when its folder does not exist."""
    if not Path(path).resolve().parent.is_dir():
        raise SigningError(f"dossier {Path(path).parent} introuvable")
    return str(Path(path).resolve())


def _ps(script: str, **values: str):
    """Run ``script`` in powershell.exe, ``values`` as EPDF_<NAME> variables; return its JSON.

    The script runs inside try/catch: a failure reaches Python as the message of its exception
    alone, never the error record of PowerShell (line of the script, underline, CategoryInfo).
    """
    env = {**os.environ, **{f"EPDF_{k.upper()}": v for k, v in values.items()}}
    guarded = (_PREFIX + "try {\n" + script
               + "\n} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }\n")
    try:
        done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                               guarded], capture_output=True, env=env, timeout=_TIMEOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise SigningError(f"PowerShell n'a pas répondu en {_TIMEOUT} s") from None
    out = done.stdout.decode("utf-8-sig", "replace").strip()
    if done.returncode != 0:
        err = done.stderr.decode("utf-8-sig", "replace").strip() or out
        raise SigningError(f"PowerShell a échoué : {' '.join(err.split()) or done.returncode}")
    return json.loads(out) if out else None


def thumbprint_of(value: str) -> str:
    """A thumbprint written by the human (spaces, lower case) in the form of the store."""
    clean = re.sub(r"\s", "", value).upper()
    if not re.fullmatch(r"[0-9A-F]{40}", clean):
        raise SigningError(f"« {value} » n'est pas une empreinte de certificat (40 chiffres hexadécimaux)")
    return clean


def describe(subject: str = "", thumbprint: str = "") -> list[dict]:
    return _ps(_DESCRIBE, subject=subject, thumbprint=thumbprint) or []


def _unusable(cert: dict) -> str:
    """Why ``cert`` cannot sign code, or ''."""
    if not cert["has_key"]:
        return "sa clé privée n'est pas dans ce magasin"
    if not cert["valid_now"]:
        return "il n'est pas valide aujourd'hui"
    if not cert["code_signing"]:
        return "il ne sert pas à signer du code"
    return ""


def _usable(subject: str) -> str | None:
    certs = [c for c in describe(subject=subject) if not _unusable(c)]
    return max(certs, key=lambda c: c["not_after"])["thumbprint"] if certs else None


def check(thumbprint: str) -> str:
    """``thumbprint`` if that certificate of My can sign code, else SigningError."""
    found = describe(thumbprint=thumbprint)
    if not found:
        raise SigningError(f"certificat {thumbprint} introuvable dans Cert:\\CurrentUser\\My")
    why = _unusable(found[0])
    if why:
        raise SigningError(f"le certificat {thumbprint} ne peut pas signer : {why}")
    return thumbprint


def find_certificate(subject: str = SUBJECT, environ=None) -> str | None:
    """The thumbprint to sign with: ``EDITEUR_PDF_SIGN_CERT``, else the most lasting usable
    certificate of ``subject``, else None. A given thumbprint that cannot sign is an error."""
    given = (os.environ if environ is None else environ).get(ENV_CERT, "").strip()
    if given:
        try:
            return check(thumbprint_of(given))
        except SigningError as exc:
            raise SigningError(f"{ENV_CERT} : {exc}") from None
    return _usable(subject)


def create(subject: str = SUBJECT) -> str:
    existing = _usable(subject)
    if existing:
        raise SigningError(f"un certificat valide existe déjà ({existing}) : aucun second n'est créé")
    return _ps(_CREATE, subject=subject)


def export(path: Path, thumbprint: str) -> Path:
    """Write the public part only (DER, no private key) of the certificate to ``path``."""
    _ps(_EXPORT, thumbprint=check(thumbprint), file=_in_folder(path))
    return Path(path)


def verify(exe: Path) -> dict:
    """The signature of ``exe`` read back: status, message, chain status, signer thumbprint and subject.

    ``message`` is the French text of the status (``STATUS_TEXT``), never PowerShell's.
    """
    found = _ps(_VERIFY, file=_file(exe))
    found["message"] = STATUS_TEXT.get(found["status"], f"statut {found['status']}")
    return found


def sign(exe: Path, thumbprint: str) -> dict:
    """Sign ``exe`` (SHA-256, no time stamp) and return the signature read back.

    SigningError unless the signature read back names ``thumbprint``.
    """
    file = _file(exe)
    check(thumbprint)
    status = _ps(_SIGN, thumbprint=thumbprint, file=file)
    found = verify(exe)
    if found["signer"] != thumbprint:
        raise SigningError(f"{Path(exe).name} n'a pas été signé (statut {status} : "
                           f"{found['message']})")
    return found


def _parse(argv: list[str] | None) -> argparse.Namespace:
    english = argparse._  # argparse's gettext, read when the parser is made and when it speaks
    argparse._ = lambda text: ARGPARSE_TEXT.get(text, text)
    try:
        parser = argparse.ArgumentParser(description="Certificat de signature de PurePDF.")
        parser.add_argument("--subject", default=SUBJECT, help=argparse.SUPPRESS)  # tests only
        commands = parser.add_subparsers(dest="command", metavar="commande", required=True,
                                         title="commandes")
        commands.add_parser("create", help="créer le certificat dans Cert:\\CurrentUser\\My")
        commands.add_parser("export", help="écrire sa partie publique (.cer)").add_argument(
            "file", metavar="fichier", help="fichier .cer à écrire")
        commands.add_parser("verify", help="relire la signature d'un exe").add_argument(
            "file", metavar="fichier", help="exe à relire")
        return parser.parse_args(argv)
    finally:
        argparse._ = english


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    try:
        if args.command == "create":
            print(f"certificat créé dans Cert:\\CurrentUser\\My, empreinte {create(args.subject)}")
        elif args.command == "export":
            thumbprint = find_certificate(args.subject)
            if thumbprint is None:
                raise SigningError("aucun certificat : lancez d'abord packaging\\sign.py create")
            print(f"partie publique de {thumbprint} écrite dans {export(Path(args.file), thumbprint)}")
        else:
            found = verify(Path(args.file))
            print(f"statut : {found['status']} ({found['message']})")
            if found["signer"]:
                print(f"signataire : {found['subject']} {found['signer']} ; chaîne : {found['chain'] or 'OK'}")
            else:
                print("aucun signataire : le fichier n'est pas signé, aucune chaîne n'a été relue")
    except SigningError as exc:
        print(f"échec : {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
