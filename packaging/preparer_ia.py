"""Prepare the files of the optional readers of tables to publish on GitHub. Publishes and signs nothing.

``python packaging/preparer_ia.py <source> <target> [--release ia-1]``

``<source>``: a folder with ``modeles/`` (the folders of the official repositories, as downloaded, and
``PaddleOCR-VL-1.8-Q8``, made here) and ``moteur/vulkan`` (the archive of llama.cpp, unpacked).
``<target>``: an empty folder, which receives one zip for each piece of ``app/engine/ia_pieces.py``,
``ia.json`` (the list, still to sign by ``packaging/signer_mise_a_jour.py signer``) and
``A-PUBLIER.md`` (names, sizes, digests, licences, by mode).

The zips are the same at each run for the same source: fixed dates and order. Python of the project,
Windows (the compiled library is the one of this Python).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine import ia_pieces  # noqa: E402

LLAMA = ("llama-server.exe", "llama-server-impl.dll", "llama-common.dll", "llama.dll", "mtmd.dll", "ggml.dll",
         "ggml-base.dll", "ggml-vulkan.dll", "libomp.dll", "LICENSE-LLVM-OpenMP")
MIT = """MIT License

Copyright (c) 2023-2026 The ggml authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
ORIGIN = {
    "mots": "PP-OCRv6_small_det_onnx and PP-OCRv6_small_rec_onnx, https://huggingface.co/PaddlePaddle, Apache License 2.0.\n"
            "inference.onnx of each, renamed, unchanged. lettres.json: the characters of inference.yml, in JSON.",
    "grille": "SLANet_plus_onnx, https://huggingface.co/PaddlePaddle, Apache License 2.0.\n"
              "inference.onnx, renamed, unchanged. balises.json: the marks of inference.yml, in JSON.",
    "reperage": "PP-DocLayoutV4_onnx, https://huggingface.co/PaddlePaddle, Apache License 2.0.\ninference.onnx, renamed, unchanged.",
    "lecteur": "PaddleOCR-VL-1.8 (PaddlePaddle), https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8-GGUF, Apache License 2.0.\n"
               "CHANGED for PurePDF: both files were converted to 8 bits (Q8_0) by llama-quantize of llama.cpp, build b13683.\n"
               "The reading differs slightly from the one of the original files.",
    "moteur": "llama.cpp, build b13683, https://github.com/ggml-org/llama.cpp, MIT License.\n"
              "The files of llama-b13683-bin-win-vulkan-x64.zip that llama-server needs, unchanged. libomp.dll: LICENSE-LLVM-OpenMP.",
    "calcul": "ONNX Runtime, https://github.com/microsoft/onnxruntime, MIT License.\n"
              "The compiled module of the package onnxruntime for Python, unchanged. Its telemetry is switched off by PurePDF.",
}


def characters(folder: Path) -> list[str]:
    import yaml

    text = (folder / "inference.yml").read_text(encoding="utf-8")
    return [str(c) for c in yaml.safe_load(text)["PostProcess"]["character_dict"]]


def marks(folder: Path) -> list[str]:
    """The marks in the order of the model, as PaddleOCR builds them."""
    held = [m for m in characters(folder) if m != "<td>"]
    return ["sos", *held, *([] if "<td></td>" in held else ["<td></td>"]), "eos"]


def pieces(source: Path) -> dict[str, dict[str, Path | bytes]]:
    import onnxruntime

    models, llama = source / "modeles", source / "moteur" / "vulkan"
    ort = Path(onnxruntime.__file__).parent
    apache = (Path(onnxruntime.__file__).parents[1] / "cryptography-51.0.1.dist-info/licenses/LICENSE.APACHE").read_bytes()

    def text(value) -> bytes:
        return json.dumps(value, ensure_ascii=False).encode("utf-8")

    out: dict = {
        "calcul": {"onnxruntime_pybind11_state.pyd": ort / "capi/onnxruntime_pybind11_state.pyd",
                   "onnxruntime_providers_shared.dll": ort / "capi/onnxruntime_providers_shared.dll",
                   "LICENSE": ort / "LICENSE", "ThirdPartyNotices.txt": ort / "ThirdPartyNotices.txt"},
        "mots": {"detection.onnx": models / "PP-OCRv6_small_det_onnx/inference.onnx",
                 "lecture.onnx": models / "PP-OCRv6_small_rec_onnx/inference.onnx",
                 "lettres.json": text(characters(models / "PP-OCRv6_small_rec_onnx"))},
        "grille": {"structure.onnx": models / "SLANet_plus_onnx/inference.onnx",
                   "balises.json": text(marks(models / "SLANet_plus_onnx"))},
        "reperage": {"reperage.onnx": models / "PP-DocLayoutV4_onnx/inference.onnx"},
        "moteur": {**{name: llama / name for name in LLAMA}, "LICENSE-llama.cpp.txt": MIT.encode(),
                   **{p.name: p for p in sorted(llama.glob("ggml-cpu-*.dll"))}},
        "lecteur": {"lecteur.gguf": models / "PaddleOCR-VL-1.8-Q8/PaddleOCR-VL-1.8-Q8.gguf",
                    "lecteur-vue.gguf": models / "PaddleOCR-VL-1.8-Q8/PaddleOCR-VL-1.8-Q8-mmproj.gguf"},
    }
    for name, files in out.items():
        files["ORIGINE.txt"] = (ORIGIN[name] + "\n").encode()
        if name not in ("calcul", "moteur"):
            files["LICENSE-APACHE-2.0.txt"] = apache
    return out


def build(files: dict, target: Path) -> list[dict]:
    """Write the zip of a piece; its files as the list tells them."""
    told = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (2026, 12, 25, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".gguf") else zipfile.ZIP_DEFLATED
            data, digest, size = files[name], hashlib.sha256(), 0
            with (io.BytesIO(data) if isinstance(data, bytes) else open(data, "rb")) as read, \
                    z.open(info, "w", force_zip64=True) as write:
                while chunk := read.read(1024 * 1024):
                    write.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            told.append({"name": name, "size": size, "sha256": digest.hexdigest()})
    return told


def digest_of(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--release", default="ia-1")
    asked = parser.parse_args()
    asked.target.mkdir(parents=True, exist_ok=True)
    if any(asked.target.iterdir()):
        sys.exit("the target folder is not empty")
    listed = {}
    for name, files in pieces(asked.source).items():
        path = asked.target / f"PurePDF-{asked.release}-{name}.zip"
        inside = build(files, path)
        listed[name] = {"url": f"https://github.com/nerolave/PurePDF/releases/download/{asked.release}/{path.name}",
                        "size": path.stat().st_size, "sha256": digest_of(path), "files": inside}
        if name == "calcul":
            listed[name]["abi"] = ia_pieces.abi()
    raw = json.dumps({"kind": "purepdf-ia", "format": ia_pieces.FORMAT, "pieces": listed}, indent=1).encode()
    (asked.target / ia_pieces.LIST_NAME).write_bytes(raw)

    def mb(value: int) -> str:
        return f"{value / 1e6:.1f} Mo"

    lines = ["# IA locale : fichiers à publier", "",
             f"Rien n'est en ligne. Les zips vont dans une version GitHub nommée `{asked.release}` ; `ia.json`, une fois signé, "
             "va à côté de `latest.json` avec `ia.json.sig`.", ""]
    for mode, names in ia_pieces.MODES.items():
        lines.append(f"* Mode `{mode}` : {', '.join(names)}. Téléchargement {mb(sum(listed[n]['size'] for n in names))}, "
                     f"sur le disque {mb(sum(f['size'] for n in names for f in listed[n]['files']))}.")
    for name, piece in listed.items():
        lines += ["", f"## {name}", "", "```", ORIGIN[name], "```", "",
                  "| Fichier | Taille (octets) | SHA-256 |", "| --- | --- | --- |",
                  f"| **{piece['url'].rsplit('/', 1)[-1]}** | {piece['size']} | `{piece['sha256']}` |",
                  *(f"| {f['name']} | {f['size']} | `{f['sha256']}` |" for f in piece["files"])]
    (asked.target / "A-PUBLIER.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(line for line in lines if line.startswith("* ")))


if __name__ == "__main__":
    main()
