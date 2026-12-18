"""PurePDF.

Single source of truth for the application version. Bump ``__version__`` to cut a
new build: "1.00", then "1.01", "1.02"... (major.minor, minor on two digits). The
PyInstaller spec reads it into the executable's Windows version resource, and the
window title shows it.
"""

__version__ = "1.44"
