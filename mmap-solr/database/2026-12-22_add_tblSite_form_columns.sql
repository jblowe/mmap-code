-- Columns in tblSite for fields added to the QField form (v2.1.0 and v2.2.0).
-- Safe to run more than once. Checkboxes are real, like the older ones: -1 = ticked, 0 = not.
-- The form field "Revisit" needs no new column: it loads into "Revisits".
BEGIN;
ALTER TABLE "tblSite"
  ADD COLUMN IF NOT EXISTS "Rock_Art" real,
  ADD COLUMN IF NOT EXISTS "LogCoffTyp" real,
  ADD COLUMN IF NOT EXISTS "CvMthWd" real,
  ADD COLUMN IF NOT EXISTS "War_Amer" real,
  ADD COLUMN IF NOT EXISTS "War_Other" real,
  ADD COLUMN IF NOT EXISTS "DepositRem" real,
  ADD COLUMN IF NOT EXISTS "Spring" real,
  ADD COLUMN IF NOT EXISTS "Adze" real,
  ADD COLUMN IF NOT EXISTS "FlakedOth" real,
  ADD COLUMN IF NOT EXISTS "GrindStone" real,
  ADD COLUMN IF NOT EXISTS "HammerPest" real,
  ADD COLUMN IF NOT EXISTS "Bangle" real,
  ADD COLUMN IF NOT EXISTS "BangleCore" real,
  ADD COLUMN IF NOT EXISTS "GlazedPnt" real,
  ADD COLUMN IF NOT EXISTS "Porcelain" real,
  ADD COLUMN IF NOT EXISTS "NonVessel" real,
  ADD COLUMN IF NOT EXISTS "WarArtif" real,
  ADD COLUMN IF NOT EXISTS "Env_Photo" real,
  ADD COLUMN IF NOT EXISTS "MetalWork" real,
  ADD COLUMN IF NOT EXISTS "CvHtTerr" real,
  ADD COLUMN IF NOT EXISTS "Trench" real,
  ADD COLUMN IF NOT EXISTS "Moat" real,
  ADD COLUMN IF NOT EXISTS "Fire" real,
  ADD COLUMN IF NOT EXISTS "BombCrater" real,
  ADD COLUMN IF NOT EXISTS "Animist" real,
  ADD COLUMN IF NOT EXISTS "WarOccup" real,
  ADD COLUMN IF NOT EXISTS "Pictograph" text,
  ADD COLUMN IF NOT EXISTS "Kiln_Func" text,
  ADD COLUMN IF NOT EXISTS "RockArtAge" text,
  ADD COLUMN IF NOT EXISTS "Bag_ID" text;
COMMIT;
