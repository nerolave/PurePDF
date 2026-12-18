"""Step 30, B16: the precondition of a test that holds a sentence of docs/guide.md.

A test that checks what the guide promises must never pass when the sentence is gone: it raises
RuntimeError (a precondition, not an AssertionError), so the run shows an error instead of a green.
"""
from pathlib import Path


def require_guide_sentence(guide: Path, sentence: str) -> None:
    """Raise RuntimeError when ``guide`` does not hold ``sentence``."""
    if sentence not in guide.read_text(encoding="utf-8"):
        raise RuntimeError(f"precondition: {guide.name} no longer says « {sentence} »")
