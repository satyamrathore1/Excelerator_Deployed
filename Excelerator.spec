# -*- mode: python ; coding: utf-8 -*-
"""
Excelerator.spec
----------------
PyInstaller build recipe for Excelerator.

Streamlit is awkward to freeze: it loads its own static web assets at runtime,
reads its version from package metadata, and pulls in a lot of lazily-imported
submodules that PyInstaller's static analysis misses. collect_all() +
copy_metadata() below handle all three. pywebview needs the same treatment
for its Windows backend (edgechromium, via pythonnet).

Built as ONEDIR (not onefile) on purpose:
  - onefile unpacks ~200MB to a temp dir on every launch (slow, and some
    corporate AV scanners flag the behaviour),
  - onedir starts much faster and is easy to zip and share as-is.

Build with:   python -m PyInstaller Excelerator.spec --noconfirm
Or just run:  build_exe.bat
"""

from PyInstaller.utils.hooks import collect_all, copy_metadata

datas = []
binaries = []
hiddenimports = []

# Packages that need their data files / submodules pulled in wholesale.
for pkg in ("streamlit", "openpyxl", "reportlab", "requests", "altair", "pyarrow",
            "webview", "psutil", "clr_loader", "pythonnet"):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception as exc:  # a missing optional package shouldn't kill the build
        print(f"[Excelerator.spec] skipping collect_all({pkg}): {exc}")

# Streamlit (and pywebview) check their own installed version at import time,
# which needs the dist-info metadata to be present in the bundle.
for pkg in ("streamlit", "openpyxl", "reportlab", "requests", "pywebview"):
    try:
        datas += copy_metadata(pkg)
    except Exception as exc:
        print(f"[Excelerator.spec] skipping copy_metadata({pkg}): {exc}")

# Our own modules, placed at the bundle root so app.py can import them.
datas += [
    ("app.py", "."),
    ("config.py", "."),
    ("gcloud_ops.py", "."),
    ("report_builder.py", "."),
    ("pdf_builder.py", "."),
    ("settings.py", "."),
    ("hosted.py", "."),
    ("excelerator.ico", "."),
]

hiddenimports += [
    "streamlit.web.cli",
    "streamlit.runtime.scriptrunner.magic_funcs",
    "config",
    "gcloud_ops",
    "report_builder",
    "pdf_builder",
    "settings",
    "hosted",
    # pywebview's Windows backend is resolved dynamically at runtime, which
    # PyInstaller's static import scan can miss.
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "webview.platforms.mshtml",
    "clr",
]

a = Analysis(
    ["run_excelerator.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # tkinter is deliberately NOT excluded - it's used for the small native
    # error dialogs when startup fails (e.g. no free port, missing files),
    # so those failures are visible instead of silently doing nothing.
    excludes=["matplotlib", "PyQt5", "PySide2", "notebook", "IPython"],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Excelerator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # no black terminal window behind the app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="excelerator.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Excelerator",
)
