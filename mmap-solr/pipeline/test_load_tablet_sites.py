"""python3 -m pytest mmap-solr/pipeline/test_load_tablet_sites.py"""
from datetime import datetime

from load_tablet_sites import adds_nothing, make_unique, plain_name, siblings, taken

ROWS = [{"Site_Name": "Kiew Lom 2", "Site_Short": "KL", "Point_X": 102.1},
        {"Site_Name": "Kiew Lom 2 [20261227094500]", "Site_Short": "KL-2"}]
NOW = datetime(2026, 12, 27, 9, 45, 0)


def test_stamp_is_ignored_when_matching():
    assert plain_name("Kiew Lom 2 [20261227094500]") == plain_name("kiew  lom 2")
    assert not siblings("Kiew Lom 2", "Kiew Lom 2 [20261227094500]")
    assert siblings("Kiew Lom 1", "Kiew Lom 2 [20261227094500]")


def test_taken_names_and_short_ids_are_made_unique():
    out, notes = make_unique({"Site_Name": "KiewLom 2", "Site_Short": "kl"}, ROWS, NOW)
    assert out == {"Site_Name": "KiewLom 2 [20261227094501]", "Site_Short": "kl-3"} and len(notes) == 2
    assert make_unique({"Site_Name": "New place", "Site_Short": None}, ROWS, NOW) == (
        {"Site_Name": "New place", "Site_Short": None}, [])
    assert not taken("Site_Name", "Kiew Lom 2", ROWS[:1], but=ROWS[0])


def test_adds_nothing_disregards_spelling_of_the_name():
    assert adds_nothing({"Site_Name": "kiewlom 2", "Point_X": 102.1}, ROWS[0])
    assert not adds_nothing({"Site_Name": "Kiew Lom 2", "Point_X": 103}, ROWS[0])
