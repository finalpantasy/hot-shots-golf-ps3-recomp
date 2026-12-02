#!/usr/bin/env python3
"""Set up the PC port from the player's own files, with no RPCS3 and no PS3 firmware.

usage: hsg_setup.py --setup <folder with .pkg and .rap files> <install dir>
                    [--edition us|ult|auto] [--dev-flash <real dev_flash>] [--keep-staging]

(also reachable as `HotShotsGolfLauncher.exe --setup ...`)

What it does
  1. Scans the folder (recursively) for .pkg and .rap files. A package is identified by the
     content ID in its header and the TITLE_ID, CATEGORY and version in its PARAM.SFO, never
     by its file name.
  2. US (World Invitational 1.03): extracts the 1.00 base to <install>/game, lays the 1.01 and
     1.02 data into <install>/hdd0/game/NPUA80864/USRDIR, decrypts the newest EBOOT.BIN to
     <install>/EBOOT.elf and checks its SHA-256.
  3. Ultimate (JP 1.27): extracts the JP updates 01.01 .. 01.27, runs the existing Ultimate data
     build, decrypts the 1.27 EBOOT to <install>/ultimate/data/eboot/jp127.elf and checks its
     SHA-256.
  4. Fonts: copies a real dev_flash/data/font when the player gives one (--dev-flash), else
     installs the bundled free substitute font (fonts/, SIL OFL) under the names the runtime opens.

The decryption keys are Sony's public PS3 keys. They are not in the repository: they come from
work/keys/ps3keys.json (git-ignored) and the frozen launcher carries a copy
(tools/build_launcher.py embeds it). This file holds no key bytes.

The SELF/NPDRM layout used here follows the public format description (psdevwiki: SELF_File_Format
and NPDRM, PKG files). It was written from that description, not copied from another program.
"""
import hashlib
import json
import os
import re
import shutil
import struct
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
US_FONT = "SCE-PS3-RD-R-LATIN2.TTF"


class SetupError(Exception):
    """A plain, user-facing failure."""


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
        h = self.f.read(0xC0)
        if len(h) < 0xA0 or h[:4] != b"\x7fPKG":
            raise SetupError("%s is not a PS3 .pkg file." % os.path.basename(path))
        self.rev, self.ptype = struct.unpack(">HH", h[4:8])
        self.item_count = struct.unpack(">I", h[0x14:0x18])[0]
        self.total_size, self.data_off, self.data_size = struct.unpack(">QQQ", h[0x18:0x30])
        self.content_id = h[0x30:0x54].split(b"\0")[0].decode("ascii", "replace")
        self.digest = h[0x60:0x70]
        self.riv = h[0x70:0x80]
        self.mode = "debug" if self.rev == 0 else "retail"
        if self.ptype != 1:
            raise SetupError("%s is not a PS3 package (type %d). PSP and PS Vita packages are not used here."
                             % (os.path.basename(path), self.ptype))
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
            ks = AES.new(_kb("pkg_gpkg_key"), AES.MODE_CTR, nonce=b"", initial_value=ctr).encrypt(b"\0" * len(raw))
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
                raise SetupError("%s has a damaged file table." % os.path.basename(self.path))
            no, ns, fo, fs, flags = struct.unpack(">IIQQI", e[:28])
            nm = t[no:no + ns]
            if not nm or any(c < 0x20 or c > 0x7E for c in nm):
                raise SetupError("%s has an unreadable file table (is the file complete?)"
                                 % os.path.basename(self.path))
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
        (matched against the full in-package path) are left out. Returns the file count."""
        count = 0
        base = os.path.abspath(out_dir)
        for name, fo, fs, typ in self.items:
            parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")
                     and not os.path.splitdrive(p)[0]]
            if not parts:
                continue
            dst = os.path.join(base, *parts)
            if os.path.commonpath([base, os.path.abspath(dst)]) != base:
                continue
            if typ == 4:
                os.makedirs(dst, exist_ok=True)
                continue
            if "/".join(parts) in skip:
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


def scan(folder):
    """-> (list of PkgInfo, list of rap paths, list of skipped .pkg paths)."""
    pkgs, raps, bad = [], [], []
    for dp, _dn, fn in os.walk(folder):
        for n in sorted(fn):
            full = os.path.join(dp, n)
            low = n.lower()
            if low.endswith(".pkg"):
                info = identify(full)
                if info:
                    pkgs.append(info)
                else:
                    bad.append(full)
            elif low.endswith(".rap") and os.path.getsize(full) == 16:
                raps.append(full)
    return dedupe(pkgs), raps, bad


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


class SelfInfo:
    pass


def self_info(data):
    """Header facts about a SELF: NPDRM content ID (or None), key type and revision."""
    if data[:4] != b"SCE\0":
        raise SetupError("The program file is not a PS3 executable (SELF).")
    si = SelfInfo()
    _ver, si.rev, _typ, si.meta, si.hsize, si.dsize = struct.unpack(">IHHIQQ", data[4:0x20])
    (si.app_off, si.elf_off, si.phdr_off, si.shdr_off, si.seg_off, _vo,
     si.ctrl_off, si.ctrl_size) = struct.unpack(">8Q", data[0x28:0x68])
    si.ptype = struct.unpack(">I", data[si.app_off + 12:si.app_off + 16])[0]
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
    mi = bytearray(data[si.meta + 0x20:si.meta + 0x60])
    if si.npd:
        lic, cid = si.npd
        if lic in (1, 2):
            rap = rap_lookup(cid) if rap_lookup else None
            if rap is None:
                raise SetupError("Missing license file %s.rap (the game's license, from your own purchase)." % cid)
            klic = rap_to_klic(rap)
        elif lic == 3:
            klic = bytes.fromhex(k["np_klic_free"])
        else:
            raise SetupError("Unknown license type %d in the executable." % lic)
        npkey = AES.new(_kb("np_klic_key"), AES.MODE_ECB).decrypt(klic)
        mi = bytearray(AES.new(npkey, AES.MODE_CBC, iv=b"\0" * 16).decrypt(bytes(mi)))
    mi = AES.new(bytes.fromhex(ks["erk"]), AES.MODE_CBC, iv=bytes.fromhex(ks["riv"])).decrypt(bytes(mi))
    if mi[16] != 0 or mi[48] != 0:
        raise SetupError("Could not decrypt the executable: the license file does not match it.")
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
    """content ID -> rap bytes, by the rap's file name (the way a PS3 names it); a lone .rap is the
    fallback when no name matches."""
    def look(cid):
        for r in raps:
            if os.path.splitext(os.path.basename(r))[0].lower() == cid.lower():
                with open(r, "rb") as f:
                    return f.read(16)
        return None
    return look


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


def _extract(info, out_dir, log, skip=()):
    p = Pkg(info.path)
    try:
        n = p.extract(out_dir, skip=skip)
    finally:
        p.close()
    log("[pkg] %s -> %s (%d files)" % (os.path.basename(info.path), out_dir, n))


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
            if r in skip_rel:
                continue
            d = os.path.join(dst, os.path.normpath(os.path.join(rel, n)))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(os.path.join(dp, n), d)


def setup_us(pkgs, raps, dest, log, dev_flash=None):
    us = [p for p in pkgs if p.title == US_TITLE]
    base = [p for p in us if p.kind == "base"]
    upd = sorted((p for p in us if p.kind == "update"), key=lambda i: i.vkey())
    miss = []
    if not base:
        miss.append("The 1.00 game package for World Invitational (US, %s): a .pkg of about 3 GB." % US_TITLE)
    if not upd:
        miss.append("The update packages 01.01, 01.02 and 01.03 for %s (UP9000-%s_00-...-A0101/A0102/A0103-...pkg)."
                    % (US_TITLE, US_TITLE))
    elif upd[-1].vkey() < (1, 3):
        miss.append("The 01.03 update package for %s (the newest found is %s)." % (US_TITLE, upd[-1].version))
    if not raps:
        miss.append("The game's license file, UP9000-%s_00-0000111122223333.rap (16 bytes, from your own purchase)."
                    % US_TITLE)
    if miss:
        raise SetupError("US setup is missing:\n  - " + "\n  - ".join(miss))
    # Decrypt the program first: it is the cheap step that proves the licence and packages fit.
    log("[us] decrypting the newest EBOOT.BIN (version %s)" % upd[-1].version)
    info, blob = _newest_eboot(upd, log)
    if blob is None:
        raise SetupError("None of the update packages holds an EBOOT.BIN, so there is no program to decrypt.")
    elf = decrypt_self(blob, make_rap_lookup(raps))
    got = sha256_hex(elf)
    if got != KNOWN["us103"]:
        raise SetupError("The decrypted program (from %s, version %s) is not the supported US 1.03 one.\n"
                         "SHA-256 %s, expected %s. Check that the 1.03 update is the newest package in the folder."
                         % (os.path.basename(info.path), info.version, got, KNOWN["us103"]))
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, "EBOOT.elf"), "wb") as f:
        f.write(elf)
    log("[us] EBOOT.elf OK, SHA-256 %s" % got)
    game = os.path.join(dest, "game")
    log("[us] extracting the 1.00 base game (%s), this takes a few minutes" % _fmt_mb(base[0].size))
    _extract(base[0], game, log)
    hdd = os.path.join(dest, "hdd0", "game", US_TITLE)
    for u in upd:
        if u.vkey() > (1, 2):
            continue
        tmp = os.path.join(dest, "work", "us-%s" % u.version)
        _extract(u, tmp, log)
        _copy_tree(os.path.join(tmp, "USRDIR"), os.path.join(hdd, "USRDIR"), skip_rel=("EBOOT.BIN",))
        if os.path.isfile(os.path.join(tmp, "PARAM.SFO")):
            os.makedirs(hdd, exist_ok=True)
            shutil.copyfile(os.path.join(tmp, "PARAM.SFO"), os.path.join(hdd, "PARAM.SFO"))
        shutil.rmtree(tmp, ignore_errors=True)
    install_fonts(dest, dev_flash, log)
    return {"elf": os.path.join(dest, "EBOOT.elf"), "game": game, "sha": got}


def setup_ultimate(pkgs, raps, dest, log, us_game_dir=None, dev_flash=None, keep_staging=False):
    jp = [p for p in pkgs if p.title in JP_TITLES and p.kind == "update"]
    titles = sorted({p.title for p in jp})
    if not jp:
        raise SetupError("Ultimate setup is missing the Japanese update packages 01.01 to 01.27 "
                         "(BCJS30089 .pkg files, or NPJA00086 for the PSN copy).")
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
        raise SetupError("Ultimate setup needs the US base game too (the 1.00 .pkg for %s)." % US_TITLE)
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
    sys.argv = ["build_ultimate_data", "--base", "us", "--lang", "en", "--out", out,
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


def run_setup(src, dest, edition="auto", dev_flash=None, keep_staging=False, log=print):
    """The whole flow. Returns 0 on success, 2 on a plain user-facing failure."""
    try:
        if not os.path.isdir(src):
            raise SetupError("The folder %s does not exist." % src)
        load_keys()
        log("[scan] looking in %s" % src)
        pkgs, raps, bad = scan(src)
        for i in pkgs:
            log("[scan] %s" % i.short())
        for r in raps:
            log("[scan] license file %s" % os.path.basename(r))
        for b in bad:
            log("[scan] skipped %s (not a PS3 game package)" % os.path.basename(b))
        has_us = any(p.title == US_TITLE for p in pkgs)
        has_jp = any(p.title in JP_TITLES for p in pkgs)
        if edition == "auto":
            if not (has_us or has_jp):
                raise SetupError("No Hot Shots Golf packages found in %s. Expected the %s game and updates "
                                 "(US) or the BCJS30089 / NPJA00086 updates (Ultimate)." % (src, US_TITLE))
            edition = "both" if (has_us and has_jp) else ("us" if has_us else "ult")
        res = {}
        if edition in ("us", "both"):
            res["us"] = setup_us(pkgs, raps, dest, log, dev_flash)
        if edition in ("ult", "both"):
            game = os.path.join(dest, "game")
            if not os.path.isfile(os.path.join(game, "PARAM.SFO")):
                # Ultimate only: the base game is still needed for its data.
                base = [p for p in pkgs if p.title == US_TITLE and p.kind == "base"]
                if base:
                    log("[ult] extracting the US base game")
                    _extract(base[0], game, log)
            res["ult"] = setup_ultimate(pkgs, raps, dest, log, game, dev_flash, keep_staging)
        shutil.rmtree(os.path.join(dest, "work"), ignore_errors=True)
        log("[done] setup finished. Open HotShotsGolfLauncher.exe and press Save and Play.")
        return 0
    except SetupError as e:
        for line in str(e).splitlines():
            log("[error] " + line)
        return 2


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="--setup", description="Set up from your own .pkg and .rap files")
    ap.add_argument("src", help="folder with your .pkg and .rap files (searched recursively)")
    ap.add_argument("dest", help="install folder (next to HotShotsGolfRecomp.exe)")
    ap.add_argument("--edition", choices=("auto", "us", "ult", "both"), default="auto")
    ap.add_argument("--dev-flash", help="a real dev_flash folder, if you have one (fonts are copied from it)")
    ap.add_argument("--keep-staging", action="store_true")
    a = ap.parse_args(argv)
    return run_setup(a.src, a.dest, a.edition, a.dev_flash, a.keep_staging, log=lambda s: print(s, flush=True))


if __name__ == "__main__":
    sys.exit(main())
