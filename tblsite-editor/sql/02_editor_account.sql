-- Optional: limit an existing database user to what this app needs.
--   psql -d mmap -v editor=NAME -f sql/02_editor_account.sql
-- Create the user first (on DigitalOcean, in the control panel).
BEGIN;
GRANT USAGE ON SCHEMA public TO :"editor";
GRANT SELECT, INSERT, UPDATE, DELETE ON "tblSite" TO :"editor";
GRANT SELECT, INSERT ON "tblSite_history" TO :"editor";
COMMIT;
