"""Parser tests on invented text (no project data: this repository is public)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parse  # noqa: E402
from import_stories import story_key  # noqa: E402


class ParseTests(unittest.TestCase):
    def test_heading_with_answer_on_same_line(self):
        line = "5. Observations of owners (such as finds, including name of village). A hill."
        self.assertEqual(parse._heading(line, "en"), ("observations", "A hill."))

    def test_lao_heading(self):
        line = "4. ການຄົ້ນພົບວັດຖຸບູຮານຂອງເຈົ້າຂອງພື້ນທີ່ ລວມທັງພາບຖ່າຍ."
        self.assertEqual(parse._heading(line, "lo"), ("chance_finds", ""))

    def test_informant(self):
        p = parse.parse_informant(
            "1. Names, ages: ignored", "en")
        self.assertIsNone(p["age"])
        p = parse.parse_informant(
            "Mr. Test Person. Age: 40 years old, Farmer. Ethnicity: Example. Also a remark.", "en")
        self.assertEqual((p["name"], p["age"], p["occupation"], p["ethnicity"], p["remark"]),
                         ("Test Person", 40, "Farmer", "Example", "Also a remark."))

    def test_informant_without_age(self):
        for line in ("ທ່ານ ທົດສອບ, ອາຍຸ ... ປີ, ນາຍບ້ານ, ຊົນເຜົ່າ: ລາວ",
                     "1. ທ່ານ ທົດສອບ, ນາຍບ້ານ, ຊົນເຜົ່າ: ລາວ"):
            p = parse.parse_informant(line, "lo")
            self.assertEqual((p["name"], p["age"], p["occupation"], p["ethnicity"]),
                             ("ທົດສອບ", None, "ນາຍບ້ານ", "ລາວ"), line)

    def test_village_form_headings(self):
        _, sec = parse.split_sections(
            ["3. ແຫຼ່ງບູຮານວິທະຍາ", "a", "4. ແຫຼ່ງບູຮານວິທະຍາທີ່ໄດ້ທໍາການສໍາຫຼວດ", "b",
             "5.\u200b ຫຼັກຖານທາງບູຮານວິທະຍາ", "c"], "lo")
        self.assertEqual(sec, {"archaeological_sites": ["a"], "surveyed_sites": ["b"],
                               "archaeological_evidence": ["c"]})

    def test_dates(self):
        for text in ("04 Jan 2026", "January 4, 2026", "04 ມັງກອນ 2026"):
            self.assertEqual(parse.parse_date(text), date(2026, 1, 4), text)

    def test_story_key(self):
        for name in ("A Site-bilingle.docx", "A Site- bilingle_jw.docx", "A Site bilngle.docx", "A Site _edit.docx"):
            self.assertEqual(story_key(Path(name)), "A Site")


if __name__ == "__main__":
    unittest.main()
