from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH)
datas = [
    (str(root / "packs"), "packs"),
    (str(root / "assets"), "assets"),
    (str(root / "src" / "coach" / "web" / "templates"), "coach/web/templates"),
    (str(root / "src" / "coach" / "web" / "static"), "coach/web/static"),
    (str(root / "src" / "coach" / "demo" / "vault"), "coach/demo/vault"),
]

a = Analysis(
    [str(root / "src" / "coach" / "desktop.py")],
    pathex=[str(root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=collect_submodules("coach") + collect_submodules("keyring.backends"),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="HoldMyHorses", console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, name="HoldMyHorses")
