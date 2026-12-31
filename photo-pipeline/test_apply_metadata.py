"""python3 -m unittest, from this folder. Needs ExifTool and rclone; folders
stand in for Box."""
import base64
import csv
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import apply_metadata as am

JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJ"
    "DRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=")
LAO = "Souliya Bounxaythip : ສຸລິຍາ ບຸນໄຊທິບ : สุลิยา  บุนไซทิบ"
COLUMNS = ["original_path", "author", "title", "subject", "author_now", "title_now", "subject_now"]
A = "2005_03_01 Tham A/General view/a.jpg"
B = "2005_03_01 Tham A/General view/b.jpg"
C = "2005_03_02 Tham C/People/c.jpg"


@unittest.skipUnless(shutil.which("exiftool") and shutil.which("rclone"), "needs ExifTool and rclone")
class Apply(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.box, self.originals = self.root / "SitePhotos", self.root / "originals"
        self.names = self.root / "names.toml"
        self.names.write_text(f'"MMAP_A_2005" = "MMAP_A_2005"\n"SOULIYA" = "{LAO}"\n', encoding="utf-8")
        for path in (A, B, C):
            self.put(path)
        self.rows = [self.row(A, "MMAP_A_2005", "Tham A", "General view"),
                     self.row(B, LAO, "Tham A", "General view"),
                     self.row(C, "MMAP_A_2005", "Tham C", "People")]
        hook = am.before_upload
        self.addCleanup(setattr, am, "before_upload", hook)

    def put(self, path, **tags):
        for root in (self.box / "sites", self.originals):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(JPEG)
        if tags:
            self.tag(self.box / "sites" / path, **tags)
            shutil.copy2(self.box / "sites" / path, self.originals / path)

    def tag(self, path, **tags):
        subprocess.run(["exiftool", "-q", "-overwrite_original", "-P",
                        *[f"-{k.replace('_', ':')}={v}" for k, v in tags.items()], str(path)], check=True)

    def row(self, path, author="", title="", subject="", **now):
        return {**dict.fromkeys(COLUMNS, ""), "original_path": path, "author": author,
                "title": title, "subject": subject, **now}

    def apply(self, **options):
        review = self.root / "review.csv"
        with open(review, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(self.rows)
        results = am.apply(review, self.originals, str(self.box), self.names, self.root / "report.csv",
                           log=lambda line: None, **options)
        return {r["original_path"]: r for r in results}

    def tags(self, path, root=None):
        return am.read_tags(root or self.box / "sites", [path], image_hash=True)[path]

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes()
                for top in (self.box, self.originals) for p in top.rglob("*") if p.is_file()}

    def test_report_only_changes_nothing(self):
        before = self.snapshot()
        done = self.apply()
        self.assertEqual({r["status"] for r in done.values()}, {"would write"})
        self.assertEqual(done[A]["author"], "fill")
        self.assertEqual(self.snapshot(), before)

    def test_write_fills_blanks_and_keeps_the_picture(self):
        image = self.tags(A)["File:ImageDataHash"]
        stamp = (self.box / "sites" / A).stat().st_mtime
        done = self.apply(write=True)
        self.assertEqual({r["status"] for r in done.values()}, {"written"})
        tags = self.tags(A)
        for tag in ("IFD0:XPAuthor", "IFD0:Artist", "XMP-dc:Creator"):
            self.assertEqual(tags[tag], "MMAP_A_2005")
        self.assertEqual((tags["IFD0:XPTitle"], tags["XMP-dc:Title"], tags["IFD0:XPSubject"]),
                         ("Tham A", "Tham A", "General view"))
        self.assertEqual(tags["File:ImageDataHash"], image)
        self.assertAlmostEqual((self.box / "sites" / A).stat().st_mtime, stamp, delta=1)
        self.assertEqual(am.current(self.tags(B), "author"), am.squash(LAO))
        replaced = [p for p in (self.root / "SitePhotos-replaced").rglob("*.jpg")]
        self.assertEqual(len(replaced), 3)
        self.assertEqual((self.originals / A).read_bytes(), JPEG)     # the nightly run's job

    def test_values_already_there(self):
        self.put(A, IFD0_XPTitle="Old title", IFD0_XPSubject="Cave", IFD0_Artist="Joce")
        self.rows[0] = self.row(A, LAO, "Tham A", "General view", author_now="Joce",
                                title_now="Something else")
        done = self.apply(write=True)
        # typed over what the review saw; filled since the review; the same
        self.assertEqual((done[A]["author"], done[A]["title"], done[A]["subject"]),
                         ("replace", "kept", "kept"))
        tags = self.tags(A)
        self.assertEqual(am.current(tags, "author"), am.squash(LAO))
        self.assertEqual((tags["IFD0:XPTitle"], tags["IFD0:XPSubject"]), ("Old title", "Cave"))

    def test_a_changed_folder_and_a_skipped_one_are_left_alone(self):
        self.tag(self.box / "sites" / B, IFD0_XPTitle="being edited")
        before = (self.box / "sites" / A).read_bytes()
        done = self.apply(write=True, skip=["2005_03_02 Tham C"])
        self.assertEqual(done[A]["status"], "skipped: folder changed since the last nightly run")
        self.assertEqual(done[C]["status"], "skipped: --skip")
        self.assertEqual((self.box / "sites" / A).read_bytes(), before)

    def test_an_edit_during_the_run_stops_that_folder(self):
        def edit(folder):
            if folder == "2005_03_01 Tham A":
                self.tag(self.box / "sites" / B, IFD0_XPTitle="just now")
        am.before_upload = edit
        done = self.apply(write=True)
        self.assertEqual(done[A]["status"], "skipped: the folder changed during the run")
        self.assertEqual(done[B]["status"], "skipped: the folder changed during the run")
        self.assertEqual(done[C]["status"], "written")
        self.assertEqual(self.tags(B)["IFD0:XPTitle"], "just now")
        self.assertNotIn("IFD0:XPTitle", self.tags(A))

    def test_an_author_not_in_the_list_stops_the_run(self):
        self.rows[0]["author"] = "Somebody"
        with self.assertRaises(SystemExit):
            self.apply(write=True)


if __name__ == "__main__":
    unittest.main()
