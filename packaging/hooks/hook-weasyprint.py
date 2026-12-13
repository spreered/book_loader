"""Replaces pyinstaller-hooks-contrib's WeasyPrint hook.

The contrib hook finds native libraries with ctypes.util.find_library, which
searches system and Homebrew locations rather than the Pixi environment. Here
we collect WeasyPrint's data files only; the spec file collects the native
libraries from the Pixi environment explicitly.
"""

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("weasyprint")
