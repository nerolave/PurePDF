"""PDF documents for the tests of step 45 (struck and highlighted text).

``old_keys_pdf()`` gives a PDF written by the editor at commit 91b7f71, before step 45: one page of
595 x 842 points holding two texts of the tool Texte, the first of version 1 (« Version un »,
underlined, at 72, 120), the second of version 2 (« Bonjour gras et\nsouligné », three passages,
at 72, 300). Their keys ``EditeurPDFTexte`` have no ``strike`` nor ``highlight``. It was made by
``textlayer.add`` of 91b7f71 on a blank page, identifiers drawn as 0...04 and 0...05, then
``tobytes(garbage=3, deflate=True)``, and is kept here as it came out, in base 64.
"""

from __future__ import annotations

import base64

import pymupdf

OLD_V1_TEXT = "Version un"
OLD_V2_TEXT = "Bonjour gras et\nsouligné"
OLD_V1_FIELDS = {"v", "id", "text", "font", "font_name", "size", "color", "bold", "italic", "underline",
                 "align", "line_height", "x", "y", "rotation", "rect"}
OLD_RUN_FIELDS = {"text", "font", "font_name", "size", "color", "bold", "italic", "underline"}

_OLD_KEYS_PDF = (
    "JVBERi0xLjcKJcK1wrYKJSBXcml0dGVuIGJ5IE11UERGIDEuMjguNgoKMSAwIG9iago8PC9UeXBlL0NhdGFsb2cvUGFnZXMgMiAw"
    "IFIvSW5mbzw8L1Byb2R1Y2VyKE11UERGIDEuMjguNik+Pj4+CmVuZG9iagoKMiAwIG9iago8PC9UeXBlL1BhZ2VzL0NvdW50IDEv"
    "S2lkc1szIDAgUl0+PgplbmRvYmoKCjMgMCBvYmoKPDwvVHlwZS9QYWdlL01lZGlhQm94WzAgMCA1OTUgODQyXS9Sb3RhdGUgMC9S"
    "ZXNvdXJjZXMgOSAwIFIvUGFyZW50IDIgMCBSL0NvbnRlbnRzWzggMCBSIDE1IDAgUl0+PgplbmRvYmoKCjQgMCBvYmoKPDwvRm9u"
    "dDw8L0UwNEYwIDUgMCBSPj4+PgplbmRvYmoKCjUgMCBvYmoKPDwvVHlwZS9Gb250L1N1YnR5cGUvVHlwZTEvQmFzZUZvbnQvSGVs"
    "dmV0aWNhL0VuY29kaW5nL1dpbkFuc2lFbmNvZGluZz4+CmVuZG9iagoKNiAwIG9iago8PC9UeXBlL1hPYmplY3QvU3VidHlwZS9G"
    "b3JtL0JCb3hbMCAwIDU5NSA4NDJdL01hdHJpeFsxIDAgMCAxIDAgMF0vUmVzb3VyY2VzIDQgMCBSL0xlbmd0aCAxNTkvRmlsdGVy"
    "L0ZsYXRlRGVjb2RlPj4Kc3RyZWFtCnjapU5BCsIwELzvK+YDrptNk1gQD0L1XM0PxApiD62Hgq83IZCDCB7cwM5kZzaZCfsIQZxz"
    "u+S2wEiCV+ZPEpZc+MT5BlNonQlWlVUtKBcUz63LD49Yd9IckqcpUhywdd67oMH61g/+ukO8f3OpZOXvTEYtW6c/QwVXolAX0RNo"
    "oqBpx7EGjGTshtt6fxBvGiyUfk7ndMSZenoDAEhGuAplbmRzdHJlYW0KZW5kb2JqCgo3IDAgb2JqCjw8L1R5cGUvWE9iamVjdC9T"
    "dWJ0eXBlL0Zvcm0vQkJveFswIDAgNTk1IDg0Ml0vTWF0cml4WzEgMCAwIDEgMCAwXS9SZXNvdXJjZXM8PC9YT2JqZWN0PDwvZnVs"
    "bHBhZ2UgNiAwIFI+Pj4+L0xlbmd0aCAyMC9FZGl0ZXVyUERGVGV4dGUoeyJ2IjoxLCJpZCI6IjAwMDAwMDAwMDAwMDAwMDAwMDAw"
    "MDAwMDAwMDAwMDA0IiwidGV4dCI6IlZlcnNpb24gdW4iLCJmb250IjoiaGVsdiIsImZvbnRfbmFtZSI6IkhlbHZldGljYSIsInNp"
    "emUiOjE0LjAsImNvbG9yIjoiIzAwMDAwMCIsImJvbGQiOmZhbHNlLCJpdGFsaWMiOmZhbHNlLCJ1bmRlcmxpbmUiOnRydWUsImFs"
    "aWduIjoiZ2F1Y2hlIiwibGluZV9oZWlnaHQiOjEuMCwieCI6NzIuMCwieSI6MTIwLjAsInJvdGF0aW9uIjowLCJyZWN0IjpbNzEu"
    "NDIsMTIzLjg0NCwxMzkuMzQsMTM3LjE1XX0pL0ZpbHRlci9GbGF0ZURlY29kZT4+CnN0cmVhbQp4nNNPK83JKUhMT1VwyQcAHKQE"
    "UwplbmRzdHJlYW0KZW5kb2JqCgo4IDAgb2JqCjw8L0xlbmd0aCAyNC9GaWx0ZXIvRmxhdGVEZWNvZGU+PgpzdHJlYW0KeJxTKFTQ"
    "T6tyK8o1UHDJVwhUAAAnQAR6CmVuZHN0cmVhbQplbmRvYmoKCjkgMCBvYmoKPDwvWE9iamVjdDw8L2Z6RnJtMCA3IDAgUi9mekZy"
    "bTEgMTQgMCBSPj4+PgplbmRvYmoKCjEwIDAgb2JqCjw8L0ZvbnQ8PC9FMDRGMCA1IDAgUi9FMDRGMSAxMSAwIFIvRTA0RjIgMTIg"
    "MCBSPj4+PgplbmRvYmoKCjExIDAgb2JqCjw8L1R5cGUvRm9udC9TdWJ0eXBlL1R5cGUxL0Jhc2VGb250L0hlbHZldGljYS1Cb2xk"
    "L0VuY29kaW5nL1dpbkFuc2lFbmNvZGluZz4+CmVuZG9iagoKMTIgMCBvYmoKPDwvVHlwZS9Gb250L1N1YnR5cGUvVHlwZTEvQmFz"
    "ZUZvbnQvVGltZXMtUm9tYW4vRW5jb2RpbmcvV2luQW5zaUVuY29kaW5nPj4KZW5kb2JqCgoxMyAwIG9iago8PC9UeXBlL1hPYmpl"
    "Y3QvU3VidHlwZS9Gb3JtL0JCb3hbMCAwIDU5NSA4NDJdL01hdHJpeFsxIDAgMCAxIDAgMF0vUmVzb3VyY2VzIDEwIDAgUi9MZW5n"
    "dGggMjM5L0ZpbHRlci9GbGF0ZURlY29kZT4+CnN0cmVhbQp42q2RzU7DMAyA73kKvwDBdlLbkxCHSRvnQV4ATS0SYoeOw6Q9/ZwV"
    "dR3qxGHkYDv+iT/HPSwLIJR9FdsqDkDo6ljt74AR64Hfev8BNJijD+FhtMaY8tmChlPELP7mDh5XmNeek4dQ6eAps3TSyrt02ig/"
    "Q/mcy2KskbuZiHOkJDNQdNVOVFlI0wXH4xLJlK5x7D6cxiJjnsFhIJvgNJrPDVcFNgH6Pzdn/7M5zDEZ36LSVHcmW1mIStsuJoSh"
    "Dz+z+WiOYwK7QEqRx/tX8H4GhxDNqRFeX+AtDKXqWciRmTHVuuSfg1PfjdoTqYCSbAplbmRzdHJlYW0KZW5kb2JqCgoxNCAwIG9i"
    "ago8PC9UeXBlL1hPYmplY3QvU3VidHlwZS9Gb3JtL0JCb3hbMCAwIDU5NSA4NDJdL01hdHJpeFsxIDAgMCAxIDAgMF0vUmVzb3Vy"
    "Y2VzPDwvWE9iamVjdDw8L2Z1bGxwYWdlIDEzIDAgUj4+Pj4vTGVuZ3RoIDIwL0VkaXRldXJQREZUZXh0ZSh7InYiOjIsImlkIjoi"
    "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDUiLCJ0ZXh0IjoiQm9uam91ciBncmFzIGV0XFxuc291bGlnblwzNTEiLCJm"
    "b250IjoiaGVsdiIsImZvbnRfbmFtZSI6IkhlbHZldGljYSIsInNpemUiOjE0LjAsImNvbG9yIjoiIzAwMDAwMCIsImJvbGQiOmZh"
    "bHNlLCJpdGFsaWMiOmZhbHNlLCJ1bmRlcmxpbmUiOmZhbHNlLCJhbGlnbiI6ImdhdWNoZSIsImxpbmVfaGVpZ2h0IjoxLjAsIngi"
    "OjcyLjAsInkiOjMwMC4wLCJyb3RhdGlvbiI6MCwicmVjdCI6WzcxLjQ2LDMwNy41MzIsMTcyLjIxOCwzNDIuNTQyXSwicnVucyI6"
    "W3sidGV4dCI6IkJvbmpvdXIgIiwiZm9udCI6ImhlbHYiLCJmb250X25hbWUiOiJIZWx2ZXRpY2EiLCJzaXplIjoxNC4wLCJjb2xv"
    "ciI6IiMwMDAwMDAiLCJib2xkIjpmYWxzZSwiaXRhbGljIjpmYWxzZSwidW5kZXJsaW5lIjpmYWxzZX0seyJ0ZXh0IjoiZ3JhcyIs"
    "ImZvbnQiOiJoZWx2IiwiZm9udF9uYW1lIjoiSGVsdmV0aWNhIiwic2l6ZSI6MTQuMCwiY29sb3IiOiIjMDAwMDAwIiwiYm9sZCI6"
    "dHJ1ZSwiaXRhbGljIjpmYWxzZSwidW5kZXJsaW5lIjpmYWxzZX0seyJ0ZXh0IjoiIGV0XFxuc291bGlnblwzNTEiLCJmb250Ijoi"
    "dGlybyIsImZvbnRfbmFtZSI6IlRpbWVzIiwic2l6ZSI6MTguMCwiY29sb3IiOiIjY2MwMDAwIiwiYm9sZCI6ZmFsc2UsIml0YWxp"
    "YyI6ZmFsc2UsInVuZGVybGluZSI6dHJ1ZX1dfSkvRmlsdGVyL0ZsYXRlRGVjb2RlPj4Kc3RyZWFtCnic008rzckpSExPVXDJBwAc"
    "pARTCmVuZHN0cmVhbQplbmRvYmoKCjE1IDAgb2JqCjw8L0xlbmd0aCAyNC9GaWx0ZXIvRmxhdGVEZWNvZGU+PgpzdHJlYW0KeJxT"
    "KFTQT6tyK8o1VHDJVwhUAAAnRwR7CmVuZHN0cmVhbQplbmRvYmoKCnhyZWYKMCAxNgowMDAwMDAwMDAwIDY1NTM1IGYgCjAwMDAw"
    "MDAwNDIgMDAwMDAgbiAKMDAwMDAwMDEyMCAwMDAwMCBuIAowMDAwMDAwMTcyIDAwMDAwIG4gCjAwMDAwMDAyODYgMDAwMDAgbiAK"
    "MDAwMDAwMDMyOCAwMDAwMCBuIAowMDAwMDAwNDE3IDAwMDAwIG4gCjAwMDAwMDA3MjUgMDAwMDAgbiAKMDAwMDAwMTIyMCAwMDAw"
    "MCBuIAowMDAwMDAxMzEyIDAwMDAwIG4gCjAwMDAwMDEzNzIgMDAwMDAgbiAKMDAwMDAwMTQ0MSAwMDAwMCBuIAowMDAwMDAxNTM2"
    "IDAwMDAwIG4gCjAwMDAwMDE2MjggMDAwMDAgbiAKMDAwMDAwMjAxOCAwMDAwMCBuIAowMDAwMDAyOTQ3IDAwMDAwIG4gCgp0cmFp"
    "bGVyCjw8L1NpemUgMTYvUm9vdCAxIDAgUi9JRFs8QzJCQzU2NTcxNkMzOTkyQTZDQzM4RUMyQkZDM0FDMzg+PDg4REUwMEVBMTYx"
    "NDFFNjZFNzQyMDlEMzc1OUM0M0I2Pl0+PgpzdGFydHhyZWYKMzA0MAolJUVPRgo="
)


def old_keys_pdf() -> bytes:
    """The PDF of 91b7f71 with a key of version 1 and one of version 2 (see the module)."""
    return base64.b64decode(_OLD_KEYS_PDF)


def blank_pdf(rotation: int = 0) -> bytes:
    """One blank A4 page, turned by ``rotation``."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    if rotation:
        page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data
