from generate_site_catalog import catalog_rows


def test_thai_sites_are_left_out():
    rows = [{"id": "1", "country_s": "Lao PDR"}, {"id": "2", "country_s": "Thailand"},
            {"id": "3", "country_s": ""}, {"id": "4"}]
    assert [r["id"] for r in catalog_rows(rows)] == ["1", "3", "4"]
