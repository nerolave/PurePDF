"""Routes of the editor, discovered automatically.

Extension contract, server side (cadre_initial.md, "Le contrat d'extension"):

* Routes: every module of this package that exposes ``router`` (a FastAPI
  ``APIRouter``) is included at start up, without editing any file of the base.
  Its paths start with ``/api/`` (for example ``POST /api/pages/rotate``): the
  server then requires the launch token (header ``X-Editor-Token``) and a local
  ``Host`` header on them. A route that changes the document calls
  ``app.engine.document.apply(name, fn)`` and returns ``document.info()``.
* Errors: raise ``app.engine.document.DocumentError(code, detail)``; the page
  receives ``{"error": code, "detail": detail}`` and shows its French message.
* Scripts of the page: every ``app/static/*.js`` except ``core.js`` is listed by
  ``GET /api/modules`` and loaded by the page after ``core.js`` (see the head of
  ``core.js`` for the ``Editor`` API).
* Hooks before save: ``app.engine.document.before_save(fn)``.

``include_routers`` is the single discovery code: ``create_app`` calls it with
this package and with any extra package given to it (the tests use that for a
fake module that lives outside ``app/``).
"""

from __future__ import annotations

import importlib
import pkgutil

from fastapi import FastAPI


def include_routers(app: FastAPI, packages: list[str]) -> list[str]:
    """Include the ``router`` of every module of each package; return the module names."""
    found = []
    for package_name in packages:
        package = importlib.import_module(package_name)
        for module_info in sorted(pkgutil.iter_modules(package.__path__), key=lambda m: m.name):
            if module_info.name.startswith("_"):
                continue
            module = importlib.import_module(f"{package_name}.{module_info.name}")
            router = getattr(module, "router", None)
            if router is not None:
                app.include_router(router)
                found.append(module.__name__)
    return found
