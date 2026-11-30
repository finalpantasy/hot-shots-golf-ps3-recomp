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


class ReleaseFolder(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
