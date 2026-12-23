-- Columns used by pipeline/load_tablet_sites.py. Safe to run more than once.
-- Run this before pipeline/sites_for_report_view.sql, which reads "Load_Status".
ALTER TABLE "tblSite"
  ADD COLUMN IF NOT EXISTS "Load_Status" text,   -- new, known, duplicate, invalid; empty once accepted
  ADD COLUMN IF NOT EXISTS "Load_Hash" text;     -- fingerprint of the tablet record
