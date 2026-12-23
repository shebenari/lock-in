# -*- mode: python ; coding: utf-8 -*-

import os


# SPECPATH задаёт PyInstaller (папка .spec-файла). Fallback — текущая папка,
# чтобы сборка не зависела от того, откуда запущен PyInstaller.
here = os.path.abspath(globals().get("SPECPATH") or os.getcwd())
icon_path = os.path.join(here, "app.ico")

if not os.path.isfile(icon_path):
    raise SystemExit(f"[IP_Inspector.spec] app.ico not found: {icon_path}")

a = Analysis(
    [os.path.join(here, "main.py")],
    pathex=[here],
    binaries=[],
    # app.ico кладём в корень бандла: в onedir он окажется в _internal/app.ico,
    # откуда его находит sys._MEIPASS/app.ico.
    datas=[
        (os.path.join(here, "web"), "web"),
        (os.path.join(here, "read_nodes.ps1"), "."),
        (icon_path, "."),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Пилот WebView2: окно работает через edgechromium (pythonnet), поэтому
    # Qt WebEngine в бандл не нужен. Веб-интерфейс остаётся file://.
    # LOCKIN_WEBVIEW_GUI=qt в этой сборке недоступен: pywebview без Qt
    # откатывается на WinForms/edgechromium (qt-переключатель — для исходников).
    excludes=[
        "PyQt6",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "PyQt6.QtWidgets",
        "PyQt6.QtWebChannel",
        "PyQt6.QtWebEngineCore",
        "PyQt6.QtWebEngineWidgets",
        "PyQt5",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LOCK.IN",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LOCK.IN",
)
