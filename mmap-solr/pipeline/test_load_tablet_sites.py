"""python3 -m pytest mmap-solr/pipeline/test_load_tablet_sites.py"""
from datetime import datetime

from load_tablet_sites import adds_nothing, find_village, make_unique, plain_name, siblings, taken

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


def test_look_alikes_are_taken():
    assert taken("Site_Name", "kiew-lom  2", ROWS) and taken("Site_Short", "kl 2", ROWS)
    assert not taken("Site_Name", "Kiew Lom 3", ROWS)


def test_adds_nothing_disregards_spelling_of_the_name():
    assert adds_nothing({"Site_Name": "kiewlom 2", "Point_X": 102.1}, ROWS[0])
    assert not adds_nothing({"Site_Name": "Kiew Lom 2", "Point_X": 103}, ROWS[0])


VILLAGES = [(1, "Ban Xienglek", None, "Luang Prabang"), (2, "Houaythong", "Paktha", "Bokeo"),
            (3, "Ban Houay Thong", "Luang Prabang", "Luang Prabang")]


def test_village_is_found_by_name_then_by_place():
    def found(name, **place):
        village = find_village(dict(place, Vill_Name=name), VILLAGES)
        return village and village[0]

    assert found("ban  xieng lek") == 1 and found("Xienglek") == 1
    assert found("Ban Houay Thong") == 3 and found("Houaythong") == 2      # an exact name wins
    assert found("houay thong") is None                                    # two villages
    assert found("houay thong", province="Bokeo") == 2
    assert found("Ban Nowhere") is None and found("") is None
