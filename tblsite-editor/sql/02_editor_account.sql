-- Optional: limit an existing database user to what this app needs.
--   psql -d mmap -v editor=NAME -f sql/02_editor_account.sql
-- Create the user first: see "Database users" in README.md.
BEGIN;
GRANT USAGE ON SCHEMA public TO :"editor";
GRANT SELECT, INSERT, UPDATE, DELETE ON "tblSite" TO :"editor";
GRANT SELECT, INSERT ON "tblSite_history" TO :"editor";
-- The village stories (loaded by ../site-stories): read and correct; stories are not added or deleted.
SELECT format('GRANT SELECT, UPDATE ON %s TO %I', t, :'editor')
  FROM unnest(ARRAY['"tblStories"', '"tblStorySites"', '"tblStoryParticipants"', '"tblParticipants"']) AS t
 WHERE to_regclass(t) IS NOT NULL
\gexec
-- Villages: read, to pick one; correct only the Lao name.
GRANT SELECT ON "tblVillage" TO :"editor";
GRANT UPDATE ("Village_Name_Lo") ON "tblVillage" TO :"editor";
-- People in a story can be added and removed from the story page.
SELECT format('GRANT INSERT, DELETE ON %s TO %I', t, :'editor')
  FROM unnest(ARRAY['"tblStoryParticipants"', '"tblParticipants"']) AS t
 WHERE to_regclass(t) IS NOT NULL
\gexec
COMMIT;
