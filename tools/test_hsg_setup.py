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


def make_pkg(path, content_id, files, size_pad=0):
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
        table += struct.pack(">IIQQII", noff, len(n), off, len(blob), 3, 0)
        noff += len(n) + 1
        body += blob + b"\0" * ((-len(blob)) % 16)
        off += len(blob) + ((-len(blob)) % 16)
    plain = table + names + b"\0" * (data_at - base - len(names)) + body + b"\0" * size_pad
    riv = bytes(range(16))
    ks = AES.new(S._kb("pkg_gpkg_key"), AES.MODE_CTR, nonce=b"",
                 initial_value=int.from_bytes(riv, "big")).encrypt(plain)
    hdr = bytearray(0xC0)
    hdr[0:4] = b"\x7fPKG"
    struct.pack_into(">HH", hdr, 4, 0x8000, 1)
    struct.pack_into(">I", hdr, 0x14, len(files))
    struct.pack_into(">QQQ", hdr, 0x18, 0xC0 + len(plain), 0xC0, len(plain))
    hdr[0x30:0x30 + len(content_id)] = content_id.encode()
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
        self.assertIn("This .rap is for a different game (content ID UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP)", text)
        self.assertIn(CID + ".rap", text)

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

    def test_rap_with_another_name_says_different_game(self):
        if not os.path.isfile(RAP):
            self.skipTest("rap not present")
        blob = self.eboot(US_UPD, "0103")
        with tempfile.TemporaryDirectory() as d:
            other = os.path.join(d, "UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP.rap")
            with open(other, "wb") as f:
                f.write(open(RAP, "rb").read())
            with self.assertRaises(S.MissingRap) as c:
                S.decrypt_self(blob, S.make_rap_lookup([other]))
        self.assertIn("different game (content ID UP0001-NPUA00001_00-ABCDEFGHIJKLMNOP)", str(c.exception))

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
        self.assertIn("the .rap does not match it", str(c.exception))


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


if __name__ == "__main__":
    unittest.main()
