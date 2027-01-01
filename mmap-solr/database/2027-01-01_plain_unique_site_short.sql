-- Short IDs are unique as typed too. Tham Pha Kong - near had "TPKn", beside
-- Tham Phou Kao Ngom's "TPKN"; it becomes "TPKNN".
--   psql -d mmap -f database/2027-01-01_plain_unique_site_short.sql
BEGIN;
UPDATE "tblSite" SET "Site_Short" = 'TPKNN'
    WHERE "Site_Name" = 'Tham Pha Kong - near' AND "Site_Short" = 'TPKn';
DROP INDEX IF EXISTS "tblSite_short_unique";
CREATE UNIQUE INDEX "tblSite_short_unique" ON "tblSite" ("Site_Short") WHERE "Site_Short" <> '';
COMMIT;
