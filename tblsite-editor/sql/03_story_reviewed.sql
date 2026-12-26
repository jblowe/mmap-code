-- The "Reviewed" tick on the story page: the Lao and English texts are approved.
--   psql -d mmap -f sql/03_story_reviewed.sql
ALTER TABLE "tblStories" ADD COLUMN IF NOT EXISTS "Reviewed" boolean NOT NULL DEFAULT false;
