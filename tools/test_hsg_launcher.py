"""Launcher checks for a release-style folder (run: python -m unittest tools/test_hsg_launcher.py).

Each test builds an empty release folder in a temp dir with placeholder files, so no game
data is needed. The launcher runs as if frozen, so the dev-tree fallbacks are not used."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hsg_launcher as L  # noqa: E402


def touch(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


class FolderBase(unittest.TestCase):
    """Temp release folder; holds no tests."""

    def setUp(self):
        self._frozen = L.FROZEN
        L.FROZEN = True
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.sf = os.path.join(self.dir, L.SETTINGS_NAME)
        touch(os.path.join(self.dir, L.EXE_NAME))
        touch(os.path.join(self.dir, "EBOOT.elf"))

    def tearDown(self):
        L.FROZEN = self._frozen
        self.tmp.cleanup()

    def errors(self, edition="us", **paths):
        s = L.load_settings(self.sf)
        s["edition"] = edition
        s["editions"][edition].update(paths)
        return "\n".join(L.validate(s, self.sf)[0])

    def add_base_game(self, sub="game"):
        touch(os.path.join(self.dir, sub, "PARAM.SFO"))

    def add_fonts(self, root="dev_flash"):
        touch(os.path.join(self.dir, root, "data", "font", L.US_FONT))


class ReleaseFolder(FolderBase):
    def test_missing_base_game_and_fonts_are_errors(self):
        e = self.errors()
        self.assertIn("base game was not found", e)
        self.assertIn("firmware fonts were not found", e)

    def test_complete_folder_has_no_file_errors(self):
        self.add_base_game()
        self.add_fonts()
        self.assertEqual(self.errors(), "")

    def test_disc_layout_is_accepted(self):
        self.add_base_game(os.path.join("game", "PS3_GAME"))
        self.add_fonts()
        self.assertEqual(self.errors(), "")

    def test_param_sfo_beside_the_exe_is_accepted(self):
        touch(os.path.join(self.dir, "PARAM.SFO"))
        self.add_fonts()
        self.assertEqual(self.errors(), "")

    def test_chosen_game_folder_without_sfo_is_an_error(self):
        self.add_base_game()                     # the default folder would pass
        self.add_fonts()
        os.makedirs(os.path.join(self.dir, "other"))
        self.assertIn("base game was not found", self.errors(game_dir="other"))

    def test_dev_flash_without_the_us_font_is_an_error(self):
        self.add_base_game()
        os.makedirs(os.path.join(self.dir, "dev_flash", "data", "font"))
        self.assertIn("firmware fonts were not found", self.errors())

    def test_chosen_dev_flash_folder_is_used(self):
        self.add_base_game()
        self.add_fonts("fw")
        self.assertIn("firmware fonts", self.errors())
        self.assertEqual(self.errors(dev_flash="fw"), "")

    def test_ultimate_needs_a_font_folder(self):
        touch(os.path.join(self.dir, "ultimate", L.EXE_NAME))
        touch(os.path.join(self.dir, "ultimate", "jp127.elf"))
        touch(os.path.join(self.dir, "ultimate", "data", "game", "PARAM.SFO"))
        self.assertIn("firmware fonts were not found", self.errors("ult"))
        os.makedirs(os.path.join(self.dir, "dev_flash", "data", "font"))
        self.assertEqual(self.errors("ult"), "")


class EarlyExit(unittest.TestCase):
    def test_message_shows_the_games_last_lines(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "run.log")
            touch(log, b"[launcher] 2026-11-30 cmd\n\nGame files not found.\n"
                       b"ELF path checked: x\n\n[launcher] game exited with code 1\n")
            m = L.early_exit_message(1, log)
        self.assertIn("exit code 1, 0x00000001", m)
        self.assertIn("Game files not found.\nELF path checked: x", m)
        self.assertNotIn("[launcher]", m.split("Full log:")[0])
        self.assertIn("Full log: " + log, m)

    def test_message_without_a_log(self):
        m = L.early_exit_message(-1073741819, "")
        self.assertIn("0xC0000005", m)
        self.assertNotIn("Full log", m)


class FirstRun(FolderBase):
    def test_empty_folder_needs_setup(self):
        os.remove(os.path.join(self.dir, "EBOOT.elf"))
        self.assertTrue(L.needs_setup(L.load_settings(self.sf), self.sf))

    def test_elf_without_game_folder_still_needs_setup(self):
        self.assertTrue(L.needs_setup(L.load_settings(self.sf), self.sf))

    def test_finished_install_does_not(self):
        touch(os.path.join(self.dir, "game", "PARAM.SFO"))
        self.assertFalse(L.needs_setup(L.load_settings(self.sf), self.sf))

    def test_message_says_set_up_first(self):
        self.assertTrue(L.NEEDS_SETUP_TEXT.startswith("Set up the game first"))


class Dropped(unittest.TestCase):
    def test_folder_stays_a_folder(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(L.folder_from_paths([d]), os.path.normpath(d))

    def test_file_becomes_its_folder(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.pkg")
            touch(p)
            self.assertEqual(L.folder_from_paths([p]), os.path.normpath(d))

    def test_several_files_use_the_common_folder(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "x", "a.pkg"), os.path.join(d, "y", "b.pkg")
            touch(a)
            touch(b)
            self.assertEqual(L.folder_from_paths([a, b]), os.path.normpath(d))

    def test_nothing_real_gives_empty(self):
        self.assertEqual(L.folder_from_paths(["Z:/does/not/exist"]), "")


class ReadyEdition(unittest.TestCase):
    """An install set up from an Asia or Japanese disc has only the Ultimate Edition."""

    def setUp(self):
        self._frozen = L.FROZEN
        L.FROZEN = True
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.sf = os.path.join(self.dir, L.SETTINGS_NAME)
        touch(os.path.join(self.dir, L.EXE_NAME))
        touch(os.path.join(self.dir, "ultimate", L.EXE_NAME))

    def tearDown(self):
        L.FROZEN = self._frozen
        self.tmp.cleanup()

    def add_ult(self):
        touch(os.path.join(self.dir, "ultimate", "data", "eboot", "jp127.elf"))
        touch(os.path.join(self.dir, "ultimate", "data", "game", "PARAM.SFO"))

    def ed(self):
        return L.ready_edition(L.load_settings(self.sf), self.sf)

    def test_nothing_set_up_keeps_the_saved_edition(self):
        self.assertEqual(self.ed(), "us")

    def test_ultimate_only_install_opens_on_ultimate(self):
        self.add_ult()
        touch(os.path.join(self.dir, L.SETUP_STATE_NAME), b'{"state": "done", "editions": ["ult"]}')
        self.assertEqual(self.ed(), "ult")
        self.assertFalse(L.needs_setup(L.load_settings(self.sf), self.sf))

    def test_both_ready_keeps_the_saved_edition(self):
        self.add_ult()
        touch(os.path.join(self.dir, "EBOOT.elf"))
        touch(os.path.join(self.dir, "game", "PARAM.SFO"))
        self.assertEqual(self.ed(), "us")

    def test_print_command_without_edition_uses_the_ready_one(self):
        self.add_ult()
        out = os.path.join(self.dir, "cmd.txt")
        L.main(["--settings", self.sf, "--print-command", "--out-file", out])
        with open(out, encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("edition=ult"))


class SetupState(FolderBase):
    def setUp(self):
        super().setUp()
        touch(os.path.join(self.dir, "game", "PARAM.SFO"))
        self.state = os.path.join(self.dir, L.SETUP_STATE_NAME)

    def ready(self):
        return not L.needs_setup(L.load_settings(self.sf), self.sf)

    def test_no_state_file_keeps_old_logic(self):
        self.assertTrue(self.ready())
        self.assertFalse(L.setup_unfinished(self.sf))

    def test_running_state_is_not_ready(self):
        touch(self.state, b'{"state": "running", "started": "2026-12-02T10:00:00"}')
        self.assertFalse(self.ready())
        self.assertTrue(L.setup_unfinished(self.sf))
        self.assertEqual(L.setup_text(self.sf), "Setup did not finish last time. Run Set up again.")

    def test_done_state_is_ready(self):
        touch(self.state, b'{"state": "done", "finished": "2026-12-02T10:05:00", "editions": ["us"]}')
        self.assertTrue(self.ready())
        self.assertEqual(L.setup_text(self.sf), L.NEEDS_SETUP_TEXT)

    def test_running_state_keeps_listed_editions_ready(self):
        touch(self.state, b'{"state": "running", "editions": ["us"]}')
        self.assertTrue(L.edition_ready(L.load_settings(self.sf), self.sf, "us"))
        self.assertTrue(L.setup_unfinished(self.sf))
        self.assertEqual(L.setup_text(self.sf), L.DID_NOT_FINISH_TEXT)

    def test_running_state_blocks_unlisted_editions(self):
        touch(self.state, b'{"state": "running", "editions": ["ult"]}')
        self.assertFalse(L.edition_ready(L.load_settings(self.sf), self.sf, "us"))
        touch(self.state, b'{"state": "running"}')
        self.assertFalse(L.edition_ready(L.load_settings(self.sf), self.sf, "us"))

    def test_done_state_blocks_editions_it_does_not_list(self):
        touch(self.state, b'{"state": "done", "editions": ["ult"]}')
        self.assertFalse(L.edition_ready(L.load_settings(self.sf), self.sf, "us"))
        touch(self.state, b'{"state": "done", "editions": ["us", "ult"]}')
        self.assertTrue(L.edition_ready(L.load_settings(self.sf), self.sf, "us"))
        touch(self.state, b'{"state": "done"}')
        self.assertTrue(L.edition_ready(L.load_settings(self.sf), self.sf, "us"))

    def test_setup_done_branch(self):
        self.assertEqual(L.setup_done_branch(False, False)[2], 1)
        self.assertEqual(L.setup_done_branch(True, False)[:3], (L.NEEDS_SETUP_TEXT, "#b00", 0))
        self.assertEqual(L.setup_done_branch(False, True)[0], L.DID_NOT_FINISH_TEXT)

    def test_unreadable_state_is_not_ready(self):
        touch(self.state, b"{not json")
        self.assertFalse(self.ready())


class ZipAndWrite(unittest.TestCase):
    def test_zip_paths(self):
        for p in (r"C:\Users\x\AppData\Local\Temp\Temp1_HotShotsGolf.zip\HotShotsGolf",
                  "C:/Temp/Temp1_game-v0.4.4-win64.zip/HotShotsGolf/launcher", "D:/dl/build.ZIP/inner"):
            self.assertTrue(L.in_zip_path(p), p)
        for p in (r"C:\Games\HotShotsGolf", "D:/zipped/stuff", "C:/a.zipper/b"):
            self.assertFalse(L.in_zip_path(p), p)

    def test_preflight_refuses_zip_and_allows_normal_folder(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(L.setup_preflight(d, d), "")
            self.assertEqual(L.setup_preflight(d, "C:/Temp/Temp1_x.zip/x"), L.IN_ZIP_TEXT)

    def test_unwritable_folder_message(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as d:
            with mock.patch("tempfile.mkstemp", side_effect=PermissionError(13, "denied")):
                msg = L.write_problem(d)
            self.assertIn("denied access", msg)
            self.assertIn("antivirus", msg)
            with mock.patch("tempfile.mkstemp", side_effect=OSError(28, "No space left")):
                self.assertIn("Free some space", L.write_problem(d))


class Scrub(unittest.TestCase):
    def test_home_and_user_are_replaced(self):
        home = r"C:\Users\Pat Player"
        text = ("path C:\\Users\\Pat Player\\Games\n"
                "json C:\\\\Users\\\\Pat Player\\\\x\n"
                "fwd c:/users/pat player/g\n"
                "name Pat Player")
        out = L.scrub_text(text, home, "Pat Player")
        self.assertNotIn("Pat Player", out)
        self.assertIn("%USERPROFILE%\\Games", out)
        self.assertIn("%USERPROFILE%/g", out)
        self.assertIn("name <user>", out)

    def test_generic_users_path_and_env_are_scrubbed(self):
        keys = ("USERPROFILE", "TEMP", "TMP", "USERNAME")
        old = {k: os.environ.get(k) for k in keys}
        try:
            os.environ.update(USERPROFILE=r"C:\Users\Admin2", TEMP=r"D:\tmpx\Admin2", TMP=r"D:\tmpx",
                              USERNAME="Admin2")
            out = L.scrub_text(r"a C:\Users\JOHNSM~1\AppData\Temp\_MEI1 b C:\Users\Admin2\x c D:\tmpx\q",
                               r"C:\Users\Pat", "Pat")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertNotIn("JOHNSM", out)
        self.assertNotIn("Admin2", out)
        self.assertIn("%USERPROFILE%\\AppData", out)

    def test_users_path_name_with_spaces_goes_to_separator(self):
        out = L.scrub_text(r"x C:\Users\Mary Ann Smith\AppData\y and C:/Users/Bo Peep/z", r"D:\h", "")
        self.assertEqual(out, r"x %USERPROFILE%\AppData\y and %USERPROFILE%/z")

    def test_users_path_stops_at_quotes_and_separators(self):
        out = L.scrub_text(r"p 'C:\Users\bob', free 5 GB; D:\Users\al;x", r"D:\h", "")
        self.assertEqual(out, r"p '%USERPROFILE%', free 5 GB; %USERPROFILE%;x")

    def test_temp_outside_profile_is_left_alone(self):
        keys = ("USERPROFILE", "TEMP", "TMP", "USERNAME")
        old = {k: os.environ.get(k) for k in keys}
        try:
            os.environ.update(USERPROFILE=r"C:\Users\Pat", TEMP=r"D:\tmpx\work", TMP=r"D:\tmpx", USERNAME="Pat")
            out = L.scrub_text(r"D:\tmpx\work\a and C:\Users\Pat\AppData\Local\Temp\b", r"C:\Users\Pat", "Pat")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertEqual(out, r"D:\tmpx\work\a and %USERPROFILE%\AppData\Local\Temp\b")

    def test_common_word_user_names_are_not_scrubbed_as_words(self):
        for u in ("us", "Ult", "game", "Admin", "ab"):
            self.assertEqual(L.scrub_text("Editions ready: us, ult in game", r"D:\h", u),
                             "Editions ready: us, ult in game")
        self.assertEqual(L.scrub_text(r"C:\Users\game\x", r"C:\Users\game", "game"), r"%USERPROFILE%\x")

    def test_user_name_inside_a_word_is_kept(self):
        self.assertEqual(L.scrub_text("Patrick and Pat", r"C:\Users\Pat", "Pat"), "Patrick and <user>")


class Pump(unittest.TestCase):
    def test_status_after_diag_restores_only_the_gathering_line(self):
        self.assertEqual(L.status_after_diag(L.GATHERING_TEXT, "old"), "old")
        self.assertEqual(L.status_after_diag("Game started", "old"), "Game started")

    def test_reschedule_survives_a_destroyed_root(self):
        class Dead:
            def after(self, *a):
                raise RuntimeError("application has been destroyed")

        class Live:
            def after(self, *a):
                self.a = a
        self.assertFalse(L.reschedule(Dead(), 200, None))
        self.assertTrue(L.reschedule(Live(), 200, None))

    def test_raising_callback_does_not_stop_the_rest(self):
        import queue
        q, ran, logs = queue.Queue(), [], []

        def bad():
            raise RuntimeError("closed window")
        q.put(lambda: ran.append(1))
        q.put(bad)
        q.put(lambda: ran.append(2))
        L.run_queued(q, logs.append)
        self.assertEqual(ran, [1, 2])
        self.assertEqual(len(logs), 1)
        self.assertTrue(q.empty())


class Diagnostics(FolderBase):
    def test_block_has_the_facts_and_no_user_name(self):
        touch(os.path.join(self.dir, "game", "PARAM.SFO"))
        touch(os.path.join(self.dir, "logs", "run-2026-12-02_10-00-00.log"), b"a\nb C:\\Users\\Pat\\x\n")
        touch(os.path.join(self.dir, "logs", "setup-20261202-100000.log"), b"setup line\n")
        with open(self.sf, "w", encoding="utf-8") as f:
            f.write('{"note": "C:\\\\Users\\\\Pat\\\\saves"}')
        out = L.diagnostics_text(self.sf, "9.9.9", gpus="Test GPU (driver 1.2)", home=r"C:\Users\Pat", user="Pat")
        for want in ("launcher 9.9.9", "Windows:", "Editions ready: us", "no state file", "EBOOT.elf SHA-256",
                     "jp127.elf SHA-256 (first 16): missing", "Test GPU (driver 1.2)", "setup line", "%USERPROFILE%"):
            self.assertIn(want, out)
        self.assertNotIn("Pat", out)

    def test_setup_log_rotation_and_name(self):
        f, path = L.open_setup_log(self.sf)
        f.close()
        self.assertRegex(os.path.basename(path), r"^setup-\d{8}-\d{6}\.log$")
        self.assertEqual(os.path.dirname(path), L.logs_dir(self.sf))


if __name__ == "__main__":
    unittest.main()


class GraphicsPreset(FolderBase):
    def setUp(self):
        super().setUp()
        self.add_base_game()
        self.add_fonts()

    def run_with(self, **changes):
        s = L.load_settings(self.sf)
        s.update(changes)
        errs, warns = L.validate(s, self.sf)
        argv = L.build_command(s, self.sf)[0]
        return errs, warns, argv

    def test_standard_adds_no_flags(self):
        errs, warns, argv = self.run_with()
        self.assertEqual(errs, [])
        self.assertNotIn("--rsx-render-scale", argv)
        self.assertNotIn("--rsx-async-pso", argv)

    def test_low_and_very_low_flags(self):
        for name, pct in (("Low", "67"), ("Very low", "50")):
            errs, warns, argv = self.run_with(graphics=name)
            self.assertEqual(errs, [])
            i = argv.index("--rsx-render-scale")
            self.assertEqual(argv[i + 1], pct)
            self.assertEqual(argv[argv.index("--rsx-async-pso") + 1], "1")

    def test_unknown_preset_is_an_error(self):
        errs = self.run_with(graphics="Ultra")[0]
        self.assertIn("Unknown graphics preset: Ultra", "\n".join(errs))

    def test_low_warns_about_high_fps_and_hd_textures(self):
        warns = "\n".join(self.run_with(graphics="Low", fps="60", tex_enable=True)[1])
        self.assertIn("saves the most at 30 FPS", warns)
        self.assertIn("HD textures use more video memory", warns)
