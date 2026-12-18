"""Fix B05 of step 32 (reported out of scope, 2026-11-25): test_e19 failed once under load at its
Ctrl+Y, after Ctrl+Z.

Two causes, each proved here.

1. The application. Editor.api counted a call that changes the document (the counter « changing »
   that holds « Annuler » and « Rétablir », 05/B09) only once its checks were over: the input in
   progress, then the watchers of the modules (« Préparer » writes what it still has to write,
   formprep.js). A Ctrl+Z pressed during those checks was sent at once, beside the gesture, and
   the engine played them in either order. Expected: during the checks, Ctrl+Z says « Une
   opération est en cours » and sends nothing, as during the call itself.

2. The test. After its second deletion, test_e19 waited for the message « Texte supprimé. »
   that the first deletion had already left, then for the label « Ajout de texte » that the
   document already bore before Ctrl+Z: both waits held at once. Under load, Ctrl+Z and Ctrl+Y
   left while the deletion was still running, and the test failed, or passed without having
   undone anything (both refused). Expected: each key is pressed once the gesture before it has
   landed, checked on a state that differs from the one before.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as e19

IN_PROGRESS = "Une opération est en cours\u00a0: attendez qu'elle finisse pour annuler."


def test_ctrl_z_during_the_checks_of_a_gesture_waits_for_it(page, ui):
    e19._open(page, ui)
    e19._add(page, ui, "Annulable")  # something to undo
    assert e19._doc(page)["undo_label"] == "Ajout de texte"
    # a watcher held by the test: the checks of the gesture last until it is let go
    page.evaluate("""() => {
        window.b05Gate = new Promise((go) => { window.b05Go = go; });
        Editor.watchCalls({ before: (path) => path === '/api/pages/rotate' ? window.b05Gate.then(() => true) : true });
        window.b05Rotate = Editor.api('/api/pages/rotate', { json: { pages: [0], delta: 90 } });
    }""")
    sent = []
    page.on("request", lambda r: sent.append(r.url) if "/api/document/undo" in r.url else None)
    page.locator("#viewer").click(position={"x": 4, "y": 4})
    page.keyboard.press("Control+z")
    expect(page.locator(".message.info").last).to_have_text(IN_PROGRESS)
    page.wait_for_timeout(300)
    assert not sent, "Ctrl+Z was sent beside the gesture still in its checks"
    page.evaluate("() => { window.b05Go(); return window.b05Rotate; }")
    page.evaluate("Editor.refresh()")
    page.wait_for_function("Editor.state.doc.undo_label === 'Rotation des pages'")
    assert not sent


def test_undo_and_redo_of_a_deletion_by_the_key_each_wait_for_the_gesture_before(page, ui):
    """The end of test_e19, with each wait on a state the gesture before changes, under a
    latency of the network that made the old waits hold too early."""
    e19._open(page, ui)
    e19._add(page, ui, "Supprimable")
    obj = e19._one(page, "Supprimable")
    e19._hover(page, obj)
    page.mouse.click(*e19._centre(page, obj))
    expect(page.get_by_label(e19.AREA)).to_be_visible()
    page.locator(e19.BLOCK).locator(".e03-grip").click()
    expect(page.locator(e19.BLOCK)).to_be_focused()
    cdp = page.context.new_cdp_session(page)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions",
             {"offline": False, "latency": 150, "downloadThroughput": -1, "uploadThroughput": -1})
    page.keyboard.press("Delete")
    e19.wait_deleted(page)
    page.keyboard.press("Control+z")
    e19.wait_undone(page)
    page.keyboard.press("Control+y")
    e19.wait_redone(page)
    cdp.send("Network.emulateNetworkConditions",
             {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
    assert not [o for o in e19._objects(page) if o["editable"]]
    shown = page.locator(".message").all_inner_texts()
    assert not [m for m in shown if "opération est en cours" in m], shown
