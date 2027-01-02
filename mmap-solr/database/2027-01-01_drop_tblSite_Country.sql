-- "Country" (capital C) was never filled; the country is in "country".
--   psql -d mmap -f database/2027-01-01_drop_tblSite_Country.sql
-- Refuses if any row has a value. Safe to run again.
BEGIN;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM "tblSite" t WHERE coalesce(to_jsonb(t)->>'Country', '') <> '') THEN
        RAISE EXCEPTION 'tblSite."Country" has values; nothing dropped';
    END IF;
END $$;
ALTER TABLE "tblSite" DROP COLUMN IF EXISTS "Country";
COMMIT;
