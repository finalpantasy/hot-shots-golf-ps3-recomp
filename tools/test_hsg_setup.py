"""Checks for tools/hsg_setup.py (run: python -m unittest tools/test_hsg_setup.py).

Synthetic tests build tiny packages in a temp dir; they need the PS3 key file
(work/keys/ps3keys.json, see tools/make_keyfile.py) and skip without it. The decryptor tests
use the player's real files and skip when those are absent. Point them elsewhere with
HSG_TEST_US_UPDATES, HSG_TEST_JP_UPDATES and HSG_TEST_RAP."""
import glob
import hashlib
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hsg_setup as S  # noqa: E402

US_UPD = os.environ.get("HSG_TEST_US_UPDATES", "A:/hsg-updates/NPUA80864")
JP_UPD = os.environ.get("HSG_TEST_JP_UPDATES", "A:/hsg-updates/BCJS30089")
RAP = os.environ.get("HSG_TEST_RAP", "F:/Hotshots Golf/external/rpcs3/dev_hdd0/home/00000001/exdata/"
                                       "UP9000-NPUA80864_00-0000111122223333.rap")
HAVE_KEYS = bool(S.keys_path())


def make_sfo(**kv):
    keys, data, ents = b"", b"", b""
    for k, v in kv.items():
        raw = v.encode() + b"\0"
        ents += struct.pack("<HHIII", len(keys), 0x0204, len(raw), len(raw), len(data))
        keys += k.encode() + b"\0"
        data += raw
    kt = 20 + len(ents)
    dt = kt + len(keys)
    return struct.pack("<4sIIII", b"\0PSF", 0x101, kt, dt, len(kv)) + ents + keys + data


def make_pkg(path, content_id, files, size_pad=0, debug=False):
    """Retail-style PS3 package holding `files` {name: bytes}, encrypted with the package key."""
    from Crypto.Cipher import AES
    names = b""
    table = b""
    body = b""
    base = 0x20 * len(files)
    for n in files:
        names += n.encode() + b"\0"
    name_at = base
    data_at = base + len(names)
    data_at += (-data_at) % 16
    off = data_at
    noff = name_at
    for n, blob in files.items():
        if blob is None:        # a directory entry
            table += struct.pack(">IIQQII", noff, len(n), off, 0, 4, 0)
            noff += len(n) + 1
            continue
        table += struct.pack(">IIQQII", noff, len(n), off, len(blob), 3, 0)
        noff += len(n) + 1
        body += blob + b"\0" * ((-len(blob)) % 16)
        off += len(blob) + ((-len(blob)) % 16)
    plain = table + names + b"\0" * (data_at - base - len(names)) + body + b"\0" * size_pad
    riv = bytes(range(16))
    digest = bytes(range(0xA0, 0xB0))
    if debug:
        import hashlib as _h
        ks = b""
        for i in range((len(plain) + 15) // 16):
            k = bytearray(0x40)
            k[0:8] = k[8:16] = digest[0:8]
            k[16:24] = k[24:32] = digest[8:16]
            k[0x38:0x40] = i.to_bytes(8, "big")
            ks += _h.sha1(bytes(k)).digest()[:16]
        ks = bytes(a ^ b for a, b in zip(plain, ks))
    else:
        ks = AES.new(S._kb("pkg_gpkg_key"), AES.MODE_CTR, nonce=b"",
                     initial_value=int.from_bytes(riv, "big")).encrypt(plain)
    hdr = bytearray(0xC0)
    hdr[0:4] = b"\x7fPKG"
    struct.pack_into(">HH", hdr, 4, 0 if debug else 0x8000, 1)
    struct.pack_into(">I", hdr, 0x14, len(files))
    struct.pack_into(">QQQ", hdr, 0x18, 0xC0 + len(plain), 0xC0, len(plain))
    hdr[0x30:0x30 + len(content_id)] = content_id.encode()
    hdr[0x60:0x70] = digest
    hdr[0x70:0x80] = riv
    with open(path, "wb") as f:
        f.write(bytes(hdr) + ks)


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class Identify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def pkg(self, name, title, cat, ver, eboot=True, sub=""):
        files = {"PARAM.SFO": make_sfo(TITLE_ID=title, CATEGORY=cat, APP_VER=ver)}
        if eboot:
            files["USRDIR/EBOOT.BIN"] = b"SCE\0stub"
        p = os.path.join(self.d, sub, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        make_pkg(p, "UP9000-%s_00-0000111122223333" % title, files)
        return p

    def test_identified_by_content_not_file_name(self):
        p = self.pkg("whatever-name.pkg", "NPUA80864", "HG", "01.02")
        i = S.identify(p)
        self.assertEqual((i.title, i.category, i.version, i.kind), ("NPUA80864", "HG", "01.02", "update"))
        self.assertEqual(i.content_id, "UP9000-NPUA80864_00-0000111122223333")

    def test_base_update_and_dlc_kinds(self):
        self.assertEqual(S.identify(self.pkg("a.pkg", "NPUA80864", "HG", "01.00")).kind, "base")
        self.assertEqual(S.identify(self.pkg("b.pkg", "BCJS30089", "GD", "01.27")).kind, "update")
        self.assertEqual(S.identify(self.pkg("c.pkg", "NPUA80864", "AC", "01.00", eboot=False)).kind, "dlc")
        self.assertEqual(S.identify(self.pkg("d.pkg", "NPUA80864", "GD", "01.00", eboot=False)).kind, "other")

    def test_not_a_package(self):
        p = os.path.join(self.d, "x.pkg")
        with open(p, "wb") as f:
            f.write(b"not a package at all" * 20)
        self.assertIsNone(S.identify(p))

    def test_scan_is_recursive_and_dedupes(self):
        self.pkg("one.pkg", "NPUA80864", "HG", "01.01", sub="a")
        self.pkg("two.pkg", "NPUA80864", "HG", "01.01", sub="b/c")      # same update twice
        self.pkg("three.pkg", "NPUA80864", "HG", "01.02", sub="b")
        open(os.path.join(self.d, "k.rap"), "wb").write(b"\0" * 16)
        open(os.path.join(self.d, "junk.rap"), "wb").write(b"\0" * 5)   # wrong size: not a rap
        pkgs, raps, bad = S.scan(self.d)
        self.assertEqual([p.version for p in pkgs], ["01.01", "01.02"])
        self.assertEqual(len(raps), 1)
        self.assertEqual(bad, [])

    def test_extract_keeps_tree_and_content(self):
        p = self.pkg("e.pkg", "NPUA80864", "HG", "01.03")
        out = os.path.join(self.d, "out")
        pk = S.Pkg(p)
        pk.extract(out)
        pk.close()
        self.assertEqual(open(os.path.join(out, "USRDIR", "EBOOT.BIN"), "rb").read(), b"SCE\0stub")

    def test_rust_and_python_extractors_give_the_same_tree(self):
        exe = S.hsg_pkg_path()
        if not exe:
            self.skipTest("hsg_pkg.exe is not built (cargo build --release in tools/hsg_pkg)")
        files = {"PARAM.SFO": make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG", APP_VER="01.03"),
                 "USRDIR": None, "USRDIR/EBOOT.BIN": b"SCE\0stub", "USRDIR/a/b.dat": bytes(range(256)) * 20011 + b"xyz",
                 "USRDIR/empty": b"", "ICON0.PNG": b"png", "../evil.txt": b"no", "C:/drive.txt": b"d",
                 "USRDIR/odd.bin": b"q" * 13}
        for debug in (False, True):
            p = os.path.join(self.d, "x%d.pkg" % debug)
            make_pkg(p, "UP9000-NPUA80864_00-0000111122223333", files, debug=debug)
            trees = []
            for name, rust in (("py", False), ("rs", True)):
                out = os.path.join(self.d, "o%d%s" % (debug, name))
                pk = S.Pkg(p)
                try:
                    skip = ("ICON0.PNG", "USRDIR/odd.bin")
                    n = pk._extract_rust(exe, out, skip) if rust else pk._extract_py(out, skip)
                finally:
                    pk.close()
                t = {}
                for dp, dn, fn in os.walk(out):
                    for d in dn:
                        t[os.path.relpath(os.path.join(dp, d), out) + "/"] = None
                    for f in fn:
                        with open(os.path.join(dp, f), "rb") as fh:
                            t[os.path.relpath(os.path.join(dp, f), out)] = fh.read()
                trees.append((n, t))
            self.assertEqual(trees[0], trees[1])
            self.assertEqual(trees[1][1][os.path.join("USRDIR", "a", "b.dat")], files["USRDIR/a/b.dat"])
            self.assertNotIn("ICON0.PNG", trees[1][1])
            self.assertEqual(trees[1][0], 6)

    def test_missing_inputs_are_plain_lines(self):
        lines = []
        rc = S.run_setup(self.d, os.path.join(self.d, "inst"), log=lines.append)
        self.assertEqual(rc, 2)
        self.assertIn("No Hot Shots Golf files found", "\n".join(lines))
        self.pkg("u.pkg", "NPUA80864", "HG", "01.01")
        lines = []
        rc = S.run_setup(self.d, os.path.join(self.d, "inst"), log=lines.append)
        text = "\n".join(lines)
        self.assertEqual(rc, 2)
        self.assertIn("No 1.00 game package found", text)
        self.assertIn("Update 1.03 is missing: it holds the program", text)
        self.assertIn(".rap", text)


CID = "UP9000-NPUA80864_00-0000111122223333"


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class PlainErrors(unittest.TestCase):
    """Every way setup can fail names the file and the fix."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.dest = os.path.join(self.d, "inst")

    def tearDown(self):
        self.tmp.cleanup()

    def pkg(self, name, title, cat, ver, eboot=True, sub=""):
        files = {"PARAM.SFO": make_sfo(TITLE_ID=title, CATEGORY=cat, APP_VER=ver)}
        if eboot:
            files["USRDIR/EBOOT.BIN"] = b"SCE\0stub"
        p = os.path.join(self.d, "src", sub, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        make_pkg(p, CID, files)
        return p

    def rap(self, name=CID + ".rap"):
        p = os.path.join(self.d, "src", name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b"\1" * 16)
        return p

    def run_setup(self, src=None):
        lines = []
        rc = S.run_setup(src or os.path.join(self.d, "src"), self.dest, log=lines.append)
        self.assertEqual(rc, 2)
        return "\n".join(lines)

    def full_set(self, skip=()):
        for v in ("01.01", "01.02", "01.03"):
            if v not in skip:
                self.pkg("u%s.pkg" % v, "NPUA80864", "HG", v)
        if "base" not in skip:
            self.pkg("base.pkg", "NPUA80864", "DG", "01.00")
        if "rap" not in skip:
            self.rap()

    def test_no_base_package(self):
        self.full_set(skip=("base",))
        self.assertIn("No 1.00 game package found", self.run_setup())

    def test_update_103_missing_holds_the_program(self):
        self.full_set(skip=("01.03",))
        self.assertIn("Update 1.03 is missing: it holds the program", self.run_setup())

    def test_update_101_missing_holds_game_data(self):
        self.full_set(skip=("01.01",))
        text = self.run_setup()
        self.assertIn("Update 1.01 is missing", text)
        self.assertIn("A0101", text)

    def test_no_rap_names_the_file(self):
        self.full_set(skip=("rap",))
        self.assertIn(CID + ".rap", self.run_setup())

    def test_truncated_pkg_is_named_as_damaged(self):
        self.full_set()
        p = self.pkg("half.pkg", "NPUA80864", "HG", "01.02", sub="more")
        os.remove(os.path.join(self.d, "src", "u01.02.pkg"))
        data = open(p, "rb").read()
        open(p, "wb").write(data[:len(data) // 2])
        text = self.run_setup()
        self.assertIn("half.pkg is damaged: only", text)
        self.assertIn("Download it again", text)

    def test_text_file_named_pkg_is_not_a_package(self):
        self.full_set()
        bad = os.path.join(self.d, "src", "notes.pkg")
        open(bad, "wb").write(b"this is not a package" * 20)
        os.remove(os.path.join(self.d, "src", "base.pkg"))
        text = self.run_setup()
        self.assertIn("notes.pkg is damaged or not a PS3 package", text)
        self.assertIn("No 1.00 game package found", text)

    def test_rap_for_a_different_game_names_both_ids(self):
        self.full_set(skip=("rap",))
        self.rap("UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP.rap")
        real = S.decrypt_self

        def fake(blob, lookup):
            if lookup(CID) is None:
                raise S.MissingRap(CID, lookup.files)
            return b""
        S.decrypt_self = fake
        try:
            text = self.run_setup()
        finally:
            S.decrypt_self = real
        self.assertIn("The .rap in your folder (UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP.rap) does not open this "
                      "game's update", text)
        self.assertNotIn("different game", text)
        self.assertIn(CID, text)

    def test_unpacked_game_for_another_title(self):
        g = os.path.join(self.d, "src", "other")
        os.makedirs(os.path.join(g, "USRDIR"))
        open(os.path.join(g, "PARAM.SFO"), "wb").write(make_sfo(TITLE_ID="BLUS30001", CATEGORY="DG", APP_VER="01.00"))
        text = self.run_setup()
        self.assertIn("is BLUS30001, not Hot Shots Golf", text)

    def test_rpcs3_folder_without_the_game(self):
        os.makedirs(os.path.join(self.d, "src", "dev_hdd0", "game", "OTHER"))
        text = self.run_setup()
        self.assertIn("This RPCS3 folder has no Hot Shots Golf installed", text)
        self.assertIn("NPUA80864", text)

    def test_unpacked_base_only_asks_for_update_103(self):
        g = os.path.join(self.d, "src", "NPUA80864")
        os.makedirs(os.path.join(g, "USRDIR"))
        open(os.path.join(g, "PARAM.SFO"), "wb").write(make_sfo(TITLE_ID="NPUA80864", CATEGORY="DG", APP_VER="01.00"))
        open(os.path.join(g, "USRDIR", "EBOOT.BIN"), "wb").write(b"SCE\0stub")
        self.rap()
        text = self.run_setup()
        self.assertIn("Update 1.03 is missing: it holds the program", text)
        self.assertIn("version 01.00", text)

    def test_missing_folder_says_how_to_pick_one(self):
        lines = []
        self.assertEqual(S.run_setup(os.path.join(self.d, "nope"), self.dest, log=lines.append), 2)
        self.assertIn("does not exist. Pick the folder", "\n".join(lines))


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class InstalledFolders(unittest.TestCase):
    def test_rpcs3_layout_is_found_with_its_rap(self):
        with tempfile.TemporaryDirectory() as d:
            g = os.path.join(d, "dev_hdd0", "game", "NPUA80864")
            os.makedirs(os.path.join(g, "USRDIR"))
            open(os.path.join(g, "PARAM.SFO"), "wb").write(make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG", APP_VER="01.03"))
            ex = os.path.join(d, "dev_hdd0", "home", "00000001", "exdata")
            os.makedirs(ex)
            open(os.path.join(ex, CID + ".rap"), "wb").write(b"\2" * 16)
            for start in (d, os.path.join(d, "dev_hdd0"), g):
                pkgs, raps, bad, games = S.scan_all(start)
                self.assertEqual([x.title for x in games], ["NPUA80864"], start)
                self.assertEqual([x.version for x in games], ["01.03"], start)
                self.assertEqual([os.path.basename(r) for r in raps], [CID + ".rap"], start)

    def test_ps3_game_subfolder_is_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            g = os.path.join(d, "PS3_GAME")
            os.makedirs(os.path.join(g, "USRDIR"))
            open(os.path.join(g, "PARAM.SFO"), "wb").write(make_sfo(TITLE_ID="NPUA80864", APP_VER="01.00"))
            self.assertEqual(S.read_installed(d).path, g)


class Versions(unittest.TestCase):
    def test_numeric_not_text_order(self):
        v = ["01.10", "01.02", "01.27", "01.09", "", "x"]
        self.assertEqual(sorted(v, key=S.version_key), ["", "x", "01.02", "01.09", "01.10", "01.27"])

    def test_sfo_roundtrip(self):
        self.assertEqual(S.parse_sfo(make_sfo(TITLE_ID="A", APP_VER="01.05"))["APP_VER"], "01.05")


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class RealIdentify(unittest.TestCase):
    def test_us_updates(self):
        files = sorted(glob.glob(US_UPD + "/*.pkg"))
        if not files:
            self.skipTest("US update packages not present")
        got = sorted((i.version, i.title, i.kind) for i in map(S.identify, files))
        self.assertEqual(got, [("01.01", "NPUA80864", "update"), ("01.02", "NPUA80864", "update"),
                               ("01.03", "NPUA80864", "update")])

    def test_jp_updates_sorted_numerically(self):
        files = glob.glob(JP_UPD + "/*.pkg")
        if len(files) < 27:
            self.skipTest("JP update packages not present")
        infos = sorted(map(S.identify, files), key=lambda i: i.vkey())
        self.assertEqual([i.version for i in infos], ["01.%02d" % n for n in range(1, 28)])
        self.assertTrue(all(i.title == "BCJS30089" for i in infos))


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class RealDecrypt(unittest.TestCase):
    def eboot(self, folder, ver):
        f = [p for p in glob.glob(folder + "/*.pkg") if "-A%s-" % ver in p]
        if not f:
            self.skipTest("package not present")
        pk = S.Pkg(f[0])
        try:
            return pk.read("USRDIR/EBOOT.BIN")
        finally:
            pk.close()

    def test_us_103_npdrm_with_rap(self):
        if not os.path.isfile(RAP):
            self.skipTest("rap not present")
        elf = S.decrypt_self(self.eboot(US_UPD, "0103"), S.make_rap_lookup([RAP]))
        self.assertEqual(S.sha256_hex(elf), S.KNOWN["us103"])

    def test_us_103_without_rap_says_which_file(self):
        blob = self.eboot(US_UPD, "0103")
        with self.assertRaises(S.SetupError) as c:
            S.decrypt_self(blob, S.make_rap_lookup([]))
        self.assertIn("UP9000-NPUA80864_00-0000111122223333.rap", str(c.exception))

    def test_renamed_real_rap_still_opens_the_program(self):
        if not os.path.isfile(RAP):
            self.skipTest("rap not present")
        blob = self.eboot(US_UPD, "0103")
        with tempfile.TemporaryDirectory() as d:
            other = os.path.join(d, "my license (1).rap")
            with open(other, "wb") as f:
                f.write(open(RAP, "rb").read())
            elf = S.decrypt_self(blob, S.make_rap_lookup([other]))
        self.assertEqual(S.sha256_hex(elf), S.KNOWN["us103"])

    def test_jp_127(self):
        elf = S.decrypt_self(self.eboot(JP_UPD, "0127"), S.make_rap_lookup([]))
        self.assertEqual(S.sha256_hex(elf), S.KNOWN["jp127"])

    def test_wrong_rap_is_refused(self):
        if not os.path.isfile(RAP):
            self.skipTest("rap not present")
        blob = self.eboot(US_UPD, "0103")
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "UP9000-NPUA80864_00-0000111122223333.rap")
            with open(bad, "wb") as f:
                f.write(hashlib.md5(b"x").digest())
            with self.assertRaises(S.BadRap) as c:
                S.decrypt_self(blob, S.make_rap_lookup([bad]))
        self.assertIn("does not open this game's update", str(c.exception))
        self.assertNotIn("different game", str(c.exception))


# ---------------------------------------------------------------- console license (.rif + act.dat + IDPS)
# No real console files exist here. The tests run the derivation forward: they take the licensee key the
# real .rap yields, encrypt it into a .rif and act.dat under a made-up console ID, then run setup's
# backward derivation. The made-up values live only in memory and temp folders, never in git.
FAKE_IDPS = hashlib.sha256(b"synthetic console id for tests").digest()[:16]
NPUA = "UP9000-NPUA80864_00-0000111122223333"


def make_console_set(folder, klic, idps=FAKE_IDPS, cid=NPUA, idx=37, with_actdat=True, name=None):
    from Crypto.Cipher import AES
    os.makedirs(folder, exist_ok=True)
    console_key = AES.new(idps, AES.MODE_ECB).encrypt(S._kb("np_idps_const"))
    table = bytearray(hashlib.sha256(b"filler").digest() * 64)[:0x800]      # unused slots: noise
    act_key = hashlib.sha256(b"act key").digest()[:16]
    table[16 * idx:16 * idx + 16] = AES.new(console_key, AES.MODE_ECB).encrypt(act_key)
    act = b"\0\0\0\1" + b"\0" * 12 + bytes(table) + b"\xAA" * 0x800 + b"\0" * 0x28
    rif = bytearray(S.RIF_SIZE)
    rif[0:4] = b"\0\0\0\1"
    rif[0x10:0x10 + len(cid)] = cid.encode()
    blk = b"\x55" * 12 + struct.pack(">I", idx)
    rif[0x40:0x50] = AES.new(S._kb("np_rif_key"), AES.MODE_ECB).encrypt(blk)
    rif[0x50:0x60] = AES.new(act_key, AES.MODE_ECB).encrypt(klic)
    rp = os.path.join(folder, name or cid + ".rif")
    with open(rp, "wb") as f:
        f.write(bytes(rif))
    ap = os.path.join(folder, "act.dat")
    if with_actdat:
        with open(ap, "wb") as f:
            f.write(act)
    return rp, ap


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class ConsoleLicense(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.klic = hashlib.sha256(b"a licensee key").digest()[:16]

    def tearDown(self):
        self.tmp.cleanup()

    def test_derivation_round_trip(self):
        rif, act = make_console_set(self.d, self.klic)
        got = S.rif_to_klic(open(rif, "rb").read(), open(act, "rb").read(), FAKE_IDPS)
        self.assertEqual(got, self.klic)

    def test_wrong_idps_gives_another_key(self):
        rif, act = make_console_set(self.d, self.klic)
        got = S.rif_to_klic(open(rif, "rb").read(), open(act, "rb").read(), b"\x07" * 16)
        self.assertNotEqual(got, self.klic)

    def test_idps_forms(self):
        self.assertEqual(S.parse_idps(FAKE_IDPS.hex()), FAKE_IDPS)
        self.assertEqual(S.parse_idps(" 0x" + FAKE_IDPS.hex().upper() + "\n"), FAKE_IDPS)
        self.assertEqual(S.parse_idps(FAKE_IDPS), FAKE_IDPS)
        self.assertIsNone(S.parse_idps(""))
        for bad in ("abc", "zz" * 16, "00" * 17):
            with self.assertRaises(S.SetupError):
                S.parse_idps(bad)

    def test_message_act_dat_missing(self):
        rif, _ = make_console_set(self.d, self.klic, with_actdat=False)
        lic = S.Licenses([], [rif], [], FAKE_IDPS)
        with self.assertRaises(S.SetupError) as c:
            lic.candidates(NPUA)
        self.assertIn("act.dat is missing (it sits next to the .rif in exdata)", str(c.exception))

    def test_message_no_console_id(self):
        rif, act = make_console_set(self.d, self.klic)
        lic = S.Licenses([], [rif], [act], None)
        with self.assertRaises(S.SetupError) as c:
            lic.candidates(NPUA)
        self.assertIn("Console license found but no console ID: put idps.bin in the folder or type the ID",
                      str(c.exception))

    def test_message_rif_for_a_different_game(self):
        other = "UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP"
        rif, act = make_console_set(self.d, self.klic, cid=other)
        lic = S.Licenses([], [rif], [act], FAKE_IDPS)
        with self.assertRaises(S.SetupError) as c:
            lic.candidates(NPUA)
        self.assertIn("This .rif is for a different game (content ID %s)" % other, str(c.exception))

    def test_scan_finds_a_copied_exdata_folder_and_idps_file(self):
        ex = os.path.join(self.d, "dev_hdd0", "home", "00000001", "exdata")
        make_console_set(ex, self.klic)
        with open(os.path.join(self.d, "idps.bin"), "wb") as f:
            f.write(FAKE_IDPS)
        for start in (self.d, ex):
            extra = {}
            S.scan_all(start, extra=extra)
            self.assertEqual([os.path.basename(x) for x in extra["rifs"]], [NPUA + ".rif"], start)
            self.assertEqual([os.path.basename(x) for x in extra["actdats"]], ["act.dat"], start)
        extra = {}
        S.scan_all(self.d, extra=extra)
        self.assertEqual(extra["idps"], [FAKE_IDPS])

    def test_scan_reads_a_hex_text_idps(self):
        with open(os.path.join(self.d, "idps.txt"), "w") as f:
            f.write(FAKE_IDPS.hex().upper() + "\n")
        extra = {}
        S.scan_all(self.d, extra=extra)
        self.assertEqual(extra["idps"], [FAKE_IDPS])


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class ConsoleLicenseReal(unittest.TestCase):
    """The real 1.03 EBOOT.BIN through a synthetic console license built from the real .rap's key."""

    def setUp(self):
        if not os.path.isfile(RAP):
            self.skipTest("rap not present")
        f = [p for p in glob.glob(US_UPD + "/*.pkg") if "-A0103-" in p]
        if not f:
            self.skipTest("package not present")
        pk = S.Pkg(f[0])
        try:
            self.blob = pk.read("USRDIR/EBOOT.BIN")
        finally:
            pk.close()
        self.klic = S.rap_to_klic(open(RAP, "rb").read(16))
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.rif, self.act = make_console_set(os.path.join(self.d, "exdata"), self.klic)

    def tearDown(self):
        self.tmp.cleanup()

    def test_console_license_decrypts_to_the_known_program(self):
        lic = S.Licenses([], [self.rif], [self.act], FAKE_IDPS)
        elf = S.decrypt_self(self.blob, lic)
        self.assertEqual(S.sha256_hex(elf), S.KNOWN["us103"])

    def test_idps_as_hex_text(self):
        lic = S.Licenses([], [self.rif], [self.act], FAKE_IDPS.hex())
        self.assertEqual(S.sha256_hex(S.decrypt_self(self.blob, lic)), S.KNOWN["us103"])

    def test_message_wrong_console_id(self):
        lic = S.Licenses([], [self.rif], [self.act], b"\x07" * 16)
        with self.assertRaises(S.BadConsole) as c:
            S.decrypt_self(self.blob, lic)
        self.assertIn("The console ID does not open this act.dat (wrong IDPS, or act.dat from another console)",
                      str(c.exception))

    def test_rap_is_preferred_over_a_console_license(self):
        # the console set has the wrong ID, so it would fail; the .rap must be used first
        lic = S.Licenses([RAP], [self.rif], [self.act], b"\x07" * 16)
        self.assertEqual(S.sha256_hex(S.decrypt_self(self.blob, lic)), S.KNOWN["us103"])
        self.assertEqual(lic.candidates(NPUA)[0][0], "rap")

    def test_scan_then_decrypt_from_a_copied_exdata_folder(self):
        with open(os.path.join(self.d, "idps.bin"), "wb") as f:
            f.write(FAKE_IDPS)
        extra = {}
        _p, raps, _b, _g = S.scan_all(self.d, extra=extra)
        lic = S.Licenses(raps, extra["rifs"], extra["actdats"], extra["idps"][0])
        self.assertEqual(S.sha256_hex(S.decrypt_self(self.blob, lic)), S.KNOWN["us103"])


# ---------------------------------------------------------------- license matching, plain errors, state file

def make_npdrm_self(rap, cid=CID, pad=None):
    """A minimal NPDRM SELF with no sections, whose key chain opens only with this 16-byte .rap."""
    from Crypto.Cipher import AES
    ks = S.load_keys()["self_npdrm"][0]
    mi = bytearray(64)
    mi[0:16] = b"M" * 16
    mi[32:48] = b"I" * 16
    if pad:
        mi[pad[0]] = 1
    npkey = AES.new(S._kb("np_klic_key"), AES.MODE_ECB).decrypt(S.rap_to_klic(rap))
    step = AES.new(bytes.fromhex(ks["erk"]), AES.MODE_CBC, iv=bytes.fromhex(ks["riv"])).encrypt(bytes(mi))
    mi0 = AES.new(npkey, AES.MODE_CBC, iv=b"\0" * 16).encrypt(step)
    meta, hsize = 0x200, 0x300
    data = bytearray(0x400)
    data[0:4] = b"SCE\0"
    struct.pack_into(">IHHIQQ", data, 4, 2, ks["revision"], 1, meta, hsize, 0x400)
    struct.pack_into(">8Q", data, 0x28, 0x70, 0x100, 0x140, 0, 0, 0, 0x180, 0x80)
    struct.pack_into(">I", data, 0x70 + 12, 8)
    struct.pack_into(">II", data, 0x180, 3, 0x80)
    data[0x190:0x194] = b"NPD\0"
    struct.pack_into(">I", data, 0x198, 2)
    data[0x1A0:0x1A0 + len(cid)] = cid.encode()
    data[meta + 0x20:meta + 0x60] = mi0
    hdrs = struct.pack(">QIIIIII", 0, 0, 0, 0, 0, 0, 0) + bytes(hsize - meta - 0x60 - 0x20)
    data[meta + 0x60:hsize] = S._ctr(b"M" * 16, b"I" * 16, hdrs)
    return bytes(data)


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class RenamedRaps(unittest.TestCase):
    RIGHT = hashlib.md5(b"the right license").digest()
    WRONG = hashlib.md5(b"another game's license").digest()
    WRONG2 = hashlib.md5(b"a third license").digest()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.blob = make_npdrm_self(self.RIGHT)

    def tearDown(self):
        self.tmp.cleanup()

    def rap(self, name, data):
        p = os.path.join(self.d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_nonzero_pad_bytes_are_not_accepted(self):
        p = self.rap(CID + ".rap", self.RIGHT)
        for off in (17, 31, 49, 63):
            with self.assertRaises(S.BadRap, msg=off):
                S.decrypt_self(make_npdrm_self(self.RIGHT, pad=(off,)), S.make_rap_lookup([p]))

    def test_synthetic_program_opens_with_its_own_rap(self):
        p = self.rap(CID + ".rap", self.RIGHT)
        self.assertEqual(len(S.decrypt_self(self.blob, S.make_rap_lookup([p]))), 0x40)

    def test_renamed_lone_rap_opens_the_program(self):
        p = self.rap("my license (1).rap", self.RIGHT)
        self.assertEqual(len(S.decrypt_self(self.blob, S.make_rap_lookup([p]))), 0x40)

    def test_two_raps_only_one_is_right(self):
        bad = self.rap("UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP.rap", self.WRONG)
        good = self.rap("copy of rap.rap", self.RIGHT)
        for order in ([bad, good], [good, bad]):
            self.assertEqual(len(S.decrypt_self(self.blob, S.make_rap_lookup(order))), 0x40)

    def test_wrong_name_match_does_not_hide_the_right_rap(self):
        named_wrong = self.rap(CID + ".rap", self.WRONG)
        renamed_right = self.rap("x.rap", self.RIGHT)
        self.assertEqual(len(S.decrypt_self(self.blob, S.make_rap_lookup([named_wrong, renamed_right]))), 0x40)

    def test_only_a_wrong_rap_says_it_does_not_open_this_update(self):
        p = self.rap("UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP.rap", self.WRONG)
        with self.assertRaises(S.SetupError) as c:
            S.decrypt_self(self.blob, S.make_rap_lookup([p]))
        text = str(c.exception)
        self.assertIn("does not open this game's update", text)
        self.assertIn("UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP.rap", text)
        self.assertIn(CID, text)
        self.assertNotIn("different game", text)

    def test_several_wrong_raps_are_all_named(self):
        a, b = self.rap("a.rap", self.WRONG), self.rap("b.rap", self.WRONG2)
        with self.assertRaises(S.SetupError) as c:
            S.decrypt_self(self.blob, S.make_rap_lookup([a, b]))
        self.assertIn("None of the .rap files in your folder (a.rap, b.rap) open this game's update", str(c.exception))

    def test_no_rap_at_all_still_says_missing(self):
        with self.assertRaises(S.MissingRap) as c:
            S.decrypt_self(self.blob, S.make_rap_lookup([]))
        self.assertIn(CID + ".rap is missing", str(c.exception))

    def test_whole_setup_with_a_renamed_rap_gets_past_the_license(self):
        """run_setup with a renamed .rap: the license opens the program, so the failure is the hash check."""
        src = os.path.join(self.d, "src")
        os.makedirs(src)
        for v in ("01.01", "01.02", "01.03"):
            make_pkg(os.path.join(src, "u%s.pkg" % v), CID,
                     {"PARAM.SFO": make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG", APP_VER=v),
                      "USRDIR/EBOOT.BIN": self.blob})
        make_pkg(os.path.join(src, "b.pkg"), CID,
                 {"PARAM.SFO": make_sfo(TITLE_ID="NPUA80864", CATEGORY="DG", APP_VER="01.00"),
                  "USRDIR/EBOOT.BIN": b"SCE\0stub"})
        self.rap(os.path.join("src", "renamed.rap"), self.RIGHT)
        lines = []
        rc = S.run_setup(src, os.path.join(self.d, "inst"), log=lines.append)
        text = "\n".join(lines)
        self.assertEqual(rc, 2)
        self.assertIn("is not the supported US 1.03 one", text)
        self.assertNotIn("open this game's update", text)


import errno  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
from collections import namedtuple  # noqa: E402
from unittest import mock  # noqa: E402


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class SetupResilience(unittest.TestCase):
    """Plain OSError messages, the writable and free-space checks, and the setup state file, on a
    synthetic US set whose program decrypt is stubbed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.src = os.path.join(self.d, "src")
        self.dest = os.path.join(self.d, "inst")
        os.makedirs(self.src)
        for name, cat, ver in (("base", "DG", "01.00"), ("u1", "HG", "01.01"), ("u2", "HG", "01.02"),
                               ("u3", "HG", "01.03")):
            make_pkg(os.path.join(self.src, name + ".pkg"), CID,
                     {"PARAM.SFO": make_sfo(TITLE_ID="NPUA80864", CATEGORY=cat, APP_VER=ver),
                      "USRDIR/EBOOT.BIN": b"SCE\0stub"})
        with open(os.path.join(self.src, CID + ".rap"), "wb") as f:
            f.write(b"\1" * 16)
        for p in (mock.patch.object(S, "decrypt_self", lambda blob, lookup: b"elf"),
                  mock.patch.dict(S.KNOWN, {"us103": S.sha256_hex(b"elf")}),
                  mock.patch.object(S, "install_fonts", lambda *a, **k: "stub")):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def run_setup(self, **kw):
        lines = []
        kw.setdefault("download", False)
        kw.setdefault("edition", "us")
        rc = S.run_setup(self.src, self.dest, log=lines.append, **kw)
        return rc, "\n".join(lines)

    def state(self):
        try:
            with open(os.path.join(self.dest, S.STATE_FILE), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    # --- state file
    def test_success_writes_done_with_the_editions(self):
        rc, text = self.run_setup()
        self.assertEqual(rc, 0, text)
        st = self.state()
        self.assertEqual(st["state"], "done")
        self.assertEqual(st["editions"], ["us"])
        self.assertTrue(st["finished"])
        self.assertFalse([n for n in os.listdir(self.dest) if n.endswith(".tmp")])

    def test_state_is_running_while_setup_writes(self):
        seen = []
        real = S._extract

        def spy(info, out, log, skip=()):
            seen.append(self.state())
            return real(info, out, log, skip)
        with mock.patch.object(S, "_extract", spy):
            self.assertEqual(self.run_setup()[0], 0)
        self.assertEqual(seen[0]["state"], "running")
        self.assertTrue(seen[0]["started"])

    def test_failure_leaves_the_state_running(self):
        with mock.patch.object(S, "_extract", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            rc, _text = self.run_setup()
        self.assertEqual(rc, 2)
        self.assertEqual(self.state()["state"], "running")

    def test_missing_inputs_write_no_state_file(self):
        os.remove(os.path.join(self.src, "base.pkg"))
        rc, text = self.run_setup()
        self.assertEqual(rc, 2)
        self.assertIn("No 1.00 game package found", text)
        self.assertIsNone(self.state())

    def test_rerun_after_failure_finishes_as_done(self):
        with mock.patch.object(S, "_extract", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(self.run_setup()[0], 2)
        self.assertEqual(self.run_setup()[0], 0)
        self.assertEqual(self.state()["state"], "done")

    # --- plain OSError messages
    def failing(self, exc):
        with mock.patch.object(S, "_extract", side_effect=exc):
            rc, text = self.run_setup()
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", text)
        return text

    def test_disk_full_says_free_space(self):
        path = os.path.join(self.dest, "game", "USRDIR", "big.bin")
        text = self.failing(OSError(errno.ENOSPC, "No space left on device", path))
        self.assertIn("The disk is full", text)
        self.assertIn(path, text)
        self.assertIn("Free some space", text)

    def test_access_denied_says_pick_a_folder_you_own(self):
        path = os.path.join(self.dest, "game")
        text = self.failing(PermissionError(errno.EACCES, "Permission denied", path))
        self.assertIn(path, text)
        self.assertIn("access was denied", text)
        self.assertIn("not Program Files", text)
        self.assertIn("OneDrive", text)
        self.assertIn("antivirus", text)

    def test_long_path_says_move_closer_to_the_root(self):
        path = os.path.join(self.dest, "x" * 300)
        for exc in (OSError(errno.ENAMETOOLONG, "File name too long", path),
                    FileNotFoundError(errno.ENOENT, "No such file or directory", path)):
            text = self.failing(exc)
            self.assertIn("too long for Windows", text)
            self.assertIn("closer to the drive root", text)
            self.assertIn(path, text)

    def test_other_errors_give_the_error_text_and_the_path(self):
        path = os.path.join(self.dest, "game", "a.bin")
        text = self.failing(OSError(errno.EIO, "Input/output error", path))
        self.assertIn(path, text)
        self.assertIn("Input/output error", text)

    def test_an_error_without_a_path_names_the_install_folder(self):
        text = self.failing(OSError(errno.ENOSPC, "No space left on device"))
        self.assertIn(self.dest, text)

    def test_plain_oserror_is_one_paragraph(self):
        for exc in (OSError(errno.ENOSPC, "full", "p"), PermissionError(errno.EACCES, "no", "p"),
                    OSError(errno.ENAMETOOLONG, "long", "p"), OSError(errno.EIO, "io", "p")):
            self.assertNotIn("\n", S.plain_oserror(exc, "d"))

    # --- writable check and free space
    def test_unwritable_install_folder_is_access_denied_and_nothing_is_written(self):
        real = open

        def fake(path, *a, **k):
            if ".hsg_write_test" in str(path):
                raise PermissionError(errno.EACCES, "Permission denied", str(path))
            return real(path, *a, **k)
        with mock.patch("builtins.open", fake):
            rc, text = self.run_setup()
        self.assertEqual(rc, 2)
        self.assertIn("access was denied", text)
        self.assertIn("Pick an install folder you own", text)
        self.assertFalse(os.path.exists(os.path.join(self.dest, "EBOOT.elf")))
        self.assertIsNone(self.state())

    def test_probe_file_is_removed(self):
        self.assertEqual(self.run_setup()[0], 0)
        self.assertFalse([n for n in os.listdir(self.dest) if n.startswith(".hsg_write_test")])

    def test_not_enough_space_says_needed_and_free_before_extracting(self):
        usage = namedtuple("usage", "total used free")
        with mock.patch.object(shutil, "disk_usage", lambda p: usage(10 << 30, 10 << 30, 5 << 20)):
            rc, text = self.run_setup()
        self.assertEqual(rc, 2)
        self.assertIn("Not enough free disk space", text)
        self.assertIn("setup needs about", text)
        self.assertIn("5 MB is free", text)
        self.assertFalse(os.path.exists(os.path.join(self.dest, "game")))
        self.assertIsNone(self.state())

    def test_estimate_counts_base_updates_and_the_ultimate_data(self):
        pkgs, _raps, _bad, games = S.scan_all(self.src)
        us = S.estimate_need(pkgs, games, "us", False)
        self.assertGreater(us, sum(p.size for p in pkgs if p.kind == "base"))
        import hsg_fetch
        both = S.estimate_need(pkgs, games, "both", True)
        self.assertGreater(both - us, 2 * hsg_fetch.total_size(hsg_fetch.entries(hsg_fetch.ULT_TITLE)))


    # --- review fixes: state file contract
    def seed_state(self, **rec):
        os.makedirs(self.dest, exist_ok=True)
        with open(os.path.join(self.dest, S.STATE_FILE), "w", encoding="utf-8") as f:
            json.dump(rec, f)

    def test_failed_fetch_leaves_a_done_install_done(self):
        import hsg_fetch
        os.remove(os.path.join(self.src, "u3.pkg"))
        done = {"state": "done", "finished": "x", "editions": ["us", "ult"]}
        self.seed_state(**done)
        with mock.patch.object(hsg_fetch, "fetch", side_effect=hsg_fetch.FetchError("offline")):
            rc, text = self.run_setup(download=True)
        self.assertEqual(rc, 2, text)
        self.assertEqual(self.state(), done)

    def test_running_record_carries_the_prior_editions(self):
        self.seed_state(state="done", finished="x", editions=["us", "ult"])
        seen = []
        real = S._extract

        def spy(info, out, log, skip=()):
            seen.append(self.state())
            return real(info, out, log, skip)
        with mock.patch.object(S, "_extract", spy):
            self.assertEqual(self.run_setup()[0], 0)
        self.assertEqual(seen[0]["state"], "running")
        self.assertEqual(seen[0]["editions"], ["ult"])
        self.assertEqual(self.state()["editions"], ["us", "ult"])

    def test_running_record_without_a_prior_done_has_no_editions(self):
        seen = []
        real = S._extract

        def spy(info, out, log, skip=()):
            seen.append(self.state())
            return real(info, out, log, skip)
        with mock.patch.object(S, "_extract", spy):
            self.assertEqual(self.run_setup()[0], 0)
        self.assertEqual(seen[0]["editions"], [])

    def test_failure_after_writing_keeps_the_other_edition_listed(self):
        self.seed_state(state="done", finished="x", editions=["us", "ult"])
        with mock.patch.object(S, "_extract", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(self.run_setup()[0], 2)
        self.assertEqual(self.state()["state"], "running")
        self.assertEqual(self.state()["editions"], ["ult"])

    # --- second-round fixes
    def test_finished_us_stays_listed_when_the_ultimate_stage_fails(self):
        rc, text = self.run_setup(edition="both")          # no Japanese updates: the Ultimate stage fails
        self.assertEqual(rc, 2, text)
        self.assertEqual(self.state()["state"], "running")
        self.assertEqual(self.state()["editions"], ["us"])

    def test_begin_ult_after_us_in_one_run_keeps_us(self):
        seen = []

        def fake_ult(pkgs, raps, dest, log, *a, **k):
            S._begin(dest, log, "ult")
            seen.append(self.state())
            return {"elf": "x", "out": "y", "sha": "z"}
        with mock.patch.object(S, "setup_ultimate", fake_ult):
            rc, text = self.run_setup(edition="both")
        self.assertEqual(rc, 0, text)
        self.assertEqual(seen[0]["state"], "running")
        self.assertEqual(seen[0]["editions"], ["us"])
        self.assertEqual(self.state()["editions"], ["us", "ult"])

    def test_ultimate_space_failure_after_us_keeps_us_listed(self):
        real = S._preflight
        calls = []

        def pre(dest):
            calls.append(1)
            if len(calls) > 1:
                raise S.SetupError("Not enough free disk space for x")
            return real(dest)
        with mock.patch.object(S, "_preflight", pre):
            rc, text = self.run_setup(edition="both")
        self.assertEqual(rc, 2, text)
        self.assertIn("Not enough free disk space", text)
        self.assertEqual(self.state()["editions"], ["us"])

    def seed_files(self, us=True, ult=True):
        if us or ult:
            os.makedirs(os.path.join(self.dest, "game"), exist_ok=True)
            open(os.path.join(self.dest, "game", "PARAM.SFO"), "wb").close()
        if us:
            open(os.path.join(self.dest, "EBOOT.elf"), "wb").close()
        if ult:
            os.makedirs(os.path.join(self.dest, "ultimate", "data", "eboot"), exist_ok=True)
            open(os.path.join(self.dest, "ultimate", "data", "eboot", "jp127.elf"), "wb").close()
            os.makedirs(os.path.join(self.dest, "ultimate", "data", "game"), exist_ok=True)
            for n in ("PARAM.SFO", "LANG.txt"):
                open(os.path.join(self.dest, "ultimate", "data", "game", n), "wb").close()

    def test_half_built_ultimate_is_not_counted(self):
        self.seed_files()
        os.remove(os.path.join(self.dest, "ultimate", "data", "game", "LANG.txt"))   # the English build died
        self.assertEqual(S._prior_editions(self.dest), ["us"])

    def test_damaged_state_file_falls_back_to_the_files(self):
        self.seed_files()
        with open(S.state_path(self.dest), "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(S._prior_editions(self.dest), ["us", "ult"])

    def test_us_rerun_unlists_ultimate_that_shares_the_game_files(self):
        self.seed_files()
        a = os.path.join(self.dest, "game", "USRDIR", "x.bin")
        os.makedirs(os.path.dirname(a))
        open(a, "wb").close()
        b = os.path.join(self.dest, "ultimate", "data", "game", "USRDIR", "x.bin")
        os.makedirs(os.path.dirname(b))
        try:
            os.link(a, b)
        except OSError:
            self.skipTest("no hard links here")
        S._PRIOR.pop(os.path.abspath(self.dest), None)
        S._MARKED.pop(os.path.abspath(self.dest), None)
        S._DONE.pop(os.path.abspath(self.dest), None)
        S._BEGUN.discard(os.path.abspath(self.dest))
        S._NEED.pop(os.path.abspath(self.dest), None)
        S._begin(self.dest, edition="us")
        self.assertEqual(self.state()["editions"], [])       # a stop part way would damage both
        self.assertEqual(S._complete(os.path.abspath(self.dest)), ["ult"])   # a finished run lists it again

    def test_no_state_file_infers_the_editions_from_files(self):
        self.assertEqual(S._prior_editions(self.dest), [])
        self.seed_files(us=True, ult=False)
        self.assertEqual(S._prior_editions(self.dest), ["us"])
        self.seed_files(us=False, ult=True)
        self.assertEqual(S._prior_editions(self.dest), ["us", "ult"])

    def test_old_install_keeps_ultimate_listed_through_a_us_rerun(self):
        self.seed_files()
        seen = []
        real = S._extract

        def spy(info, out, log, skip=()):
            seen.append(self.state())
            return real(info, out, log, skip)
        with mock.patch.object(S, "_extract", spy):
            self.assertEqual(self.run_setup()[0], 0)
        self.assertEqual(seen[0]["editions"], ["ult"])
        self.assertEqual(self.state()["state"], "done")
        self.assertEqual(self.state()["editions"], ["us", "ult"])

    def test_reclaim_counts_hard_links_once(self):
        os.makedirs(os.path.join(self.dest, "game"))
        os.makedirs(os.path.join(self.dest, "ultimate"))
        a = os.path.join(self.dest, "game", "a.bin")
        with open(a, "wb") as f:
            f.write(b"x" * 1000)
        try:
            os.link(a, os.path.join(self.dest, "ultimate", "a.bin"))
        except OSError:
            self.skipTest("no hard links here")
        with open(os.path.join(self.dest, "ultimate", "b.bin"), "wb") as f:
            f.write(b"y" * 500)
        self.assertEqual(S._reclaimable(self.dest, ("game", "ultimate")), 1500)
        self.assertEqual(S._reclaimable(self.dest, ("ultimate",)), 500)     # the linked file stays in game/
        self.assertEqual(S._reclaimable(self.dest, ("game",), ("game",)), 1000)   # rewritten in place

    def fake_jp(self, title, n=27, size=100):
        from types import SimpleNamespace as NS
        return [NS(title=title, kind="update", size=size, version="01.%02d" % i, vkey=(lambda i=i: (1, i)))
                for i in range(1, n + 1)]

    def test_estimate_skips_the_us_base_when_it_is_already_installed(self):
        pkgs, _r, _b, games = S.scan_all(self.src)
        before = S.estimate_need(pkgs, games, "ult", False, self.dest)
        self.seed_files(us=True, ult=False)
        after = S.estimate_need(pkgs, games, "ult", False, self.dest)
        self.assertEqual(before - after, [p.size for p in pkgs if p.kind == "base"][0])

    def test_estimate_does_not_count_existing_staging_as_new(self):
        pkgs = self.fake_jp("BCJS30089", 3, 1000)
        fresh = S.estimate_need(pkgs, [], "ult", False, self.dest)
        for v in ("01.01", "01.02"):
            d = os.path.join(self.dest, "work", "jp-updates", v)
            os.makedirs(d)
            open(os.path.join(d, ".done"), "w").close()
            with open(os.path.join(d, "f.bin"), "wb") as f:
                f.write(b"x" * 1000)
        self.assertEqual(fresh - S.estimate_need(pkgs, [], "ult", False, self.dest), 2000)

    def test_estimate_has_no_downloads_for_a_full_set_of_the_other_title(self):
        import hsg_fetch
        ents = [hsg_fetch.Entry(hsg_fetch.ULT_TITLE, "01.%02d" % i, 5000, "0" * 64, "x/u%d.pkg" % i)
                for i in range(1, 28)]
        with mock.patch.object(hsg_fetch, "ENTRIES", ents):
            self.assertEqual(S.estimate_need(self.fake_jp("NPJA00086"), [], "ult", True, self.dest), 2 * 27 * 100)
            part = S.estimate_need(self.fake_jp("NPJA00086", 5), [], "ult", True, self.dest)
        self.assertEqual(part, 2 * 27 * 5000 + 27 * 5000)       # replaced by the 27 downloads

    def test_merged_us_source_does_not_reclaim_hdd0(self):
        from types import SimpleNamespace as NS
        self.assertTrue(S._us_merged([NS(title="NPUA80864", vkey=lambda: (1, 3), path="x", eboot=None)]))
        self.assertFalse(S._us_merged([]))
        seen = {}
        real = S.estimate_need

        def spy(*a, **k):
            seen["called"] = True
            return real(*a, **k)
        pkgs, _r, _b, games = S.scan_all(self.src)
        self.assertEqual(S._us_merged(games), False)
        os.makedirs(os.path.join(self.dest, "hdd0"))
        with mock.patch.object(S, "_us_merged", lambda g: True):
            self.run_setup()
        self.assertEqual(S._NEED[os.path.abspath(self.dest)][1], ("game",))

    # --- review fixes: space check per stage
    def test_auto_with_room_for_us_only_installs_us_and_skips_ultimate(self):
        import hsg_fetch
        usage = namedtuple("usage", "total used free")
        with mock.patch.object(shutil, "disk_usage", lambda p: usage(10 << 40, 0, 1 << 30)), \
                mock.patch.object(hsg_fetch, "fetch", side_effect=AssertionError("no download expected")):
            rc, text = self.run_setup(edition="auto", download=True)
        self.assertEqual(rc, 0, text)
        self.assertIn("Not enough free disk space", text)
        self.assertIn("the Ultimate Edition was skipped; the US game is ready", text)
        self.assertEqual(self.state()["editions"], ["us"])
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "EBOOT.elf")))

    def test_explicit_both_without_room_for_ultimate_fails(self):
        import hsg_fetch
        usage = namedtuple("usage", "total used free")
        with mock.patch.object(shutil, "disk_usage", lambda p: usage(10 << 40, 0, 1 << 30)), \
                mock.patch.object(hsg_fetch, "fetch", side_effect=AssertionError("no download expected")):
            rc, text = self.run_setup(edition="both", download=True)
        self.assertEqual(rc, 2)
        self.assertIn("Not enough free disk space", text)

    # --- review fixes: kept downloads are not counted again
    def test_estimate_does_not_count_kept_downloads_twice(self):
        import hsg_fetch
        ents = [hsg_fetch.Entry(hsg_fetch.ULT_TITLE, "01.%02d" % i, 1000, "0" * 64, "x/u%d.pkg" % i)
                for i in range(1, 4)]
        pkgs, _raps, _bad, games = S.scan_all(self.src)
        with mock.patch.object(hsg_fetch, "ENTRIES", ents):
            fresh = S.estimate_need(pkgs, games, "ult", True, self.dest)
            os.makedirs(os.path.join(self.dest, "downloads"))
            for e in ents[:2]:
                with open(os.path.join(self.dest, "downloads", e.name), "wb") as f:
                    f.write(b"x" * 1000)
            kept = S.estimate_need(pkgs, games, "ult", True, self.dest)
        self.assertEqual(fresh - kept, 2000)

    def test_hdd0_is_reclaimable_space(self):
        os.makedirs(os.path.join(self.dest, "hdd0"))
        with open(os.path.join(self.dest, "hdd0", "big.bin"), "wb") as f:
            f.write(b"x" * (3 << 20))
        S._NEED[os.path.abspath(self.dest)] = (400 << 20, ("game", "hdd0"))
        S._BEGUN.discard(os.path.abspath(self.dest))
        usage = namedtuple("usage", "total used free")
        # 400 MB needed + 256 MB margin: 3 MB reclaimed from hdd0 makes 397 MB + margin
        free = (397 << 20) + S.SPACE_MARGIN + (1 << 20)
        with mock.patch.object(shutil, "disk_usage", lambda p: usage(1 << 40, 0, free)):
            S._preflight(self.dest)

    # --- review fixes: probe errors
    def test_probe_only_permission_errors_are_access_denied(self):
        for code, kind in ((errno.EACCES, PermissionError), (errno.EPERM, PermissionError),
                           (errno.EROFS, PermissionError), (errno.ENOENT, FileNotFoundError),
                           (errno.EIO, OSError)):
            with mock.patch("builtins.open", side_effect=OSError(code, "x", "p")):
                with self.assertRaises(OSError) as cm:
                    S._probe_writable(self.d)
            self.assertEqual(type(cm.exception) is kind or isinstance(cm.exception, kind), True, code)
            self.assertEqual(isinstance(cm.exception, PermissionError), kind is PermissionError, code)

    def test_probe_enoent_is_not_reported_as_access_denied(self):
        long = os.path.join(self.d, "x" * 260)
        err = FileNotFoundError(errno.ENOENT, "No such file", long)
        with mock.patch("builtins.open", side_effect=err):
            with self.assertRaises(FileNotFoundError):
                S._probe_writable(self.d)
        self.assertNotIn("access was denied", S.plain_oserror(err, long))

    # --- review fixes: bad .rap message
    def test_bad_rap_message_caps_the_names_and_names_the_right_copy(self):
        files = ["C:/e/%03d.rap" % i for i in range(300)]
        us = S.bad_rap_message("UP9000-NPUA80864_00-0000111122223333", files)
        self.assertIn("000.rap, 001.rap, 002.rap and 297 more", us)
        self.assertNotIn("003.rap", us)
        self.assertIn("US PSN copy, NPUA80864", us)
        jp = S.bad_rap_message("JP0102-NPJA00086_00-0000111122223333", files[:2])
        self.assertIn("NPJA00086", jp)
        self.assertNotIn("NPUA80864", jp)
        self.assertNotIn("US PSN", jp)
        self.assertNotIn("more", jp)


@unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
class OtherRegions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.src = os.path.join(self.d, "src")
        os.makedirs(self.src)

    def tearDown(self):
        self.tmp.cleanup()

    def pkg(self, name, title, cat="DG", ver="01.00", cid=None):
        make_pkg(os.path.join(self.src, name), cid or "EP0102-%s_00-0000111122223333" % title,
                 {"PARAM.SFO": make_sfo(TITLE_ID=title, CATEGORY=cat, APP_VER=ver),
                  "USRDIR/EBOOT.BIN": b"SCE\0stub"})

    def game_folder(self, title):
        g = os.path.join(self.src, title)
        os.makedirs(os.path.join(g, "USRDIR"))
        with open(os.path.join(g, "PARAM.SFO"), "wb") as f:
            f.write(make_sfo(TITLE_ID=title, CATEGORY="DG", APP_VER="01.00"))

    def run_setup(self, **kw):
        lines = []
        kw.setdefault("download", False)
        rc = S.run_setup(self.src, os.path.join(self.d, "inst"), log=lines.append, **kw)
        self.assertEqual(rc, 2)
        return "\n".join(lines)

    def test_europe_package_is_named_with_its_region(self):
        self.pkg("eu.pkg", "NPEA00424")
        text = self.run_setup()
        self.assertIn("NPEA00424 (Europe, Everybody's Golf)", text)
        self.assertIn("the US edition needs the US PSN copy of World Invitational (NPUA80864)", text)
        self.assertIn("Asia disc (BCAS20276)", text)        # the disc route is named
        self.assertFalse(os.path.exists(os.path.join(self.d, "inst", "game")))

    def test_asia_package_and_game_folder_are_both_named(self):
        self.pkg("asia.pkg", "NPHA80248")
        self.game_folder("BCAS20276")         # no EBOOT.BIN: not a complete disc dump
        text = self.run_setup()
        self.assertIn("NPHA80248 (Asia, Everybody's Golf 6)", text)
        self.assertIn("BCAS20276 (Asia, Everybody's Golf 6)", text)

    def test_asia_disc_dump_is_ultimate_input_not_a_wrong_region(self):
        self.pkg("asia.pkg", "NPHA80248")
        self.game_folder("BCAS20276")
        open(os.path.join(self.src, "BCAS20276", "USRDIR", "EBOOT.BIN"), "wb").close()
        text = self.run_setup()
        self.assertIn("missing the Japanese update packages", text)    # downloads are off in these tests
        self.assertIn("NPHA80248 (Asia", text)
        self.assertNotIn("BCAS20276 (Asia", text)
        self.assertNotIn("PS3_GAME folder in the folder you pick", text)   # the disc is already here
        self.assertFalse(os.path.exists(os.path.join(self.d, "inst", "game")))

    def test_japanese_game_alone_is_named_and_asks_for_the_us_base(self):
        self.pkg("jp.pkg", "BCJS30089", cid="JP9000-BCJS30089_00-0000111122223333")
        text = self.run_setup()
        self.assertIn("BCJS30089 (Japan", text)
        self.assertIn("US PSN copy", text)
        self.assertIn("NPUA80864", text)

    def test_psn_japanese_game_alone(self):
        self.pkg("jp2.pkg", "NPJA00086", cid="JP0102-NPJA00086_00-0000111122223333")
        self.assertIn("NPJA00086 (Japan", self.run_setup(edition="ult"))

    def test_forced_us_edition_with_a_europe_package_names_it(self):
        self.pkg("eu.pkg", "NPEA00424")
        text = self.run_setup(edition="us")
        self.assertIn("No 1.00 game package found", text)
        self.assertIn("NPEA00424 (Europe", text)

    def test_no_note_when_the_us_base_is_here(self):
        self.pkg("eu.pkg", "NPEA00424")
        self.pkg("us.pkg", "NPUA80864", cid=CID)
        pkgs, _r, _b, games = S.scan_all(self.src)
        self.assertEqual(S.other_edition_note(pkgs, games), "")

    def test_unrelated_game_folder_gets_no_region_note(self):
        self.game_folder("BLUS30001")
        text = self.run_setup()
        self.assertIn("is BLUS30001, not Hot Shots Golf", text)
        self.assertNotIn("US PSN copy", text)


    def test_jp_updates_are_valid_ultimate_input_and_get_no_region_note(self):
        self.pkg("jpu.pkg", "BCJS30089", cat="HG", ver="01.01", cid="JP9000-BCJS30089_00-0000111122223333")
        pkgs, _r, _b, games = S.scan_all(self.src)
        self.assertEqual(S.other_edition_note(pkgs, games), "")

    def test_no_region_note_when_the_us_game_is_already_installed(self):
        self.pkg("jpb.pkg", "BCJS30089", cid="JP9000-BCJS30089_00-0000111122223333")
        inst = os.path.join(self.d, "inst")
        os.makedirs(os.path.join(inst, "game"))
        open(os.path.join(inst, "game", "PARAM.SFO"), "wb").close()
        open(os.path.join(inst, "EBOOT.elf"), "wb").close()
        text = self.run_setup(edition="ult")
        self.assertIn("missing the Japanese update packages", text)
        self.assertNotIn("not the US copy", text)

    def test_region_note_only_on_the_missing_base_error(self):
        self.pkg("jpu.pkg", "BCJS30089", cat="HG", ver="01.01", cid="JP9000-BCJS30089_00-0000111122223333")
        self.pkg("jpb.pkg", "BCJS30089", cid="JP9000-BCJS30089_00-0000111122223333")
        text = self.run_setup(edition="ult")
        self.assertIn("Missing: ", text)
        self.assertNotIn("not the US copy", text)
        self.assertNotIn("Found BCJS30089", text)


def make_disc(root, title, cat="DG", eboot=True, sub="PS3_GAME"):
    """A disc dump: <root>/PS3_GAME/{PARAM.SFO, USRDIR/EBOOT.BIN, USRDIR/xbdata/...}."""
    g = os.path.join(root, sub) if sub else root
    os.makedirs(os.path.join(g, "USRDIR", "xbdata", "menu"), exist_ok=True)
    with open(os.path.join(g, "PARAM.SFO"), "wb") as f:
        f.write(make_sfo(TITLE_ID=title, CATEGORY=cat, APP_VER="01.00"))
    if eboot:
        open(os.path.join(g, "USRDIR", "EBOOT.BIN"), "wb").close()
    with open(os.path.join(g, "USRDIR", "xbdata", "menu", "a.AS_01.xb"), "wb") as f:
        f.write(b"x" * 1000)
    return g


class DiscBase(unittest.TestCase):
    """An Asia or Japanese disc dump as the Ultimate Edition's base data (no US copy)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.src = os.path.join(self.d, "src")
        self.dest = os.path.join(self.d, "inst")
        os.makedirs(self.src)

    def tearDown(self):
        self.tmp.cleanup()

    def games(self):
        return S.scan_all(self.src)[3]

    def test_asia_disc_dump_is_a_base(self):
        g = make_disc(os.path.join(self.src, "EG6"), "BCAS20276")
        b = S.disc_base(self.games())
        self.assertIsNotNone(b)
        self.assertEqual(os.path.normpath(b.path), os.path.normpath(g))

    def test_patch_folder_and_incomplete_dump_are_not_bases(self):
        make_disc(os.path.join(self.src, "dev_hdd0", "game"), "BCJS30089", cat="GD", sub="BCJS30089")
        make_disc(os.path.join(self.src, "half"), "BCAS20276", eboot=False)
        self.assertIsNone(S.disc_base(self.games()))

    def test_asia_disc_wins_over_japanese_disc(self):
        make_disc(os.path.join(self.src, "a"), "BCJS30089")
        make_disc(os.path.join(self.src, "b"), "BCAS20276")
        self.assertEqual(S.disc_base(self.games()).title, "BCAS20276")

    def test_us_disc_like_folder_of_another_game_is_ignored(self):
        make_disc(os.path.join(self.src, "x"), "BLUS30001")
        self.assertIsNone(S.disc_base(self.games()))

    @unittest.skipUnless(HAVE_KEYS, "PS3 key file not present")
    def test_disc_only_auto_sets_up_only_the_ultimate_edition(self):
        make_disc(os.path.join(self.src, "EG6"), "BCAS20276")
        lines = []
        rc = S.run_setup(self.src, self.dest, log=lines.append, download=False)
        text = "\n".join(lines)
        self.assertEqual(rc, 2)
        self.assertIn("only the Ultimate Edition is set up", text)
        self.assertIn("missing the Japanese update packages", text)
        self.assertNotIn("No 1.00 game package found", text)
        self.assertFalse(os.path.exists(os.path.join(self.dest, "game")))

    def test_ultimate_stage_uses_the_disc_folder_as_base(self):
        g = make_disc(os.path.join(self.src, "EG6"), "BCAS20276")
        seen = {}

        def fake(pkgs, raps, dest, log, us_game_dir=None, *a, **k):
            seen["base"] = us_game_dir
            return {"sha": "x"}
        real, S.setup_ultimate = S.setup_ultimate, fake
        try:
            S._ult_stage([], [], self.games(), self.dest, print, None, False, False, [], {})
        finally:
            S.setup_ultimate = real
        self.assertEqual(os.path.normpath(seen["base"]), os.path.normpath(g))
        self.assertFalse(os.path.exists(os.path.join(self.dest, "game")))   # the disc is read in place

    def test_us_game_wins_over_the_disc(self):
        make_disc(os.path.join(self.src, "EG6"), "BCAS20276")
        os.makedirs(os.path.join(self.dest, "game"))
        with open(os.path.join(self.dest, "game", "PARAM.SFO"), "wb") as f:
            f.write(make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG", APP_VER="01.00"))
        seen = {}

        def fake(pkgs, raps, dest, log, us_game_dir=None, *a, **k):
            seen["base"] = us_game_dir
            return {"sha": "x"}
        real, S.setup_ultimate = S.setup_ultimate, fake
        try:
            S._ult_stage([], [], self.games(), self.dest, print, None, False, False, [], {})
        finally:
            S.setup_ultimate = real
        self.assertEqual(os.path.normpath(seen["base"]), os.path.normpath(os.path.join(self.dest, "game")))

    def test_merged_us_install_builds_ultimate_from_the_disc(self):
        g = make_disc(os.path.join(self.src, "EG6"), "BCAS20276")
        us = os.path.join(self.src, "dev_hdd0", "game", "NPUA80864")
        os.makedirs(os.path.join(us, "USRDIR"))
        with open(os.path.join(us, "PARAM.SFO"), "wb") as f:
            f.write(make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG", APP_VER="01.03"))
        os.makedirs(os.path.join(self.dest, "game"))
        with open(os.path.join(self.dest, "game", "PARAM.SFO"), "wb") as f:
            f.write(make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG", APP_VER="01.03"))
        seen = {}

        def fake(pkgs, raps, dest, log, us_game_dir=None, *a, **k):
            seen["base"] = us_game_dir
            return {"sha": "x"}
        real, S.setup_ultimate = S.setup_ultimate, fake
        try:
            S._ult_stage([], [], self.games(), self.dest, print, None, False, False, [], {"us": {}})
        finally:
            S.setup_ultimate = real
        self.assertEqual(os.path.normpath(seen["base"]), os.path.normpath(g))

    def test_space_estimate_counts_no_base_copy_on_the_same_drive(self):
        make_disc(os.path.join(self.src, "EG6"), "BCAS20276")
        self.assertEqual(S.estimate_need([], self.games(), "ult", False, self.dest), 0)

    def test_ultimate_install_without_us_game_is_complete_on_disk(self):
        ult = os.path.join(self.dest, "ultimate", "data")
        for f in (("eboot", "jp127.elf"), ("game", "PARAM.SFO"), ("game", "LANG.txt")):
            os.makedirs(os.path.join(ult, f[0]), exist_ok=True)
            open(os.path.join(ult, *f), "wb").close()
        self.assertEqual(S._editions_on_disk(self.dest), ["ult"])

    def test_missing_base_message_names_the_disc_route(self):
        with self.assertRaises(S.SetupError) as cm:
            S._fetch_ult([], [], self.dest, print, [])
        self.assertIn("BCAS20276", str(cm.exception))
        self.assertIn("Nothing was downloaded", str(cm.exception))


class DiscRecipe(unittest.TestCase):
    """build_ultimate_data's disc recipes."""

    def setUp(self):
        import build_ultimate_data as B
        self.B = B
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_base_kind_from_title_id(self):
        for title, kind in (("NPUA80864", "us"), ("BCAS20276", "asia"), ("BCJS30089", "jp"), ("NPEA00424", None)):
            g = make_disc(os.path.join(self.d, title), title)
            self.assertEqual(self.B.base_kind(g), kind, title)
        self.assertIsNone(self.B.base_kind(os.path.join(self.d, "nowhere")))

    def test_asia_renames(self):
        cfg = self.B.BASES["asia"]
        self.assertEqual(self.B.base_target("xbdata/chara_asia/a.xb", cfg), "xbdata/chara/a.xb")
        self.assertEqual(self.B.base_target("xbdata/menu/m.AS_01.xb", cfg), "xbdata/menu/m.JP_00.xb")
        self.assertEqual(self.B.base_target("movie_AS/op.pam", cfg), "movie/op.pam")
        self.assertIsNone(self.B.base_target("xbdata/menu/m.AS_09.xb", cfg))

    def test_japanese_disc_keeps_its_names(self):
        cfg = self.B.BASES["jp"]
        for rel in ("xbdata/chara/a.xb", "xbdata/menu/m.JP_00.xb", "movie/op.pam"):
            self.assertEqual(self.B.base_target(rel, cfg), rel)
        self.assertIsNone(self.B.base_target("xbdata/menu/m.US_01.xb", cfg))

    def test_auto_base_with_an_unsupported_folder_stops(self):
        g = make_disc(os.path.join(self.d, "eu"), "NPEA00424")
        argv = sys.argv
        sys.argv = ["build_ultimate_data", "--base", "auto", "--base-dir", g, "--out", os.path.join(self.d, "o")]
        try:
            self.assertEqual(self.B.main(), 2)
        finally:
            sys.argv = argv
        self.assertFalse(os.path.exists(os.path.join(self.d, "o")))


if __name__ == "__main__":
    unittest.main()
