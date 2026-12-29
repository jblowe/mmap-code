"""Parser tests on invented text (no project data: this repository is public)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parse  # noqa: E402
from database import find_person  # noqa: E402
import tomllib  # noqa: E402
import translate  # noqa: E402
from import_stories import find_village, refuse, story_key  # noqa: E402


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

    def test_village_file_is_not_matched_by_a_mention(self):
        cfg = {"village": [{"name": "Ban A", "lo": ["ກກ"]}]}
        parsed = {"lo": {"informants": []}, "header": "ຍ້າຍມາແຕ່ບ້ານກກ"}
        self.assertIsNone(find_village("ບ້ານຂຂ", parsed, cfg, {}))

    def test_only_missing_english_is_wanted(self):
        parsed = {"lo": {"history_settlement": "a", "surveyed_sites": "b", "title": "t"},
                  "en": {"history_settlement": "done"}}
        self.assertEqual(translate.sources(parsed), {"surveyed": "b"})

    def test_text_in_a_removed_section_refuses_the_document(self):
        def parsed(lo, en):
            return {"lo": parse._numbered(parse.split_sections(lo, "lo")[1], "lo"),
                    "en": parse._numbered(parse.split_sections(en, "en")[1], "en")}
        heading = "4. ການຄົ້ນພົບວັດຖຸບູຮານຂອງເຈົ້າຂອງພື້ນທີ່ ລວມທັງພາບຖ່າຍ."
        observed = "5. Observations of owners (such as finds, including name of village)."
        empty = parsed([heading, "- ."], [observed])
        self.assertEqual(parse.removed_sections(empty), [])
        full = parsed([heading, "ຂໍ້ຄວາມ"], [observed + " A hill."])
        self.assertEqual(parse.removed_sections(full),
                         [("Lao", "Chance finds"), ("English", "Observations")])
        found = {"a": (Path("a.docx"), empty), "b": (Path("b.docx"), full)}
        self.assertEqual(len(refuse(found)), 1)
        self.assertEqual(list(found), ["a"])

    def test_adding_fields_keeps_what_is_there(self):
        text = '# note\n["x"]\nhistory = "mine"\nchecked = true\n\n["y"]\nchecked = true\n'
        out = translate.add_fields(text, "x", {"sites": 'a "b"\nc'})
        data = tomllib.loads(out)
        self.assertEqual(data["x"], {"history": "mine", "sites": 'a "b"\nc'})
        self.assertTrue(data["y"]["checked"])
        self.assertIn("# note", out)
        self.assertEqual(tomllib.loads(translate.add_fields(text, "z", {"sites": "s"}))["z"], {"sites": "s"})

    def test_dates(self):
        for text in ("04 Jan 2026", "January 4, 2026", "04 ມັງກອນ 2026"):
            self.assertEqual(parse.parse_date(text), date(2026, 1, 4), text)

    def test_story_key(self):
        for name in ("A Site-bilingle.docx", "A Site- bilingle_jw.docx", "A Site bilngle.docx", "A Site _edit.docx"):
            self.assertEqual(story_key(Path(name)), "A Site")


class PeopleTests(unittest.TestCase):
    KNOWN = [{"Participant_ID": 1, "Name_En": "Test Person", "Name_Lo": None, "villages": {7}},
             {"Participant_ID": 2, "Name_En": "Single", "Name_Lo": None, "villages": {7}},
             {"Participant_ID": 3, "Name_En": None, "Name_Lo": "ທົດສອບ", "villages": set()}]

    def test_reuses_someone_already_loaded(self):
        self.assertEqual(find_person(self.KNOWN, {"name_en": "test  person"}, {9}), 1)
        self.assertEqual(find_person(self.KNOWN, {"name_lo": "ທົດສອບ"}, {9}), 3)

    def test_one_word_name_needs_the_same_village(self):
        self.assertEqual(find_person(self.KNOWN, {"name_en": "Single"}, {7}), 2)
        self.assertIsNone(find_person(self.KNOWN, {"name_en": "Single"}, {9}))


if __name__ == "__main__":
    unittest.main()
