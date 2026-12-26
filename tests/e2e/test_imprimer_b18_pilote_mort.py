"""The child that talks to the printers dies between two calls (a driver that crashes, a program ended
in the task manager): the next printing starts another one. No printer is asked anything here."""

from __future__ import annotations

import os
import time

import psutil
import pytest

from app.engine import imprimer
from app.engine.document import DocumentError


@pytest.fixture
def child():
    imprimer._end_pool()
    pid = imprimer._call(os.getpid)
    assert pid != os.getpid(), "precondition: the printers are asked in another process"
    yield psutil.Process(pid)
    imprimer._end_pool()


def test_another_child_takes_the_place_of_the_dead_one(child):
    child.kill()
    child.wait(10)
    time.sleep(1)
    said = []
    for _ in range(3):              # one refusal is fair, the ones after it are not
        try:
            assert imprimer._call(os.getpid) != child.pid
            return
        except DocumentError as error:
            said.append(error.code)
        except Exception as error:
            said.append(type(error).__name__)
    raise AssertionError(f"no printer answers any more until PurePDF is started again: {said}")
