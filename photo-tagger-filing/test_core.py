import tempfile
import unittest
from pathlib import Path

import core

AUTHORS = {"SOULIYA": "Souliya Bounxaythip : ສຸລິຍາ : สุลิยา", "NITIXAY": "Nitixay Khamphoumy: ນິຕີໄຊ",
           "KONGKEO": "Kongkeo Phannasy"}
SUBJECTS = ["General view", "Artifacts on site", "Action-process", "Miscellaneous", "Studio bag shot"]
SITES = [{"name": "Tham Khong 1", "lat": 20.5005, "lon": 102.5674},
         {"name": "Tham Khong 2", "lat": 20.5100, "lon": 102.5674}]


def photo(**values):
    meta = {}
    for field, value in values.items():
        meta.update({tag: value for tag in core.TAGS[field]})
    return {"meta": meta}


class Matching(unittest.TestCase):
    def test_author_agrees_with_any_form_of_the_same_name(self):
        for name in (AUTHORS["SOULIYA"], "Souliya  Bounxaythip", "SOULIYA"):
            self.assertTrue(core.author_agrees(name, "SOULIYA", AUTHORS["SOULIYA"]), name)

    def test_misspelled_author_is_chosen_but_does_not_agree(self):
        self.assertEqual(core.guess_author("Souliya Bpounxaythip", AUTHORS), "SOULIYA")
        self.assertFalse(core.author_agrees("Souliya Bpounxaythip", "SOULIYA", AUTHORS["SOULIYA"]))

    def test_unknown_author_is_not_guessed(self):
        self.assertEqual(core.guess_author("Chanty Manyphong", AUTHORS), "")

    def test_subject_spellings(self):
        for typed, listed in (("Action process", "Action-process"), ("Artifact", "Artifacts on site"),
                              ("Studio Bag shot", "Studio bag shot"), ("Spelethem", "Spelethem")):
            self.assertEqual(core.match_subject(typed, SUBJECTS), listed)

    def test_site_suggestion(self):
        self.assertEqual(core.suggest_site(SITES[:1], None)[0], "Tham Khong 1")
        self.assertEqual(core.suggest_site(SITES, (20.5101, 102.5674))[0], "Tham Khong 2")
        self.assertEqual(core.suggest_site(SITES, None)[0], "")
        self.assertEqual(core.suggest_site(SITES, (21.0, 102.0))[0], "")

    def test_dates(self):
        self.assertEqual(core.parse_date("2026/12/3"), "2026-12-03")
        self.assertEqual(core.parse_date("2026:12:03 10:00:00"), "2026-12-03")
        self.assertEqual(core.parse_date("4/6/2005 2:26:52 AM"), "2005-04-06")
        self.assertIsNone(core.parse_date("2026-13-01"))


class Writing(unittest.TestCase):
    def test_empty_values_never_erase(self):
        self.assertEqual(core.changes(photo(author="A", title="B"), "", "", "", ""), {})

    def test_new_title_replaces_the_description_too(self):
        old = photo(title="Ban Chom Ngua")
        written = core.changes(old, "", "That Bosot", "", "")
        self.assertEqual(written["XMP-dc:Description"], "That Bosot")

    def test_subject_is_also_a_keyword_and_others_are_kept(self):
        old = photo(subject="Feature")
        old["meta"][core.KEYWORDS] = ["cave", "Feature"]
        written = core.changes(old, "", "", "People", "")
        self.assertEqual(written[core.KEYWORDS], ["cave", "People"])
        old = photo(subject="Feature")
        self.assertEqual(core.changes(old, "", "", "Feature", ""), {core.KEYWORDS: ["Feature"]})
        old["meta"][core.KEYWORDS] = "Feature"
        self.assertEqual(core.changes(old, "", "", "Feature", ""), {})

    def test_changed_date_keeps_the_time(self):
        written = core.changes(photo(date="2026:12:03 09:04:01"), "", "", "", "2026-12-04")
        self.assertEqual(written, {"ExifIFD:DateTimeOriginal": "2026:12:04 09:04:01"})
        self.assertEqual(core.changes(photo(date="2026:12:03 09:04:01"), "", "", "", "2026-12-03"), {})

    def test_site_list_import(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "s.csv"
            path.write_text("Site_Name,Site_Date,Point_Y,Point_X,Load_Status\n"
                            "Tham Din,2026/12/03,19.87,102.07,\nBad,2026/12/03,0,0,invalid\n")
            self.assertEqual(core.parse_sites_csv(path),
                             {"2026-12-03": [{"name": "Tham Din", "lat": 19.87, "lon": 102.07}]})


class Filing(unittest.TestCase):
    SITES = {"2026-12-03": [{"name": "Tham Din", "lat": None, "lon": None}]}

    def where(self, author="A", title="Tham Din", subject="People", day="2026-12-03"):
        folder, problems = core.classify(author, title, subject, day, self.SITES, ["People"])
        return folder.as_posix(), problems

    def test_complete_photo_gets_site_and_subject_folders(self):
        self.assertEqual(self.where(), ("2026_12_03 Tham Din/People", []))

    def test_missing_or_unknown_goes_to_unclassified(self):
        for change in ({"author": ""}, {"title": ""}, {"title": "Elsewhere"}, {"subject": ""},
                       {"subject": "Cat"}, {"day": ""}):
            self.assertEqual(self.where(**change)[0], "Unclassified", change)

    def test_copied_first_then_moved_when_classified(self):
        with tempfile.TemporaryDirectory() as folder:
            top = Path(folder).resolve()
            source, out = top / "card" / "a.jpg", top / "out"
            source.parent.mkdir()
            source.write_bytes(b"picture")
            first, done = core.place(source, out, "Unclassified", {})
            self.assertEqual((done, source.exists()), ("copied", True))
            self.assertEqual(core.place(source, out, "Unclassified", {}), (first, "copied"))
            self.assertEqual(len(list(first.parent.iterdir())), 1)
            second, done = core.place(first, out, "2026_12_03 Tham Din/People", {})
            self.assertEqual((done, first.parent.exists(), second.read_bytes()),
                             ("moved", False, b"picture"))
            self.assertEqual(core.place(second, out, "2026_12_03 Tham Din/People", {})[1],
                             "unchanged")

    def test_another_photo_of_the_same_name_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            top = Path(folder).resolve()
            for name, content in (("one", b"1"), ("two", b"2")):
                (top / name).mkdir()
                (top / name / "a.jpg").write_bytes(content)
                core.place(top / name / "a.jpg", top / "out", "Unclassified", {})
            kept = sorted(p.name for p in (top / "out" / "Unclassified").iterdir())
            self.assertEqual(kept, ["a.jpg", "a_2.jpg"])

    def test_same_name_anywhere_in_the_destination_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            top = Path(folder).resolve()
            new, old = top / "card" / "a.JPG", top / "out" / "2020_01_01 X" / "People" / "a.jpg"
            for path in (new, old):
                path.parent.mkdir(parents=True)
                path.write_bytes(b"x")
            self.assertEqual(core.already_there([new], top / "out"),
                             {new: ["2020_01_01 X/People"]})
            self.assertEqual(core.already_there([old], top / "out"), {})

    def test_incomplete_photo_stays_in_its_site_folder(self):
        root = Path("/x/out").resolve()
        for folder in ("2017_01_04 Ban Sop Van/Artifacts", "2026-01-02 Suan/1. General view",
                       "2005_03_18 X/Old-Artifacts/In situ"):
            self.assertEqual(core.stays_in(root / folder / "a.jpg", root), Path(folder), folder)
        for elsewhere in (root / "a.jpg", root / "Sengphone/2026-02-06/a.jpg",
                          root / "Unclassified/a.jpg", Path("/x/card/2017_01_04 Y/a.jpg").resolve()):
            self.assertIsNone(core.stays_in(elsewhere, root), elsewhere)

    def test_choosing_a_folder_inside_the_destination(self):
        root = Path("/x/out").resolve()
        for inside in ("", "Unclassified", "2026_12_03 Tham Din", "2026_12_03 Tham Din/People"):
            self.assertEqual(core.output_root(root / inside), root, inside)


if __name__ == "__main__":
    unittest.main()
