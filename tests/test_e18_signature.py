"""Step 18: the self-signed code signing certificate and the signed EditeurPDF.exe.

Every certificate made here has a random subject ``CN=EditeurPDF-Essai-<hex>``, never
the subject of ``packaging/sign.py``, and is removed at the end from
``Cert:\\CurrentUser\\My`` and from ``Cert:\\CurrentUser\\CA`` (where
New-SelfSignedCertificate leaves a copy). The signed file is a copy of the PyInstaller
boot loader ``runw.exe`` (the binary that becomes EditeurPDF.exe), never the full build.
The signature is read back here by ``Get-AuthenticodeSignature`` run apart from sign.py.
Nothing here touches Root, TrustedPublisher nor Smart App Control.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
DOC = ROOT / "docs" / "installation.md"
SHA256_OID = "2.16.840.1.101.3.4.2.1"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"e18_{name}", PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build")
sign = build.sign  # the module build.py signs with
RUNW = Path(importlib.util.find_spec("PyInstaller").origin).parent / "bootloader" / "Windows-64bit-intel" / "runw.exe"
_REAL_RUN = subprocess.run


def _ps(script: str, **values: str):
    """Independent PowerShell call: ``values`` as E18_<NAME> variables, JSON out."""
    env = {**os.environ, **{f"E18_{k.upper()}": v for k, v in values.items()}}
    done = _REAL_RUN(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                      "$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [Text.Encoding]::UTF8;\n"
                      + script], capture_output=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    out = done.stdout.decode("utf-8-sig").strip()
    return json.loads(out) if out else None


def _left(subject: str) -> list:
    """Certificates of ``subject`` in My and CA of the user, and in Root and TrustedPublisher of both."""
    return _ps(r"""
        $stores = 'CurrentUser\My','CurrentUser\CA','CurrentUser\Root','CurrentUser\TrustedPublisher',
                  'LocalMachine\Root','LocalMachine\TrustedPublisher'
        ConvertTo-Json -Compress -InputObject @($stores | ForEach-Object { $s = $_
            Get-ChildItem ('Cert:\' + $s) | Where-Object { $_.Subject -eq $env:E18_SUBJECT } |
            ForEach-Object { $s + '\' + $_.Thumbprint } })""", subject=subject)


@pytest.fixture
def subject():
    """A random test subject; every certificate of it is removed at the end from My and CA."""
    name = "CN=EditeurPDF-Essai-" + secrets.token_hex(6)
    assert name != sign.SUBJECT
    try:
        yield name
    finally:
        _ps(r"""
            Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -eq $env:E18_SUBJECT } |
                ForEach-Object { if ($_.HasPrivateKey) { Remove-Item -LiteralPath $_.PSPath -DeleteKey }
                                 else { Remove-Item -LiteralPath $_.PSPath } }
            Get-ChildItem Cert:\CurrentUser\CA | Where-Object { $_.Subject -eq $env:E18_SUBJECT } |
                ForEach-Object { Remove-Item -LiteralPath $_.PSPath }""", subject=name)
    assert _left(name) == []


@pytest.fixture
def cert(subject):
    return sign.create(subject)


def _new_cert(subject: str, years: int) -> str:
    """A second certificate of ``subject``, made apart from sign.py."""
    return _ps(r"""
        $c = New-SelfSignedCertificate -Type CodeSigningCert -Subject $env:E18_SUBJECT `
            -CertStoreLocation Cert:\CurrentUser\My -KeyAlgorithm RSA -KeyLength 3072 `
            -HashAlgorithm SHA256 -NotAfter (Get-Date).AddYears([int]$env:E18_YEARS)
        ConvertTo-Json -InputObject $c.Thumbprint""", subject=subject, years=str(years))


def _keyless(subject: str, folder: Path) -> str:
    """A certificate of ``subject`` in My whose private key is gone (30 years, the most lasting)."""
    thumbprint = _new_cert(subject, 30)
    _ps(r"""
        $p = Join-Path Cert:\CurrentUser\My $env:E18_T
        Export-Certificate -Type CERT -Cert (Get-Item -LiteralPath $p) -FilePath $env:E18_F | Out-Null
        Remove-Item -LiteralPath $p -DeleteKey
        Import-Certificate -FilePath $env:E18_F -CertStoreLocation Cert:\CurrentUser\My | Out-Null
        if ((Get-Item -LiteralPath $p).HasPrivateKey) { throw 'key still there' }""",
        t=thumbprint, f=str(folder / "keyless.cer"))
    return thumbprint


def _read_signature(exe: Path) -> dict:
    return _ps(r"""
        $s = Get-AuthenticodeSignature -LiteralPath $env:E18_F
        $chain = @()
        if ($s.SignerCertificate) {
            $ch = New-Object Security.Cryptography.X509Certificates.X509Chain
            $ch.ChainPolicy.RevocationMode = 'NoCheck'
            [void]$ch.Build($s.SignerCertificate)
            $chain = @($ch.ChainStatus | ForEach-Object { [string]$_.Status })
        }
        ConvertTo-Json -Compress -InputObject ([pscustomobject]@{ status = [string]$s.Status
            signer = $(if ($s.SignerCertificate) { $s.SignerCertificate.Thumbprint } else { '' })
            subject = $(if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { '' })
            stamped = [bool]$s.TimeStamperCertificate; chain = $chain })""", f=str(exe))


def _digest_algorithm(exe: Path, folder: Path) -> list:
    """Digest OIDs of the signers of the PKCS#7 blob in the PE security directory of ``exe``."""
    data = exe.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    optional = pe + 4 + 20
    assert struct.unpack_from("<H", data, optional)[0] == 0x20B  # PE32+
    offset, size = struct.unpack_from("<II", data, optional + 112 + 4 * 8)
    assert size > 8, "no security directory: the file is not signed"
    blob = folder / "signature.p7"
    blob.write_bytes(data[offset + 8: offset + size])
    return _ps(r"""
        Add-Type -AssemblyName System.Security
        $cms = New-Object Security.Cryptography.Pkcs.SignedCms
        $cms.Decode([IO.File]::ReadAllBytes($env:E18_F))
        ConvertTo-Json -Compress -InputObject @($cms.SignerInfos | ForEach-Object {
            $_.DigestAlgorithm.Value + '/' + $_.CounterSignerInfos.Count })""", f=str(blob))


def _exe(folder: Path) -> Path:
    exe = folder / "dossier d'essai é" / "EditeurPDF.exe"
    exe.parent.mkdir(parents=True)
    shutil.copyfile(RUNW, exe)
    return exe


# ---- point 1: create ---------------------------------------------------------------------

def test_create_makes_a_code_signing_certificate_in_my_only(subject, cert):
    assert sign.SUBJECT.isascii() and sign.SUBJECT.startswith("CN=") and "Essai" not in sign.SUBJECT
    found = _ps(r"""
        $c = Get-Item -LiteralPath (Join-Path Cert:\CurrentUser\My $env:E18_T)
        ConvertTo-Json -Compress -InputObject ([pscustomobject]@{ subject = $c.Subject; key = $c.HasPrivateKey
            eku = @($c.EnhancedKeyUsageList | ForEach-Object { $_.ObjectId })
            bits = [Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPublicKey($c).KeySize
            algorithm = $c.SignatureAlgorithm.FriendlyName
            days = ($c.NotAfter - (Get-Date)).TotalDays })""", t=cert)
    assert found["subject"] == subject and found["key"] is True
    assert found["eku"] == [sign.CODE_SIGNING]
    assert found["bits"] >= 3072 and found["algorithm"] == "sha256RSA"
    assert found["days"] >= 20 * 365 - 1
    # My only: no copy left in CA, nothing in Root nor TrustedPublisher (user and machine).
    assert _left(subject) == ["CurrentUser\\My\\" + cert]


def test_create_refuses_a_second_certificate_and_says_its_thumbprint(subject, cert, capsys):
    with pytest.raises(sign.SigningError, match=cert):
        sign.create(subject)
    assert sign.main(["--subject", subject, "create"]) == 2
    assert cert in capsys.readouterr().err
    assert _left(subject) == ["CurrentUser\\My\\" + cert]


def test_create_by_the_command_says_the_thumbprint(subject, capsys):
    assert sign.main(["--subject", subject, "create"]) == 0
    [made] = [p.rsplit("\\", 1)[1] for p in _left(subject)]
    assert f"empreinte {made}" in capsys.readouterr().out


def test_no_store_of_trust_nor_time_stamp_nor_network_in_the_code():
    for name in ("sign.py", "build.py"):
        text = (PACKAGING / name).read_text(encoding="utf-8")
        assert "TimestampServer" not in text and "signtool" not in text.lower(), name
    scripts = [sign._DESCRIBE, sign._CREATE, sign._EXPORT, sign._SIGN, sign._VERIFY, sign._PREFIX]
    for script in scripts:
        assert not re.search(r"Root|TrustedPublisher|LocalMachine|http|Import-Certificate", script), script
    assert not re.search(r"https?://", (PACKAGING / "sign.py").read_text(encoding="utf-8"))


# ---- point 2: export ---------------------------------------------------------------------

def test_export_writes_the_public_part_only(subject, cert, tmp_path, capsys):
    target = tmp_path / "public.cer"
    assert sign.main(["--subject", subject, "export", str(target)]) == 0
    assert cert in capsys.readouterr().out
    read = _ps(r"""
        $c = New-Object Security.Cryptography.X509Certificates.X509Certificate2 $env:E18_F
        ConvertTo-Json -Compress -InputObject ([pscustomobject]@{ t = $c.Thumbprint; key = $c.HasPrivateKey })""",
        f=str(target))
    assert read == {"t": cert, "key": False}
    assert target.read_bytes()[:1] == b"\x30"  # DER, not a PFX container
    assert sign.main(["--subject", "CN=EditeurPDF-Essai-absent-" + secrets.token_hex(4),
                      "export", str(tmp_path / "none.cer")]) == 2
    assert "sign.py create" in capsys.readouterr().err


# ---- point 3: finding the certificate -------------------------------------------------------

def test_find_takes_the_most_lasting_usable_one_and_the_variable_replaces_it(subject, tmp_path):
    assert sign.find_certificate(subject, environ={}) is None
    first = sign.create(subject)  # 20 years
    assert sign.find_certificate(subject, environ={}) == first
    longer = _new_cert(subject, 25)
    keyless = _keyless(subject, tmp_path)  # 30 years, but without its key
    assert sign.find_certificate(subject, environ={}) == longer
    spaced = " ".join(re.findall("..", first.lower()))
    assert sign.find_certificate(subject, environ={sign.ENV_CERT: spaced}) == first
    for given, said in ((keyless, "clé privée"), ("AB" * 20, "introuvable"), ("pas une empreinte", "empreinte")):
        with pytest.raises(sign.SigningError) as caught:
            sign.find_certificate(subject, environ={sign.ENV_CERT: given})
        assert sign.ENV_CERT in str(caught.value) and said in str(caught.value)


def test_build_stops_on_a_given_thumbprint_it_cannot_find(monkeypatch, capsys):
    called = []
    monkeypatch.setenv(sign.ENV_CERT, "AB" * 20)
    monkeypatch.setattr(build, "build", lambda dist, tessdata: called.append(dist))
    monkeypatch.setattr(build, "find_tessdata", lambda option, env: Path("."))
    assert build.main([]) == 2
    assert "introuvable" in capsys.readouterr().err and called == []


# ---- points 4, 5, 6: signing ---------------------------------------------------------------

def test_sign_makes_the_exe_signed_by_the_certificate_with_sha256(subject, cert, tmp_path, monkeypatch):
    exe = _exe(tmp_path)
    assert _read_signature(exe)["status"] == "NotSigned"
    calls = []

    def spy(cmd, **kwargs):
        calls.append((cmd, kwargs["env"]))
        return _REAL_RUN(cmd, **kwargs)

    monkeypatch.setattr(sign.subprocess, "run", spy)
    found = sign.sign(exe, cert)
    read = _read_signature(exe)
    assert read["signer"] == cert == found["signer"] and read["subject"] == subject
    # This PC does not trust the root: the status says so, and sign.py returns it.
    assert read["status"] == found["status"] == "UnknownError"
    assert "UntrustedRoot" in read["chain"] and "UntrustedRoot" in found["chain"]
    assert read["stamped"] is False
    assert _digest_algorithm(exe, tmp_path) == [SHA256_OID + "/0"]  # SHA-256, no time stamp
    # The path (quote, space, accent) and the thumbprint reach PowerShell by variables only.
    assert calls
    for cmd, env in calls:
        text = " ".join(cmd)
        assert str(exe) not in text and cert not in text and exe.parent.name not in text
    assert any(str(exe) in env.values() for _cmd, env in calls)
    assert any(cert in env.values() for _cmd, env in calls)


def test_sign_failures_are_errors_and_never_a_signed_file(subject, cert, tmp_path):
    text = tmp_path / "note.txt"
    text.write_text("pas un exe")
    with pytest.raises(sign.SigningError):
        sign.sign(text, cert)
    assert text.read_text() == "pas un exe"
    exe = _exe(tmp_path)
    keyless = _keyless(subject, tmp_path)
    with pytest.raises(sign.SigningError, match="clé privée"):
        sign.sign(exe, keyless)
    assert exe.read_bytes() == RUNW.read_bytes()
    assert _read_signature(exe)["status"] == "NotSigned"


# ---- points 7 and 8: build.py --------------------------------------------------------------

@pytest.fixture
def fake_build(tmp_path, monkeypatch):
    """PyInstaller writes a real runw.exe copy; the launch is replaced; PowerShell stays real."""
    state = {"refuse": False, "started": []}

    def run(cmd, *args, **kwargs):
        if "PyInstaller" not in cmd:
            return _REAL_RUN(cmd, *args, **kwargs)
        staging = Path(cmd[cmd.index("--distpath") + 1]) / build.NAME
        staging.mkdir(parents=True)
        shutil.copyfile(RUNW, staging / build.EXE)

    def try_start(exe):
        state["started"].append(exe)
        if state["refuse"]:
            raise build.RefusedError("[WinError 4551]")

    monkeypatch.setattr(build.subprocess, "run", run)
    monkeypatch.setattr(build, "try_start", try_start)
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in build.LANGUAGE_FILES:
        (tessdata / name).write_bytes(b"x")
    state["dist"] = tmp_path / "out" / build.NAME
    state["args"] = ["--dist", str(state["dist"]), "--tessdata", str(tessdata)]
    return state


def _lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line]


def test_build_signs_the_exe_before_the_start_even_when_windows_refuses_it(
        fake_build, cert, subject, monkeypatch, capsys):
    monkeypatch.setattr(sign, "find_certificate", lambda: cert)
    fake_build["refuse"] = True
    assert build.main(fake_build["args"]) == build.REFUSED_EXIT
    exe = fake_build["dist"] / build.EXE
    assert fake_build["started"] == [exe]
    assert _read_signature(exe)["signer"] == cert
    assert not (fake_build["dist"] / build.FINGERPRINT_FILE).exists()
    unsigned = hashlib.sha256(RUNW.read_bytes()).hexdigest()
    signed = hashlib.sha256(exe.read_bytes()).hexdigest()
    assert signed != unsigned
    lines = _lines(capsys.readouterr().out)
    expected = [f"built: {exe}", f"sha256 of {exe.name}: {unsigned}",
                f"signed by: {subject} ({cert})", f"sha256 of {exe.name} signed: {signed}"]
    assert lines[1:5] == expected, lines
    assert lines[5].startswith("signature read back: UnknownError, chain ")
    # step 25 (18/B06): one language per line, the French note on a line of its own
    assert "UntrustedRoot" in lines[5] and "racine" not in lines[5]
    assert "racine non approuvée" in lines[6]
    assert len(lines) == 7


def test_build_stops_when_signing_fails(fake_build, subject, tmp_path, monkeypatch, capsys):
    keyless = _keyless(subject, tmp_path)
    monkeypatch.setattr(sign, "find_certificate", lambda: keyless)
    assert build.main(fake_build["args"]) == 2
    assert "clé privée" in capsys.readouterr().err
    assert fake_build["started"] == []
    assert not (fake_build["dist"] / build.FINGERPRINT_FILE).exists()


@pytest.mark.parametrize("how", ["no certificate", "--unsigned"])
def test_build_without_certificate_is_the_build_before_the_step(fake_build, monkeypatch, capsys, how):
    def forbidden(*args, **kwargs):
        raise AssertionError("PowerShell called to sign")

    monkeypatch.setattr(sign, "sign", forbidden)
    monkeypatch.setattr(sign, "_ps", forbidden)
    args = fake_build["args"]
    if how == "--unsigned":
        monkeypatch.setattr(sign, "find_certificate", forbidden)  # not even looked for
        args = [*args, "--unsigned"]
    else:
        monkeypatch.setattr(sign, "find_certificate", lambda: None)
    assert build.main(args) == 0
    exe = fake_build["dist"] / build.EXE
    assert exe.read_bytes() == RUNW.read_bytes()
    assert (fake_build["dist"] / build.FINGERPRINT_FILE).is_file()
    lines = _lines(capsys.readouterr().out)
    assert lines[1:] == [f"built: {exe}", f"sha256 of {exe.name}: {hashlib.sha256(RUNW.read_bytes()).hexdigest()}",
                         f"{exe.name} n'est pas signé (aucun certificat, ou --unsigned : docs/installation.md)",
                         f"{exe.name} started and was stopped: Windows lets it run"]


def test_build_with_two_arguments_never_signs(fake_build, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("PowerShell called to sign")

    monkeypatch.setattr(sign, "_ps", forbidden)
    tessdata = Path(fake_build["args"][3])
    dist = build.build(fake_build["dist"], tessdata)
    assert (dist / build.EXE).read_bytes() == RUNW.read_bytes()


def test_the_guarded_refusal_test_of_step_06_holds_with_a_certificate_found(monkeypatch, capsys):
    """test_main_exit_code_of_a_refusal_and_no_salt_option, a certificate being found."""
    seen = []

    def refused(dist, tessdata):
        seen.append(build._signing.get())
        raise build.RefusedError("refusé")

    monkeypatch.setattr(sign, "find_certificate", lambda: "AB" * 20)
    monkeypatch.setattr(build, "build", refused)
    monkeypatch.setattr(build, "find_tessdata", lambda option, env: Path("."))
    assert build.main([]) == build.REFUSED_EXIT
    assert "refusé" in capsys.readouterr().err
    assert seen == ["AB" * 20] and build._signing.get() is None
    with pytest.raises(SystemExit) as caught:
        build.main(["--sel", "12"])
    assert caught.value.code == 2


# ---- point 9: keys out of git ---------------------------------------------------------------

def test_keys_and_certificates_are_ignored_and_none_is_tracked():
    extensions = ("pfx", "p12", "cer", "crt", "key", "pvk")
    for ext in extensions:
        for path in (f"cle.{ext}", f"packaging/dist/cle.{ext}", f"docs/cle.{ext}"):
            done = _REAL_RUN(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", path])
            assert done.returncode == 0, path
    tracked = _REAL_RUN(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True,
                        check=True).stdout.splitlines()
    assert tracked and not [p for p in tracked if p.lower().rsplit(".", 1)[-1] in extensions]


# ---- point 10: docs/installation.md ---------------------------------------------------------

def test_installation_document_says_each_gesture():
    text = DOC.read_text(encoding="utf-8")
    for expected in (
            r".venv\Scripts\python.exe packaging\sign.py create", r"Cert:\CurrentUser\My",
            r".venv\Scripts\python.exe packaging\build.py", "--unsigned", "EDITEUR_PDF_SIGN_CERT",
            r"packaging\sign.py export", r"packaging\sign.py verify", "administrateur",
            r"Import-Certificate -FilePath", r"-CertStoreLocation Cert:\LocalMachine\TrustedPublisher",
            r"-CertStoreLocation Cert:\LocalMachine\Root", "Éditeurs approuvés",
            "Autorités de certification racines de confiance", "UnknownError", "Get-AuthenticodeSignature",
            "Valid", "Remove-Item", "Export-PfxCertificate", "mot de passe", "hors du dépôt", ".gitignore",
            "Contrôle intelligent des applications", "non confirmé", "Ce que la signature ne lève pas"):
        assert expected in text, expected
    # The subcommands the document gives are those of sign.py.
    for command in re.findall(r"packaging\\sign\.py (\w+)", text):
        assert command in ("create", "export", "verify"), command


def test_installation_document_has_no_punctuation_dash():
    text = DOC.read_text(encoding="utf-8")
    prose = re.sub(r"```.*?```|`[^`]*`", "", text, flags=re.S)
    assert "—" not in prose and "–" not in prose
    assert not re.search(r"\S - \S", prose)
