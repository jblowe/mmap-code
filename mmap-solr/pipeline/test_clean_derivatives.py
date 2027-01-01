"""python3 -m unittest test_clean_derivatives"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import clean_derivatives as cd


class Clean(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "originals").mkdir()
        (self.root / "derivatives").mkdir()

    def put(self, path):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(path)

    def files(self, top):
        return sorted(p.relative_to(self.root / top).as_posix()
                      for p in (self.root / top).rglob("*") if p.is_file())

    def clean(self, *options):
        with contextlib.redirect_stdout(io.StringIO()):
            cd.main([str(self.root), *options])

    def test_only_derivatives_with_an_original_stay(self):
        for path in ("originals/a/1.jpg", "originals/a/map.pdf", "derivatives/a/1.jpg",
                     "derivatives/a/map.jpg", "derivatives/a/deleted.jpg", "derivatives/b/gone.jpg",
                     "derivatives/extra_maps/m.jpg"):
            self.put(path)
        self.clean("--dry-run")
        self.assertEqual(len(self.files("derivatives")), 5)
        self.clean()
        self.assertEqual(self.files("derivatives"), ["a/1.jpg", "a/map.jpg", "extra_maps/m.jpg"])
        self.assertEqual(self.files("derivatives-removed"), ["a/deleted.jpg", "b/gone.jpg"])
        self.assertFalse((self.root / "derivatives" / "b").exists())

    def test_nothing_moves_when_originals_looks_wrong(self):
        self.put("derivatives/a/1.jpg")
        with self.assertRaises(SystemExit):
            self.clean()                        # no originals at all
        self.put("originals/a/2.jpg")
        self.put("derivatives/a/3.jpg")
        with self.assertRaises(SystemExit):
            self.clean("--max-moves", "1")
        self.assertEqual(self.files("derivatives"), ["a/1.jpg", "a/3.jpg"])


if __name__ == "__main__":
    unittest.main()
