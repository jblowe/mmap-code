"""
python3 -m unittest test_nightly_photos

The whole-run tests use real ExifTool and rclone, with folders standing in for
Box, and are skipped where either is not installed.
"""
import base64
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import nightly_photos as np

SITES = {"Tham Din": "2026-12-03", "Tham Din 2": "2026-12-03", "No Date": ""}
AUTHORS = {"JOYCE": "Joyce White : ຈອຍສ໌ ໄວທ໌"}


def photo(picture="p1", author="Joyce White", title="Tham Din", subject="Feature", date="2026-12-03"):
    return {"picture": picture, "tags": {}, "meta":
            {"author": author, "title": title, "subject": subject, "date": date}}


class Rules(unittest.TestCase):
    def test_complete_photo_has_no_problems(self):
        self.assertEqual(np.problems(photo(), SITES), [])

    def test_each_requirement(self):
        for change, why in ((dict(author=""), "no author"), (dict(title=""), "no title"),
                            (dict(title="Elsewhere"), "title names no site"),
                            (dict(subject=""), "no subject"),
                            (dict(subject="Misc"), "subject not in the list"),
                            (dict(date=""), "no date"),
                            (dict(title="No Date"), "site has no Site_Date")):
            self.assertEqual(np.problems(photo(**change), SITES), [why], change)

    def test_known_authors(self):
        for name in ("Joyce White", "JOYCE", AUTHORS["JOYCE"]):
            self.assertTrue(np.author_known(name, AUTHORS), name)
        self.assertFalse(np.author_known("J. White", AUTHORS))

    def test_description_is_a_title_only_when_it_names_a_site(self):
        self.assertEqual(np.metadata({"IFD0:ImageDescription": "OLYMPUS DIGITAL CAMERA"}, SITES)["title"], "")
        self.assertEqual(np.metadata({"IFD0:ImageDescription": "Tham Din"}, SITES)["title"], "Tham Din")


    def test_names_must_match_in_case(self):
        self.assertEqual(np.problems(photo(subject="feature"), SITES), ["subject not in the list"])
        self.assertEqual(np.problems(photo(title="tham din"), SITES), ["title names no site"])
        self.assertFalse(np.author_known("joyce white", AUTHORS))

    def test_photos_need_not_be_dated_at_the_visit(self):
        for date in ("2027-02-05", ""):
            self.assertEqual(np.problems(photo(subject="Studio bag shot", date=date), SITES), [])
        self.assertEqual(np.problems(photo(date="2027-02-05"), SITES), [])


class Inventory(unittest.TestCase):
    def test_overview_comes_before_the_findings(self):
        import validate_database as vd
        sites = [{"no": 1, "name": "Tham Din", "short": "TD", "village": "Ban A", "date": "2026-12-03"}]
        records = {"users": {"2026/Joyce/a.jpg": photo()},
                   "originals": {"2026_12_03 Tham Din/Feature/a.jpg": photo(),
                                 "2026_12_03 Tham Din/Feature/b.jpg": photo(author="Nobody", subject="")}}
        derivatives = {"2026_12_03 Tham Din/Feature/a.jpg": 10}
        with tempfile.TemporaryDirectory() as folder:
            overview = vd.inventory(Path(folder), sites, [(1, "Ban A"), (2, "Ban B")],
                                    {"tblLaoBags": [("Tham Din", 3), ("Elsewhere", 1)]},
                                    records, derivatives, AUTHORS)
        report = vd.markdown(["Report"], [vd.Section(1, "Findings")], overview)
        self.assertLess(report.index("## What matched"), report.index("## DISCREPANCIES NOTED IN DATABASE AND IN PHOTOS"))
        for row in ("| originals/ photos whose author is in the list | 1 | 2 | 50% |",
                    "| tblLaoBags: Site_Name is in tblSite | 3 | 4 | 75% |",
                    "| Villages with a site | 1 | 2 | 50% |",
                    "| originals/ images with a derivative | 1 | 2 | 50% |",
                    "| Nobody | 0 | 1 | no |",
                    "| Feature | 1 | 1 | 1 | yes |",
                    "| Tham Din | 1 | 2 | 1 |"):
            self.assertIn(row, report)
        self.assertIn("WHAT MATCHED", vd.plain_text(["Report"], [], overview))
        self.assertNotIn("site visit", report)
        authors = report[report.index("### Authors"):report.index("### Subjects")]
        self.assertLess(authors.index("| Joyce White |"), authors.index("| Nobody |"))
        unused = vd.inventory(Path("."), sites, [], {}, records, derivatives,
                              dict(AUTHORS, PONG="Pong"))[2]
        self.assertIn(["Pong", "0", "0", "yes"], unused.blocks[0][3])

    def test_folders_must_agree_exactly(self):
        import validate_database as vd
        sites = [{"no": 1, "name": "Tham Din", "short": "TD", "village": "A", "date": "2026-12-03"}]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in ("2026_12_03 Tham Din/Feature", "2026_12_04 Tham Din/feature",
                         "2026_12_03 tham  din/Feature/extra", "extra_maps"):
                (root / path).mkdir(parents=True)
            (root / "2026_12_03 Tham Din" / "loose.jpg").write_text("x")
            section = vd.check_agreement(sites, root)
        counts = [n for _, n in section.counts]
        self.assertEqual(counts, [3, 1, 1, 1, 0, 0])

    def test_totals_are_shown_but_not_counted(self):
        import validate_database as vd
        s = vd.Section(1, "Users")
        s.table("By user", ["User", "Files"], [["JB", 14]], ["Total", 14])
        for text in (vd.markdown(["R"], [s]), vd.plain_text(["R"], [s])):
            self.assertIn("By user (1)", text)
            self.assertIn("Total", text)

    def test_text_report_fits_a4(self):
        import validate_database as vd
        s = vd.Section(1, "A long section title " * 6)
        s.table("Table", ["Photo", "Author", "Photos"],
                [["users/" + "Folder_name/" * 12 + "a.jpg",
                  "Souliya Bounxaythip : ສຸລິຍາ ບຸນໄຊທິບ : สุลิยา บุนไซทิบ " * 2, "1,234"]])
        s.names("Names", ["Tham Din"] * 40)
        text = vd.plain_text(["Report", "Photo folders: /" + "x" * 120], [s])
        self.assertLessEqual(max(map(vd.width, text.splitlines())), vd.WIDTH)
        self.assertIn("1,234", text)

    def test_many_columns_keep_names_whole(self):
        import validate_database as vd
        headers = ["User", "Files", "Photos", "Author", "Title", "Subject", "Date",
                   "Tagged", "Not tagged", "Complete"]
        lines = list(vd.text_table(headers, [["Sengphone", "239", "239", "238", "238", "196",
                                              "239", "238", "1", "116"]]))
        self.assertLessEqual(max(map(vd.width, lines)), vd.WIDTH)
        self.assertTrue(any("Sengphone" in line for line in lines))


class UserFolders(unittest.TestCase):
    def test_the_level_above_the_user_is_ignored(self):
        users = {"2025-2026 photos downloads/Joyce/d/a.jpg": photo(),
                 "2026-2027 photos downloads/Joyce/b.jpg": photo("p2"),
                 "2026-2027 photos downloads/JB/c.jpg": photo("p3"),
                 "2026-2027 photos downloads/stray.jpg": photo("p4")}
        section = np.report_users(users, {p: ["to copy"] for p in users})
        rows = section.blocks[0][3]
        self.assertEqual([(r[0], r[1]) for r in rows],
                         [("(not in a user's folder)", "1"), ("JB", "1"), ("Joyce", "2")])


class Plan(unittest.TestCase):
    def test_studio_shot_goes_in_the_folder_of_the_visit(self):
        users = {"Joyce/a.jpg": photo(subject="Studio bag shot", date="2027-02-05")}
        actions = np.plan(users, {}, SITES, {})[0]
        self.assertEqual(actions[0]["dest"], "2026_12_03 Tham Din/Studio bag shot/a.jpg")

    def test_first_run_leaves_the_existing_sorting(self):
        users = {"Joyce/a.jpg": photo(), "Joyce/b.jpg": photo("p2"), "Joyce/c.jpg": photo("p3", subject="Cave")}
        originals = {"2026_12_03 Tham Din/People/a.jpg": photo(subject="People"),
                     "2026_12_03 Tham Din/People/c.jpg": photo("p3", subject="")}
        state = np.baseline(users, originals, SITES)
        self.assertEqual(sorted(state), ["p1", "p3"])
        actions, _, _, changed = np.plan(users, originals, SITES, state)
        self.assertEqual(([a["source"] for a in actions], changed), (["Joyce/b.jpg"], []))
        # and a later change by the owner still counts
        users["Joyce/c.jpg"] = photo("p3")
        later = np.plan(users, originals, SITES, state)[0]
        self.assertIn("2026_12_03 Tham Din/People/c.jpg", [p for a in later for p in a["aside"]])

    def test_new_photo_goes_to_a_new_site_folder(self):
        actions, status, _, _ = np.plan({"Joyce/d/a.jpg": photo()}, {}, SITES, {})
        self.assertEqual(actions[0]["dest"], "2026_12_03 Tham Din/Feature/a.jpg")
        self.assertEqual(status["Joyce/d/a.jpg"], ["to copy"])

    def test_existing_folders_are_used(self):
        originals = {"2026-12-03 Tham Din/feature/x.jpg": photo("other")}
        actions = np.plan({"Joyce/a.jpg": photo()}, originals, SITES, {})[0]
        self.assertEqual(actions[0]["dest"], "2026-12-03 Tham Din/feature/a.jpg")

    def test_other_copies_are_set_aside(self):
        originals = {"2026_12_03 Tham Din/People/a.jpg": photo(subject="People")}
        action = np.plan({"Joyce/a.jpg": photo()}, originals, SITES, {})[0][0]
        self.assertEqual(action["aside"], ["2026_12_03 Tham Din/People/a.jpg"])
        self.assertTrue(action["upload"])

    def test_copy_already_in_place_is_kept(self):
        originals = {"2026_12_03 Tham Din/Feature/z.jpg": photo()}
        action = np.plan({"Joyce/a.jpg": photo()}, originals, SITES, {})[0][0]
        self.assertEqual((action["upload"], action["aside"], action["dest"]),
                         (False, [], "2026_12_03 Tham Din/Feature/z.jpg"))

    def test_another_picture_of_the_same_name_is_not_overwritten(self):
        originals = {"2026_12_03 Tham Din/Feature/A.JPG": photo("other")}
        action = np.plan({"Joyce/a.jpg": photo()}, originals, SITES, {})[0][0]
        self.assertEqual(action["dest"], "2026_12_03 Tham Din/Feature/a_2.jpg")

    def test_two_pictures_of_the_same_name_on_one_night(self):
        users = {"Joyce/a.jpg": photo("p1"), "JB/a.jpg": photo("p2")}
        dests = sorted(a["dest"] for a in np.plan(users, {}, SITES, {})[0])
        self.assertEqual(dests, ["2026_12_03 Tham Din/Feature/a.jpg",
                                 "2026_12_03 Tham Din/Feature/a_2.jpg"])

    def test_different_metadata_from_two_users_copies_neither(self):
        users = {"Joyce/a.jpg": photo(), "JB/a.jpg": photo(subject="People")}
        actions, _, conflicts, _ = np.plan(users, {}, SITES, {})
        self.assertEqual((actions, len(conflicts)), ([], 1))

    def test_hand_correction_in_sites_is_left_and_reported(self):
        state = {"p1": {"meta": photo()["meta"], "dest": "2026_12_03 Tham Din/Feature/a.jpg"}}
        originals = {"2026_12_03 Tham Din/People/a.jpg": photo(subject="People")}
        actions, _, _, changed = np.plan({"Joyce/a.jpg": photo()}, originals, SITES, state)
        self.assertEqual(actions, [])
        self.assertEqual(changed[0][2], "now at 2026_12_03 Tham Din/People/a.jpg")

    def test_owner_changing_the_metadata_copies_again(self):
        state = {"p1": {"meta": photo()["meta"], "dest": "2026_12_03 Tham Din/Feature/a.jpg"}}
        originals = {"2026_12_03 Tham Din/Feature/a.jpg": photo()}
        action = np.plan({"Joyce/a.jpg": photo(subject="People")}, originals, SITES, state)[0][0]
        self.assertEqual(action["dest"], "2026_12_03 Tham Din/People/a.jpg")
        self.assertEqual(action["aside"], ["2026_12_03 Tham Din/Feature/a.jpg"])


# a 1x1 JPEG
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJ"
    "DRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=")


@unittest.skipUnless(shutil.which("exiftool") and shutil.which("rclone"), "needs ExifTool and rclone")
class WholeRun(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.box, self.photos = self.root / "SitePhotos", self.root / "server"
        self.user = self.box / "users" / "Joyce" / "2026-12-03" / "a.jpg"
        self.user.parent.mkdir(parents=True)
        (self.box / "sites").mkdir()
        (self.photos / "originals").mkdir(parents=True)
        self.user.write_bytes(JPEG)

    def tag(self, title):
        subprocess.run(["exiftool", "-q", "-overwrite_original", "-P", "-IFD0:Artist=Joyce White",
                        f"-IFD0:XPTitle={title}", "-IFD0:XPSubject=Feature",
                        "-ExifIFD:DateTimeOriginal=2026:12:03 09:00:00", str(self.user)], check=True)

    def run_it(self, **options):
        failed = np.run(self.photos, str(self.box), self.root / "reports", SITES, AUTHORS,
                        log=lambda line: None, **options)
        self.assertEqual(failed, 0)

    def files(self, top):
        return sorted(p.relative_to(top).as_posix() for p in top.rglob("*") if p.is_file())

    def report(self, suffix):
        return f"site_photo_activity_{datetime.now():%Y-%m-%d}.{suffix}"

    def test_copy_then_correct(self):
        self.tag("Tham Din")
        first = "2026_12_03 Tham Din/Feature/a.jpg"
        self.run_it(dry_run=True)
        self.assertEqual(self.files(self.box / "sites"), [])

        team = self.root / "team folder"
        self.run_it(reports_to=str(team))
        self.assertEqual(self.files(team), [self.report("md"), self.report("txt")])
        self.assertEqual(self.files(self.box / "sites"), [first])
        self.assertEqual(self.files(self.photos / "originals"), [first])

        # the same length, and -P keeps the modified date: only the content differs
        self.tag("Tham Din 2")
        self.run_it()
        second = "2026_12_03 Tham Din 2/Feature/a.jpg"
        self.assertEqual(self.files(self.box / "sites"), [second])
        self.assertEqual(self.files(self.photos / "originals"), [second])
        replaced = self.files(self.root / "SitePhotos-replaced")
        self.assertEqual([p.split("/", 1)[1] for p in replaced], [first])
        self.assertIn("Copied", (self.root / "reports" / self.report("md")).read_text())

    def test_untagged_photo_is_only_reported(self):
        self.run_it()
        self.assertEqual(self.files(self.box / "sites"), [])
        self.assertIn("no author", (self.root / "reports" / self.report("txt")).read_text())


if __name__ == "__main__":
    unittest.main()
