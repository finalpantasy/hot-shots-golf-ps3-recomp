#!/usr/bin/env python3
"""Set up the PC port from the player's own files, with no RPCS3 and no PS3 firmware.

usage: hsg_setup.py --setup <folder with .pkg and .rap files, an RPCS3 folder, or an unpacked game folder> <install dir>
                    [--edition us|ult|auto] [--dev-flash <real dev_flash>] [--keep-staging]
                    [--idps <32 hex characters>] [--no-download] [--keep-downloads]

(also reachable as `HotShotsGolfLauncher.exe --setup ...`)

What it does
  1. Scans the folder (recursively) for .pkg and .rap files. A package is identified by the
     content ID in its header and the TITLE_ID, CATEGORY and version in its PARAM.SFO, never
     by its file name.
     The license is the game's .rap, or, for a game bought on a PS3 console, its .rif and act.dat
     (from exdata) plus the console's ID (IDPS: an idps.bin in the folder, or --idps). A .rap wins
     when both are there.
  2. US (World Invitational 1.03): extracts the 1.00 base to <install>/game, lays the 1.01 and
     1.02 data into <install>/hdd0/game/NPUA80864/USRDIR, decrypts the newest EBOOT.BIN to
     <install>/EBOOT.elf and checks its SHA-256.
  3. Ultimate (JP 1.27): extracts the JP updates 01.01 .. 01.27, runs the existing Ultimate data
     build, decrypts the 1.27 EBOOT to <install>/ultimate/data/eboot/jp127.elf and checks its
     SHA-256. The base data is the US game, or with no plain US game a dumped Asia (BCAS20276)
     or Japanese (BCJS30089) disc's PS3_GAME folder, read in place. A folder with a disc and no
     US game sets up the Ultimate Edition alone.
  4. Fonts: copies a real dev_flash/data/font when the player gives one (--dev-flash), else
     installs the bundled free substitute font (fonts/, SIL OFL) under the names the runtime opens.
  Updates the folder lacks (US 1.01 to 1.03, JP 01.01 to 01.27) are downloaded from Sony's update
  server first (tools/hsg_fetch.py, checked against pinned SHA-256s) unless --no-download, so the
  folder needs only the 1.00 game and the license. Then edition auto means both editions.

The decryption keys are Sony's public PS3 keys. They are not in the repository: they come from
work/keys/ps3keys.json (git-ignored) and the frozen launcher carries a copy
(tools/build_launcher.py embeds it). This file holds no key bytes.

The SELF/NPDRM layout used here follows the public format description (psdevwiki: SELF_File_Format
and NPDRM, PKG files). It was written from that description, not copied from another program.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib

from Crypto.Cipher import AES

FROZEN = bool(getattr(sys, "frozen", False))
HERE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
ROOT = HERE if FROZEN else os.path.dirname(HERE)
BUNDLE = getattr(sys, "_MEIPASS", HERE)

# SHA-256 of the decrypted programs this port accepts (the exe checks the same values).
KNOWN = {
    "us103": "8CB18C2EC06C8A0ED2DE12D3DD3BDD09CAA36AF55D49C18A869DBAC0F52E140B",
    "jp127": "D981EB7068076BEF9EDAC62C823201A010C0F33F692EF1ED35D8D948BCAB5960",
}
US_TITLE = "NPUA80864"
JP_TITLES = ("BCJS30089", "NPJA00086")      # disc game, PSN download (NPJA00086 is untested here)
# Disc releases whose dumped PS3_GAME folder (CATEGORY DG) can stand in for the US game as the Ultimate
# Edition's base data. Asia first: its disc carries English text. The Japanese disc is untested (no dump).
DISC_BASES = {"BCAS20276": "the Asia disc (Everybody's Golf 6)",
              "BCJS30089": "the Japanese disc (Minna no Golf 6)"}
US_FONT = "SCE-PS3-RD-R-LATIN2.TTF"


class SetupError(Exception):
    """A plain, user-facing failure."""


def bad_rap_message(content_id, files=()):
    """The license files were tried against the program and none opened it."""
    names = [os.path.basename(f) for f in files]
    if len(names) == 1:
        who = "The .rap in your folder (%s) does not open" % names[0]
    elif names:
        shown = ", ".join(names[:3]) + (" and %d more" % (len(names) - 3) if len(names) > 3 else "")
        who = "None of the .rap files in your folder (%s) open" % shown
    else:
        who = "The .rap does not open"
    m = re.search(r"[A-Z]{4}\d{5}", content_id or "")
    title = m.group(0) if m else ""
    if title == US_TITLE:
        copy = "the US PSN copy, %s" % title
    elif title in JP_TITLES:
        copy = "the Japanese copy, %s" % title
    else:
        copy = "the copy for %s" % (title or content_id)
    return ("%s this game's update: it needs the license for %s. Use the .rap from your own purchase of "
            "this game (%s). A damaged .rap, or one for another game or region, will not work."
            % (who, content_id, copy))


class MissingRap(SetupError):
    """The program needs a license (.rap) that is not in the folder, or none of the ones there opens it."""

    def __init__(self, content_id, found=()):
        self.content_id = content_id
        self.found = [os.path.basename(f) for f in found]
        if self.found:
            msg = bad_rap_message(content_id, self.found)
        else:
            msg = "The game's license file %s.rap is missing (the .rap from your own purchase)." % content_id
        super().__init__(msg)


class BadRap(SetupError):
    """The .rap files tried (the right name or not) do not decrypt the program."""


class BadConsole(SetupError):
    """A console license (.rif + act.dat + console ID) that does not decrypt the program."""


MSG_NO_ACTDAT = "act.dat is missing (it sits next to the .rif in exdata)."
MSG_BAD_IDPS = ("The console ID does not open this act.dat (wrong IDPS, or act.dat from another "
                "console).")
MSG_NO_IDPS = ("Console license found but no console ID: put idps.bin in the folder or type the ID "
               "(32 hex characters) in the Console ID box.")
RIF_SIZE, ACTDAT_SIZE = 0x98, 0x1038


# ---------------------------------------------------------------------------- keys

_KEYS = None


def keys_path():
    for p in (os.environ.get("HSG_KEYS", ""), os.path.join(BUNDLE, "ps3keys.json"),
              os.path.join(ROOT, "work", "keys", "ps3keys.json")):
        if p and os.path.isfile(p):
            return p
    return ""


def load_keys():
    global _KEYS
    if _KEYS is None:
        p = keys_path()
        if not p:
            raise SetupError("The PS3 key file is missing from this build (work/keys/ps3keys.json). "
                             "Use the release launcher, or see docs/INSTALL.md for developers.")
        with open(p, "r", encoding="utf-8") as f:
            _KEYS = json.load(f)
    return _KEYS


def _kb(name):
    return bytes.fromhex(load_keys()[name])


def hsg_pkg_path():
    """The Rust package extractor (hsg_pkg.exe): next to the bundled files in the launcher exe, else the
    cargo release build in tools/hsg_pkg. '' when neither exists (the Python extractor is used)."""
    if os.environ.get("HSG_NO_RUST"):
        return ""
    exe = "hsg_pkg.exe" if os.name == "nt" else "hsg_pkg"
    for p in (os.path.join(BUNDLE, exe), os.path.join(HERE, "hsg_pkg", "target", "release", exe)):
        if os.path.isfile(p):
            return p
    return ""


# --------------------------------------------------------------------- PARAM.SFO

def parse_sfo(data):
    """PARAM.SFO bytes -> {key: str or int}."""
    if data[:4] != b"\x00PSF":
        return {}
    kt, dt, n = struct.unpack_from("<III", data, 8)
    out = {}
    for i in range(n):
        ko, fmt, ln, _mx, do = struct.unpack_from("<HHIII", data, 20 + 16 * i)
        k = data[kt + ko:data.index(b"\0", kt + ko)].decode("ascii", "replace")
        raw = data[dt + do:dt + do + ln]
        if fmt == 0x0404:
            out[k] = struct.unpack("<I", raw[:4])[0]
        else:
            out[k] = raw.split(b"\0")[0].decode("utf-8", "replace")
    return out


# ------------------------------------------------------------------------ PKG

class Pkg:
    """A PS3 .pkg opened for reading. Decrypts on demand, so a 3 GB package costs nothing to open."""

    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        try:
            self._init(path)
        except BaseException:
            self.f.close()
            raise

    def _init(self, path):
        h = self.f.read(0xC0)
        if len(h) < 0xA0 or h[:4] != b"\x7fPKG":
            raise SetupError("%s is damaged or not a PS3 package (it does not start like a .pkg). "
                             "Download it again, or remove it from the folder." % os.path.basename(path))
        self.rev, self.ptype = struct.unpack(">HH", h[4:8])
        self.item_count = struct.unpack(">I", h[0x14:0x18])[0]
        self.total_size, self.data_off, self.data_size = struct.unpack(">QQQ", h[0x18:0x30])
        self.content_id = h[0x30:0x54].split(b"\0")[0].decode("ascii", "replace")
        self.digest = h[0x60:0x70]
        self.riv = h[0x70:0x80]
        self.mode = "debug" if self.rev == 0 else "retail"
        if self.ptype != 1:
            raise SetupError("%s is damaged or not a PS3 package (type %d: PSP and PS Vita packages are not used "
                             "here). Remove it from the folder." % (os.path.basename(path), self.ptype))
        have = os.path.getsize(path)
        if have < self.total_size:
            raise SetupError("%s is damaged: only %.0f of %.0f MB are there, so the download stopped early. "
                             "Download it again." % (os.path.basename(path), have / 1048576.0,
                                                     self.total_size / 1048576.0))
        self.items = self._table()

    def close(self):
        self.f.close()

    def _stream(self, start, length):
        """Decrypted bytes [start, start+length) of the package's data area."""
        if length <= 0:
            return b""
        blk = start // 16
        pre = start - blk * 16
        nb = (pre + length + 15) // 16
        self.f.seek(self.data_off + blk * 16)
        raw = self.f.read(nb * 16)
        if self.mode == "retail":
            ctr = (int.from_bytes(self.riv, "big") + blk) & ((1 << 128) - 1)
            dec = AES.new(_kb("pkg_gpkg_key"), AES.MODE_CTR, nonce=b"", initial_value=ctr).decrypt(raw)
            return dec[pre:pre + length]
        else:
            qa = self.digest
            parts = []
            for i in range(len(raw) // 16):
                k = bytearray(0x40)
                k[0:8] = qa[0:8]
                k[8:16] = qa[0:8]
                k[16:24] = qa[8:16]
                k[24:32] = qa[8:16]
                k[0x38:0x40] = ((blk + i) & ((1 << 64) - 1)).to_bytes(8, "big")
                parts.append(hashlib.sha1(bytes(k)).digest()[:16])
            ks = b"".join(parts)
        m = min(len(raw), len(ks))
        dec = (int.from_bytes(raw[:m], "big") ^ int.from_bytes(ks[:m], "big")).to_bytes(m, "big")
        return dec[pre:pre + length]

    def _table(self):
        n = min(self.data_size, self.item_count * 0x20 + (1 << 20))
        t = self._stream(0, n)
        items = []
        for i in range(self.item_count):
            e = t[i * 0x20:(i + 1) * 0x20]
            if len(e) < 0x20:
                raise SetupError("%s is damaged (its file list is cut short). Download it again."
                                 % os.path.basename(self.path))
            no, ns, fo, fs, flags = struct.unpack(">IIQQI", e[:28])
            nm = t[no:no + ns]
            if not nm or any(c < 0x20 or c > 0x7E for c in nm):
                raise SetupError("%s is damaged or not a PS3 package (its file list is unreadable). "
                                 "Download it again." % os.path.basename(self.path))
            items.append((nm.decode("ascii"), fo, fs, flags & 0xFF))
        return items

    def has(self, name):
        return any(n == name for n, _o, _s, _t in self.items)

    def read(self, name):
        for n, fo, fs, _t in self.items:
            if n == name:
                return self._stream(fo, fs)
        return None

    def extract(self, out_dir, skip=(), log=None):
        """Write every file under out_dir, keeping the package's own tree. Names in skip
        (matched against the full in-package path; directories too) are left out. Returns the file count."""
        exe = hsg_pkg_path()
        if exe:
            n = self._extract_rust(exe, out_dir, skip)
            if n is not None:
                return n
        return self._extract_py(out_dir, skip)

    def _extract_rust(self, exe, out_dir, skip):
        env = dict(os.environ, HSG_PKG_KEY=_kb("pkg_gpkg_key").hex())
        cmd = [exe, "extract", self.path, out_dir]
        for s in skip:
            cmd += ["--skip", s]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                               creationflags=flags)
        except OSError:
            return None
        if r.returncode != 0:
            raise SetupError("Unpacking %s failed: %s" % (os.path.basename(self.path),
                                                          (r.stderr or "").strip() or "exit %d" % r.returncode))
        try:
            return int(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return None

    def _extract_py(self, out_dir, skip):
        count = 0
        base = os.path.abspath(out_dir)
        for name, fo, fs, typ in self.items:
            parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")
                     and not os.path.splitdrive(p)[0]]
            if not parts or "/".join(parts) in skip:
                continue
            dst = os.path.join(base, *parts)
            if os.path.commonpath([base, os.path.abspath(dst)]) != base:
                continue
            if typ == 4:
                os.makedirs(dst, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as out:
                done = 0
                while done < fs:
                    n = min(fs - done, 8 << 20)
                    out.write(self._stream(fo + done, n))
                    done += n
            count += 1
        return count


class PkgInfo:
    def __init__(self, path, content_id, sfo, size, names):
        self.path = path
        self.content_id = content_id
        self.title = sfo.get("TITLE_ID", "") or (re.search(r"-([A-Z]{4}\d{5})_", content_id) or [None, ""])[1]
        self.category = sfo.get("CATEGORY", "")
        ver = sfo.get("APP_VER") or sfo.get("VERSION") or ""
        self.version = ver
        self.size = size
        self.has_eboot = any(n.upper().endswith("USRDIR/EBOOT.BIN") for n in names)
        self.kind = self._kind()

    def _kind(self):
        c, v = self.category, self.vkey()
        if c == "AC":
            return "dlc"
        if c in ("HG", "DG") and v[0] >= 0 and v <= (1, 0) and self.has_eboot:
            return "base"
        if c in ("HG", "GD") and v > (1, 0) and self.has_eboot:
            return "update"
        return "other"

    def vkey(self):
        return version_key(self.version)

    def short(self):
        return "%s %s %s v%s (%s)" % (os.path.basename(self.path), self.title, self.kind, self.version or "?",
                                      self.content_id)


def version_key(v):
    """'01.27' -> (1, 27); anything unreadable sorts first."""
    m = re.match(r"^\s*(\d+)\.(\d+)", v or "")
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


def identify(path):
    """PkgInfo for one file, or None when it is not a readable PS3 package."""
    try:
        p = Pkg(path)
    except (SetupError, OSError, struct.error):
        return None
    try:
        raw = p.read("PARAM.SFO")
        sfo = parse_sfo(raw) if raw else {}
        return PkgInfo(path, p.content_id, sfo, os.path.getsize(path), [n for n, _o, _s, _t in p.items])
    except (SetupError, OSError, struct.error, ValueError):
        return None
    finally:
        p.close()


def diagnose_pkg(path):
    """Why a .pkg cannot be used, as a sentence that names the file; '' when it opens fine."""
    try:
        Pkg(path).close()
    except SetupError as e:
        return str(e)
    except (OSError, struct.error) as e:
        return "%s could not be read (%s). It may be damaged: download it again." % (os.path.basename(path), e)
    return ""


class Installed:
    """A game folder that is already unpacked (PARAM.SFO + USRDIR): RPCS3's dev_hdd0/game/<id>,
    a disc dump's PS3_GAME, or the output of any extractor."""

    def __init__(self, path, sfo):
        self.path = path
        self.title = sfo.get("TITLE_ID", "")
        self.category = sfo.get("CATEGORY", "")
        self.version = sfo.get("APP_VER") or sfo.get("VERSION") or ""
        self.eboot = _find_eboot(path)

    def vkey(self):
        return version_key(self.version)

    def short(self):
        return "%s %s v%s at %s" % (os.path.basename(self.path), self.title, self.version or "?", self.path)


def _find_eboot(game):
    ud = os.path.join(game, "USRDIR")
    try:
        for n in os.listdir(ud):
            if n.upper() == "EBOOT.BIN":
                return os.path.join(ud, n)
    except OSError:
        pass
    return ""


def read_installed(path):
    """Installed for a folder that holds PARAM.SFO and USRDIR (or PS3_GAME with both), else None."""
    for g in (path, os.path.join(path, "PS3_GAME")):
        sfo_path = os.path.join(g, "PARAM.SFO")
        if os.path.isfile(sfo_path) and os.path.isdir(os.path.join(g, "USRDIR")):
            try:
                with open(sfo_path, "rb") as f:
                    sfo = parse_sfo(f.read())
            except OSError:
                return None
            return Installed(g, sfo) if sfo.get("TITLE_ID") else None
    return None


_SKIP_DIRS = {"dev_flash", "dev_flash2", "dev_flash3", "dev_hdd1", "dev_usb000", "dev_bdvd", "qt6", "shaderlog",
              "spu_progs", "ppu_progs", "savestates", "captures", "log", "logs", "$recycle.bin",
              "system volume information", ".git"}


def _rap_dirs_near(game_path):
    """Where a game folder's license usually sits: RPCS3 keeps it in dev_hdd0/home/<user>/exdata."""
    out = [os.path.dirname(game_path)]
    hdd = os.path.dirname(os.path.dirname(game_path))
    if os.path.basename(os.path.dirname(game_path)).lower() == "game":
        home = os.path.join(hdd, "home")
        if os.path.isdir(home):
            for u in sorted(os.listdir(home)):
                out.append(os.path.join(home, u, "exdata"))
        out.append(os.path.join(hdd, "game"))
    return out


def _idps_from_file(path):
    """The console ID in an idps.bin (16 raw bytes) or a text file of 32 hex characters, else None."""
    try:
        with open(path, "rb") as f:
            b = f.read(200)
        if len(b) == 16:
            return b
        return parse_idps(b.decode("ascii", "strict")) if len(b) <= 80 else None
    except (OSError, UnicodeDecodeError, SetupError):
        return None


def scan_all(folder, max_depth=8, max_entries=400000, extra=None):
    """Look through a folder (and its subfolders) for everything setup can use.
    -> (list of PkgInfo, list of rap paths, list of damaged .pkg paths, list of Installed games).
    An unpacked game folder is recorded and not searched inside.
    extra, when a dict, also receives the console license files: "rifs", "actdats" (lists of paths)
    and "idps" (list of 16-byte console IDs found in idps.bin files)."""
    pkgs, raps, bad, games = [], [], [], []
    if extra is not None:
        extra.setdefault("rifs", [])
        extra.setdefault("actdats", [])
        extra.setdefault("idps", [])
    seen = 0

    def add_rap(full):
        try:
            if os.path.getsize(full) == 16 and full not in raps:
                raps.append(full)
        except OSError:
            pass

    def add_console(full):
        if extra is None:
            return
        low = os.path.basename(full).lower()
        try:
            size = os.path.getsize(full)
        except OSError:
            return
        if low.endswith(".rif") and size == RIF_SIZE and full not in extra["rifs"]:
            extra["rifs"].append(full)
        elif low == "act.dat" and size == ACTDAT_SIZE and full not in extra["actdats"]:
            extra["actdats"].append(full)
        elif low in ("idps.bin", "idps", "idps.txt") and size <= 80:
            v = _idps_from_file(full)
            if v and v not in extra["idps"]:
                extra["idps"].append(v)

    for dp, dn, fn in os.walk(folder):
        seen += len(fn) + len(dn)
        inst = read_installed(dp)
        if inst:
            games.append(inst)
            dn[:] = []
            for d in _rap_dirs_near(dp):
                if os.path.isdir(d):
                    for n in sorted(os.listdir(d)):
                        if n.lower().endswith(".rap"):
                            add_rap(os.path.join(d, n))
                        else:
                            add_console(os.path.join(d, n))
            continue
        dn[:] = sorted(d for d in dn if d.lower() not in _SKIP_DIRS)
        if len(os.path.relpath(dp, folder).split(os.sep)) >= max_depth or seen > max_entries:
            dn[:] = []
        for n in sorted(fn):
            full = os.path.join(dp, n)
            low = n.lower()
            if low.endswith(".pkg"):
                info = identify(full)
                if info:
                    pkgs.append(info)
                else:
                    bad.append(full)
            elif low.endswith(".rap"):
                add_rap(full)
            else:
                add_console(full)
    return dedupe(pkgs), raps, bad, games


def scan(folder):
    """-> (list of PkgInfo, list of rap paths, list of skipped .pkg paths)."""
    pkgs, raps, bad, _games = scan_all(folder)
    return pkgs, raps, bad


def dedupe(pkgs, log=None):
    """One package per (title, kind, version). The same update often sits in a folder twice, and
    community 'fix' repacks reuse an official version number: the largest file is the full one."""
    best = {}
    for p in pkgs:
        k = (p.title, p.kind, p.version)
        if k not in best or p.size > best[k].size:
            best[k] = p
    return sorted(best.values(), key=lambda p: (p.title, p.kind, p.vkey()))


# ------------------------------------------------------------------------ RAP / SELF

def rap_to_klic(rap):
    """16-byte .rap -> 16-byte licensee key (the PS3's published rap-to-rif transform)."""
    box, e1, e2 = _kb("rap_pbox"), _kb("rap_e1"), _kb("rap_e2")
    key = bytearray(AES.new(_kb("rap_key"), AES.MODE_CBC, iv=b"\0" * 16).decrypt(rap))
    for _ in range(5):
        for i in range(16):
            p = box[i]
            key[p] ^= e1[p]
        for i in range(15, 0, -1):
            p, pp = box[i], box[i - 1]
            key[p] ^= key[pp]
        o = 0
        for i in range(16):
            p = box[i]
            kc = (key[p] - o) & 0xFF
            ec2 = e2[p]
            if o != 1 or kc != 0xFF:
                o = 1 if kc < ec2 else 0
                key[p] = (kc - ec2) & 0xFF
            else:
                key[p] = (kc - ec2) & 0xFF
    return bytes(key)


def parse_idps(value):
    """The console ID (IDPS) as 16 bytes, from bytes or from 32 hex characters (spaces and a 0x
    prefix are ignored). Returns None for an empty value; raises SetupError for a malformed one."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        if len(value) == 16:
            return bytes(value)
        value = bytes(value).decode("ascii", "replace")
    t = "".join(str(value).split())
    if t[:2].lower() == "0x":
        t = t[2:]
    if not t:
        return None
    if len(t) != 32 or any(c not in "0123456789abcdefABCDEF" for c in t):
        raise SetupError("The console ID (IDPS) must be 32 hex characters (16 bytes); got %d characters."
                         % len(t))
    return bytes.fromhex(t)


def rif_to_klic(rif, actdat, idps):
    """Console license -> 16-byte licensee key: the PS3's own act.dat chain.
    rif is the 0x98-byte .rif, actdat the 0x1038-byte act.dat, idps the 16-byte console ID.
    Returns None when the key index in the .rif is out of range (a wrong console ID or act.dat)."""
    idx_blk = AES.new(_kb("np_rif_key"), AES.MODE_ECB).decrypt(rif[0x40:0x50])
    idx = struct.unpack(">I", idx_blk[12:16])[0]
    if idx > 127:
        return None
    console_key = AES.new(idps, AES.MODE_ECB).encrypt(_kb("np_idps_const"))
    act_key = AES.new(console_key, AES.MODE_ECB).decrypt(actdat[0x10 + 16 * idx:0x20 + 16 * idx])
    return AES.new(act_key, AES.MODE_ECB).decrypt(rif[0x50:0x60])


def rif_content_id(rif):
    return rif[0x10:0x40].split(b"\0")[0].decode("ascii", "replace")


class Licenses:
    """Everything setup can turn into a licensee key: .rap files, and console licenses (.rif files
    with their act.dat and the console ID). A .rap wins when both exist. Calling it with a content ID
    returns the .rap bytes whose file name is the content ID (the old lookup); candidates() gives the keys
    to try in order: the .rap named for the content ID first, then every other .rap found, so a renamed
    .rap still works."""

    def __init__(self, raps=(), rifs=(), actdats=(), idps=None):
        self.raps, self.rifs, self.actdats = list(raps), list(rifs), list(actdats)
        self.idps = parse_idps(idps)
        self.files = list(self.raps)          # MissingRap lists these
        self.last = None                      # "rap" or "rif": which kind candidates() tried last

    def __bool__(self):
        return bool(self.raps or self.rifs)

    def __iter__(self):
        return iter(self.raps)

    def __call__(self, cid):
        for r in self.raps:
            if os.path.splitext(os.path.basename(r))[0].lower() == cid.lower():
                with open(r, "rb") as f:
                    return f.read(16)
        return None

    def _rifs(self):
        out = []
        for p in self.rifs:
            try:
                with open(p, "rb") as f:
                    b = f.read(RIF_SIZE + 1)
            except OSError:
                continue
            if len(b) == RIF_SIZE:
                out.append((p, b))
        return out

    def _actdat_for(self, rif_path):
        near = [a for a in self.actdats if os.path.dirname(a) == os.path.dirname(rif_path)]
        for a in near + [a for a in self.actdats if a not in near]:
            try:
                with open(a, "rb") as f:
                    b = f.read(ACTDAT_SIZE + 1)
            except OSError:
                continue
            if len(b) == ACTDAT_SIZE:
                return b
        return None

    def candidates(self, cid):
        """-> [(kind, klic)] to try for this content ID, the .rap first. Raises a plain SetupError
        when there is nothing to try and a console license is why."""
        out = []
        seen = set()
        named = [r for r in self.raps if os.path.splitext(os.path.basename(r))[0].lower() == cid.lower()]
        for r in named + [r for r in self.raps if r not in named]:       # a renamed .rap still gets its turn
            try:
                with open(r, "rb") as f:
                    rap = f.read(16)
            except OSError:
                continue
            if len(rap) == 16 and rap not in seen:
                seen.add(rap)
                out.append(("rap", rap_to_klic(rap)))
        rifs = self._rifs()
        mine = [(p, b) for p, b in rifs if rif_content_id(b).lower() == cid.lower()]
        problem = None
        if rifs and not mine and not self.raps:
            raise SetupError("This .rif is for a different game (content ID %s). The program needs %s."
                             % (rif_content_id(rifs[0][1]), cid))
        for p, b in mine:
            act = self._actdat_for(p)
            if act is None:
                problem = problem or SetupError(MSG_NO_ACTDAT)
            elif self.idps is None:
                problem = problem or SetupError(MSG_NO_IDPS)
            else:
                k = rif_to_klic(b, act, self.idps)
                if k is None:
                    problem = problem or BadConsole(MSG_BAD_IDPS)
                else:
                    out.append(("rif", k))
        if not out and problem:
            raise problem
        return out


class SelfInfo:
    pass


def self_info(data):
    """Header facts about a SELF: NPDRM content ID (or None), key type and revision."""
    if data[:4] != b"SCE\0":
        raise SetupError("The program file is not a PS3 executable (SELF).")
    try:
        si = SelfInfo()
        _ver, si.rev, _typ, si.meta, si.hsize, si.dsize = struct.unpack(">IHHIQQ", data[4:0x20])
        (si.app_off, si.elf_off, si.phdr_off, si.shdr_off, si.seg_off, _vo,
         si.ctrl_off, si.ctrl_size) = struct.unpack(">8Q", data[0x28:0x68])
        si.ptype = struct.unpack(">I", data[si.app_off + 12:si.app_off + 16])[0]
    except struct.error:
        raise SetupError("The program file (EBOOT.BIN) is cut short or damaged (%d bytes). Copy the game "
                         "or the update package again." % len(data))
    si.npd = None
    off, end = si.ctrl_off, si.ctrl_off + si.ctrl_size
    while off + 16 <= end and off + 16 <= len(data):
        ctype, csize = struct.unpack(">II", data[off:off + 8])
        if csize < 16:
            break
        if ctype == 3 and data[off + 16:off + 20] == b"NPD\0":
            lic = struct.unpack(">I", data[off + 24:off + 28])[0]
            cid = data[off + 32:off + 80].split(b"\0")[0].decode("ascii", "replace")
            si.npd = (lic, cid)
        off += csize
    return si


def _ctr(key, iv, data):
    return AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=int.from_bytes(iv, "big")).decrypt(data)


def decrypt_self(data, rap_lookup=None):
    """Retail SELF (plain APP or NPDRM) -> ELF bytes.

    rap_lookup(content_id) -> 16 rap bytes or None, for NPDRM programs."""
    si = self_info(data)
    k = load_keys()
    table = {8: "self_npdrm", 4: "self_app"}.get(si.ptype)
    if not table:
        raise SetupError("Unsupported executable type %d." % si.ptype)
    ks = next((e for e in k[table] if e["revision"] == si.rev), None)
    if ks is None:
        raise SetupError("No key for this executable (revision 0x%04x)." % si.rev)
    mi0 = bytes(data[si.meta + 0x20:si.meta + 0x60])
    tries = [None]
    kinds = ["free"]
    if si.npd:
        lic, cid = si.npd
        if lic in (1, 2):
            if hasattr(rap_lookup, "candidates"):
                cands = rap_lookup.candidates(cid)
                if not cands:
                    raise MissingRap(cid, rap_lookup.files)
                kinds, tries = [c[0] for c in cands], [c[1] for c in cands]
            else:
                rap = rap_lookup(cid) if rap_lookup else None
                if rap is None:
                    raise MissingRap(cid, getattr(rap_lookup, "files", ()))
                kinds, tries = ["rap"], [rap_to_klic(rap)]
        elif lic == 3:
            kinds, tries = ["free"], [bytes.fromhex(k["np_klic_free"])]
        else:
            raise SetupError("Unknown license type %d in the executable." % lic)
    for kind, klic in zip(kinds, tries):
        mi = mi0
        if klic is not None:
            npkey = AES.new(_kb("np_klic_key"), AES.MODE_ECB).decrypt(klic)
            mi = AES.new(npkey, AES.MODE_CBC, iv=b"\0" * 16).decrypt(mi)
        mi = AES.new(bytes.fromhex(ks["erk"]), AES.MODE_CBC, iv=bytes.fromhex(ks["riv"])).decrypt(bytes(mi))
        if not any(mi[16:32]) and not any(mi[48:64]):      # both pads of key,pad,iv,pad are zero
            break
    else:
        if kinds[-1] == "rif":
            raise BadConsole(MSG_BAD_IDPS)
        if kinds[-1] == "rap" and si.npd:
            raise BadRap(bad_rap_message(si.npd[1], getattr(rap_lookup, "files", ())))
        raise BadRap("Could not decrypt the program: the license does not match it. It is damaged, or it is "
                     "not the one from the purchase of this game.")
    mkey, miv = mi[0:16], mi[32:48]
    hdrs = _ctr(mkey, miv, data[si.meta + 0x60:si.hsize])
    # metadata header (0x20) then section headers (0x30 each) then data keys
    _sig, _u1, nsec, nkeys, _opt, _u2, _u3 = struct.unpack(">QIIIIII", hdrs[:0x20])
    secs = []
    for i in range(nsec):
        secs.append(struct.unpack(">QQIIIIIIII", hdrs[0x20 + 0x30 * i:0x20 + 0x30 * (i + 1)]))
    koff = 0x20 + 0x30 * nsec
    dkeys = [hdrs[koff + 16 * i:koff + 16 * (i + 1)] for i in range(nkeys)]
    e_phoff, e_shoff = struct.unpack(">QQ", data[si.elf_off + 0x20:si.elf_off + 0x30])
    e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack(">HHHH", data[si.elf_off + 0x36:si.elf_off + 0x3e])
    phdrs = []
    for i in range(e_phnum):
        o = si.phdr_off + 0x38 * i
        phdrs.append(struct.unpack(">IIQQQQQQ", data[o:o + 0x38]))   # type flags offset vaddr paddr filesz memsz align
    out = bytearray()

    def put(off, blob):
        if len(out) < off:
            out.extend(b"\0" * (off - len(out)))
        out[off:off + len(blob)] = blob

    put(0, data[si.elf_off:si.elf_off + 0x40])
    for (doff, dsize, typ, pidx, _hashed, _sha, enc, kidx, iidx, comp) in secs:
        if typ != 2:
            continue
        blob = data[doff:doff + dsize]
        if enc == 3:
            if kidx >= nkeys or iidx >= nkeys:
                raise SetupError("The executable's section table is damaged.")
            blob = _ctr(dkeys[kidx], dkeys[iidx], blob)
        if comp == 2:
            blob = zlib.decompress(blob)
        put(phdrs[pidx][2], blob)
    if si.shdr_off:
        put(e_shoff, data[si.shdr_off:si.shdr_off + e_shentsize * e_shnum])
    put(e_phoff, data[si.phdr_off:si.phdr_off + e_phentsize * e_phnum])
    return bytes(out)


def sha256_hex(b):
    return hashlib.sha256(b).hexdigest().upper()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest().upper()


def make_rap_lookup(raps):
    """A Licenses object for these .rap paths: the .rap named for the content ID is tried first, then
    every other .rap (a renamed one, or a lone one). A Licenses object passes through."""
    if isinstance(raps, Licenses):
        return raps
    return Licenses(raps)


# ------------------------------------------------------------------------ fonts

def bundled_fonts_dir():
    for p in (os.path.join(BUNDLE, "fonts"), os.path.join(ROOT, "fonts")):
        if os.path.isdir(p):
            return p
    return ""


def install_fonts(dest, dev_flash=None, log=print):
    """Put fonts where the runtime reads them: <dest>/dev_flash/data/font/. A real dev_flash
    wins; otherwise the bundled substitute is written under each name the port opens."""
    font_dir = os.path.join(dest, "dev_flash", "data", "font")
    if dev_flash and os.path.isfile(os.path.join(dev_flash, "data", "font", US_FONT)):
        if os.path.abspath(dev_flash) != os.path.abspath(os.path.join(dest, "dev_flash")):
            shutil.copytree(os.path.join(dev_flash, "data", "font"), font_dir, dirs_exist_ok=True)
        log("[fonts] copied the fonts from your dev_flash")
        return "real"
    if os.path.isfile(os.path.join(font_dir, US_FONT)):
        log("[fonts] %s already present, left as it is" % US_FONT)
        return "kept"
    src = bundled_fonts_dir()
    if not src:
        raise SetupError("The substitute font is missing from this build (fonts/). "
                         "Put your own dev_flash/data/font/%s in the install folder." % US_FONT)
    os.makedirs(font_dir, exist_ok=True)
    manifest = json.load(open(os.path.join(src, "map.json"), encoding="utf-8"))
    for name, srcname in manifest["map"].items():
        shutil.copyfile(os.path.join(src, srcname), os.path.join(font_dir, name))
    for lic in manifest.get("licenses", []):
        shutil.copyfile(os.path.join(src, lic), os.path.join(font_dir, lic))
    log("[fonts] installed the free substitute font (%d file names)" % len(manifest["map"]))
    return "substitute"


# ------------------------------------------------------------------------ setup flow

def _fmt_mb(n):
    return "%.0f MB" % (n / 1048576.0)


def _fmt_size(n):
    return ("%.1f GB" % (n / 1e9)) if n >= 1e9 else ("%.0f MB" % (n / 1e6))


# ------------------------------------------------------ plain file errors, space check, state file

STATE_FILE = "hsg_setup_state.json"
SPACE_MARGIN = 256 << 20


def plain_oserror(e, default_path=""):
    """One plain paragraph for an OSError: the path, then what to do about it."""
    path = getattr(e, "filename", None) or default_path or "the install folder"
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    code, win = getattr(e, "errno", None), getattr(e, "winerror", None)
    if code == errno.ENOSPC or code == getattr(errno, "EDQUOT", -1) or win in (39, 112):
        return ("The disk is full: setup could not write %s. Free some space on that drive and run setup "
                "again (finished downloads are kept)." % path)
    if (code == errno.ENAMETOOLONG or win in (111, 206)
            or (code == errno.ENOENT and len(os.path.abspath(str(path))) >= 250)):
        return ("The path %s is too long for Windows. Move the install folder closer to the drive root "
                "(for example C:\\HotShotsGolf) and run setup again." % path)
    if code in (errno.EACCES, errno.EPERM, errno.EROFS) or win == 5:
        return ("Setup cannot write to %s: access was denied. Pick an install folder you own (not Program "
                "Files, and not a OneDrive-protected or Controlled folder access folder), or allow "
                "HotShotsGolfLauncher.exe in your antivirus, then run setup again." % path)
    return ("Setup could not use %s: %s. Check that the folder is not open in another program and that the "
            "drive is connected, then run setup again." % (path, getattr(e, "strerror", None) or e))


def _now():
    import datetime
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def state_path(dest):
    return os.path.join(dest, STATE_FILE)


def write_state(dest, data):
    """Write the setup state file in one step, so a crash never leaves half a file."""
    os.makedirs(dest, exist_ok=True)
    tmp = state_path(dest) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, state_path(dest))


def _probe_writable(dest):
    """Create and delete a small file in dest. Only a permission failure is reported as access denied;
    any other error is raised as it is, for plain_oserror to describe."""
    probe = os.path.join(dest, ".hsg_write_test_%d.tmp" % os.getpid())
    try:
        with open(probe, "wb") as f:
            f.write(b"ok")
        os.remove(probe)
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS) or getattr(e, "winerror", None) == 5:
            raise PermissionError(errno.EACCES, "access denied", dest) from e
        raise


def _dir_size(path):
    total = 0
    for dp, _dn, fn in os.walk(path):
        for n in fn:
            try:
                total += os.path.getsize(os.path.join(dp, n))
            except OSError:
                pass
    return total


def _reclaimable(dest, reclaim, inplace=()):
    """Bytes freed by deleting these folders under dest. A file hard-linked into more than one place
    (the Ultimate data links the US game's files) counts once, and only when every link is inside the
    folders deleted. Folders in inplace are rewritten file by file (the same file is truncated and
    written again), so their files count in full whatever else links to them."""
    total, links = 0, {}
    for r in reclaim:
        for dp, _dn, fn in os.walk(os.path.join(dest, r)):
            for n in fn:
                try:
                    st = os.stat(os.path.join(dp, n))
                except OSError:
                    continue
                if st.st_nlink > 1 and st.st_ino:
                    ent = links.setdefault((st.st_dev, st.st_ino), [st.st_size, 0, st.st_nlink])
                    ent[1] += 1
                    if r in inplace:
                        ent[1] = ent[2]
                else:
                    total += st.st_size
    return total + sum(sz for sz, seen, nl in links.values() if seen >= nl)


def _us_merged(games):
    inst = _best_game(games, (US_TITLE,))
    return bool(inst and inst.vkey() >= (1, 1))


def _staged_size(dest):
    """Bytes of Japanese update packages already unpacked (marked .done) in the Ultimate staging folder."""
    root = os.path.join(dest, "work", "jp-updates")
    total = 0
    try:
        for d in os.listdir(root):
            p = os.path.join(root, d)
            if os.path.isfile(os.path.join(p, ".done")):
                total += _dir_size(p)
    except OSError:
        pass
    return total


def estimate_need(pkgs, games, edition, download, dest=None):
    """About how many bytes one stage holds at its peak: the base game, the update data, the Ultimate
    staging and data (about twice the Japanese updates), and the downloads that stay until the end.
    edition is "us", "ult" or "both". Updates already kept in <dest>/downloads (right size) are not
    downloaded again, so they are not counted as new downloads."""
    import hsg_fetch
    have = {(p.title, p.vkey()) for p in pkgs}

    def absent(title):
        return [e for e in hsg_fetch.entries(title) if (title, version_key(e.version)) not in have] if download else []

    def kept(e):
        if not dest:
            return False
        try:
            return os.path.getsize(os.path.join(dest, "downloads", e.name)) == e.size
        except OSError:
            return False

    def todo(title):
        return [e for e in absent(title) if not kept(e)]

    inst = _best_game(games, (US_TITLE,))
    base = [p for p in pkgs if p.title == US_TITLE and p.kind == "base"]
    need = base[0].size if base else (_dir_size(inst.path) if inst else 0)
    if edition == "ult" and dest and os.path.isfile(os.path.join(dest, "game", "PARAM.SFO")):
        need = 0                                    # the US game is already in place: nothing is copied
    elif edition == "ult" and not base and not inst and disc_base(games):
        # A disc dump is read in place; its files are hard-linked when on the install's drive, else copied.
        disc = disc_base(games).path
        same = dest and os.path.splitdrive(os.path.abspath(disc))[0].upper() == \
            os.path.splitdrive(os.path.abspath(dest))[0].upper()
        need = 0 if same else _dir_size(os.path.join(disc, "USRDIR"))
    if edition in ("us", "both"):
        ups = [p.size for p in pkgs if p.title == US_TITLE and p.kind == "update" and p.vkey() <= (1, 2)]
        if not (inst and inst.vkey() >= (1, 1)):
            ups += [e.size for e in absent(US_TITLE) if version_key(e.version) <= (1, 2)]
            need += sum(ups) + max(ups or [0])            # the copy under hdd0 plus one package being unpacked
        dl = todo(US_TITLE)
        if inst and inst.vkey() >= (1, 1):          # mirror _fetch_us: a merged install wants 1.03 at most
            dl = [] if (inst.vkey() >= (1, 3) or (US_TITLE, (1, 3)) in have) else                 [e for e in dl if version_key(e.version) == (1, 3)]
        need += sum(e.size for e in dl) + (100 << 20)
    if edition in ("ult", "both"):
        jpp = [p for p in pkgs if p.title in JP_TITLES and p.kind == "update"]
        got, new = absent(hsg_fetch.ULT_TITLE), todo(hsg_fetch.ULT_TITLE)
        if download:                                # mirror _fetch_ult
            disc = [p for p in jpp if p.title == hsg_fetch.ULT_TITLE]
            other = [p for p in jpp if p.title != hsg_fetch.ULT_TITLE]
            if other and not disc and len({p.vkey() for p in other}) >= 27:
                got, new = [], []                   # a full set of another title's updates is used as it is
            elif other:
                jpp = disc                          # the other title's packages are replaced by downloads
        jp = sum(p.size for p in jpp)
        total = 2 * (jp + sum(e.size for e in got))
        if dest:
            total -= min(_staged_size(dest), total // 2)     # already unpacked by an earlier, interrupted run
        need += total + sum(e.size for e in new)
    return need


_BEGUN = set()      # install folders this process has probed and checked for space
_NEED = {}          # install folder -> (estimated bytes for the current stage, folders it overwrites)
_PRIOR = {}         # install folder -> editions the state file called complete when this run started
_MARKED = {}        # install folder -> editions this run has marked as being rewritten
_DONE = {}          # install folder -> editions this run has finished


def _preflight(dest):
    """Make sure the install folder is writable and has room for the current stage. Once per stage.
    Writes no state file."""
    key = os.path.abspath(dest)
    if key in _BEGUN:
        return
    os.makedirs(dest, exist_ok=True)
    _probe_writable(dest)
    need, reclaim = _NEED.get(key, (0, ()))
    if need:
        need = max(0, need - _reclaimable(dest, reclaim, ("game", "hdd0") if "hdd0" in reclaim or
                                          reclaim == ("game",) else ()))
        need += max(SPACE_MARGIN, need // 20)
        free = shutil.disk_usage(dest).free
        if free < need:
            raise SetupError("Not enough free disk space for %s: setup needs about %s and %s is free. Free at "
                             "least %s more, or pick an install folder on a drive with more room, then run "
                             "setup again." % (dest, _fmt_size(need), _fmt_size(free), _fmt_size(need - free)))
    _BEGUN.add(key)


def _prior_editions(dest):
    """The editions an earlier run left complete (from its state file)."""
    try:
        with open(state_path(dest), encoding="utf-8") as f:
            st = json.load(f)
        eds = st.get("editions", []) if st.get("state") in ("done", "running") else []
        return [e for e in eds if e in ("us", "ult")]
    except (OSError, ValueError, AttributeError):
        return _editions_on_disk(dest)           # no state file (an install from before it existed) or a damaged one


def _editions_on_disk(dest):
    """Editions whose files setup writes are all there (for an install with no state file)."""
    sfo = os.path.isfile(os.path.join(dest, "game", "PARAM.SFO"))
    out = []
    if sfo and os.path.isfile(os.path.join(dest, "EBOOT.elf")):
        out.append("us")
    ult = os.path.join(dest, "ultimate", "data")
    if all(os.path.isfile(os.path.join(ult, *f)) for f in (("eboot", "jp127.elf"), ("game", "PARAM.SFO"),
                                                            ("game", "LANG.txt"))):
        out.append("ult")       # LANG.txt is written last, by the English build; a disc base has no game/
    return out


def _complete(key, exclude=()):
    """Editions that are complete right now: the earlier run's, minus those this run began rewriting,
    plus those this run finished."""
    prior = _PRIOR.get(key) or []
    marked = _MARKED.get(key, set())
    have = {e for e in prior if e not in marked} | _DONE.get(key, set())
    return [e for e in ("us", "ult") if e in have and e not in exclude]


def _finished(dest, edition):
    """An edition finished in this run: keep it listed, with the install still marked unfinished."""
    key = os.path.abspath(dest)
    _DONE.setdefault(key, set()).add(edition)
    write_state(dest, {"state": "running", "started": _now(), "editions": _complete(key)})


def _begin(dest, log=print, edition="us"):
    """Called right before setup first overwrites install files of this edition: run the preflight, then mark
    the install as unfinished, listing the editions that stay complete. Once per edition and run."""
    _preflight(dest)
    key = os.path.abspath(dest)
    marked = _MARKED.setdefault(key, set())
    if edition in marked:
        return
    prior = _PRIOR.get(key)
    if prior is None:
        prior = _PRIOR[key] = _prior_editions(dest)
    marked.add(edition)
    _DONE.get(key, set()).discard(edition)
    skip = (edition,)
    if edition == "us" and _ult_links_game(dest):
        skip = ("us", "ult")    # the Ultimate data shares these files: a stop part way damages it too
    write_state(dest, {"state": "running", "started": _now(), "editions": _complete(key, skip)})


def _ult_links_game(dest):
    """True when the Ultimate data hard-links the US game's files (same drive), so rewriting the US
    game rewrites them in the Ultimate data as well."""
    for dp, _dn, fn in os.walk(os.path.join(dest, "ultimate", "data", "game")):
        for n in fn:
            try:
                if os.stat(os.path.join(dp, n)).st_nlink > 1:
                    return True
            except OSError:
                pass
    return False


# Other editions of the game that this project cannot use as its base today.
OTHER_EDITIONS = {
    "NPEA00424": ("Europe", "Everybody's Golf"),
    "NPHA80248": ("Asia", "Everybody's Golf 6"),
    "BCAS20276": ("Asia", "Everybody's Golf 6"),
    "NPJA00086": ("Japan", "Minna no Golf 6"),
    "BCJS30089": ("Japan", "Minna no Golf 6"),
}


# Errors about a missing US base game or missing Japanese packages: only these get the region note.
NOTE_ERRORS = ("No 1.00 game package found", "No Hot Shots Golf files found", "Ultimate setup needs base game data",
               "Ultimate setup is missing the Japanese update packages")

DISC_HINT = ("The Ultimate Edition can also be built from a dump of the Asia disc (BCAS20276) or the Japanese "
             "disc (BCJS30089): put the disc's PS3_GAME folder in the folder you pick.")


def other_edition_note(pkgs, games):
    """'' when the US base game is here; else, if the folder holds a package or game folder of another
    edition, a sentence that names it (title ID and region) and says what it can and cannot be used for."""
    if any(p.title == US_TITLE and p.kind == "base" for p in pkgs) or _best_game(games, (US_TITLE,)):
        return ""
    found = []
    ult_input = {p.title for p in pkgs if p.title in JP_TITLES and p.kind == "update"}     # valid Ultimate input
    disc = disc_base(games)
    if disc:
        ult_input.add(disc.title)
    for t in [p.title for p in pkgs] + [g.title for g in games]:
        if t in OTHER_EDITIONS and t not in found and t not in ult_input:
            found.append(t)
    if not found:
        return ""
    names = ", ".join("%s (%s, %s)" % (t, OTHER_EDITIONS[t][0], OTHER_EDITIONS[t][1]) for t in found)
    return ("Found %s in your folder. That is not the US copy: the US edition needs the US PSN copy of World "
            "Invitational (%s), and other regions cannot be used in its place. %s"
            % (names, US_TITLE, "" if disc else DISC_HINT)).rstrip()


def _extract(info, out_dir, log, skip=()):
    p = Pkg(info.path)
    try:
        n = p.extract(out_dir, skip=skip)
    finally:
        p.close()
    log("[pkg] %s -> %s (%d files)" % (os.path.basename(info.path), out_dir, n))


def _hdd_skip(info):
    """In-package names a 1.01/1.02 update must not put into hdd0/game/<id>: its EBOOT.BIN and everything
    outside USRDIR except PARAM.SFO (icons, logos, trophy folders)."""
    p = Pkg(info.path)
    try:
        names = [n for n, _o, _s, _t in p.items]
    finally:
        p.close()
    out = []
    for n in names:
        parts = [x for x in n.replace("\\", "/").split("/") if x not in ("", ".", "..") and not os.path.splitdrive(x)[0]]
        if not parts:
            continue
        j = "/".join(parts)
        if j.upper() == "USRDIR/EBOOT.BIN" or (parts[0].upper() != "USRDIR" and j.upper() != "PARAM.SFO"):
            out.append(j)
    return out


def _newest_eboot(pkgs, log):
    """Highest-version package that carries an EBOOT.BIN -> (info, bytes)."""
    for info in sorted(pkgs, key=lambda i: i.vkey(), reverse=True):
        p = Pkg(info.path)
        try:
            for nm, _o, _s, _t in p.items:
                if nm.upper().endswith("USRDIR/EBOOT.BIN"):
                    return info, p.read(nm)
        finally:
            p.close()
    return None, None


def _copy_tree(src, dst, skip_rel=()):
    for dp, _dn, fn in os.walk(src):
        rel = os.path.relpath(dp, src)
        for n in fn:
            r = os.path.normpath(os.path.join(rel, n)).replace("\\", "/")
            if r.upper() in [s.upper() for s in skip_rel]:
                continue
            d = os.path.join(dst, os.path.normpath(os.path.join(rel, n)))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(os.path.join(dp, n), d)


def _best_game(games, titles):
    """The highest-version unpacked game folder for one of these titles, or None."""
    c = [g for g in games if g.title in titles]
    return max(c, key=lambda g: g.vkey()) if c else None


def disc_base(games):
    """A dumped Asia or Japanese disc (its PS3_GAME folder, CATEGORY DG, with an EBOOT.BIN) that can be the
    Ultimate Edition's base data, or None. Asia wins over Japan: its disc has the English text."""
    c = [g for g in games if g.title in DISC_BASES and g.category == "DG" and g.eboot]
    c.sort(key=lambda g: list(DISC_BASES).index(g.title))
    return c[0] if c else None


def _us_base_here(pkgs, games, dest=None):
    """True when the US game can be the Ultimate base: already in <dest>/game, a 1.00 .pkg, or a 1.00 folder."""
    inst = _best_game(games, (US_TITLE,))
    return bool((dest and os.path.isfile(os.path.join(dest, "game", "PARAM.SFO")))
                or any(p.title == US_TITLE and p.kind == "base" for p in pkgs) or (inst and inst.vkey() <= (1, 0)))


def _program_hash_error(label, got, want, edition_name, hint=""):
    return ("The decrypted program (%s) is not the supported %s one.\nSHA-256 %s, expected %s.%s"
            % (label, edition_name, got, want, hint))


def setup_us(pkgs, raps, dest, log, dev_flash=None, games=()):
    us = [p for p in pkgs if p.title == US_TITLE]
    base = [p for p in us if p.kind == "base"]
    upd = sorted((p for p in us if p.kind == "update"), key=lambda i: i.vkey())
    inst = _best_game(games, (US_TITLE,))
    merged = bool(inst and inst.vkey() >= (1, 1))        # RPCS3 keeps the updates merged into one folder
    have_ver = {p.vkey() for p in upd}
    miss = []
    if not base and not inst:
        miss.append("No 1.00 game package found. Setup needs the base game .pkg for World Invitational "
                    "(US, %s), a file of about 3 GB. An unpacked game folder or an RPCS3 install works too." % US_TITLE)
    elif inst and not base and not merged and not inst.eboot:
        miss.append("The game folder %s has no USRDIR/EBOOT.BIN, so it is not a complete copy of the game." % inst.path)
    if not merged:
        for v, what in (((1, 1), "it holds game data (Toro and more)"), ((1, 2), "it holds game data")):
            if v not in have_ver:
                miss.append("Update %d.%02d is missing: %s. Add UP9000-%s_00-0000111122223333-A%02d%02d-V0100-PE.pkg."
                            % (v[0], v[1], what, US_TITLE, v[0], v[1]))
    prog_ok = (upd and upd[-1].vkey() >= (1, 3)) or (inst and inst.vkey() >= (1, 3) and inst.eboot)
    if not prog_ok:
        found = ("the newest update found is %s" % upd[-1].version) if upd else                 ("the game folder found is version %s" % (inst.version or "1.00")) if inst else "none was found"
        miss.append("Update 1.03 is missing: it holds the program (%s). Add "
                    "UP9000-%s_00-0000111122223333-A0103-V0100-PE.pkg." % (found, US_TITLE))
    if not raps:
        miss.append("The game's license file, UP9000-%s_00-0000111122223333.rap (16 bytes, from your own purchase), "
                    "or from a PS3 console its .rif and act.dat from exdata plus the console ID (IDPS)." % US_TITLE)
    if miss:
        raise SetupError("US setup is missing:\n  - " + "\n  - ".join(miss))
    # Decrypt the program first: it is the cheap step that proves the licence and packages fit.
    if upd and upd[-1].vkey() >= (1, 3) and not (inst and inst.vkey() > upd[-1].vkey()):
        log("[us] decrypting the newest EBOOT.BIN (version %s)" % upd[-1].version)
        info, blob = _newest_eboot(upd, log)
        label, ver = os.path.basename(info.path) if info else "", upd[-1].version
    else:
        log("[us] decrypting EBOOT.BIN from the game folder (version %s)" % inst.version)
        with open(inst.eboot, "rb") as f:
            blob = f.read()
        label, ver = inst.path, inst.version
    if blob is None:
        raise SetupError("None of the update packages holds an EBOOT.BIN, so there is no program to decrypt.")
    elf = decrypt_self(blob, make_rap_lookup(raps))
    got = sha256_hex(elf)
    if got != KNOWN["us103"]:
        raise SetupError(_program_hash_error(
            "%s, version %s" % (label, ver), got, KNOWN["us103"], "US 1.03",
            "\nCheck that update 1.03 is the newest one in the folder."))
    _begin(dest, log, "us")
    with open(os.path.join(dest, "EBOOT.elf"), "wb") as f:
        f.write(elf)
    log("[us] EBOOT.elf OK, SHA-256 %s" % got)
    game = os.path.join(dest, "game")
    if merged:
        log("[us] copying the installed game (%s, version %s) into game/" % (inst.path, inst.version))
        _copy_tree(inst.path, game, skip_rel=("USRDIR/EBOOT.BIN",))
        hdd_overlay = ()
    else:
        if base:
            log("[us] extracting the 1.00 base game (%s), this takes a few minutes" % _fmt_mb(base[0].size))
            _extract(base[0], game, log)
        else:
            log("[us] copying the 1.00 game folder %s into game/" % inst.path)
            _copy_tree(inst.path, game)
        hdd_overlay = [u for u in upd if u.vkey() <= (1, 2)]
    hdd = os.path.join(dest, "hdd0", "game", US_TITLE)
    for u in hdd_overlay:
        # straight into hdd0: USRDIR and PARAM.SFO only, never the program or the other root files
        _extract(u, hdd, log, skip=_hdd_skip(u))
    install_fonts(dest, dev_flash, log)
    return {"elf": os.path.join(dest, "EBOOT.elf"), "game": game, "sha": got}


def setup_ultimate(pkgs, raps, dest, log, us_game_dir=None, dev_flash=None, keep_staging=False, games=()):
    """us_game_dir is the base data's game folder: the US game (<dest>/game) or a dumped Asia/Japanese disc's
    PS3_GAME folder; build_ultimate_data picks the recipe from its TITLE_ID."""
    jp = [p for p in pkgs if p.title in JP_TITLES and p.kind == "update"]
    titles = sorted({p.title for p in jp})
    if not jp:
        msg = ("Ultimate setup is missing the Japanese update packages 01.01 to 01.27 "
               "(BCJS30089 .pkg files, or NPJA00086 for the PSN copy).")
        jgame = _best_game(games, JP_TITLES)
        if jgame:
            msg += ("\nThe game folder %s (version %s) holds the updates merged into one, and the Ultimate "
                    "build needs the 27 separate update packages, so it cannot use it." % (jgame.path, jgame.version or "?"))
        raise SetupError(msg)
    if len(titles) > 1:
        raise SetupError("The folder holds updates for more than one Japanese title (%s). Keep one." % ", ".join(titles))
    jp.sort(key=lambda i: i.vkey())
    vers = sorted({p.version for p in jp})
    if len(vers) != len(jp):
        raise SetupError("The folder holds two packages with the same update version. Remove the duplicates.")
    want = ["01.%02d" % i for i in range(1, 28)]
    gone = [v for v in want if v not in vers]
    if gone:
        raise SetupError("Ultimate setup needs every Japanese update from 01.01 to 01.27. Missing: %s." % ", ".join(gone))
    if not us_game_dir or not os.path.isfile(os.path.join(us_game_dir, "PARAM.SFO")):
        raise SetupError("Ultimate setup needs base game data: the US 1.00 game .pkg (%s), or a dump of the Asia "
                         "disc (BCAS20276) or Japanese disc (BCJS30089), meaning the folder that holds its "
                         "PS3_GAME folder." % US_TITLE)
    log("[ult] decrypting the 01.27 EBOOT.BIN (title %s)" % titles[0])
    info, blob = _newest_eboot(jp, log)
    if blob is None:
        raise SetupError("Update 01.27 holds no EBOOT.BIN.")
    elf = decrypt_self(blob, make_rap_lookup(raps))
    got = sha256_hex(elf)
    if got != KNOWN["jp127"]:
        raise SetupError("This copy's program differs from the supported one (Japanese 1.27, BCJS30089).\n"
                         "Its decrypted SHA-256 is %s; the supported one is %s.\n"
                         "The port runs only the supported program, so setup stops here. "
                         "(PSN copy NPJA00086 has not been tested.)" % (got, KNOWN["jp127"]))
    out = os.path.join(dest, "ultimate", "data")
    _begin(dest, log, "ult")
    os.makedirs(os.path.join(out, "eboot"), exist_ok=True)
    with open(os.path.join(out, "eboot", "jp127.elf"), "wb") as f:
        f.write(elf)
    log("[ult] jp127.elf OK, SHA-256 %s" % got)
    stage = os.path.join(dest, "work", "jp-updates")
    for p in jp:
        o = os.path.join(stage, p.version)
        if os.path.isfile(os.path.join(o, ".done")):
            continue
        shutil.rmtree(o, ignore_errors=True)
        _extract(p, o, log)
        open(os.path.join(o, ".done"), "w").close()
    log("[ult] building the Ultimate data (this is the long step)")
    if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_ultimate_data
    argv_save = sys.argv
    kind = build_ultimate_data.base_kind(us_game_dir) or "us"
    log("[ult] base data: %s (%s)" % ({"us": "the US game", "asia": DISC_BASES["BCAS20276"],
                                       "jp": DISC_BASES["BCJS30089"]}[kind], us_game_dir))
    sys.argv = ["build_ultimate_data", "--base", kind, "--lang", "en", "--out", out,
                "--base-dir", us_game_dir, "--updates", stage]
    try:
        rc = build_ultimate_data.main()
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else (1 if e.code else 0)
    finally:
        sys.argv = argv_save
    if rc:
        raise SetupError("The Ultimate data build failed (exit %s). The lines above say why." % rc)
    if not keep_staging:
        shutil.rmtree(stage, ignore_errors=True)
    install_fonts(dest, dev_flash, log)
    return {"elf": os.path.join(out, "eboot", "jp127.elf"), "out": out, "sha": got}


def _no_game_message(src, games, bad_notes):
    """Why nothing in this folder is a Hot Shots Golf install, in plain words."""
    lines = []
    hdd = src if os.path.basename(src.rstrip("\\/")).lower() == "dev_hdd0" else os.path.join(src, "dev_hdd0")
    other = [g for g in games if g.title not in (US_TITLE,) + JP_TITLES and g.title not in OTHER_EDITIONS]
    if os.path.isdir(os.path.join(hdd, "game")):
        lines.append("This RPCS3 folder has no Hot Shots Golf installed: %s holds no %s folder (US) and no "
                     "BCJS30089 or NPJA00086 folder (Ultimate). Install the game in RPCS3 first (File, Install "
                     ".pkg), or point setup at your .pkg and .rap files instead." % (os.path.join(hdd, "game"), US_TITLE))
    elif other:
        lines.append("The game folder %s is %s, not Hot Shots Golf (%s)." %
                     (other[0].path, other[0].title, US_TITLE))
    else:
        lines.append("No Hot Shots Golf files found in %s. Expected the .pkg files for %s (the 1.00 game and "
                     "updates 01.01 to 01.03) with the game's .rap, or an RPCS3 folder, or an unpacked game folder "
                     "(PARAM.SFO and USRDIR)." % (src, US_TITLE))
    return "\n".join(lines + bad_notes)


def _fetch(want, dest, log, fetched):
    """Download these official updates into <dest>/downloads -> list of PkgInfo."""
    import hsg_fetch
    _preflight(dest)
    try:
        paths = hsg_fetch.fetch(want, os.path.join(dest, "downloads"), log)
    except hsg_fetch.FetchError as e:
        raise SetupError(str(e))
    infos = []
    for p in paths:
        info = identify(p)
        if info is None:
            raise SetupError("The downloaded update %s could not be read. Delete the downloads folder in %s "
                             "and run setup again." % (os.path.basename(p), dest))
        infos.append(info)
        if p not in fetched:
            fetched.append(p)
    return infos


def _fetch_us(pkgs, raps, games, dest, log, fetched):
    """Download the US updates the folder lacks. Checks first that the parts no server can give are
    there (the 1.00 game and the license), and that the license opens update 1.03's program before
    fetching the rest. -> the package list with the downloads added."""
    import hsg_fetch
    us = [p for p in pkgs if p.title == US_TITLE]
    base = [p for p in us if p.kind == "base"]
    inst = _best_game(games, (US_TITLE,))
    miss = []
    if not base and not inst:
        miss.append("No 1.00 game package found. Setup needs the base game .pkg for World Invitational "
                    "(US, %s), a file of about 3 GB. An unpacked game folder or an RPCS3 install works too." % US_TITLE)
    elif inst and not base and inst.vkey() < (1, 1) and not inst.eboot:
        miss.append("The game folder %s has no USRDIR/EBOOT.BIN, so it is not a complete copy of the game." % inst.path)
    if not raps:
        miss.append("The game's license file, UP9000-%s_00-0000111122223333.rap (16 bytes, from your own purchase), "
                    "or from a PS3 console its .rif and act.dat from exdata plus the console ID (IDPS)." % US_TITLE)
    if miss:
        raise SetupError("US setup is missing:\n  - " + "\n  - ".join(miss) +
                         "\nThe updates 1.01 to 1.03 are not needed in the folder: setup downloads them from "
                         "Sony's update server.")
    have = {p.vkey() for p in us if p.kind == "update"}
    if inst and inst.vkey() >= (1, 1):          # an RPCS3-style install with the updates merged in
        want = [] if (inst.vkey() >= (1, 3) or (1, 3) in have) else \
            [e for e in hsg_fetch.entries(US_TITLE) if version_key(e.version) == (1, 3)]
    else:
        want = [e for e in hsg_fetch.entries(US_TITLE) if version_key(e.version) not in have]
    if not want:
        return pkgs
    want.sort(key=lambda e: version_key(e.version) != (1, 3))      # the program first
    got = []
    if version_key(want[0].version) == (1, 3):
        got = _fetch(want[:1], dest, log, fetched)
        _license_opens_103(got, raps, log)
        want = want[1:]
    else:                                        # 1.03 is in the folder already: check it before fetching
        _license_opens_103([p for p in us if p.kind == "update" and p.vkey() == (1, 3)], raps, log)
    got += _fetch(want, dest, log, fetched) if want else []
    return dedupe(pkgs + got)


def _license_opens_103(infos, raps, log):
    """Stop before any (further) download when the license does not open update 1.03's program."""
    _info, blob = _newest_eboot(infos, log)
    if blob is None:
        return
    if sha256_hex(decrypt_self(blob, make_rap_lookup(raps))) != KNOWN["us103"]:
        raise SetupError("Your license does not open the 1.03 program: check that the .rap (or .rif) "
                         "belongs to %s. Nothing else was downloaded." % US_TITLE)
    log("[download] the license opens update 1.03")


def _plain_us_base(pkgs, games):
    """True when the plain 1.00 US game is here (a .pkg or an unpacked 1.00 folder): the Ultimate data build
    was tested on that, not on an install with the updates merged in."""
    inst = _best_game(games, (US_TITLE,))
    return any(p.title == US_TITLE and p.kind == "base" for p in pkgs) or bool(inst and inst.vkey() <= (1, 0))


def _fetch_ult(pkgs, games, dest, log, fetched):
    """Download the Japanese updates 01.01 to 01.27 (the disc game's, BCJS30089) the folder lacks.
    -> the package list with the downloads added."""
    import hsg_fetch
    if not (_us_base_here(pkgs, games, dest) or disc_base(games)):
        raise SetupError("The Ultimate Edition is built on base game data: put the 1.00 game package for World "
                         "Invitational (US, %s) in the folder, or a dump of the Asia disc (BCAS20276) or Japanese "
                         "disc (BCJS30089) with its PS3_GAME folder. Nothing was downloaded." % US_TITLE)
    jp = [p for p in pkgs if p.title in JP_TITLES and p.kind == "update"]
    disc = [p for p in jp if p.title == hsg_fetch.ULT_TITLE]
    other = [p for p in jp if p.title != hsg_fetch.ULT_TITLE]
    if other and not disc and len({p.vkey() for p in other}) >= 27:
        return pkgs                              # a full set of another title's updates: use it as before
    if other:
        log("[download] using the disc game's updates (%s) instead of the %d %s package(s) in the folder"
            % (hsg_fetch.ULT_TITLE, len(other), other[0].title))
        pkgs = [p for p in pkgs if p not in other]
    have = {p.vkey() for p in disc}
    want = [e for e in hsg_fetch.entries(hsg_fetch.ULT_TITLE) if version_key(e.version) not in have]
    if not want:
        return pkgs
    return dedupe(pkgs + _fetch(want, dest, log, fetched))


def _drop_downloads(fetched, dest, log):
    total = 0
    for p in fetched:
        try:
            total += os.path.getsize(p)
            os.remove(p)
        except OSError:
            pass
    try:
        os.rmdir(os.path.join(dest, "downloads"))
    except OSError:
        pass
    if fetched:
        log("[download] removed the %d downloaded update package(s) (%.2f GB): the game does not need them"
            % (len(fetched), total / 1e9))


def run_setup(src, dest, edition="auto", dev_flash=None, keep_staging=False, log=print, idps=None,
              download=False, keep_downloads=False):
    """The whole flow. Returns 0 on success, 2 on a plain user-facing failure.

    src is a folder of .pkg and .rap files, an RPCS3 folder (or its dev_hdd0), or an unpacked game
    folder (PARAM.SFO and USRDIR); any mix of these in one folder works.
    download: fetch the official updates the folder lacks from Sony's update server (hsg_fetch.py),
    so only the 1.00 game and the license are needed. With edition "auto" it then sets up both
    editions. The downloads are deleted after a successful setup unless keep_downloads."""
    bad_notes = []
    fetched = []
    scanned = ([], [])            # what the folder holds, for the other-edition note on a failure
    optional_ult = False          # Ultimate added by "auto" with downloads: its failure leaves the US result
    try:
        src = os.path.normpath(src)
        if not os.path.isdir(src):
            raise SetupError("The folder %s does not exist. Pick the folder that holds your .pkg and .rap "
                             "files, or drop it on the launcher window." % src)
        load_keys()
        log("[scan] looking in %s" % src)
        extra = {}
        pkgs, raps, bad, games = scan_all(src, extra=extra)
        scanned = (pkgs, games)
        typed = parse_idps(idps)
        if typed is None and extra["idps"]:
            if len(extra["idps"]) > 1:
                log("[scan] more than one console ID file found; using the first (%d found)" % len(extra["idps"]))
            typed = extra["idps"][0]
        raps = Licenses(raps, extra["rifs"], extra["actdats"], typed)
        for i in pkgs:
            log("[scan] %s" % i.short())
        for g in games:
            log("[scan] game folder %s" % g.short())
        for r in raps.raps + raps.rifs + raps.actdats:
            log("[scan] license file %s" % os.path.basename(r))
        if typed is not None and (raps.rifs or raps.actdats):
            log("[scan] console ID given")
        for b in bad:
            note = diagnose_pkg(b) or ("%s is damaged or not a PS3 package." % os.path.basename(b))
            bad_notes.append(note)
            log("[scan] skipped: " + note)
        has_us = any(p.title == US_TITLE for p in pkgs) or any(g.title == US_TITLE for g in games)
        has_jp = any(p.title in JP_TITLES for p in pkgs)
        disc = disc_base(games)
        if disc:
            log("[scan] %s can be the Ultimate Edition's base data%s" % (
                DISC_BASES[disc.title], " (the US game is used instead)" if has_us else ""))
        if edition == "auto":
            if not (has_us or has_jp or disc):
                raise SetupError(_no_game_message(src, games, []))
            if not has_us and disc:
                log("[scan] no US game here: only the Ultimate Edition is set up, from %s" % DISC_BASES[disc.title])
            if not has_jp and any(g.title in JP_TITLES and g.category != "DG" for g in games):
                log("[scan] the Japanese game folder is one merged install: Ultimate needs the 27 update "
                    "packages, so only the US game is set up")
            if download and has_us:
                if _plain_us_base(pkgs, games) or disc:
                    edition, optional_ult = "both", True
                else:
                    edition = "us"
                    log("[scan] the US game here is an install with its updates merged in; the Ultimate Edition "
                        "is built from the plain 1.00 game package, so only the US game is set up")
            else:
                edition = "both" if (has_us and has_jp) else ("us" if has_us else "ult")
                if has_us and not has_jp and not download:
                    log("[scan] no Japanese updates in the folder and downloads are off: the Ultimate Edition "
                        "is skipped")
        key = os.path.abspath(dest)
        _BEGUN.discard(key)
        _PRIOR[key] = _prior_editions(dest)
        _MARKED[key] = set()
        _DONE[key] = set()
        first = "us" if edition in ("us", "both") else "ult"
        _NEED[key] = (estimate_need(pkgs, games, first, download, dest),
                      (("game",) if _us_merged(games) else ("game", "hdd0")) if first == "us"
                      else (("ultimate",) if os.path.isfile(os.path.join(dest, "game", "PARAM.SFO"))
                            else ("game", "ultimate")))
        res = {}
        if edition in ("us", "both"):
            if download:
                pkgs = _fetch_us(pkgs, raps, games, dest, log, fetched)
            res["us"] = setup_us(pkgs, raps, dest, log, dev_flash, games)
            _finished(dest, "us")
        if edition in ("ult", "both"):
            try:
                res["ult"] = _ult_stage(pkgs, raps, games, dest, log, dev_flash, keep_staging, download, fetched,
                                        res)
            except (SetupError, OSError) as e:
                if not optional_ult:
                    raise
                for line in (str(e) if isinstance(e, SetupError) else plain_oserror(e, dest)).splitlines():
                    log("[error] " + line)
                log("[ult] the Ultimate Edition was skipped; the US game is ready. Run setup again with the same "
                    "folder to add the Ultimate Edition (finished downloads are kept).")
                fetched[:] = [f for f in fetched if hsg_fetch_title(f) == US_TITLE]
        shutil.rmtree(os.path.join(dest, "work"), ignore_errors=True)
        if not keep_downloads:
            _drop_downloads(fetched, dest, log)
        write_state(dest, {"state": "done", "finished": _now(),
                           "editions": [k for k in ("us", "ult") if k in res or k in _complete(key)]})
        log("[done] setup finished. Open HotShotsGolfLauncher.exe and press Save and Play.")
        return 0
    except (SetupError, OSError) as e:
        text = str(e) if isinstance(e, SetupError) else plain_oserror(e, dest)
        if isinstance(e, SetupError):
            have_us = (os.path.isfile(os.path.join(dest, "game", "PARAM.SFO"))
                       and os.path.isfile(os.path.join(dest, "EBOOT.elf")))
            if any(m in text for m in NOTE_ERRORS) and not have_us:
                text = "\n".join(filter(None, [text, other_edition_note(*scanned)]))
        for line in (text.splitlines() + [n for n in bad_notes if n not in text]):
            log("[error] " + line)
        return 2


def hsg_fetch_title(path):
    """Title ID in a downloaded update's file name (UP9000-NPUA80864_00-...)."""
    m = re.search(r"-([A-Z]{4}\d{5})_", os.path.basename(path))
    return m.group(1) if m else ""


def _ult_stage(pkgs, raps, games, dest, log, dev_flash, keep_staging, download, fetched, res):
    """The Ultimate part of run_setup: download its updates if asked, then build it."""
    if res.get("us"):          # the US stage is done: check room for the Ultimate stage on its own
        key = os.path.abspath(dest)
        _NEED[key] = (estimate_need(pkgs, games, "ult", download, dest), ("ultimate",))
        _BEGUN.discard(key)
        _preflight(dest)
    if download:
        pkgs = _fetch_ult(pkgs, games, dest, log, fetched)
    disc = disc_base(games)
    if disc and not _plain_us_base(pkgs, games) and _us_merged(games):
        log("[ult] the US game here has its updates merged in; the Ultimate data is built from %s instead"
            % DISC_BASES[disc.title])
        return setup_ultimate(pkgs, raps, dest, log, disc.path, dev_flash, keep_staging, games)
    game = os.path.join(dest, "game")
    if not os.path.isfile(os.path.join(game, "PARAM.SFO")):
        # Ultimate only: the base game is still needed for its data.
        base = [p for p in pkgs if p.title == US_TITLE and p.kind == "base"]
        inst = _best_game(games, (US_TITLE,))
        if base:
            _begin(dest, log, "ult")
            log("[ult] extracting the US base game")
            _extract(base[0], game, log)
        elif inst and inst.vkey() <= (1, 0):
            _begin(dest, log, "ult")
            log("[ult] copying the US base game folder")
            _copy_tree(inst.path, game)
        elif disc_base(games):
            # No US game: the disc dump is read in place; its files are linked or copied into the Ultimate data.
            game = disc_base(games).path
    elif res.get("us") and _best_game(games, (US_TITLE,)) and                     _best_game(games, (US_TITLE,)).vkey() >= (1, 1) and                     not any(p.title == US_TITLE and p.kind == "base" for p in pkgs):
        log("[ult] note: the US game here is an installed copy with updates merged in; "
            "the Ultimate data build has only been tested on the plain 1.00 base")
    return setup_ultimate(pkgs, raps, dest, log, game, dev_flash, keep_staging, games)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="--setup", description="Set up from your own .pkg and .rap files")
    ap.add_argument("src", help="folder with your .pkg and .rap files (searched recursively), or an RPCS3 "
                                "folder / its dev_hdd0 with the game installed, or an unpacked game folder")
    ap.add_argument("dest", help="install folder (next to HotShotsGolfRecomp.exe)")
    ap.add_argument("--edition", choices=("auto", "us", "ult", "both"), default="auto")
    ap.add_argument("--dev-flash", help="a real dev_flash folder, if you have one (fonts are copied from it)")
    ap.add_argument("--keep-staging", action="store_true")
    ap.add_argument("--idps", help="console ID for a .rif license from a PS3 console: 32 hex characters "
                                   "(or put idps.bin in the folder)")
    ap.add_argument("--no-download", action="store_true",
                    help="do not download missing official updates from Sony's update server")
    ap.add_argument("--keep-downloads", action="store_true",
                    help="keep the downloaded update packages in <install>/downloads after setup")
    a = ap.parse_args(argv)
    return run_setup(a.src, a.dest, a.edition, a.dev_flash, a.keep_staging, log=lambda s: print(s, flush=True),
                     idps=a.idps, download=not a.no_download, keep_downloads=a.keep_downloads)


if __name__ == "__main__":
    sys.exit(main())
