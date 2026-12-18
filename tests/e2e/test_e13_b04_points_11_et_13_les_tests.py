"""Step 13, defect B04: the capture tests of points 11 and 13 judged nothing.

Defect: in ``tests/e2e/test_e13_protection_page.py`` the Edge test passed for a white
capture without a password prompt and without the banner of limited permissions, and the
real window test judged only the size of its PNG files.

Expected (recipe 13, points 11 and 13): the judgements are named functions of that module,
each comparing a capture with a reference taken in the same run (same file without
password, same file without restriction, same page without watermark, the task before it
is opened), and the two capture tests call them. This test feeds them made up images
that must be refused (a white page, an image without banner, a PNG 1000 px wide, light
equal to dark, no panel) and images drawn like the real ones that must be accepted.
"""

from __future__ import annotations

import numpy as np
import pymupdf
import pytest

import test_e13_protection_page as M

W, H = 1280, 900
JUDGES = ("edge_asks_the_password", "edge_shows_the_permission_banner", "watermark_is_shown",
          "capture_is_1440_wide", "themes_differ", "panel_is_shown")


def png(img: np.ndarray) -> bytes:
    img = np.ascontiguousarray(img.astype(np.uint8))
    pix = pymupdf.Pixmap(pymupdf.csRGB, img.shape[1], img.shape[0], img.tobytes(), False)
    return pix.tobytes("png")


def canvas(value=255, w=W, h=H) -> np.ndarray:
    return np.full((h, w, 3), value, dtype=np.uint8)


def viewer(banner=False, red=False) -> np.ndarray:
    """Edge's viewer drawn roughly: a bar, a grey back, a white page, optional banner and red text."""
    img = canvas(229)
    img[:40] = 247
    img[85:, 243:1037] = 255
    img[200:215, 340:520] = 0  # a line of text
    if banner:
        img[41:77] = 245
        img[52:66, 40:660:3] = 30  # its sentence
    if red:
        img[400:460, 400:900] = (230, 30, 30)
    return img


def prompt() -> np.ndarray:
    img = canvas(161)
    img[:40] = 170
    img[332:568, 440:840] = 255
    img[360:378, 464:680:2] = 40
    return img


def module_judge(name):
    judge = getattr(M, name, None)
    assert callable(judge), f"test_e13_protection_page.{name} is missing"
    return judge


def test_the_judges_exist():
    assert [n for n in JUDGES if not callable(getattr(M, n, None))] == []


def test_password_prompt_judged_against_the_file_without_password():
    judge = module_judge("edge_asks_the_password")
    reference = png(viewer())
    assert not judge(png(canvas(255)), reference)  # a white page
    assert not judge(reference, reference)  # the page shown, no prompt
    assert not judge(png(viewer(banner=True)), reference)
    assert judge(png(prompt()), reference)


def test_banner_judged_against_the_file_without_restriction():
    judge = module_judge("edge_shows_the_permission_banner")
    reference = png(viewer())
    assert not judge(png(canvas(255)), reference)
    assert not judge(reference, reference)  # an image without banner
    assert not judge(png(prompt()), reference)
    assert judge(png(viewer(banner=True)), reference)


def test_watermark_judged_against_the_page_without_it():
    judge = module_judge("watermark_is_shown")
    reference = png(viewer(banner=True))
    assert not judge(png(canvas(255)), reference)
    assert not judge(reference, reference)
    assert not judge(png(viewer(banner=True, red=True)), png(viewer(banner=True, red=True)))
    assert judge(png(viewer(banner=True, red=True)), reference)


@pytest.mark.parametrize("width,ratio,accepted", [(1000, 1.0, False), (1440, 1.0, True),
                                                  (1440, 1.5, False), (2160, 1.5, True)])
def test_capture_width(width, ratio, accepted):
    judge = module_judge("capture_is_1440_wide")
    assert judge(png(canvas(200, w=width, h=200)), ratio) is accepted


def test_light_and_dark_must_differ():
    judge = module_judge("themes_differ")
    light = viewer()
    assert not judge(png(light), png(light))
    assert not judge(png(canvas(255)), png(canvas(255)))
    dark = 255 - light
    assert judge(png(light), png(dark))


def test_panel_judged_against_the_capture_before_the_task():
    judge = module_judge("panel_is_shown")
    box = {"x": 900, "y": 60, "width": 360, "height": 700}
    before = viewer()
    assert not judge(png(before), png(before), box)
    assert not judge(png(canvas(255)), png(canvas(255)), box)
    after = before.copy()
    after[60:760, 900:1260] = 250
    after[100:700:20, 920:1240] = 60  # labels and fields
    assert judge(png(after), png(before), box)
