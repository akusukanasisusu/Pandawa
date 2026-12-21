# PyInstaller recipe for the standalone Pandawa app.
#
#   pip install -e . pyinstaller
#   pyinstaller packaging/pandawa.spec      ->  dist/Pandawa.exe (dist/Pandawa elsewhere)
#
# One file, no install: it carries its own Python and the dashboard files.
import os

from PyInstaller.utils.hooks import collect_data_files

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

datas = [(os.path.join(ROOT, "src", "pandawa", "web"), os.path.join("pandawa", "web"))]
try:
    datas += collect_data_files("tzdata")  # timezone database (installed on Windows only)
except Exception:
    pass

a = Analysis(
    [os.path.join(SPECPATH, "pandawa_app.py")],
    pathex=[os.path.join(ROOT, "src")],
    datas=datas,
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Pandawa",
    console=True,  # the window is how you see the address and how you stop the app
    upx=False,
)
