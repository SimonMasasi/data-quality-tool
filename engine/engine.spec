# PyInstaller spec for the engine sidecar. Build with scripts/build-engine.sh.
#
# onedir, not onefile: onefile unpacks ~200 MB to a temp dir on every launch,
# which adds seconds to startup. The Tauri bundle ships this folder as a resource.
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

datas, binaries, hiddenimports = [], [], []

# Packages whose native libs, data files or lazily imported submodules the
# default analysis misses. `--self-check` in CI catches anything still missing.
for pkg in ("duckdb", "polars", "pyarrow", "rapidfuzz", "sqlglot", "oracledb"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("sklearn.ensemble")
# keyring discovers its OS backends through entry points, which live in metadata.
datas += copy_metadata("keyring")

a = Analysis(
    ["packaging/entry.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="dq-engine",
    console=True,  # stdio is the handshake channel; the shell hides the window on Windows
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="dq-engine", upx=False)
