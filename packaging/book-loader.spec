# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for the standalone book-loader folder build.
# Run through Pixi so sys.prefix is the Pixi environment:  pixi run build

import json
import re
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parent
ENV = Path(sys.prefix).resolve()
LIB = ENV / "lib"
STAGE = ROOT / "build" / "stage"

if not (ENV / "conda-meta").is_dir():
    raise SystemExit(f"Not a Pixi/conda environment: {ENV}. Use `pixi run build`.")

if STAGE.exists():
    shutil.rmtree(STAGE)
STAGE.mkdir(parents=True)

# --- Native libraries WeasyPrint opens by name (see weasyprint/text/ffi.py) ---
# PyInstaller follows each library's own dependencies (cairo, glib, freetype,
# fribidi, ...) automatically. Only the real file is bundled; names that are
# symlinks in the environment are recorded as aliases for the runtime hook, so
# each library is loaded exactly once.
WEASYPRINT_DYLIBS = [
    "libgobject-2.0.0.dylib",
    "libpango-1.0.dylib",
    "libharfbuzz.0.dylib",
    "libharfbuzz-subset.0.dylib",
    "libharfbuzz-vector.0.dylib",
    "libfontconfig.1.dylib",
    "libpangoft2-1.0.dylib",
]

binaries = []
aliases = {}
for name in WEASYPRINT_DYLIBS:
    src = LIB / name
    if not src.exists():
        raise SystemExit(f"Missing native library in Pixi environment: {src}")
    real = src.resolve()
    binaries.append((str(real), "."))
    if real.name != name:
        aliases[name] = real.name

alias_file = STAGE / "book_loader_dylib_aliases.json"
alias_file.write_text(json.dumps(aliases, indent=2, sort_keys=True))

# --- fontconfig configuration ---
# Copy the environment's config, resolving conf.d symlinks, and replace cache
# locations (one of which is an absolute path into .pixi/) with a user cache.
fc_src = ENV / "etc" / "fonts"
fc_dst = STAGE / "etc" / "fonts"
(fc_dst / "conf.d").mkdir(parents=True)
for conf_file in sorted((fc_src / "conf.d").iterdir()):
    if conf_file.suffix == ".conf":
        shutil.copy(conf_file, fc_dst / "conf.d" / conf_file.name)

fonts_conf = (fc_src / "fonts.conf").read_text()
fonts_conf = re.sub(r"\s*<cachedir[^>]*>[^<]*</cachedir>", "", fonts_conf)
fonts_conf = fonts_conf.replace(
    "</fontconfig>",
    "\t<cachedir>~/Library/Caches/book-loader/fontconfig</cachedir>\n</fontconfig>",
)
if str(ENV) in fonts_conf:
    raise SystemExit("fonts.conf still references the Pixi environment")
(fc_dst / "fonts.conf").write_text(fonts_conf)

datas = [
    (str(alias_file), "."),
    (str(fc_dst), "etc/fonts"),
    *copy_metadata("book-loader"),  # cli.py reads its version from metadata
]

# WeasyPrint is imported lazily (only when converting), so list it explicitly.
hiddenimports = collect_submodules("book_loader") + collect_submodules("weasyprint")

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[str(ROOT / "packaging" / "hooks")],
    runtime_hooks=[str(ROOT / "packaging" / "pyi_rth_book_loader.py")],
    excludes=["tkinter", "_tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="book-loader",
    console=True,
    strip=False,
    upx=False,
    target_arch="arm64",
    codesign_identity=None,  # ad-hoc signature, applied by PyInstaller
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="book-loader",
)
