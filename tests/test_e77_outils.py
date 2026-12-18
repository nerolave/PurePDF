"""Tools of the tests of step 77 (no test here): a pair of keys made for the tests, a local HTTPS
server with a certificate made by the test, and the files of a release signed by that pair.

Nothing here reaches GitHub nor any other host: the server listens on 127.0.0.1, its certificate
and its authority are made at each run (pure Python, no package), and the source of the update
(``app.mise_a_jour.Source``) is given the address of that server, the public key of the tests,
the context TLS that trusts that authority alone and no proxy. The real private key of the human
is never read.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import importlib.util
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def signer():
    """packaging/signer_mise_a_jour.py, loaded by its path (the name ``packaging`` is a package of pip)."""
    spec = importlib.util.spec_from_file_location("e77_signer", ROOT / "packaging" / "signer_mise_a_jour.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_KEYS: dict = {}


def key_for(name: str = "release", bits: int = 3072) -> dict:
    """A pair of keys of the tests, made once per run and kept in memory only."""
    if name not in _KEYS:
        _KEYS[name] = signer().make_key(bits)
    return _KEYS[name]


def public(key: dict) -> tuple:
    return (key["n"], key["e"])


# ---- DER, enough for two certificates ------------------------------------------------------

def _length(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _tlv(tag: int, content: bytes) -> bytes:
    return bytes([tag]) + _length(len(content)) + content


def _int(value: int) -> bytes:
    raw = value.to_bytes(max(1, (value.bit_length() + 7) // 8), "big")
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return _tlv(0x02, raw)


def _oid(dotted: str) -> bytes:
    parts = [int(p) for p in dotted.split(".")]
    out = bytearray([40 * parts[0] + parts[1]])
    for part in parts[2:]:
        chunk = [part & 0x7F]
        part >>= 7
        while part:
            chunk.append(0x80 | (part & 0x7F))
            part >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def _name(common: str) -> bytes:
    return _seq(_tlv(0x31, _seq(_oid("2.5.4.3"), _tlv(0x0C, common.encode()))))


def _time(moment: datetime.datetime) -> bytes:
    return _tlv(0x17, moment.strftime("%y%m%d%H%M%SZ").encode())


def _extension(oid: str, value: bytes, critical: bool = False) -> bytes:
    return _seq(_oid(oid), *([b"\x01\x01\xff"] if critical else []), _tlv(0x04, value))


_SHA256_RSA = _seq(_oid("1.2.840.113549.1.1.11"), b"\x05\x00")


def _spki(key: dict) -> tuple[bytes, bytes]:
    rsa_key = _seq(_int(key["n"]), _int(key["e"]))
    return _seq(_seq(_oid("1.2.840.113549.1.1.1"), b"\x05\x00"), _tlv(0x03, b"\x00" + rsa_key)), \
        hashlib.sha1(rsa_key).digest()


def _certificate(subject: str, key: dict, issuer: str, issuer_key: dict, issuer_id: bytes, ca: bool,
                 serial: int) -> tuple[bytes, bytes]:
    spki, key_id = _spki(key)
    now = datetime.datetime.now(datetime.timezone.utc)
    extensions = [
        _extension("2.5.29.19", _seq(b"\x01\x01\xff") if ca else _seq(), critical=True),
        _extension("2.5.29.15", b"\x03\x02\x01\x06" if ca else b"\x03\x02\x05\xa0", critical=True),
        _extension("2.5.29.14", _tlv(0x04, key_id)),
        _extension("2.5.29.35", _seq(_tlv(0x80, issuer_id))),
    ]
    if not ca:
        extensions.append(_extension("2.5.29.17", _seq(_tlv(0x87, bytes([127, 0, 0, 1])), _tlv(0x82, b"localhost"))))
        extensions.append(_extension("2.5.29.37", _seq(_oid("1.3.6.1.5.5.7.3.1"))))
    tbs = _seq(_tlv(0xA0, _int(2)), _int(serial), _SHA256_RSA, _name(issuer),
               _seq(_time(now - datetime.timedelta(days=1)), _time(now + datetime.timedelta(days=2))),
               _name(subject), spki, _tlv(0xA3, _seq(*extensions)))
    signature = signer().sign(tbs, issuer_key)
    return _seq(tbs, _SHA256_RSA, _tlv(0x03, b"\x00" + signature)), key_id


def _pem(kind: str, der: bytes) -> str:
    text = base64.b64encode(der).decode()
    body = "\n".join(text[i:i + 64] for i in range(0, len(text), 64))
    return f"-----BEGIN {kind}-----\n{body}\n-----END {kind}-----\n"


def _private_der(key: dict) -> bytes:
    n, e, d, p, q = key["n"], key["e"], key["d"], key["p"], key["q"]
    return _seq(_int(0), _int(n), _int(e), _int(d), _int(p), _int(q), _int(d % (p - 1)), _int(d % (q - 1)),
                _int(pow(q, -1, p)))


def tls_files(folder: Path) -> tuple[Path, Path, Path]:
    """An authority and a certificate of 127.0.0.1 signed by it, made for this run: (ca, cert, key)."""
    ca_key, leaf_key = key_for("tls-ca", 2048), key_for("tls-leaf", 2048)
    _, ca_id = _spki(ca_key)
    ca_der, _ = _certificate("PurePDF tests CA", ca_key, "PurePDF tests CA", ca_key, ca_id, True, 1)
    leaf_der, _ = _certificate("127.0.0.1", leaf_key, "PurePDF tests CA", ca_key, ca_id, False, 2)
    folder.mkdir(parents=True, exist_ok=True)
    ca, cert, key = folder / "ca.pem", folder / "cert.pem", folder / "key.pem"
    ca.write_text(_pem("CERTIFICATE", ca_der))
    cert.write_text(_pem("CERTIFICATE", leaf_der))
    key.write_text(_pem("RSA " + "PRIVATE KEY", _private_der(leaf_key)))
    return ca, cert, key


# ---- the local HTTPS server ----------------------------------------------------------------

class Server:
    """``routes``: path -> ``(status, headers, body)`` or a callable ``(handler) -> None``.
    ``requests``: every request received, ``{"method", "path", "headers"}``."""

    def __init__(self, folder: Path) -> None:
        self.ca, cert, key = tls_files(folder)
        self.routes: dict = {}
        self.requests: list = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *args):
                pass

            def _any(self):
                owner.requests.append({"method": self.command, "path": self.path,
                                       "headers": {k.lower(): v for k, v in self.headers.items()}})
                route = owner.routes.get(self.path)
                if route is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if callable(route):
                    route(self)
                    return
                status, headers, body = route
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                if "Content-Length" not in headers and body is not None:
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)

            do_GET = do_POST = do_HEAD = _any

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        self.host = f"127.0.0.1:{self.port}"
        self.url = f"https://{self.host}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def client_context(self) -> ssl.SSLContext:
        return ssl.create_default_context(cafile=str(self.ca))

    def paths(self) -> list[str]:
        return [r["path"] for r in self.requests]

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


BASE_PATH = "/nerolave/PurePDF/main/"
DOWNLOAD_PATH = "/nerolave/PurePDF/releases/download/"


def source(server: Server, key: dict | None = None, **changes):
    """The source of the update aimed at ``server``, the key of the tests, no proxy."""
    from app import mise_a_jour

    values = dict(base_url=server.url + BASE_PATH, public_key=public(key or key_for()),
                  hosts={server.host: "/nerolave/PurePDF/"},
                  download_prefix=DOWNLOAD_PATH, context=server.client_context(), proxies={}, timeout=5.0)
    values.update(changes)
    return mise_a_jour.Source(**values)


def installer_bytes(size: int = 300_000, seed: bytes = b"e77") -> bytes:
    block = hashlib.sha256(seed).digest()
    return (block * (size // len(block) + 1))[:size]


def manifest(server: Server, version: str, installer: bytes, name: str = None, **changes) -> bytes:
    name = name or f"PurePDF-Setup_v{version}.exe"
    data = {"version": version, "release_date": "2026-12-18",
            "download_url": f"{server.url}{DOWNLOAD_PATH}v{version}/{name}",
            "sha256": hashlib.sha256(installer).hexdigest().upper(), "size": len(installer),
            "notes": ["Copier un tableau entier vers Excel", "Ouverture plus rapide des gros fichiers"]}
    data.update(changes)
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def signature(raw: bytes, key: dict | None = None) -> bytes:
    return base64.b64encode(signer().sign(raw, key or key_for())) + b"\n"


def publish(server: Server, version: str, installer: bytes, served: bytes | None = None,
            key: dict | None = None, **changes) -> bytes:
    """Put on ``server`` a release signed by ``key``: latest.json, its signature and the installer
    (``served``, when given, is what the server sends instead of ``installer``)."""
    raw = manifest(server, version, installer, **changes)
    server.routes[BASE_PATH + "latest.json"] = (200, {"Content-Type": "application/json"}, raw)
    server.routes[BASE_PATH + "latest.json.sig"] = (200, {}, signature(raw, key))
    url = json.loads(raw)["download_url"]
    server.routes[url[len(server.url):]] = (200, {"Content-Type": "application/octet-stream"},
                                            installer if served is None else served)
    return raw
