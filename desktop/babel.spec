# PyInstaller spec for Babel.app. Run it through build-macos-app.sh, which
# builds the frontend, the icon and babel_build.json first.
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

DESKTOP = Path(SPECPATH)
ROOT = DESKTOP.parent
BUILD = DESKTOP / "build"
VERSION = "0.1.0"

a = Analysis(
    [str(DESKTOP / "launch.py")],
    pathex=[str(ROOT / "backend")],
    datas=[
        (str(ROOT / "frontend" / "build"), "frontend"),
        (str(BUILD / "babel_build.json"), "."),
    ],
    # uvicorn and the app's routers are imported by name at run time.
    hiddenimports=collect_submodules("uvicorn") + collect_submodules("app"),
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Babel",
    console=False,
    target_arch="arm64",
)
coll = COLLECT(exe, a.binaries, a.datas, name="Babel")
app = BUNDLE(
    coll,
    name="Babel.app",
    icon=str(BUILD / "Babel.icns"),
    bundle_identifier="local.babel.app",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "Babel",
        # Lets macOS show system dialogs (file pickers, menus) in Spanish too.
        "CFBundleLocalizations": ["en", "es"],
        "CFBundleDevelopmentRegion": "en",
        "CFBundleShortVersionString": VERSION,
        "LSApplicationCategoryType": "public.app-category.productivity",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        # The window loads the UI from the app's own server on 127.0.0.1.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
    },
)
