#!/usr/bin/env python3
"""Tests for hsg_fetch.py (official update downloads) against a local fake server. No real network."""
import hashlib
import http.server
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hsg_fetch as F  # noqa: E402
import hsg_setup as S  # noqa: E402


class FakeSony:
    """Serves self.files {path: bytes}. Modes per path: 'ok', 'norange' (ignores Range), 'cut' (first
    request stops halfway), 'bad' (wrong bytes), 'big' (extra bytes), 404 via a missing path."""

    def __init__(self):
        self.files, self.mode, self.hits = {}, {}, []
        self.forbidden = set()
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                path = self.path.lstrip("/")
                outer.hits.append((path, self.headers.get("Range")))
                if path in outer.forbidden:
                    self.send_response(403)
                    self.end_headers()
                    return
                if path not in outer.files:
                    self.send_response(404)
                    self.end_headers()
                    return
                data, mode = outer.files[path], outer.mode.get(path, "ok")
                if mode == "bad":
                    data = bytes(len(data))
                elif mode == "big":
                    data = data + b"x" * 4096
                start = 0
                m = re.match(r"bytes=(\d+)-", self.headers.get("Range") or "")
                if m and mode != "norange":
                    start = int(m.group(1))
                    self.send_response(206)
                else:
                    self.send_response(200)
                body = data[start:]
                if mode == "cut" and sum(1 for p, _ in outer.hits if p == path) == 1:
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body[:len(body) // 2])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d/" % self.srv.server_address[1]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def entry(name, data, title="NPUA80864", version="01.01"):
    return F.Entry(title, version, len(data), hashlib.sha256(data).hexdigest().upper(), "T/x/" + name)


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.srv = FakeSony()
        os.environ[F.ENV_SERVER] = self.srv.base
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.log = []

    def tearDown(self):
        os.environ.pop(F.ENV_SERVER, None)
        self.srv.close()
        self.tmp.cleanup()

    def add(self, name, size=300000, mode="ok"):
        data = os.urandom(size)
        e = entry(name, data)
        self.srv.files[e.path] = data
        self.srv.mode[e.path] = mode
        return e, data

    def fetch(self, items):
        return F.fetch(items, self.d, log=self.log.append, sleep=lambda s: None, timeout=10)

    def test_download_is_checked_and_named(self):
        e, data = self.add("a.pkg")
        [p] = self.fetch([e])
        self.assertEqual(os.path.basename(p), "a.pkg")
        with open(p, "rb") as f:
            self.assertEqual(f.read(), data)
        self.assertFalse(os.path.exists(p + ".part"))

    def test_existing_good_file_is_reused_without_a_request(self):
        e, data = self.add("a.pkg")
        with open(os.path.join(self.d, "a.pkg"), "wb") as f:
            f.write(data)
        self.fetch([e])
        self.assertEqual(self.srv.hits, [])

    def test_part_file_resumes_with_a_range(self):
        e, data = self.add("a.pkg")
        with open(os.path.join(self.d, "a.pkg.part"), "wb") as f:
            f.write(data[:1000])
        [p] = self.fetch([e])
        self.assertEqual(self.srv.hits, [(e.path, "bytes=1000-")])
        self.assertTrue(F.file_ok(p, e))

    def test_server_that_ignores_range_starts_over(self):
        e, data = self.add("a.pkg", mode="norange")
        with open(os.path.join(self.d, "a.pkg.part"), "wb") as f:
            f.write(data[:1000])
        [p] = self.fetch([e])
        self.assertTrue(F.file_ok(p, e))

    def test_dropped_connection_resumes(self):
        e, data = self.add("a.pkg", mode="cut")
        [p] = self.fetch([e])
        self.assertTrue(F.file_ok(p, e))
        self.assertEqual(len(self.srv.hits), 2)
        self.assertIsNotNone(self.srv.hits[1][1])

    def test_wrong_bytes_are_never_kept(self):
        e, data = self.add("a.pkg", mode="bad")
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        self.assertIn("did not match its SHA-256", str(cm.exception))
        self.assertEqual(os.listdir(self.d), [])

    def test_oversized_answer_is_refused(self):
        e, data = self.add("a.pkg", mode="big")
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        self.assertIn("more than the expected", str(cm.exception))
        self.assertEqual(os.listdir(self.d), [])

    def test_gone_from_the_server_says_what_to_do(self):
        e = entry("gone.pkg", b"abc")
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        self.assertIn("Put that update package in your folder yourself", str(cm.exception))

    def test_403_says_refused_and_prints_the_address(self):
        e, _ = self.add("blocked.pkg")
        self.srv.forbidden.add(e.path)
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        text = str(cm.exception)
        self.assertIn("refused the request for blocked.pkg (HTTP 403)", text)
        self.assertIn("network filter, a proxy or a region block", text)
        self.assertIn(e.url(), text)
        self.assertIn("HTTP_PROXY", text)
        self.assertNotIn("no longer has", text)
        self.assertEqual(len(self.srv.hits), 1)             # not retried

    def test_404_and_410_still_say_gone(self):
        e = entry("gone.pkg", b"abc")
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        self.assertIn("no longer has gone.pkg (HTTP 404)", str(cm.exception))

    def test_proxy_environment_variable_is_honored(self):
        """A request for a host that does not exist goes to the proxy named by HTTP_PROXY."""
        e, data = self.add("p.pkg")
        self.srv.files["http://sony.test/" + e.path] = data
        os.environ[F.ENV_SERVER] = "http://sony.test/"
        old = {k: os.environ.pop(k, None) for k in ("NO_PROXY", "no_proxy", "http_proxy")}
        os.environ["HTTP_PROXY"] = self.srv.base
        urllib.request._opener = None               # urllib reads the proxy variables when it builds its opener
        try:
            [p] = self.fetch([e])
        finally:
            os.environ.pop("HTTP_PROXY", None)
            urllib.request._opener = None
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v
        self.assertTrue(F.file_ok(p, e))
        self.assertEqual(self.srv.hits[0][0], "http://sony.test/" + e.path)

    def test_full_disk_is_not_retried_as_a_connection_problem(self):
        import errno
        from unittest import mock
        e, _ = self.add("a.pkg")
        real = open

        def fake(path, *a, **k):
            if str(path).endswith(".part"):
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(path, *a, **k)
        with mock.patch("builtins.open", fake), self.assertRaises(OSError) as cm:
            self.fetch([e])
        self.assertEqual(cm.exception.errno, errno.ENOSPC)
        self.assertTrue(str(cm.exception.filename).endswith("a.pkg.part"))
        self.assertEqual(len(self.srv.hits), 1)

    def test_no_server_is_a_plain_error(self):
        e, _ = self.add("a.pkg")
        os.environ[F.ENV_SERVER] = "http://127.0.0.1:9/"
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        self.assertIn("Check your internet connection", str(cm.exception))

    def test_disk_space_is_checked_first(self):
        e = F.Entry("NPUA80864", "01.01", 1 << 62, "00" * 32, "T/x/huge.pkg")
        with self.assertRaises(F.FetchError) as cm:
            self.fetch([e])
        self.assertIn("Not enough free space", str(cm.exception))
        self.assertEqual(self.srv.hits, [])


class ManifestTests(unittest.TestCase):
    def test_us_and_disc_sets_are_complete(self):
        self.assertEqual([e.version for e in F.entries(F.US_TITLE)], ["01.01", "01.02", "01.03"])
        self.assertEqual([e.version for e in F.entries(F.ULT_TITLE)], ["01.%02d" % i for i in range(1, 28)])
        self.assertEqual(F.ULT_TITLE, S.JP_TITLES[0])
        self.assertEqual(F.US_TITLE, S.US_TITLE)

    def test_entries_are_well_formed(self):
        for e in F.ENTRIES:
            self.assertRegex(e.sha256, r"^[0-9A-F]{64}$")
            self.assertGreater(e.size, 1 << 20)
            self.assertTrue(e.path.startswith(e.title + "/"))
            self.assertIn("-A%s" % e.version.replace(".", ""), e.name)
            self.assertTrue(e.name.endswith(".pkg"))
        self.assertEqual(len({e.sha256 for e in F.ENTRIES}), len(F.ENTRIES))

    def test_sizes_match_sony_list(self):
        self.assertEqual(F.total_size(F.entries(F.US_TITLE)), 317600608)
        self.assertEqual(round(F.total_size(F.entries(F.ULT_TITLE)) / 1e9, 2), 1.73)

    def test_default_server_is_sonys(self):
        os.environ.pop(F.ENV_SERVER, None)
        self.assertTrue(F.ENTRIES[0].url().startswith("http://b0.ww.np.dl.playstation.net/tppkg/np/NPUA80864/"))


class SetupPrecheckTests(unittest.TestCase):
    """With downloads on, setup must say what only the player can supply, before any download."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        os.makedirs(os.path.join(self.d, "src"))
        os.environ[F.ENV_SERVER] = "http://127.0.0.1:9/"          # any request would fail loudly

    def tearDown(self):
        os.environ.pop(F.ENV_SERVER, None)
        self.tmp.cleanup()

    def run_setup(self, **kw):
        lines = []
        try:
            S.load_keys()
        except S.SetupError:
            self.skipTest("no key file (work/keys/ps3keys.json)")
        rc = S.run_setup(os.path.join(self.d, "src"), os.path.join(self.d, "inst"), log=lines.append,
                         download=True, **kw)
        return rc, "\n".join(lines)

    def test_empty_folder_names_the_game_not_the_updates(self):
        rc, text = self.run_setup()
        self.assertEqual(rc, 2)
        self.assertIn("No Hot Shots Golf files found", text)
        self.assertNotIn("[download]", text)

    def test_no_base_or_license_lists_both_and_downloads_nothing(self):
        rc, text = self.run_setup(edition="us")
        self.assertEqual(rc, 2)
        self.assertIn("No 1.00 game package found", text)
        self.assertIn(".rap", text)
        self.assertIn("setup downloads them from Sony's update server", text)
        self.assertNotIn("Update 1.01 is missing", text)
        self.assertFalse(os.path.isdir(os.path.join(self.d, "inst", "downloads")))

    def test_ultimate_without_the_us_game_downloads_nothing(self):
        rc, text = self.run_setup(edition="ult")
        self.assertEqual(rc, 2)
        self.assertIn("built on base game data", text)
        self.assertIn("Asia disc (BCAS20276)", text)
        self.assertFalse(os.path.isdir(os.path.join(self.d, "inst", "downloads")))


class SetupFlowTests(unittest.TestCase):
    """run_setup with downloads on synthetic packages: what is checked before any request, and how the
    optional Ultimate stage behaves. The fake server records every request."""

    def setUp(self):
        try:
            S.load_keys()
        except S.SetupError:
            self.skipTest("no key file (work/keys/ps3keys.json)")
        import test_hsg_setup as T
        self.T = T
        self.srv = FakeSony()
        os.environ[F.ENV_SERVER] = self.srv.base
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.src = os.path.join(self.d, "src")
        self.dest = os.path.join(self.d, "inst")

    def tearDown(self):
        os.environ.pop(F.ENV_SERVER, None)
        self.srv.close()
        self.tmp.cleanup()

    def pkg(self, name, cat, ver, eboot=True):
        files = {"PARAM.SFO": self.T.make_sfo(TITLE_ID="NPUA80864", CATEGORY=cat, APP_VER=ver)}
        if eboot:
            files["USRDIR/EBOOT.BIN"] = b"SCE\0stub"
        p = os.path.join(self.src, name)
        os.makedirs(self.src, exist_ok=True)
        self.T.make_pkg(p, self.T.CID, files)

    def rap(self):
        os.makedirs(self.src, exist_ok=True)
        with open(os.path.join(self.src, self.T.CID + ".rap"), "wb") as f:
            f.write(b"\1" * 16)

    def game_folder(self, ver, eboot=True):
        g = os.path.join(self.src, "NPUA80864")
        os.makedirs(os.path.join(g, "USRDIR"), exist_ok=True)
        with open(os.path.join(g, "PARAM.SFO"), "wb") as f:
            f.write(self.T.make_sfo(TITLE_ID="NPUA80864", CATEGORY="HG" if ver > "01.00" else "DG", APP_VER=ver))
        if eboot:
            with open(os.path.join(g, "USRDIR", "EBOOT.BIN"), "wb") as f:
                f.write(b"SCE\0stub")

    def run_setup(self, **kw):
        lines = []
        rc = S.run_setup(self.src, self.dest, log=lines.append, **kw)
        return rc, "\n".join(lines)

    def test_local_103_with_a_bad_license_stops_before_downloading(self):
        self.pkg("base.pkg", "DG", "01.00")
        self.pkg("u103.pkg", "HG", "01.03")
        self.rap()
        rc, text = self.run_setup(download=True, edition="us")
        self.assertEqual(rc, 2)
        self.assertEqual(self.srv.hits, [])
        self.assertNotIn("[download] getting", text)

    def test_unpacked_folder_without_eboot_stops_before_downloading(self):
        self.game_folder("01.00", eboot=False)
        self.rap()
        rc, text = self.run_setup(download=True)
        self.assertEqual(rc, 2)
        self.assertIn("has no USRDIR/EBOOT.BIN", text)
        self.assertEqual(self.srv.hits, [])

    def test_merged_install_sets_up_us_only_and_fetches_no_japanese_updates(self):
        self.game_folder("01.03")
        self.rap()
        _rc, text = self.run_setup(download=True)
        self.assertIn("only the US game is set up", text)
        self.assertFalse([h for h in self.srv.hits if "BCJS30089" in h[0]])

    def test_downloads_off_and_no_japanese_updates_says_ultimate_is_skipped(self):
        self.pkg("base.pkg", "DG", "01.00")
        self.rap()
        _rc, text = self.run_setup(download=False)
        self.assertIn("the Ultimate Edition is skipped", text)
        self.assertEqual(self.srv.hits, [])

    def test_auto_ultimate_failure_keeps_the_us_result(self):
        from unittest import mock
        self.pkg("base.pkg", "DG", "01.00")
        self.rap()
        os.environ[F.ENV_SERVER] = "http://127.0.0.1:9/"          # Japanese downloads fail
        with mock.patch.object(S, "_fetch_us", lambda pkgs, *a: pkgs), \
                mock.patch.object(S, "setup_us", lambda *a, **k: {"sha": "x"}):
            rc, text = self.run_setup(download=True)
        self.assertEqual(rc, 0, text)
        self.assertIn("Could not download", text)
        self.assertIn("the US game is ready", text)

    def test_explicit_ultimate_failure_is_an_error(self):
        from unittest import mock
        self.pkg("base.pkg", "DG", "01.00")
        self.rap()
        os.environ[F.ENV_SERVER] = "http://127.0.0.1:9/"
        with mock.patch.object(S, "_fetch_us", lambda pkgs, *a: pkgs), \
                mock.patch.object(S, "setup_us", lambda *a, **k: {"sha": "x"}):
            rc, _text = self.run_setup(download=True, edition="both")
        self.assertEqual(rc, 2)


class LauncherChoiceTests(unittest.TestCase):
    def test_boxes_to_flags(self):
        import hsg_launcher as L
        self.assertEqual(L.setup_choice_args(True, True), [])
        self.assertEqual(L.setup_choice_args(True, False), ["--edition", "us"])
        self.assertEqual(L.setup_choice_args(False, True), ["--no-download"])
        self.assertEqual(L.setup_choice_args(False, False), ["--no-download", "--edition", "us"])


if __name__ == "__main__":
    unittest.main()
