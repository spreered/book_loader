"""PyInstaller runtime hook: make WeasyPrint use only the bundled native stack.

Runs before any application code inside the frozen binary.

* WeasyPrint opens Pango/GObject/HarfBuzz/fontconfig with cffi by bare file
  name (e.g. "libpango-1.0.dylib"). A bare name would be resolved by the
  system loader, which could pick up Homebrew or other copies. We redirect
  bare names to the bundled file (via the alias map written at build time),
  and refuse bare names that are not bundled so WeasyPrint falls through to
  its next candidate instead of loading a system library.
* fontconfig is pointed at the bundled configuration, which reads macOS
  system fonts and keeps its cache under ~/Library/Caches/book-loader.
"""

import json
import os
import sys

_bundle = getattr(sys, "_MEIPASS", None)

if _bundle:
    _fc_dir = os.path.join(_bundle, "etc", "fonts")
    if os.path.isdir(_fc_dir):
        os.environ["FONTCONFIG_PATH"] = _fc_dir
        os.environ["FONTCONFIG_FILE"] = os.path.join(_fc_dir, "fonts.conf")

    try:
        with open(os.path.join(_bundle, "book_loader_dylib_aliases.json")) as fh:
            _aliases = json.load(fh)
    except OSError:
        _aliases = {}

    import cffi

    _original_dlopen = cffi.FFI.dlopen

    def _bundled_dlopen(self, name, flags=0):
        if isinstance(name, str) and "/" not in name:
            target = os.path.join(_bundle, _aliases.get(name, name))
            if not os.path.exists(target):
                raise OSError(f"{name}: not bundled with book-loader")
            name = target
        return _original_dlopen(self, name, flags)

    cffi.FFI.dlopen = _bundled_dlopen
