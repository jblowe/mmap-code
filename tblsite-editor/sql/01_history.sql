-- Run once per database, after mmap-solr/database/2026-12-23_add_tblSite_last_modified.sql.
-- Safe to repeat. Adds who made each change, and keeps a copy of deleted rows.
BEGIN;

ALTER TABLE "tblSite_history" ADD COLUMN IF NOT EXISTS changed_by text;
ALTER TABLE "tblSite_history" ALTER COLUMN changed_by SET DEFAULT current_user;

CREATE OR REPLACE FUNCTION "tblSite_keep_deleted"() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO "tblSite_history" ("Record_No", old_row) VALUES (OLD."Record_No", to_jsonb(OLD));
  RETURN OLD;
END $$;

DROP TRIGGER IF EXISTS "tblSite_keep_deleted" ON "tblSite";
CREATE TRIGGER "tblSite_keep_deleted" BEFORE DELETE ON "tblSite"
  FOR EACH ROW EXECUTE FUNCTION "tblSite_keep_deleted"();

COMMIT;
