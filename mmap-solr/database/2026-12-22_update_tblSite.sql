-- MMAP tblSite revisions. Run against database mmap. All or nothing (one transaction).
-- Sites were matched on lat/long when this script was built; rows are updated by primary key
-- "Record_No", and the old name is checked first. NULL below means "leave this column alone".
-- Site_Name is updated last.
BEGIN;

CREATE TABLE "tblSite_backup_20261222" AS SELECT * FROM "tblSite";

CREATE TEMP TABLE site_changes (
  record_no integer PRIMARY KEY, old_name text,
  new_name text, new_vill text, new_short text, new_district text, new_province text
) ON COMMIT DROP;

INSERT INTO site_changes VALUES
  (1, 'Tham Pha Nang', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (2, 'Tham Pha Noi', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (3, 'Tham Pha Noi Lum', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (4, 'Tham Pha Theung Heun', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (5, 'Tham Phavieng 1', 'Tham Pha Vieng 1', 'Ban Pha Vieng', NULL, 'Luang Prabang', 'Luang Prabang'),
  (6, 'Tham Phavieng 2', 'Tham Pha Vieng 2', 'Ban Pha Vieng', NULL, 'Luang Prabang', 'Luang Prabang'),
  (7, 'Tham Phou Kao Ngom', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (8, 'Tham Phouphathoon', 'Tham Phou Pha Thoon', NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (9, 'Tham Saking', 'Tham Sa King', NULL, NULL, 'Pak Seng', 'Luang Prabang'),
  (10, 'Tham Siew', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (11, 'Tham Sua', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (12, 'Tham Talo', 'Tham Ta Lo', NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (13, 'Tham Khong', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (14, 'Tham Kok Ha', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (15, 'Tham Kok Mu', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (16, 'Tham Luang', NULL, NULL, NULL, 'Pak Seng', 'Luang Prabang'),
  (17, 'Tham Luang 2', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (18, 'Tham Na Khang', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (19, 'Tham Vang Ta Leow', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (20, 'Tiger Cave', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (21, 'Wat Hangkao', 'Wat Hang Kao', NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (22, 'Tham Pageo 1', 'Tham Pa Geo 1', NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (23, 'Tham Pageo 2', 'Tham Pa Geo 2', NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (24, 'Tham Pakeng', 'Tham Pa Keng', NULL, NULL, 'Phonxay', 'Luang Prabang'),
  (25, 'Tham Pha', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (26, 'Tham Pha 1', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (27, 'Tham Pha Bong', NULL, 'Ban Pha-O', NULL, 'Luang Prabang', 'Luang Prabang'),
  (28, 'Tham Pha Haw Lum', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (29, 'Tham Pha Hing', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (30, 'Tham Pha Kong', NULL, 'Ban Pha Vieng', NULL, 'Luang Prabang', 'Luang Prabang'),
  (31, 'Tham Pha Kong - near', NULL, 'Ban Pha Vieng', NULL, 'Luang Prabang', 'Luang Prabang'),
  (32, 'Tham Pha Luang', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (33, 'Ban Don Kang South', NULL, 'Ban Don Kang', NULL, 'Luang Prabang', 'Luang Prabang'),
  (34, 'Ban Don Kang west 1', NULL, 'Ban Don Kang', NULL, 'Luang Prabang', 'Luang Prabang'),
  (35, 'Ban Don Kang west 2', NULL, 'Ban Don Kang', NULL, 'Luang Prabang', 'Luang Prabang'),
  (36, 'Ban Don Kang-near', NULL, 'Ban Don Kang', NULL, 'Luang Prabang', 'Luang Prabang'),
  (37, 'Ban Hadkor', 'Ban Had Kor', 'Ban Had Kor', NULL, 'Pak Ou', 'Luang Prabang'),
  (38, 'Ban Hadya', 'Ban Had Ya', 'Ban Had Ya', NULL, 'Pak Ou', 'Luang Prabang'),
  (39, 'Ban Hat Sangou', 'Ban Hat Sang Ou', 'Ban Hat Sang Ou', NULL, 'Pak Seng', 'Luang Prabang'),
  (40, 'Ban Huay Bo', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (41, 'Ban Huaykor', 'Ban Huay Kor', 'Ban Huay Kor', NULL, 'Pak Ou', 'Luang Prabang'),
  (42, 'Ban Khia Luang', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (43, 'Ban Khia Luang Riverbank', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (44, 'Ban Khua 1 east', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (45, 'Tham Na Khang 1', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (46, 'Tham Na Khang 2', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (47, 'Tham Ngiew', NULL, 'Ban Pha-O', NULL, 'Luang Prabang', 'Luang Prabang'),
  (48, 'Tham Huay Lern', NULL, NULL, NULL, 'Phonxay', 'Luang Prabang'),
  (49, 'Tham Huay Pha', NULL, 'Ban Hat Chan', NULL, 'Ngoy', 'Luang Prabang'),
  (50, 'Tham Kheo', NULL, NULL, NULL, 'Phonxay', 'Luang Prabang'),
  (51, 'Ban Khua 1 west', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (52, 'Ban Lad Kok', NULL, 'Ban Lad Kok New', NULL, 'Pak Ou', 'Luang Prabang'),
  (53, 'Ban Lak Sip', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (54, 'Ban Lesivilay', 'Ban Le Sivilay', 'Ban Le Sivilay', NULL, 'Pak Ou', 'Luang Prabang'),
  (55, 'Ban Na Kang', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (56, 'Ban Na Taan', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (57, 'Ban Pak Back', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (58, 'Ban Pak Ou', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (59, 'Ban Phanom-near', 'Ban Pha Nom-near', 'Ban Pha Nom', NULL, 'Luang Prabang', 'Luang Prabang'),
  (60, 'Ban Phonsawaad', 'Ban Phon Sa Waad', 'Ban Phon Sawaad', NULL, 'Luang Prabang', 'Luang Prabang'),
  (61, 'Ban Sand Souk', NULL, NULL, NULL, 'Nane', 'Luang Prabang'),
  (62, 'Ban Sanghai', 'Ban Sang Hai', 'Ban Sang Hai', NULL, 'Pak Ou', 'Luang Prabang'),
  (63, 'Ban Sanghai - near', 'Ban Sang Hai - near', 'Ban Sang Hai', NULL, 'Pak Ou', 'Luang Prabang'),
  (64, 'Ban Sanghai East [Phu Saithong]', 'Ban Sang Hai East [Phu Sai Thong]', 'Ban Sang Hai', NULL, 'Pak Ou', 'Luang Prabang'),
  (65, 'Ban Sop Jaem', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (66, 'Ban Sop Van', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (67, 'Ban Sopchek', 'Ban Sop Chek', 'Ban Sop Chek', NULL, 'Pak Seng', 'Luang Prabang'),
  (68, 'Ban Thin', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (69, 'Ban Vieng Sawan - near TVTL', 'Ban Viengsawan - near TVTL', 'Ban Viengsawan', NULL, 'Luang Prabang', 'Luang Prabang'),
  (70, 'Ban Xat', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (71, 'Ban Xieng Muak', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (72, 'Din Cave', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (73, 'Houay Poung Xang', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (74, 'Huay Pa No', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (75, 'Long Kood Cave', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (76, 'Long Kwian Cave', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (77, 'Neup Hin Ban Kok Waan', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (78, 'Ou Swidden', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (79, 'Pak Houa Leng', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (80, 'Pak Seuang', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (81, 'Pha Bong Rockshelter', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (82, 'Pha Kaew Cave 1', NULL, NULL, NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (83, 'Pha Kaew Cave 2', NULL, NULL, NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (84, 'Pha Noi Rockshelter', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (85, 'Pha Phra Cave', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (86, 'Phokang mountain', 'Pho Kang mountain', NULL, NULL, 'Chomphet', 'Luang Prabang'),
  (87, 'Phou Phaa Khao Cave', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (88, 'Phou Phaa Khao Rockshelter', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (89, 'Phou That', NULL, 'Ban Viengsawan', NULL, 'Luang Prabang', 'Luang Prabang'),
  (90, 'Phou Yah Tao 1', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (91, 'Phou Yah Tao 2', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (92, 'Phra Cave', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (93, 'Phu Soi 1', NULL, NULL, NULL, 'Pak Ou', 'Luang Prabang'),
  (94, 'Phu Soi 2', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (95, 'Phuseesied Cave', 'Phu See Sied Cave', NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (96, 'Poh Lang Nwan Cave', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (97, 'Seaung river at Ban Nah Pho', NULL, NULL, NULL, 'Pak Seng', 'Luang Prabang'),
  (98, 'Tad Chare Cave', NULL, 'Ban Aensawan', NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (99, 'Tam Phra Chao', NULL, NULL, NULL, 'Pak Seng', 'Luang Prabang'),
  (100, 'Tamarind Cave', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (101, 'Tham An Mah', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (102, 'Tham Duk (Bone Cave)', NULL, NULL, NULL, 'Xieng Ngeun', 'Luang Prabang'),
  (103, 'Tham Dun Noi', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (104, 'Tham Fai Mai Therng', NULL, NULL, NULL, 'Ngoy', 'Luang Prabang'),
  (125, 'Suan Bangon Duangdala', 'Suan Bang On Duang Da La', 'Ban Xieng Lek', NULL, 'Luang Prabang', 'Luang Prabang'),
  (126, 'That Douk Xang', NULL, 'Ban Visoun', NULL, 'Luang Prabang', 'Luang Prabang'),
  (127, 'Ban Mueng Nga Kiln', NULL, 'Mung Nga', NULL, 'Luang Prabang', 'Luang Prabang'),
  (128, 'Phone Sa At Complex', NULL, 'Xieng Lek', NULL, 'Luang Prabang', 'Luang Prabang'),
  (129, 'Tham Kheo (revisited 2025)', NULL, NULL, NULL, 'Phonxay', 'Luang Prabang'),
  (130, 'SaNam Nor Chong Thor', 'Sa Nam Nor Chong Thor', NULL, NULL, 'Phonxay', 'Luang Prabang'),
  (131, 'Hai Hin Phou Yon Tok', NULL, NULL, NULL, 'Phoukhoune', 'Luang Prabang'),
  (132, 'Kiew Lom 1', NULL, NULL, NULL, 'Phoukhoune', 'Luang Prabang'),
  (133, 'Kiew Lom 2', NULL, NULL, NULL, 'Phoukhoune', 'Luang Prabang'),
  (134, 'Hai Hin Phou Da Phor', NULL, NULL, NULL, 'Phoukhoune', 'Luang Prabang'),
  (135, 'Nam Phat 2', NULL, NULL, NULL, 'Phoukhoune', 'Luang Prabang'),
  (136, 'Pha Tad Kae Cave Complex', NULL, NULL, NULL, 'Chomphet', 'Luang Prabang'),
  (137, 'San Huay Sone', NULL, 'Ban Lak Sip', NULL, 'Luang Prabang', 'Luang Prabang'),
  (138, 'Pha Xot Rock shelter', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (139, 'Pha Xot 02', NULL, NULL, NULL, 'Luang Prabang', 'Luang Prabang'),
  (142, 'Museum 3', NULL, NULL, NULL, 'Pak Seng', NULL);

DO $$
DECLARE missing integer;
BEGIN
  SELECT count(*) INTO missing FROM site_changes c
   WHERE NOT EXISTS (SELECT 1 FROM "tblSite" s WHERE s."Record_No" = c.record_no AND s."Site_Name" = c.old_name);
  IF missing > 0 THEN
    RAISE EXCEPTION '% row(s) no longer match the expected old name; nothing changed', missing;
  END IF;
END $$;

UPDATE "tblSite" s SET "Vill_Name" = c.new_vill FROM site_changes c
 WHERE s."Record_No" = c.record_no AND c.new_vill IS NOT NULL;

UPDATE "tblSite" s SET "Site_Short" = c.new_short FROM site_changes c
 WHERE s."Record_No" = c.record_no AND c.new_short IS NOT NULL;

UPDATE "tblSite" s SET "district" = c.new_district FROM site_changes c
 WHERE s."Record_No" = c.record_no AND c.new_district IS NOT NULL;

UPDATE "tblSite" s SET "province" = c.new_province FROM site_changes c
 WHERE s."Record_No" = c.record_no AND c.new_province IS NOT NULL;

UPDATE "tblSite" s SET "Site_Name" = c.new_name FROM site_changes c
 WHERE s."Record_No" = c.record_no AND c.new_name IS NOT NULL;

COMMIT;
