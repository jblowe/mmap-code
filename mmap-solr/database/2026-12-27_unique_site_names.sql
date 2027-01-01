-- No two sites may share a name or a short ID.
--   psql -d mmap -f database/2026-12-27_unique_site_names.sql
-- Names are compared ignoring case, spaces and punctuation ("Sa Nam" = "SaNam");
-- short IDs ignoring case ("TPKN" = "TPKn"). Blank ones are not compared.
-- It fails, changing nothing, while there are duplicates: rename those first
-- (pipeline/validate_database.py lists them). The tablet loader and
-- tblsite-editor know these two index names.
BEGIN;
CREATE UNIQUE INDEX IF NOT EXISTS "tblSite_name_unique"
    ON "tblSite" ((lower(regexp_replace("Site_Name", '[^[:alnum:]]', '', 'g'))))
    WHERE regexp_replace("Site_Name", '[^[:alnum:]]', '', 'g') <> '';
CREATE UNIQUE INDEX IF NOT EXISTS "tblSite_short_unique"
    ON "tblSite" ((lower(trim("Site_Short"))))
    WHERE trim("Site_Short") <> '';
COMMIT;
