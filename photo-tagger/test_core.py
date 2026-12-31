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

    def test_a_camera_is_only_matched_exactly(self):
        cameras = {"MMAP_F_2010": "MMAP_F_2010"}
        self.assertEqual(core.guess_author("MMAP_F_2010", cameras), "MMAP_F_2010")
        self.assertEqual(core.guess_author("MMAP_G_2010", cameras), "")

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

    def test_descriptions_are_never_written(self):
        old = photo(title="Ban Chom Ngua")
        written = core.changes(old, "", "That Bosot", "", "")
        self.assertEqual(set(written), {"IFD0:XPTitle", "XMP-dc:Title"})
        written = core.changes(old, "A", "That Bosot", "People", "2026-12-04", "c")
        self.assertFalse(set(written) & set(core.DESCRIPTIONS))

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

    def test_comment_keeps_line_breaks_and_is_written_only_when_edited(self):
        written = core.changes(photo(), "", "", "", "", "one\r\ntwo\n")
        self.assertEqual(written, {t: "one\ntwo" for t in core.TAGS["comment"]})
        old = {"meta": {"ExifIFD:UserComment": "one\r\ntwo"}}
        self.assertEqual(core.changes(old, "", "", "", "", "one\ntwo"), {})
        self.assertEqual(core.changes(old, "", "", "", "", ""), {})
        self.assertEqual(core.argument("A", "<x&y>\nz"), "-A=&lt;x&amp;y&gt;&#xa;z")

    def test_rating_is_written_only_when_changed(self):
        written = core.changes(photo(), "", "", "", "", "", 3)
        self.assertEqual(written, {"XMP-xmp:Rating": "3", "IFD0:Rating": "3",
                                   "IFD0:RatingPercent": "50"})
        self.assertEqual(core.changed_fields(written), {"rating"})
        only_xmp = {"meta": {"XMP-xmp:Rating": 3}}
        for unchanged in (None, 3):
            self.assertEqual(core.changes(only_xmp, "", "", "", "", "", unchanged), {})
        self.assertEqual(core.changes(only_xmp, "", "", "", "", "", 0)["XMP-xmp:Rating"], "0")
        self.assertEqual(core.stars({"XMP-xmp:Rating": -1}), 0)

    def test_changed_fields(self):
        written = core.changes(photo(), "A", "", "People", "2026-12-04", "c")
        self.assertEqual(core.changed_fields(written), {"author", "subject", "date", "comment"})
        self.assertEqual(core.changed_fields({core.KEYWORDS: ["x"]}), {"subject"})

    def test_site_list_import(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "s.csv"
            path.write_text("Site_Name,Site_Date,Point_Y,Point_X,Load_Status\n"
                            "Tham Din,2026/12/03,19.87,102.07,\nBad,2026/12/03,0,0,invalid\n")
            self.assertEqual(core.parse_sites_csv(path),
                             {"2026-12-03": [{"name": "Tham Din", "lat": 19.87, "lon": 102.07}]})


if __name__ == "__main__":
    unittest.main()
