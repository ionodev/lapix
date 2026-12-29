"""lapix install and uninstall, in a home folder of their own: python3 tests/install_test.py. With dist/lapix-linux.run it tries that as well."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "dist", "lapix-linux.run")


class Installing(unittest.TestCase):
    def setUp(self):
        self.place = tempfile.TemporaryDirectory(prefix="lapix home ")                # With spaces, as homes can have
        self.addCleanup(self.place.cleanup)
        self.home = self.place.name
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "PYTHON"))}, "HOME": self.home}

    def said(self, *words, code=0):
        done = subprocess.run(words, env=self.env, capture_output=True, text=True, cwd=self.home)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def there(self): return sorted(os.path.relpath(os.path.join(here, name), self.home) for here, _, names in os.walk(self.home) for name in names if "/lapix/app" not in here and "/.cache" not in here)

    def test_from_source(self):
        lapix = os.path.join(ROOT, "bin", "lapix")
        self.said(sys.executable, lapix, "install")
        self.assertIn(".local/bin/lapix", self.there())
        self.assertIn(".local/share/applications/lapix.desktop", self.there())
        self.assertTrue(self.said(os.path.join(self.home, ".local/bin/lapix"), "version").startswith("Lapix "))
        self.said(sys.executable, lapix, "uninstall")
        self.assertFalse([name for name in self.there() if "lapix" in name])
        self.assertTrue(os.path.exists(lapix), "the source stays")

    def test_something_else_has_the_name(self):
        os.makedirs(os.path.join(self.home, ".local", "bin"))
        with open(os.path.join(self.home, ".local", "bin", "lapix"), "w") as file:
            file.write("mine")
        self.assertIn("something else", self.said(sys.executable, os.path.join(ROOT, "bin", "lapix"), "install", code=1))

    @unittest.skipUnless(os.path.exists(RUN), "there is no dist/lapix-linux.run")
    def test_the_file(self):
        self.said("sh", RUN)
        lapix = os.path.join(self.home, ".local", "bin", "lapix")
        self.said(lapix, "new", "mine")
        self.assertEqual(self.said(lapix, "check", "mine/game.py"), "No mistakes found\n")
        with open(RUN, "rb") as file, open(os.path.join(self.home, "half.run"), "wb") as half:
            half.write(file.read(30_000_000))
        self.assertIn("isn't complete", self.said("sh", "half.run", code=1))
        self.assertTrue(self.said(lapix, "version").startswith("Lapix "), "the one before is still there")
        self.said("sh", RUN, "--unpack", "looked at")
        self.assertTrue(os.path.exists(os.path.join(self.home, "looked at", "README.md")))
        self.said(lapix, "uninstall")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local", "share", "lapix", "app")))
        self.assertTrue(os.path.exists(os.path.join(self.home, "mine", "game.py")))


if __name__ == "__main__":
    unittest.main()
