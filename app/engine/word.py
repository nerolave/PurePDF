"""The conversion of a PDF to Word by pdf2docx, in a process of its own (2026-12-23).

In the server, a conversion of several minutes said nothing of its progress, could not be stopped
and kept Python from every other call. Here it runs in a child, told apart in four phases, each
counted in pages; the child is ended as soon as ``step`` raises (the user gave up) and with the
server that started it. ``run`` does the same for any other work of a share.

``convert(data, step)``: ``data`` the PDF without a password, ``step(phase, done, total)`` called
several times a second, phase one of PHASES. The PDF and the .docx only go through pipes: nothing
is written on the disk.
"""

from __future__ import annotations

import io
import logging
from typing import Callable

PHASES = ("lecture", "analyse", "mise_en_page", "ecriture")
POLL = 0.2       # s between two looks at the child, and so between two chances to give up
END_WAIT = 10.0  # s for the end of a child told to end


class ConversionFailed(Exception):
    """The child could not do its work: the message says why."""


def _quick_cells() -> None:
    """python-docx builds the grid of a table again at each cell asked, so a table of n cells costs n
    times n; pdf2docx asks each cell several times. The grid is kept until a merge or a new row."""
    from docx import table

    built = table.Table._cells.fget
    kept = "_editor_cells"

    def cells(self):
        got = self.__dict__.get(kept)
        if got is None:
            got = self.__dict__[kept] = built(self)
        return got

    def forgets(method, owner):
        def call(self, *args, **kwargs):
            holder = owner(self)
            try:
                return method(self, *args, **kwargs)
            finally:
                getattr(holder, "__dict__", {}).pop(kept, None)
        return call

    table.Table._cells = property(cells)
    table._Cell.merge = forgets(table._Cell.merge, lambda cell: cell._parent)
    for name in ("add_row", "add_column"):
        setattr(table.Table, name, forgets(getattr(table.Table, name), lambda whole: whole))


def _quick_numbers() -> None:
    """python-docx reads every number of the document again to number a picture. Only pictures take
    one here, always from this property: it counts from the first it read."""
    from docx.parts import story

    read = story.StoryPart.next_id.fget

    def next_id(self) -> int:
        last = self.__dict__.get("_editor_last_id")
        number = self.__dict__["_editor_last_id"] = read(self) if last is None else last + 1
        return number

    story.StoryPart.next_id = property(next_id)


def _quick_groups() -> None:
    """pdf2docx compares every element of a page with every other one to find its rows and columns,
    and builds the same boxes again at each comparison: minutes on a dense form (2026-12-23). The
    three groupings below ask each element once and make the very same comparisons on numbers, in
    the same order, so that the groups are the same (compared by tests/test_fix_word_a_part.py)."""
    from pdf2docx.common.Collection import Collection, graph_bfs
    from pdf2docx.common import constants
    from pdf2docx.common.Element import Element
    from pdf2docx.shape import Shapes as shapes_module

    overlap = Element.get_main_bbox

    def grouped(self, reads, near) -> list:
        """``reads(element, first)``: the numbers of the element, as the first or the second of the
        comparison; None when it is near nothing."""
        items = list(self._instances)
        firsts, seconds = [reads(e, True) for e in items], [reads(e, False) for e in items]
        links: list[set] = [set() for _ in items]
        for i, one in enumerate(firsts):
            if one is None:
                continue
            for j in range(i + 1, len(items)):
                other = seconds[j]
                if other is not None and near(one, other):
                    links[i].add(j)
                    links[j].add(i)
        return [self.__class__([items[i] for i in group]) for group in graph_bfs(links)]

    def aligned(self, across: int, factor: float, text_direction: bool) -> list:
        def reads(element, first: bool):
            if not element:
                return None
            box = tuple(element.bbox)
            if not first:
                return box
            k = 1 - across if text_direction and element.is_vertical_text else across
            return k, box[k], box[k + 2], box[k + 2] - box[k]

        def near(one, box) -> bool:
            k, low, high, length = one
            begin, end = box[k], box[k + 2]
            other = end - begin
            whole = (high if high >= end else end) - (low if low <= begin else begin)
            return length + other - whole + 1e-3 >= factor * (length if length <= other else other)

        return grouped(self, reads, near)

    def group_by_columns(self, factor: float = 0.0, sorted: bool = True, text_direction: bool = False):
        groups = aligned(self, 0, factor, text_direction)
        if sorted:
            idx = 3 if text_direction and self.is_vertical_text else 0
            groups.sort(key=lambda group: group.bbox[idx])
        return groups

    def group_by_rows(self, factor: float = 0.0, sorted: bool = True, text_direction: bool = False):
        groups = aligned(self, 1, factor, text_direction)
        if sorted:
            idx = 0 if text_direction and self.is_vertical_text else 1
            groups.sort(key=lambda group: group.bbox[idx])
        return groups

    def group_by_physical_rows(self, sorted: bool = False, text_direction: bool = False):
        def reads(element, first: bool):
            if not first and not element:
                return None
            box, flat = tuple(element.bbox), element.is_horizontal_text
            k = 1 if flat else 0
            return flat, (box[k] + box[k + 2]) / 2.0, box[k + 2]

        groups = grouped(self, reads, lambda a, b: a[0] == b[0] and a[1] <= b[2] and b[1] <= a[2])
        if sorted:
            idx = 0 if text_direction and self.is_vertical_text else 1
            groups.sort(key=lambda group: group.bbox[idx])
        return groups

    def get_main_bbox(self, e, threshold: float = 0.95):
        # two boxes apart have nothing in common: the most frequent answer, without building a box
        a, b = self.bbox, getattr(e, "bbox", None)
        if (hasattr(a, "x0") and hasattr(b, "x0")
                and a.x0 <= a.x1 and a.y0 <= a.y1 and b.x0 <= b.x1 and b.y0 <= b.y1
                and (a.x1 < b.x0 or b.x1 < a.x0 or a.y1 < b.y0 or b.y1 < a.y0)):
            return None
        return overlap(self, e, threshold)

    def touching(self) -> list:
        # the shapes of one colour that touch, as ``Shapes._merge_shapes`` compares them
        def reads(shape, first: bool):
            box = shape.bbox if first else shape.get_expand_bbox(constants.TINY_DIST)
            return None if box.is_empty or box.is_infinite else (shape.color, *box)

        return grouped(self, reads, lambda a, b: (a[1] < b[3] and b[1] < a[3] and a[2] < b[4]
                                                  and b[2] < a[4] and a[0] == b[0]))

    class ShapesToMerge(Collection):
        """The collection ``_merge_shapes`` builds, only to group its shapes by contact."""

        def group(self, _fun):
            return [Collection(list(group)) for group in touching(self)]

    shapes_module.Collection = ShapesToMerge
    Element.get_main_bbox = get_main_bbox
    Collection.group_by_columns = group_by_columns
    Collection.group_by_rows = group_by_rows
    Collection.group_by_physical_rows = group_by_physical_rows


def quicken() -> None:
    """The same .docx, in a fifth of the time on a dense form. Run in the child only, once."""
    _quick_cells()
    _quick_numbers()
    _quick_groups()


def _told(objects, name: str, phase: str, say) -> None:
    """Each object tells ``say`` when its method ``name`` begins."""
    total = len(objects)
    for done, thing in enumerate(objects):
        def run(*args, _call=getattr(thing, name), _done=done, **kwargs):
            say(phase, _done, total)
            return _call(*args, **kwargs)
        setattr(thing, name, run)


def docx_of(data: bytes, say: Callable[[str, int, int], None]) -> bytes:
    """The .docx of the PDF, the phases told to ``say``. Run in the child."""
    from pdf2docx import Converter
    from pdf2docx.page.RawPageFitz import RawPageFitz

    converter = Converter(stream=data)
    extract, sections = RawPageFitz.extract_raw_dict, RawPageFitz.parse_section
    try:
        settings = converter.default_settings
        converter.load_pages(0, None, None)
        total = len(converter.pages)

        def counted(phase: str, call):
            seen = [0]

            def told(self, *args, **kwargs):
                say(phase, min(seen[0], total - 1), total)
                seen[0] += 1
                return call(self, *args, **kwargs)
            return told

        RawPageFitz.extract_raw_dict = counted("lecture", extract)
        RawPageFitz.parse_section = counted("analyse", sections)
        converter.parse_document(**settings)
        pages = [page for page in converter.pages if not page.skip_parsing]
        _told(pages, "parse", "mise_en_page", say)
        converter.parse_pages(**settings)
        _told(pages, "make_docx", "ecriture", say)
        out = io.BytesIO()
        converter.make_docx(out, **settings)
        return out.getvalue()
    finally:
        RawPageFitz.extract_raw_dict, RawPageFitz.parse_section = extract, sections
        converter.close()


def _to_docx(say, data: bytes) -> bytes:
    quicken()
    return docx_of(data, say)


def _child(pipe, work, args) -> None:
    from app.engine import selection

    selection._watch_parent()
    logging.disable(logging.CRITICAL)
    try:
        pipe.send(("done", work(lambda *said: pipe.send(("step", said)), *args)))
    except BaseException as exc:  # noqa: BLE001 - told to the server, which says it
        pipe.send(("failed", f"{type(exc).__name__}: {exc}"))
    finally:
        pipe.close()


def convert(data: bytes, step: Callable[[str, int, int], None]) -> bytes:
    return run(_to_docx, (data,), step, (PHASES[0], 0, 0))


def run(work: Callable, args: tuple, step: Callable, said: tuple):
    """``work(say, *args)``, a function of a module, in a child of its own; ``said``: what ``step`` is
    told until the child says otherwise. An exception of ``step`` ends the child and goes on."""
    from app.engine import selection

    context = selection._spawn_context()
    here, there = context.Pipe(duplex=False)
    child = context.Process(target=_child, args=(there, work, args), name="share", daemon=True)
    step(*said)
    child.start()
    there.close()
    try:
        while True:
            step(*said)
            if not here.poll(POLL):
                if not child.is_alive() and not here.poll():
                    raise ConversionFailed(f"the conversion ended without an answer ({child.exitcode})")
                continue
            try:
                kind, value = here.recv()
            except EOFError:
                raise ConversionFailed("the conversion ended without an answer") from None
            if kind == "done":
                return value
            if kind == "failed":
                raise ConversionFailed(value)
            said = value
    finally:
        here.close()
        if child.is_alive():
            child.terminate()
        child.join(END_WAIT)
