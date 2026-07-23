# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_submodules, collect_data_files

# The frozen app reads its reference JSON from ``sys._MEIPASS/resources`` (see
# main.py), so the whole resources/ folder must be bundled as data.
datas = [('resources', 'resources')]

# mcp (FastMCP), waapi (autobahn/twisted transport) and anyio resolve some
# imports dynamically; collect their submodules so nothing is missing at
# runtime in the one-file build.
hiddenimports = []
for _pkg in ('mcp', 'waapi', 'anyio', 'fastmcp'):
    try:
        hiddenimports += collect_submodules(_pkg)
    except Exception:
        pass
for _pkg in ('mcp', 'fastmcp'):
    try:
        datas += collect_data_files(_pkg)
    except Exception:
        pass


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PyQt5'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WwiseMCP',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
