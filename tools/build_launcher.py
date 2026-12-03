#!/usr/bin/env python3
"""Freeze tools/hsg_launcher.py into one windowed exe with PyInstaller.

usage: .venv/Scripts/python.exe tools/build_launcher.py [--out dist] [--clean]

Needs PyInstaller in the Python you run this with (python -m pip install pyinstaller).
Result: <out>/HotShotsGolfLauncher.exe (default dist/, which git ignores).

Bundled inside the exe:
  tools/build_ultimate_data.py and tools/jp127_english.py   Ultimate setup (--ultimate-setup)
  translations/jp127/message_text.tsv                       English table for the JP strings
  translations/jp127/rare_labels.dxt5.z                     English rare/normal label (char select)
  translations/jp127/capsule_labels.tsv + .rgba.z           English capsule machine labels
  translations/jp127/grind_labels.rgba.z                    Ticket Pts / Tickets results labels
  external/ps3recomp/tools/pkg_extract.py (when present)    PKG extractor (--pkg-extract)
  work/keys/ps3keys.json (git-ignored)                      Sony's public PS3 keys for --setup (hsg_setup.py);
                                                            the build stops with a message when it is missing
  tools/hsg_pkg (cargo build --release)                     hsg_pkg.exe, the fast .pkg extractor for --setup
                                                            (the build stops when cargo is missing)
  fonts/                                                    free substitute fonts (M PLUS 1p, SIL OFL)
  hsg_version.txt                                           the launcher's version, for the update check
The exe holds no game data or textures. It carries the public PS3 keys, which stay out of git. The build files go to work/launcher-build.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
VERSION = "0.4.6"

VERSION_FILE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({a}, {b}, {c}, 0), prodvers=({a}, {b}, {c}, 0), mask=0x3f, flags=0x0,
    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'finalpantasy'),
    StringStruct('FileDescription', 'Hot Shots Golf PC recompilation launcher'),
    StringStruct('FileVersion', '{v}'),
    StringStruct('InternalName', 'HotShotsGolfLauncher'),
    StringStruct('OriginalFilename', 'HotShotsGolfLauncher.exe'),
    StringStruct('ProductName', 'Hot Shots Golf PC recompilation launcher'),
    StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--clean", action="store_true", help="drop PyInstaller's cache first")
    a = ap.parse_args()
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed: python -m pip install pyinstaller", file=sys.stderr)
        return 2
    keys = ROOT / "work" / "keys" / "ps3keys.json"
    if not keys.is_file():
        print("The PS3 key file is missing: %s\n"
              "It is git-ignored on purpose. Run: python tools/make_keyfile.py (it reads RPCS3's "
              "Crypto/key_vault.cpp), then run this again. Nothing was built." % keys, file=sys.stderr)
        return 2
    cargo = shutil.which("cargo") or str(Path.home() / ".cargo" / "bin" / "cargo.exe")
    if not os.path.isfile(cargo):
        print("cargo (Rust) is missing. Install it from https://rustup.rs, then run this again. "
              "It builds tools/hsg_pkg, the .pkg extractor the launcher bundles. Nothing was built.", file=sys.stderr)
        return 2
    if subprocess.call([cargo, "build", "--release", "--locked"], cwd=str(TOOLS / "hsg_pkg")) != 0:
        print("cargo build failed for tools/hsg_pkg. Nothing was built.", file=sys.stderr)
        return 2
    pkg_exe = TOOLS / "hsg_pkg" / "target" / "release" / "hsg_pkg.exe"
    if not pkg_exe.is_file():
        print("hsg_pkg.exe was not produced: %s" % pkg_exe, file=sys.stderr)
        return 2
    work = ROOT / "work" / "launcher-build"
    work.mkdir(parents=True, exist_ok=True)
    a1, b1, c1 = (int(x) for x in VERSION.split("."))
    vf = work / "version.txt"
    vf.write_text(VERSION_FILE.format(a=a1, b=b1, c=c1, v=VERSION), encoding="utf-8")
    stamp = work / "hsg_version.txt"
    stamp.write_text(VERSION, encoding="utf-8")
    sep = os.pathsep
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
           "--name", "HotShotsGolfLauncher", "--distpath", a.out,
           "--workpath", str(work / "build"), "--specpath", str(work),
           "--paths", str(TOOLS), "--version-file", str(vf),
           "--hidden-import", "build_ultimate_data", "--hidden-import", "jp127_english",
           "--hidden-import", "Crypto.Cipher.AES", "--hidden-import", "hsg_setup", "--hidden-import", "hsg_update", "--hidden-import", "hsg_fetch",
           "--add-binary", "%s%s." % (pkg_exe, sep),
           "--add-data", "%s%s." % (keys, sep), "--add-data", "%s%s." % (stamp, sep), "--add-data", "%s%sfonts" % (ROOT / "fonts", sep),
           "--add-data", "%s%s%s" % (ROOT / "translations" / "jp127" / "message_text.tsv", sep,
                                     "translations/jp127"),
           "--add-data", "%s%s%s" % (ROOT / "translations" / "jp127" / "rare_labels.dxt5.z", sep,
                                     "translations/jp127"),
           "--add-data", "%s%s%s" % (ROOT / "translations" / "jp127" / "capsule_labels.tsv", sep,
                                     "translations/jp127"),
           "--add-data", "%s%s%s" % (ROOT / "translations" / "jp127" / "capsule_labels.rgba.z", sep,
                                     "translations/jp127"),
           "--add-data", "%s%s%s" % (ROOT / "translations" / "jp127" / "grind_labels.rgba.z", sep,
                                     "translations/jp127"),
           "--exclude-module", "numpy", "--exclude-module", "PIL", "--exclude-module", "matplotlib",
           "--exclude-module", "pydoc_data", "--exclude-module", "pydoc", "--exclude-module", "xml"]
    pkg = ROOT / "external" / "ps3recomp" / "tools" / "pkg_extract.py"
    if pkg.is_file():
        cmd += ["--add-data", "%s%s." % (pkg, sep)]
    else:
        print("note: pkg_extract.py not found; the PKG extract button will be unavailable")
    if a.clean:
        cmd.append("--clean")
    cmd.append(str(TOOLS / "hsg_launcher.py"))
    print(" ".join(cmd))
    rc = subprocess.call(cmd, cwd=str(ROOT))
    exe = Path(a.out) / "HotShotsGolfLauncher.exe"
    if rc == 0 and exe.is_file():
        print("built %s (%.1f MB)" % (exe, exe.stat().st_size / 1e6))
    return rc


if __name__ == "__main__":
    sys.exit(main())
