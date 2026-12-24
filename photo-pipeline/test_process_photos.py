"""python3 -m unittest, from this folder. Needs no database or photos."""
import unittest
from datetime import datetime
from pathlib import Path

import process_photos as pp

SITES = pp.index_sites([
    ("Tham Khong 1", "2026/12/12", 19.80, 102.10, "DCIM/siteform_20261212125435514.jpg", "Ban Huay Hang"),
    ("Tham Khong 2", "2026/12/12", 19.90, 102.20, "DCIM/siteform_20261212160000000.jpg", "Ban Huay Hang"),
    ("Tham Din ", "2026/12/03", 19.87, 102.07, None, "Ban Chom Ngua"),
])
NAMES = {"SOULIYA": "Souliya Bounxaythip"}


def plan(meta, path="Souliya/IMG_20261212_160500_1.jpg"):
    return pp.plan_photo(Path(path), {"meta": meta}, NAMES, SITES)


class Matching(unittest.TestCase):
    def test_typo_matches_but_numbered_sites_stay_apart(self):
        self.assertEqual(pp.match_name("Yham Din", SITES["2026-12-03"]), "Tham Din")
        self.assertIsNone(pp.match_name("Tham Khong", SITES["2026-12-12"]))

    def test_gps_before_time(self):
        day = SITES["2026-12-12"]
        when = datetime(2026, 12, 12, 16, 5)
        self.assertEqual(pp.find_site(day, when, (19.8001, 102.10))[0], "Tham Khong 1")
        name, how = pp.find_site(day, when, None)
        self.assertEqual(name, "Tham Khong 2")
        self.assertTrue(how.startswith("CHECK"))

    def test_subject_folders(self):
        for typed, folder in [("Alrtifact on site", "Artifacts on site"),
                              ("Artifact", "Artifacts on site"),
                              ("Actio-process", "Action-process"),
                              ("Miscellaneouse", "Miscellaneous"),
                              ("feature", "Feature"), ("Lab view", "Lab views")]:
            self.assertEqual(pp.subject_folder(typed), folder)


class TitleNotInDatabase(unittest.TestCase):
    DAY = pp.index_sites([
        ("Tham Pha Sua", "2026/12/09", 20.636, 102.646, None, "Ban Huay Hoi"),
        ("Ban Huay Hoi", "2026/12/09", 20.640, 102.657, None, "Ban Huay Hoi"),
        ("Ban Huay Hang", "2026/12/09", 20.700, 102.700, None, "Ban Sop Van"),
    ])["2026-12-09"]

    def resolve(self, title, here=None, day=None):
        day = self.DAY if day is None else day
        found = pp.resolve_title(title, day, datetime(2026, 12, 12, 12, 57), here)
        return found and found[0]

    def test_name_wins_over_gps(self):
        self.assertEqual(self.resolve("Tham Sua", (20.6415, 102.6563)), "Tham Pha Sua")

    def test_gps_picks_among_numbered_sites(self):
        day = SITES["2026-12-12"]
        self.assertEqual(self.resolve("Tham Khong", (19.9001, 102.20), day), "Tham Khong 2")
        self.assertEqual(self.resolve("Tham Khong", None, day), "Tham Khong 1")

    def test_village_name(self):
        self.assertEqual(self.resolve("Ban Sop Van"), "Ban Huay Hang")
        self.assertEqual(self.resolve("Ban Chom Ngua", None, SITES["2026-12-03"]), "Tham Din")

    def test_gps_then_spelling(self):
        self.assertEqual(self.resolve("Museum lab", (20.6401, 102.657)), "Ban Huay Hoi")
        self.assertEqual(self.resolve("Bam Hat Hang"), "Ban Huay Hang")
        self.assertIsNone(self.resolve("Museum lab", (20.65, 102.60)))
        self.assertIsNone(self.resolve("Nong Khiew"))


class Planning(unittest.TestCase):
    def test_existing_values_are_never_overwritten(self):
        meta = {"IFD0:Artist": "Someone", "IFD0:XPTitle": "Museum lab",
                "IFD0:XPSubject": "People", "ExifIFD:DateTimeOriginal": "2026:12:12 09:00:00"}
        result = plan(meta)
        self.assertEqual(result["write"], {
            "XMP-dc:Creator": "Someone", "IFD0:XPAuthor": "Someone",
            "XMP-dc:Title": "Museum lab", "IFD0:ImageDescription": "Museum lab"})
        self.assertEqual(result["folder"], Path("2026_12_12 Museum lab/People"))

    def test_blank_fields_are_filled(self):
        result = plan({})
        self.assertEqual(result["write"]["IFD0:Artist"], "Souliya Bounxaythip")
        self.assertEqual(result["write"]["IFD0:XPTitle"], "Tham Khong 2")
        self.assertEqual(result["write"]["ExifIFD:DateTimeOriginal"], "2026:12:12 16:05:00")
        self.assertEqual(result["folder"], Path("2026_12_12 Tham Khong 2/General view"))

    def test_no_date(self):
        self.assertIsNone(plan({}, "Souliya/IMG_5386.JPG"))


if __name__ == "__main__":
    unittest.main()
