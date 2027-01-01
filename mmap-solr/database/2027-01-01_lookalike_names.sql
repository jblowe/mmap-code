-- Site names, short IDs and village names: no two may differ only in case,
-- spaces or punctuation, and none may carry stray spaces. Nothing is tidied
-- for anyone: a value that breaks a rule is refused.
--   psql -d mmap -f database/2027-01-01_lookalike_names.sql
-- Safe to run again.
BEGIN;
-- repeated names, told apart by a digit
UPDATE "tblSite" SET "Site_Short" = 'TPKNN'
    WHERE "Site_Name" = 'Tham Pha Kong - near' AND "Site_Short" = 'TPKn';
UPDATE "tblVillage" v SET "Village_Name" = n.new
    FROM (VALUES (153, 'Dan', 'Dan 2'), (215, 'Gnangkham', 'Gnangkham 2'), (33, 'Khe', 'Khe 2'),
                 (152, 'Khoklouang', 'Khoklouang 2'), (63, 'Pakpa', 'Pakpa 2'),
                 (272, 'Pak Pa', 'Pak Pa 3')) n(record_no, old, new)
    WHERE v."Record_No" = n.record_no AND v."Village_Name" = n.old;

DROP INDEX IF EXISTS "tblSite_name_unique", "tblSite_short_unique", "tblVillage_name_unique";
CREATE UNIQUE INDEX "tblSite_name_unique"
    ON "tblSite" ((lower(regexp_replace("Site_Name", '[^[:alnum:]]', '', 'g'))))
    WHERE regexp_replace("Site_Name", '[^[:alnum:]]', '', 'g') <> '';
CREATE UNIQUE INDEX "tblSite_short_unique"
    ON "tblSite" ((lower(regexp_replace("Site_Short", '[^[:alnum:]]', '', 'g'))))
    WHERE regexp_replace("Site_Short", '[^[:alnum:]]', '', 'g') <> '';
CREATE UNIQUE INDEX "tblVillage_name_unique"
    ON "tblVillage" ((lower(regexp_replace("Village_Name", '[^[:alnum:]]', '', 'g'))))
    WHERE regexp_replace("Village_Name", '[^[:alnum:]]', '', 'g') <> '';

-- no space at either end, no two together, no tab, line break or non-breaking space
ALTER TABLE "tblSite" DROP CONSTRAINT IF EXISTS "tblSite_name_spaces",
    ADD CONSTRAINT "tblSite_name_spaces" CHECK ("Site_Name" !~ '^ | $|  |[\t\n\r\u00a0]'),
    DROP CONSTRAINT IF EXISTS "tblSite_short_spaces",
    ADD CONSTRAINT "tblSite_short_spaces" CHECK ("Site_Short" !~ '^ | $|  |[\t\n\r\u00a0]');
ALTER TABLE "tblVillage" DROP CONSTRAINT IF EXISTS "tblVillage_name_spaces",
    ADD CONSTRAINT "tblVillage_name_spaces" CHECK ("Village_Name" !~ '^ | $|  |[\t\n\r\u00a0]');
COMMIT;
