"""Step 24: the format painter writes a font copied on another page of the document.

The painter of the page (``app/static/pinceau.js``) copies the formatting of a passage,
its font included as ``page:<name>``, and applies it to a block of any page of the same
document. ``richtext`` accepts a ``page:`` font of its page only; for a name the page
does not hold it asks this module:

* ``known(doc, name)``: the name is the font of a span of another page of ``doc``. A
  name that no page of the open document holds (a font of another document) stays
  refused (``richtext_unknown_font``).
* ``plan(page, name, bold, italic, letters)``: the font object of the document that
  writes ``letters`` in that variant (a span of that name and variant, else of that
  family and variant, on any other page), as ``richtext._choose`` reuses it on its own
  page; when it cannot (a letter or the variant missing), the replacement font of step
  04 (``fonts.replacement``), reported as a substitution by ``richtext``.

A font object of another page is written under a resource name of its own,
``E24R<xref>``: the name it has on its page may name another font on the page written
(both pages calling their first font ``F1``). The page the font comes from is only
read, never changed.
"""

from __future__ import annotations

import pymupdf

from app.engine import fonts


def _pages(doc: pymupdf.Document, name: str, skip: int):
    """The other pages whose font objects hold the family of ``name``, with their analysis."""
    from app.engine import richtext

    family = richtext._family_name(name)
    for page in doc:
        if page.number == skip:
            continue
        if not any(richtext._family_name(f[3]) == family for f in page.get_fonts(full=True) if f[3]):
            continue
        yield page, richtext._analysis(page)


def _find(doc: pymupdf.Document, name: str, skip: int, bold=None, italic=None):
    """(page, span) of a span of font ``name`` (and that variant when given) on another page."""
    from app.engine import richtext

    for page, analysis in _pages(doc, name, skip):
        span = richtext._page_span(analysis, name, bold, italic)
        if span is not None:
            return page, span
    return None, None


def _find_family(doc: pymupdf.Document, name: str, skip: int, bold: bool, italic: bool):
    from app.engine import richtext

    for page, analysis in _pages(doc, name, skip):
        span = richtext._family_span(analysis, name, bold, italic)
        if span is not None:
            return page, span
    return None, None


def known(doc: pymupdf.Document, name: str, skip: int) -> bool:
    """True when a page of ``doc`` other than ``skip`` has a span of font ``name``."""
    return _find(doc, name, skip)[1] is not None


def plan(page: pymupdf.Page, name: str, bold: bool, italic: bool, letters: str) -> fonts.FontPlan:
    """The plan that writes ``letters`` on ``page`` in the font ``name`` of another page."""
    from app.engine import richtext

    doc = page.parent
    source, span = _find(doc, name, page.number)
    if span is None:
        raise richtext._refuse("richtext_unknown_font", f"no font {name!r} in this document")
    if richtext._style(span) != (bold, italic):
        other_page, other = _find(doc, name, page.number, bold, italic)
        if other is None:
            other_page, other = _find_family(doc, name, page.number, bold, italic)
        if other is None:
            flags = (fonts.FLAG_BOLD if bold else 0) | (fonts.FLAG_ITALIC if italic else 0)
            hints = span.get("flags", 0) & (fonts.FLAG_SERIF | fonts.FLAG_MONO)
            return fonts.replacement(letters, hints | flags, name)
        source, span = other_page, other
    chosen = richtext._choose(source, letters, span)
    if chosen.kind == "resource":
        # its own name on the page written: the source page's name may be another font there
        chosen.resource = f"E24R{chosen.xref}"
    return chosen
