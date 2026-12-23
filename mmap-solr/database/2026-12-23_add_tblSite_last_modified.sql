-- Dates used by the tablet loader to decide which version of a site is newer.
-- Safe to run more than once. Times are Laos local time, as on the tablets.
BEGIN;

-- 1. Rows with no Last_Modified get the date recorded, at midnight.
--    Site_Date is text: yyyy/mm/dd, or month/day/year with an optional time.
UPDATE "tblSite" s SET "Last_Modified" = d.recorded
FROM (SELECT "Record_No",
        CASE
          WHEN t ~ '^\d{4}[/-]\d{1,2}[/-]\d{1,2}$' THEN
            make_date(split_part(u,'/',1)::int, split_part(u,'/',2)::int, split_part(u,'/',3)::int)
          WHEN t ~ '^\d{1,2}/\d{1,2}/(\d{2}|\d{4})$' THEN
            make_date(split_part(u,'/',3)::int + CASE WHEN length(split_part(u,'/',3)) = 2 THEN 2000 ELSE 0 END,
                      split_part(u,'/',1)::int, split_part(u,'/',2)::int)
        END AS recorded
      FROM (SELECT "Record_No", split_part(trim("Site_Date"),' ',1) AS t,
                   replace(split_part(trim("Site_Date"),' ',1),'-','/') AS u
            FROM "tblSite") x) d
WHERE s."Record_No" = d."Record_No" AND s."Last_Modified" IS NULL AND d.recorded IS NOT NULL;

-- 2. Every earlier version of a changed row is kept here.
CREATE TABLE IF NOT EXISTS "tblSite_history" (
  history_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  "Record_No" integer NOT NULL,
  replaced_at timestamptz NOT NULL DEFAULT now(),
  old_row     jsonb NOT NULL
);

-- 3. A change made by hand (not carrying its own Last_Modified) is stamped now,
--    so that an older tablet record cannot overwrite it.
CREATE OR REPLACE FUNCTION "tblSite_stamp"() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  bookkeeping text[] := ARRAY['Load_Status', 'Load_Hash', 'Last_Modified'];
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW."Last_Modified" IS NULL AND NEW."Load_Hash" IS NULL THEN
      NEW."Last_Modified" := date_trunc('second', now() AT TIME ZONE 'Asia/Vientiane');
    END IF;
  ELSIF (to_jsonb(NEW) - bookkeeping) IS DISTINCT FROM (to_jsonb(OLD) - bookkeeping) THEN
    INSERT INTO "tblSite_history" ("Record_No", old_row) VALUES (OLD."Record_No", to_jsonb(OLD));
    IF NEW."Last_Modified" IS NOT DISTINCT FROM OLD."Last_Modified" THEN
      NEW."Last_Modified" := date_trunc('second', now() AT TIME ZONE 'Asia/Vientiane');
    END IF;
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS "tblSite_stamp" ON "tblSite";
CREATE TRIGGER "tblSite_stamp" BEFORE INSERT OR UPDATE ON "tblSite"
  FOR EACH ROW EXECUTE FUNCTION "tblSite_stamp"();

COMMIT;
