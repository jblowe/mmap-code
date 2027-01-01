-- Site names are unique as typed (what you see is what you get): no ignoring of
-- case, spaces or punctuation. Replaces the index of 2026-12-27, keeping its
-- name, which tblsite-editor knows.
--   psql -d mmap -f database/2027-01-01_plain_unique_site_name.sql
BEGIN;
DROP INDEX IF EXISTS "tblSite_name_unique";
CREATE UNIQUE INDEX "tblSite_name_unique" ON "tblSite" ("Site_Name") WHERE "Site_Name" <> '';
COMMIT;
