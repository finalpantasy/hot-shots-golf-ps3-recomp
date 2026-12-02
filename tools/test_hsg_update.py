"""Checks for tools/hsg_update.py (run: python -m unittest tools/test_hsg_update.py).

A local HTTP server on 127.0.0.1 plays GitHub: a fake release list and a fake zip. Nothing here
contacts github.com, and HSG_UPDATE_API points at the fake server for every test."""
import hashlib
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hsg_update as U  # noqa: E402


def make_zip(version, files):
    buf = io.BytesIO()
    top = "HotShotsGolfRecomp-v%s" % version
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(top + "/" + name, data)
    return buf.getvalue()


class FakeGitHub:
    """Serves /releases and the downloads. releases: list of dicts; blobs: path -> bytes."""

    def __init__(self):
        self.blobs = {}
        self.releases = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                path = self.path.split("?")[0]
                if path == "/releases":
                    body = json.dumps(outer.releases).encode()
                elif path in outer.blobs:
                    body = outer.blobs[path]
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def add_release(self, version, files, notes="notes", prerelease=True, draft=False, bad_hash=False, assets=True):
        z = make_zip(version, files)
        name = "HotShotsGolfRecomp-v%s-win64.zip" % version
        sha = hashlib.sha256(z).hexdigest() if not bad_hash else "0" * 64
        self.blobs["/dl/%s" % name] = z
        self.blobs["/dl/%s.sha256" % name] = ("%s  %s\n" % (sha, name)).encode()
        r = {"tag_name": "v" + version, "body": notes, "prerelease": prerelease, "draft": draft, "assets": []}
        if assets:
            r["assets"] = [{"name": name, "browser_download_url": self.url + "/dl/" + name},
                           {"name": name + ".sha256", "browser_download_url": self.url + "/dl/" + name + ".sha256"}]
        self.releases.append(r)

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def tree(root):
    out = {}
    for dp, _dn, fn in os.walk(root):
        for n in fn:
            p = os.path.join(dp, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root).replace(os.sep, "/")] = hashlib.sha1(f.read()).hexdigest()
    return out


KEPT = {"game/PARAM.SFO": b"sfo", "game/USRDIR/a.bin": b"a", "hdd0/game/x/y.dat": b"h", "hdd1/c": b"c",
        "savedata/s1": b"save", "profiles/p/s": b"prof", "hsg_settings.json": b"{}", "EBOOT.elf": b"elf",
        "ultimate/data/game/PARAM.SFO": b"u", "ultimate/data/eboot/jp127.elf": b"jp", "dev_flash/data/font/f.ttf": b"font",
        "logs/run-1.log": b"log"}
PROGRAM = {"HotShotsGolfLauncher.exe": b"old launcher", "HotShotsGolfRecomp.exe": b"old game",
           "ultimate/HotShotsGolfRecomp.exe": b"old ult", "docs/INSTALL.md": b"old doc", "fonts/map.json": b"old"}


class Base(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGitHub()
        os.environ[U.ENV_API] = self.gh.url
        self.tmp = tempfile.TemporaryDirectory()
        self.inst = os.path.join(self.tmp.name, "inst")
        for rel, data in {**KEPT, **PROGRAM}.items():
            p = os.path.join(self.inst, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)

    def tearDown(self):
        os.environ.pop(U.ENV_API, None)
        self.gh.close()
        self.tmp.cleanup()


class Choosing(Base):
    def test_pre_releases_count_and_newest_wins(self):
        self.gh.add_release("0.4.0", {"x": b"1"})
        self.gh.add_release("9.9.9", {"x": b"2"}, notes="the notes")
        self.gh.add_release("0.5.0", {"x": b"3"})
        info = U.find_update("0.4.1")
        self.assertEqual((info["version"], info["newer"], info["notes"], info["prerelease"]),
                         ("9.9.9", True, "the notes", True))

    def test_same_version_is_not_newer(self):
        self.gh.add_release("0.4.1", {"x": b"1"})
        self.assertFalse(U.find_update("0.4.1")["newer"])

    def test_drafts_and_releases_without_assets_are_ignored(self):
        self.gh.add_release("9.0.0", {"x": b"1"}, draft=True)
        self.gh.add_release("8.0.0", {"x": b"1"}, assets=False)
        self.gh.add_release("0.4.0", {"x": b"1"})
        self.assertEqual(U.find_update("0.3.0")["version"], "0.4.0")

    def test_numeric_not_text_order(self):
        self.gh.add_release("0.9.0", {"x": b"1"})
        self.gh.add_release("0.10.0", {"x": b"1"})
        self.assertEqual(U.find_update("0.1.0")["version"], "0.10.0")

    def test_check_is_due_once_a_day(self):
        self.assertTrue(U.check_due(True, 0, now=1e9))
        self.assertFalse(U.check_due(True, 1e9 - 3600, now=1e9))
        self.assertTrue(U.check_due(True, 1e9 - 90000, now=1e9))
        self.assertFalse(U.check_due(False, 0, now=1e9))

    def test_server_down_is_a_plain_message(self):
        os.environ[U.ENV_API] = "http://127.0.0.1:9"
        with self.assertRaises(U.UpdateError) as c:
            U.find_update("0.4.1")
        self.assertIn("Could not reach the update server", str(c.exception))


class Applying(Base):
    def run_update(self, **kw):
        self.gh.add_release("9.9.9", {
            "HotShotsGolfLauncher.exe": b"NEW launcher", "HotShotsGolfRecomp.exe": b"NEW game",
            "ultimate/HotShotsGolfRecomp.exe": b"NEW ult", "docs/INSTALL.md": b"NEW doc", "fonts/map.json": b"NEW",
            "docs/new-guide.md": b"brand new",
            # none of these may ever be written, even from a zip:
            "game/PARAM.SFO": b"EVIL", "hdd0/x": b"EVIL", "EBOOT.elf": b"EVIL", "hsg_settings.json": b"EVIL",
            "ultimate/data/eboot/jp127.elf": b"EVIL", "savedata/s1": b"EVIL", "profiles/p/s": b"EVIL",
            "dev_flash/data/font/f.ttf": b"EVIL", "logs/run-1.log": b"EVIL"}, **kw)
        return U.fetch_and_apply(U.find_update("0.4.1"), self.inst, log=lambda s: None)

    def read(self, rel):
        with open(os.path.join(self.inst, *rel.split("/")), "rb") as f:
            return f.read()

    def test_program_files_change_and_kept_files_do_not(self):
        before = tree(self.inst)
        written = self.run_update()
        self.assertEqual(sorted(written), sorted(list(PROGRAM) + ["docs/new-guide.md"]))
        for rel in PROGRAM:
            self.assertTrue(self.read(rel).startswith(b"NEW"), rel)
        self.assertEqual(self.read("docs/new-guide.md"), b"brand new")
        after = tree(self.inst)
        for rel in KEPT:
            self.assertEqual(after[rel], before[rel], rel)
        U.recover(self.inst)
        self.assertFalse(os.path.exists(os.path.join(self.inst, "update")))

    def test_bad_hash_changes_nothing(self):
        before = tree(self.inst)
        with self.assertRaises(U.UpdateError) as c:
            self.run_update(bad_hash=True)
        self.assertIn("does not match its SHA-256", str(c.exception))
        self.assertIn("nothing was changed", str(c.exception))
        self.assertEqual(tree(self.inst), before)

    def test_failure_part_way_rolls_everything_back(self):
        before = tree(self.inst)
        real = os.replace
        calls = {"n": 0}

        def flaky(a, b):
            if str(b).endswith("INSTALL.md") and "staging" not in str(b):
                pass
            if os.sep + "staging" + os.sep in str(a):
                calls["n"] += 1
                if calls["n"] == 3:
                    raise OSError("disk full")
            return real(a, b)
        os.replace = flaky
        try:
            with self.assertRaises(U.UpdateError) as c:
                self.run_update()
        finally:
            os.replace = real
        self.assertIn("put back", str(c.exception))
        after = tree(self.inst)
        after.pop("update/journal.json", None)
        after = {k: v for k, v in after.items() if not k.startswith("update/")}
        self.assertEqual(after, before)

    def test_locked_game_exe_says_close_the_game(self):
        before = tree(self.inst)
        real = os.replace

        def locked(a, b):
            if str(a).endswith("ultimate" + os.sep + "HotShotsGolfRecomp.exe") and "staging" not in str(a):
                raise PermissionError("in use")
            return real(a, b)
        os.replace = locked
        try:
            with self.assertRaises(U.UpdateError) as c:
                self.run_update()
        finally:
            os.replace = real
        self.assertIn("Close the game", str(c.exception))
        after = {k: v for k, v in tree(self.inst).items() if not k.startswith("update/")}
        self.assertEqual(after, before)

    def test_unsafe_zip_path_is_refused(self):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("pkg/../../evil.txt", b"x")
            zf.writestr("pkg/a.txt", b"y")
        p = os.path.join(self.tmp.name, "z.zip")
        open(p, "wb").write(z.getvalue())
        sp = p + ".sha256"
        open(sp, "w").write(hashlib.sha256(z.getvalue()).hexdigest())
        with self.assertRaises(U.UpdateError) as c:
            U.apply_update(p, sp, self.inst, log=lambda s: None)
        self.assertIn("unsafe path", str(c.exception))

    def test_crash_journal_is_undone_at_next_start(self):
        # Simulate a crash after the old launcher was moved aside and before the new one landed.
        bak = os.path.join(self.inst, "update", "backup")
        os.makedirs(bak)
        os.replace(os.path.join(self.inst, "HotShotsGolfLauncher.exe"), os.path.join(bak, "HotShotsGolfLauncher.exe"))
        with open(os.path.join(self.inst, "update", "journal.json"), "w") as f:
            json.dump({"state": "applying", "moves": [{"rel": "HotShotsGolfLauncher.exe", "had_old": True}]}, f)
        U.recover(self.inst)
        self.assertEqual(self.read("HotShotsGolfLauncher.exe"), b"old launcher")


class Protection(unittest.TestCase):
    def test_protected_paths(self):
        for rel in ("game/x", "hdd0/a/b", "HDD1/a", "savedata/s", "profiles/p/x", "hsg_settings.json", "EBOOT.elf",
                    "ultimate/data/eboot/jp127.elf", "dev_flash/a", "logs/a.log", "something.elf", "update/x"):
            self.assertTrue(U.is_protected(rel), rel)
        for rel in ("HotShotsGolfLauncher.exe", "ultimate/HotShotsGolfRecomp.exe", "docs/INSTALL.md",
                    "fonts/map.json", "PLAYING.md", "LICENSE"):
            self.assertFalse(U.is_protected(rel), rel)


class DownloadFailures(unittest.TestCase):
    """Every way a download can break must come out as UpdateError, never a raw exception."""

    def run_download(self, opener):
        with tempfile.TemporaryDirectory() as d:
            old = U._open
            U._open = opener
            try:
                return U.download("https://example.invalid/x.zip", os.path.join(d, "sub", "x.zip"))
            finally:
                U._open = old

    class Resp:
        def __init__(self, chunks, length=None, exc=None):
            self.chunks, self.exc = list(chunks), exc
            self.headers = {"Content-Length": str(length) if length is not None else ""}

        def read(self, n=-1):
            if self.chunks:
                return self.chunks.pop(0)
            if self.exc:
                raise self.exc
            return b""

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def test_read_errors_become_update_errors(self):
        import http.client
        import socket
        for exc in (http.client.IncompleteRead(b"ab"), socket.timeout("timed out"), ConnectionResetError("reset"),
                    OSError("disk"), http.client.RemoteDisconnected("gone")):
            with self.assertRaises(U.UpdateError, msg=repr(exc)):
                self.run_download(lambda url, t=15, e=exc: self.Resp([b"abc"], exc=e))

    def test_short_read_is_reported(self):
        with self.assertRaises(U.UpdateError) as c:
            self.run_download(lambda url, t=15: self.Resp([b"abc"], length=10))
        self.assertIn("stopped early", str(c.exception))

    def test_good_download_still_works(self):
        self.assertTrue(self.run_download(lambda url, t=15: self.Resp([b"abc"], length=3)).endswith("x.zip"))


if __name__ == "__main__":
    unittest.main()
