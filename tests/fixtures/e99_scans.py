"""Invented scans for step 99, and what is left of their values once biffed.

The 88 names of step 92 were not kept: this set is made again on the same idea, 22 invented names, 11
Cyrillic and 11 Greek, each in four fonts. Every page knows where the letters of its values are, from the
page of text it was drawn from, so a copy is judged on its pixels and never on another reading:
``left`` gives, for each letter, the share of its ink that the picture of the copy still shows."""

from __future__ import annotations

import itertools
import math
import unicodedata
from dataclasses import dataclass, field

import numpy as np
import pymupdf

CYRILLIC = ("Тарас Орлёнович Щукарев", "Жанна Львовна Выдумкина", "Пётр Примеров", "Ольга Тестова", "Юрий Образцов",
            "Нина Шаблонова", "Фёдор Макетов", "Зоя Черновикова", "Илья Эскизов", "Мария Ложкина-Дудкина", "Глеб Цаплин")
GREEK = ("Νίκανδρος Παπαμοντέλος", "Ελένη Δοκιμαστή", "Γιώργος Υποδειγματίδης", "Σοφία Πρωτοτύπου", "Κώστας Σχεδιάκης",
         "Άννα Μακετοπούλου", "Δημήτρης Ψευδάκης", "Ζωή Φανταστικού", "Θάνος Ξυλουργέλης", "Ιωάννα Χαρτίδου", "Λουκάς Βιτρίνας")
NAMES = CYRILLIC + GREEK
FONTS = {name: f"C:/Windows/Fonts/{file}.ttf" for name, file in
         {"arial": "arial", "arialbold": "arialbd", "times": "times", "calibri": "calibri", "courier": "cour"}.items()}
FOUR = ("arial", "arialbold", "times", "calibri")
W, H = 595, 842


def plain(text: str) -> str:
    """One letter for one: a font may give the « µ » of units for the Greek one, a soft hyphen for « - »."""
    return "".join("-" if c in "\u00ad\u2010" else unicodedata.normalize("NFKC", c)[0].lower() for c in text)


@dataclass
class Sheet:
    """A page drawn, its values (as given to the biffage) and the box and shape of their letters."""

    rows: list = field(default_factory=list)              # (x, baseline, text, font, size)
    values: list = field(default_factory=list)            # what must go
    dpi: int = 200
    blur: float = 0.0
    turn: float = 0.0                                     # degrees the sheet lies askew
    noise: float = 0.0
    width: float = W
    height: float = H
    back: tuple = ()                                      # (rect, colour) under the text

    def text(self) -> pymupdf.Document:
        doc = pymupdf.open()
        page = doc.new_page(width=self.width, height=self.height)
        for rect, colour in self.back:
            page.draw_rect(rect, color=None, fill=colour)
        turn = pymupdf.Matrix(self.turn)
        for x, y, text, font, size in self.rows:
            file = {"fontname": font} if font not in FONTS else {"fontname": "F" + font, "fontfile": FONTS[font]}
            page.insert_text((x, y), text, fontsize=size, morph=(pymupdf.Point(0, 0), turn), **file)
        return doc

    def picture(self) -> np.ndarray:
        with self.text() as doc:
            pix = doc[0].get_pixmap(dpi=self.dpi, alpha=False)
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3] \
            .reshape(pix.height, pix.width, 3)
        if self.blur or self.noise:
            import cv2

            a = cv2.GaussianBlur(a, (0, 0), self.blur) if self.blur else a
            some = np.random.default_rng(99).normal(0, self.noise, a.shape[:2])[..., None] if self.noise else 0
            a = np.clip(a + some, 0, 255).astype(np.uint8)
        return a

    def scan(self) -> bytes:
        a = np.ascontiguousarray(self.picture())
        pix = pymupdf.Pixmap(pymupdf.csRGB, a.shape[1], a.shape[0], a.tobytes(), False)
        with pymupdf.open() as out:
            page = out.new_page(width=self.width, height=self.height)
            page.insert_image(page.rect, stream=pix.tobytes("jpeg", jpg_quality=88))
            return out.tobytes()

    def letters(self) -> list[tuple]:
        """(value, letter, box, (origin, font, size)) of every letter of a value, wherever it stands."""
        out = []
        with self.text() as doc:
            for block in doc[0].get_text("rawdict")["blocks"]:
                for line in block.get("lines", ()):
                    chars = [{**c, "how": (c["origin"], span["font"], span["size"])} for span in line["spans"] for c in span["chars"]]
                    text = plain("".join(c["c"] for c in chars))
                    for value in self.values:
                        at = text.find(plain(value))
                        while at >= 0:
                            out += [(value, c["c"], pymupdf.Rect(c["bbox"]), c["how"]) for c in chars[at:at + len(value)]
                                    if not c["c"].isspace()]
                            at = text.find(plain(value), at + 1)
        return out


def pixels(doc: pymupdf.Document, n: int = 0, dpi: int = 200) -> np.ndarray:
    """The picture of a page of a copy, without the text written over it."""
    with pymupdf.open() as one:
        one.insert_pdf(doc, from_page=n, to_page=n)
        page = one[0]
        page.add_redact_annot(page.rect)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].astype(int)


def left(sheet: Sheet, doc: pymupdf.Document, n: int = 0, dpi: int = 200) -> list[tuple]:
    """(value, letter, box, share of its ink still there) of each letter of a value. The ink is what the
    letter has darker than half way to the paper; it is still there when the copy is as dark."""
    now, zoom, out = pixels(doc, n, dpi), dpi / 72, []
    files = dict(zip(("ArialMT", "Arial-BoldMT", "TimesNewRomanPSMT", "Calibri", "CourierNewPSMT"), FONTS.values()))
    turn = pymupdf.Matrix(sheet.turn)
    letters = sheet.letters()
    with pymupdf.open() as drawn:                         # each letter alone: another line may touch it
        page = drawn.new_page(width=sheet.width, height=sheet.height)
        for _value, letter, _box, (origin, font, size) in letters:
            page.insert_text(origin, letter, fontsize=size, morph=(pymupdf.Point(origin), turn), fontname="F" + font.replace("-", ""),
                             fontfile=files[font])
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    was = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].astype(int)
    for value, letter, box, _how in letters:
        x0, y0, x1, y1 = (max(0, math.floor(box.x0 * zoom)), max(0, math.floor(box.y0 * zoom)),
                          math.ceil(box.x1 * zoom), math.ceil(box.y1 * zoom))
        ink = was[y0:y1, x0:x1] < 128
        if ink.any():
            out.append((value, letter, box, float((now[y0:y1, x0:x1][ink] < 170).mean())))
    return out


def readable(rows: list[tuple], least: float = 0.25) -> list[tuple]:
    return [r for r in rows if r[3] > least]


def names_page(font: str, size: float = 11, **how) -> Sheet:
    """The 22 names in one font, one to a line."""
    rows = [(60, 60 + 32 * k, f"Client : {name}, compte 14328, solde du mois.", font, size) for k, name in enumerate(NAMES)]
    return Sheet(rows, list(NAMES), **how)


STATEMENT = ("Claire Vernolle", "Paul Durand", "14328", "0009-4477-12", "FR48 3000 4000 0100 0000 1432 845",
             "12 rue des Lilas", "75012 PARIS", "12/03/1961", "claire.vernolle@mail.test", "06 12 34 56 78")
GIVEN = ("Mme Claire VERNOLLE", "Paul Durand", "14328", "0009-4477-12", "FR48 3000 4000 0100 0000 1432 845",
         "12 rue des Lilas", "75012 PARIS", "12/03/1961", "claire.vernolle@mail.test", "06 12 34 56 78")


def statement(font: str = "arial", size: float = 10, k: int = 0, **how) -> Sheet:
    """A full page of an ordinary statement; ``k`` changes its figures."""
    text = [(330, 110, "Mme Claire VERNOLLE"), (330, 124, "12 rue des Lilas"), (330, 138, "75012 PARIS"),
            (40, 60, "BANQUE DU MODELE"), (40, 74, "Agence principale, 1 place du Marché"),
            (40, 190, "Relevé de situation du compte n° 14328 au 31/12/2025"),
            (40, 215, "Votre conseiller : Paul Durand"), (40, 230, "IBAN : FR48 3000 4000 0100 0000 1432 845"),
            (40, 245, "Chère Madame Vernolle, née le 12/03/1961, voici votre relevé."),
            (40, 260, "Courriel claire.vernolle@mail.test, téléphone 06 12 34 56 78")]
    for x, t in ((40, "Support"), (170, "Code ISIN"), (290, "Nombre de parts"), (400, "Valeur"), (480, "Montant (€)")):
        text.append((x, 295, t))
    for n in range(20):
        for x, t in ((40, f"Fonds Monde {n + 1}"), (170, "FR0010315770"), (290, f"{125 + n + k},4567"), (400, "9,97"),
                     (480, f"{1 + n} {250 + n + k},75")):
            text.append((x, 312 + 16 * n, t))
    text += [(40, 660, "Contrat 0009-4477-12, souscripteur : Claire Vernolle"),
             (40, 676, "Ce document ne constitue pas une offre de vente. Les performances passées ne préjugent pas des"),
             (40, 690, "performances futures. Les frais de gestion sont prélevés chaque trimestre sur le contrat."),
             (40, 810, f"Page {k + 1}, document édité par la banque pour son client.")]
    return Sheet([(x, y, t, font, size) for x, y, t in text], list(STATEMENT), **how)


TIGHT = ("Élodie ÇÂPRÎGNY", "Îngrid Quéjygpé", "9 quai de l'Église", "(47811)")
TIGHT_GIVEN = ("Élodie ÇÂPRÎGNY", "Îngrid Quéjygpé", "9 quai de l'Église", "47811")


def tight(font: str, size: float, lead: float, **how) -> Sheet:
    """Blocks of three lines, the value in the middle one, between tall letters, descenders and accents;
    ``lead``: from one line to the next, in sizes."""
    over = ("Gérant jugé (épargne) payé, gage hypothèque, juge appelé", "Ces pages, jugées trop longues, ajoutent Âge, Élan, Ôté")
    under = ("ÉÂ bâtiment théâtre hôtel Île-de-France, dit le règlement", "blé fédéral dette Élève tâche Début haute hôte filleul")
    rows, y = [], 60.0
    for k in range(12):
        value = TIGHT[k % 4]
        middle = (f"Le client {value} habite ici depuis", f"{value}", f"Dossier de {value}, solde payé")[k % 3]
        rows += [(50, y, over[k % 2], font, size), (50, y + lead * size, middle, font, size),
                 (50, y + 2 * lead * size, under[k % 2], font, size)]
        y += 2 * lead * size + 2.4 * size + 10
    return Sheet(rows, list(TIGHT), **how)


def spoiled(sheet: Sheet, doc: pymupdf.Document, dpi: int = 200) -> float:
    """The share of the ink of the other lines that the copy lost."""
    with sheet.text() as drawn:
        pix = drawn[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
        lines = [[pymupdf.Rect(c["bbox"]) for span in line["spans"] for c in span["chars"] if not c["c"].isspace()]
                 for block in drawn[0].get_text("rawdict")["blocks"] for line in block.get("lines", ())
                 if not any(plain(v) in plain("".join(c["c"] for span in line["spans"] for c in span["chars"]))
                            for v in sheet.values)]
    was = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    now, zoom, ink, lost = pixels(doc, 0, dpi), dpi / 72, 0, 0
    for box in itertools.chain(*lines):
        cut = (slice(int(box.y0 * zoom), math.ceil(box.y1 * zoom)), slice(int(box.x0 * zoom), math.ceil(box.x1 * zoom)))
        dark = was[cut] < 90
        ink, lost = ink + int(dark.sum()), lost + int((now[cut][dark] > 200).sum())
    return lost / max(1, ink)
