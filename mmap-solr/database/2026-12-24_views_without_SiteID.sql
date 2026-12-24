-- Reinstalls the four views on "tblSite" without SiteID, which is retired.
-- The column itself stays; once this has run, nothing in the database depends on it.
--   psql -v ON_ERROR_STOP=1 -d "$CONNECT_STRING" -f database/2026-12-24_views_without_SiteID.sql
-- All or nothing: if anything else depends on a view, DROP fails and nothing changes.
-- Dropping a view also drops any GRANTs on it; check with \dp before running.

BEGIN;

DROP VIEW IF EXISTS sites_for_report, "Sites_view", mmap_geom, site_short;

\ir ../pipeline/sites_for_report_view.sql

CREATE VIEW "Sites_view" AS
 SELECT "Record_No", "Site_Name", "Point_X", "Point_Y", "UTM_X", "UTM_Y"
   FROM "tblSite";

-- id was SiteID in these two
CREATE VIEW mmap_geom AS
 SELECT "Record_No" AS id,
        "Site_Name" AS name,
        "Point_Y" AS latitude,
        "Point_X" AS longitude,
        ST_SetSRID(ST_MakePoint("Point_X"::double precision, "Point_Y"::double precision), 4326) AS geom
   FROM "tblSite";

CREATE VIEW site_short AS
 SELECT "Record_No" AS id,
        "Site_Name" AS name,
        "Point_Y" AS latitude,
        "Point_X" AS longitude
   FROM "tblSite";

COMMIT;
