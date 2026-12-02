#!/usr/bin/env python3
"""Write work/keys/ps3keys.json (git-ignored) from RPCS3's public key tables.

usage: python tools/make_keyfile.py [--rpcs3-dir <folder holding key_vault.cpp and key_vault.h>]

Without --rpcs3-dir it downloads rpcs3/Crypto/key_vault.cpp and key_vault.h from the RPCS3
repository (github.com/RPCS3/rpcs3). The keys are Sony's published PS3 keys; the file keeps out
of git (work/ is ignored) and tools/build_launcher.py embeds it in the launcher. This script
contains no key bytes: it only parses the tables it reads.
"""
import argparse
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://raw.githubusercontent.com/RPCS3/rpcs3/master/rpcs3/Crypto/"


def fetch(name, d):
    if d:
        with open(os.path.join(d, name), "r", encoding="utf-8") as f:
            return f.read()
    with urllib.request.urlopen(BASE + name, timeout=60) as r:
        return r.read().decode("utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rpcs3-dir")
    ap.add_argument("--out", default=os.path.join(ROOT, "work", "keys", "ps3keys.json"))
    a = ap.parse_args()
    h, c = fetch("key_vault.h", a.rpcs3_dir), fetch("key_vault.cpp", a.rpcs3_dir)

    def const(n):
        m = re.search(n + r"\[0x10\] = \{([^}]*)\}", h)
        return bytes(int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", m.group(1))).hex()

    out = {n.lower(): const(n) for n in ("NP_KLIC_KEY", "NP_KLIC_FREE", "RAP_KEY", "RAP_PBOX", "RAP_E1", "RAP_E2",
                                  "NP_RIF_KEY")}
    out["np_idps_const"] = const("NP_IDPS")      # RPCS3's name for the constant that turns the console ID into the act.dat key
    out["pkg_gpkg_key"] = const("PKG_AES_KEY")

    def table(fn):
        m = re.search(r"void KeyVault::%s\(\)\n\{(.*?)\n\}" % fn, c, re.S)
        rows = re.finditer(r"emplace_back\((0x[0-9A-Fa-f]+), (0x[0-9A-Fa-f]+), (0x[0-9A-Fa-f]+), \w+,\s*"
                           r"\"([0-9A-Fa-f]*)\",\s*\"([0-9A-Fa-f]*)\"", m.group(1))
        return [{"revision": int(e.group(3), 16), "erk": e.group(4).lower(), "riv": e.group(5).lower()}
                for e in rows]

    out["self_app"] = table("LoadSelfAPPKeys")
    out["self_npdrm"] = table("LoadSelfNPDRMKeys")
    if not out["self_app"] or not out["self_npdrm"]:
        print("could not read the SELF key tables; RPCS3's file layout may have changed", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("wrote %s (%d app, %d npdrm keys)" % (a.out, len(out["self_app"]), len(out["self_npdrm"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
