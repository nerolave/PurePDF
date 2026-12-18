"""B30: the children of the reading (ProcessPoolExecutor of ``_apart``) stayed in ``_pools`` until
the interpreter emptied its modules; destroyed then, each executor ran its callback once
``concurrent.futures.process.mp`` was already None, and the output of the process ended on
« Exception ignored ... 'NoneType' object has no attribute 'util' » (the proof of step 33).

The order in which Python empties its modules changes with what was imported; the test makes it
the bad one on purpose: a handler registered before the engine is imported runs after the
engine's own exit handlers, and sets ``mp`` to None as the emptying of the modules would; the
manager threads are kept alive, so that the callback of each executor runs when it is destroyed."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHILD = """
import atexit, os
import concurrent.futures.process as cfp

def modules_emptied():
    cfp.mp = None  # as when the interpreter has already emptied multiprocessing

atexit.register(modules_emptied)  # registered first: runs after the handlers of the engine
from app.engine import selection
selection._apart("read", os.getpid)
selection._apart("tables", os.getpid)
assert set(selection._pools) == {"read", "tables"}
import sys
# the manager threads outlive their executor, as in the full suite (which keeps them is not known):
# the callback of each executor then runs when the executor itself is destroyed
sys.kept_threads = [pool._executor_manager_thread for pool in selection._pools.values()]
print("children started")
"""


def test_the_children_of_the_reading_are_ended_before_the_modules_are_emptied():
    import os
    # the child gets the path of this process: under the Python of the machine, conftest.py put
    # the site-packages of the .venv in sys.path, which a child would not inherit (as for B22)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    run = subprocess.run([sys.executable, "-c", CHILD], cwd=ROOT, env=env, capture_output=True, text=True,
                         timeout=120)
    assert run.returncode == 0, run.stderr
    assert "children started" in run.stdout, run.stdout + run.stderr
    assert "Exception ignored" not in run.stderr, run.stderr
