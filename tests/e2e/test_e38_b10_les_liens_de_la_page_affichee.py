"""Step 38, B10: the links of the page shown are asked after every call of the other steps.

After an opening, the scripts of the steps each ask the engine for something (fields, structure,
text layer, the bookmarks of step 38...), and the engine serves them one at a time. liens.js asked
the links of the visible pages one frame later (requestAnimationFrame), so last of all: on the
human's PDF (27 pages) the hand and the tooltip of a link of page 1 came 7.5 to 10.8 s after the
page was shown, while the bookmarks, asked at once, came at 2.6 s (recette 38, point 1).
Expected: the links of the page shown are asked at the opening itself, before the bookmarks.
The order of the two calls of step 38 is read in the timings of the page (no duration judged).
"""

from __future__ import annotations

from fixtures import e38_pdfs

CALLS = """() => performance.getEntriesByType('resource').filter(e => e.name.includes('/api/'))
  .map(e => [e.startTime, e.name.replace(/^https?:\\/\\/[^/]+/, '').split('?')[0]])"""


def test_the_links_of_the_page_shown_are_asked_before_the_bookmarks(page, ui, tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("performance.clearResourceTimings(); performance.setResourceTimingBufferSize(2000)")
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    page.wait_for_function("!!document.querySelector('.page-slot[data-page=\"0\"] .e38-layer')")
    calls = page.evaluate(CALLS)
    starts = {}
    for start, route in calls:
        starts.setdefault(route, start)
    # precondition, read apart: both calls of step 38 were made after this opening
    assert "/api/liens/signets" in starts and "/api/liens/page/0" in starts, calls
    assert starts["/api/liens/page/0"] <= starts["/api/liens/signets"], (
        f"the links of page 1 were asked {starts['/api/liens/page/0'] - starts['/api/liens/signets']:.0f} ms "
        f"after the bookmarks, behind the calls of the other steps: {sorted(calls)}")
