-- Recreates the view behind the Site Catalog. Safe to run again:
--   psql -v ON_ERROR_STOP=1 -d mmap -f pipeline/sites_for_report_view.sql
-- Tablet records still marked known, duplicate or invalid are left out.
-- Checkboxes are -1 when ticked. Values in a list are joined with '; '; the merge
-- step makes them multi-valued Solr fields.
-- "Vill_Name" is the name, in tblVillage, of the site's "Village_ID". New columns may only be added at the end.
CREATE OR REPLACE VIEW public.sites_for_report AS
 SELECT "Record_No",
    "Site_Num",
    "Site_Name",
    "Site_Short",
    "Site_Date",
    "Year_Recorded",
    "GIS_Code",
    "Env_Contxt",
    CASE
        WHEN "Acces" LIKE '{%}'::text THEN array_to_string("Acces"::text[], '; '::text)
        ELSE "Acces"
    END AS "Acces",
    (SELECT v."Village_Name" FROM "tblVillage" v WHERE v."Location_ID" = "tblSite"."Village_ID") AS "Vill_Name",
    "Village_ID",
    "NrPrimRv",
    "NrSecRv",
    "DimenA",
    "DimAOrient",
    "DimenB",
    "DimBOrient",
    "EstDepth",
    "Exc_Pri",
    "Point_Y",
    "Point_X",
    "UTM_X",
    "UTM_Y",
    "left"((((((((((((((
        CASE
            WHEN "Cave" = '-1'::integer::double precision THEN 'cave; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Rockshelt" = '-1'::integer::double precision THEN 'rockshelter; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "OpenAir" = '-1'::integer::double precision THEN 'open air; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Hist_Vill" = '-1'::integer::double precision THEN 'historic village; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "AbandHabit" = '-1'::integer::double precision THEN 'built and abandoned; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Hist_Rel" = '-1'::integer::double precision THEN 'historic buddhist; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "BuddStruct" = '-1'::integer::double precision THEN 'buddhist structures; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "NonBuddh" = '-1'::integer::double precision THEN 'religious, nonbuddhist; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "CurrHabit" = '-1'::integer::double precision THEN 'current habitation; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Jar_Site" = '-1'::integer::double precision THEN 'jar site; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Megalith" = '-1'::integer::double precision OR "Other_Meg" = '-1'::integer::double precision THEN 'other megalithic; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Quarry" = '-1'::integer::double precision THEN 'quarry site; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN kiln_site = '-1'::integer::double precision THEN 'kiln site; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "RivCobSite" = '-1'::integer::double precision THEN 'river cobble site; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Surf_Scat" = '-1'::integer::double precision THEN 'surface scatter; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."MetalWork" = ('-1'::integer)::double precision) THEN 'metal working site; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Rock_Art" = ('-1'::integer)::double precision) THEN 'rock art; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."LogCoffTyp" = ('-1'::integer)::double precision) THEN 'log coffin; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Mine_Site" = '-1'::integer::double precision THEN 'mine site; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Dubious" = ('-1'::integer)::double precision) THEN 'dubious site; '::text
            ELSE ''::text
        END, '-2'::integer) AS site_characteristics,
    "Site_Comm",
    "left"(((((((
        CASE
            WHEN "Speleo" = '-1'::integer::double precision THEN 'speleothems; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Mean_Gall" = '-1'::integer::double precision THEN 'meandering galleries; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Platform" = '-1'::integer::double precision THEN 'platform; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Talus" = '-1'::integer::double precision THEN 'talus remains; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Riverbank" = '-1'::integer::double precision THEN 'riverbank exposure; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Mound" = '-1'::integer::double precision THEN 'mound; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Features" = '-1'::integer::double precision THEN 'features; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Strat" = '-1'::integer::double precision THEN 'stratigraphy; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Trench" = ('-1'::integer)::double precision) THEN 'trench; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Moat" = ('-1'::integer)::double precision) THEN 'moat; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."War_Amer" = ('-1'::integer)::double precision) THEN 'used during American war; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."War_Other" = ('-1'::integer)::double precision) THEN 'used during other wars; '::text
            ELSE ''::text
        END, '-2'::integer) AS site_conditions,
    "CvMthHt",
    "Cave_Fl",
    "CvMthDir",
    "CaveMoist",
    "Artdens",
    "CondComm",
    "left"((((((((
        CASE
            WHEN "SurfHabit" = '-1'::integer::double precision THEN 'surface structures; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Garden" = '-1'::integer::double precision THEN 'cultivation; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "BatGuano" = '-1'::integer::double precision THEN 'bat guano digging; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "UXO" = '-1'::integer::double precision THEN 'UXO (unexploded bombs); '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "UXOCl" = '-1'::integer::double precision THEN 'UXO cleared; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Ordnance" = '-1'::integer::double precision THEN 'other ordnance; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Looting" = '-1'::integer::double precision THEN 'looting; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Erosion" = '-1'::integer::double precision THEN 'erosion; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "AnimAct" = '-1'::integer::double precision THEN 'animal activity; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."DepositRem" = ('-1'::integer)::double precision) THEN 'deposit removal; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Fire" = ('-1'::integer)::double precision) THEN 'fire; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."BombCrater" = ('-1'::integer)::double precision) THEN 'bomb crater; '::text
            ELSE ''::text
        END, '-2'::integer) AS recent_disturbance,
    "DistComm",
    "left"((((((((
        CASE
            WHEN "PrehistHab" = '-1'::integer::double precision THEN 'prehistoric habitation; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "HistOcc" = '-1'::integer::double precision THEN 'historic occupation; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Religious" = '-1'::integer::double precision THEN 'religious; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "MetalProd" = '-1'::integer::double precision THEN 'metal production; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "STtoolWork" = '-1'::integer::double precision THEN 'stone tool workshop; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "CeramProd" = '-1'::integer::double precision THEN 'ceramic production; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "LogCoffin" = '-1'::integer::double precision THEN 'log coffin; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "MortInter" = '-1'::integer::double precision THEN 'mortuary interments; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "MortCrem" = '-1'::integer::double precision THEN 'mortuary cremation; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Animist" = ('-1'::integer)::double precision) THEN 'animist practice; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."WarOccup" = ('-1'::integer)::double precision) THEN 'wartime occupation; '::text
            ELSE ''::text
        END, '-2'::integer) AS past_site_functions,
    "PastFComm",
    "left"(((((((
        CASE
            WHEN "DrySwidden" = '-1'::integer::double precision THEN 'dryland agriculture/swidden; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "WetRice" = '-1'::integer::double precision THEN 'wet rice; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Orchards" = '-1'::integer::double precision THEN 'orchards; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "OtherHort" = '-1'::integer::double precision THEN 'other horticulture; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "FloodRec" = '-1'::integer::double precision THEN 'flood recession; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "CommFor" = '-1'::integer::double precision THEN 'commercial forest; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "NatFor" = '-1'::integer::double precision THEN 'natural forest; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Grasslnd" = '-1'::integer::double precision THEN 'grassland; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Spring" = ('-1'::integer)::double precision) THEN 'spring; '::text
            ELSE ''::text
        END, '-2'::integer) AS environment,
    "NatVeg",
    "Crops",
    "WldEdPl",
    "IndPlant",
    "Fauna",
    "EnvComm",
    "left"((((((((((((((
        CASE
            WHEN "STFlakes" = '-1'::integer::double precision THEN 'lithics - stone flakes; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "STCore" = '-1'::integer::double precision THEN 'lithics - stone core; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "PartPolish" = '-1'::integer::double precision THEN 'lithics - partly polished; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "FullPolish" = '-1'::integer::double precision THEN 'lithics - fully polished; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "PeckPolish" = '-1'::integer::double precision THEN 'lithics - pecked polished; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "CordEarth" = '-1'::integer::double precision THEN 'ceramics - earthenware - cordmarked; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "PlainEarth" = '-1'::integer::double precision THEN 'ceramics - earthenware - plain; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "DecEarth" = '-1'::integer::double precision THEN 'ceramics - earthenware - decorated; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "STware" = '-1'::integer::double precision THEN 'ceramics - stoneware; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "CopperArt" = '-1'::integer::double precision THEN 'metal - copper base; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "IronArt" = '-1'::integer::double precision THEN 'metal - iron artifacts; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "AnimBone" = '-1'::integer::double precision THEN 'bone - animal; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "HumanBone" = '-1'::integer::double precision THEN 'bone - human; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "MiscBone" = '-1'::integer::double precision THEN 'bone - misc; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "Beads" = '-1'::integer::double precision THEN 'glass or stone bead; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite".preform = '-1'::text) THEN 'lithics - preform; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Adze" = ('-1'::integer)::double precision) THEN 'lithics - adze; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."FlakedOth" = ('-1'::integer)::double precision) THEN 'lithics - other flaked; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."GrindStone" = ('-1'::integer)::double precision) THEN 'lithics - grinding stone; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."HammerPest" = ('-1'::integer)::double precision) THEN 'lithics - hammerstone/pestle; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Bangle" = ('-1'::integer)::double precision) THEN 'lithics - bangle; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."BangleCore" = ('-1'::integer)::double precision) THEN 'lithics - bangle core; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."GlazedPnt" = ('-1'::integer)::double precision) THEN 'ceramics - glazed painted stoneware; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Porcelain" = ('-1'::integer)::double precision) THEN 'ceramics - porcelain; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."NonVessel" = ('-1'::integer)::double precision) THEN 'ceramics - non-vessel; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."WarArtif" = ('-1'::integer)::double precision) THEN 'wartime artifacts; '::text
            ELSE ''::text
        END, '-2'::integer) AS artifacts_present,
    "Oth_Art",
    "ArtComm",
    "left"((((((
        CASE
            WHEN "GenView" = '-1'::integer::double precision THEN 'has general view; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "DepContext" <> 0::double precision THEN 'has depositional context view; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Panorama" = '-1'::integer::double precision THEN 'has panorama; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "MainFeat" = '-1'::integer::double precision THEN 'has main features view; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "ArtRange" = '-1'::integer::double precision THEN 'has artifact range view; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "ArtDense" = '-1'::integer::double precision THEN 'has artifact density view; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "CavePhoto" = '-1'::integer::double precision THEN 'has cave photo; '::text
            ELSE ''::text
        END) ||
        CASE
            WHEN "SpelPhoto" = '-1'::integer::double precision THEN 'has speleothem photo; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN ("tblSite"."Env_Photo" = ('-1'::integer)::double precision) THEN 'has environment photo; '::text
            ELSE ''::text
        END, '-2'::integer) AS image_info,
    "ImageNos",
    "txtImageName1",
    "ImageComm",
    "SiteDesc",
    "River_Team",
    "Time_Spent",
    "Entered_By",
    "Initial_Date",
    "Last_Modified",
    "Visit_Comm",
    province,
    country,
    district,
    preform,
    alternative,
    "tblSite"."CvMthWd",
    "tblSite"."CvHtTerr",
    "tblSite"."Pictograph",
    "tblSite"."Kiln_Func",
    "tblSite"."RockArtAge",
    "tblSite"."Bag_ID",
    CASE
        WHEN ("tblSite"."Revisits" = ('-1'::integer)::double precision) THEN 'yes'::text
        ELSE NULL::text
    END AS "Revisited",
    "tblSite"."Ethnicity",
    -- site_conditions, split as the form's Caves and Other conditions groups are
    "left"(
        CASE
            WHEN "Speleo" = '-1'::integer::double precision THEN 'speleothems; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Mean_Gall" = '-1'::integer::double precision THEN 'meandering galleries; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Platform" = '-1'::integer::double precision THEN 'platform; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "War_Amer" = '-1'::integer::double precision THEN 'used during American war; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "War_Other" = '-1'::integer::double precision THEN 'used during other wars; '::text
            ELSE ''::text
        END, '-2'::integer) AS caves,
    "left"(
        CASE
            WHEN "Trench" = '-1'::integer::double precision THEN 'trench; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Moat" = '-1'::integer::double precision THEN 'moat; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Talus" = '-1'::integer::double precision THEN 'talus remains; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Riverbank" = '-1'::integer::double precision THEN 'riverbank exposure; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Mound" = '-1'::integer::double precision THEN 'mound; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Features" = '-1'::integer::double precision THEN 'features; '::text
            ELSE ''::text
        END ||
        CASE
            WHEN "Strat" = '-1'::integer::double precision THEN 'stratigraphy; '::text
            ELSE ''::text
        END, '-2'::integer) AS other_conditions
   FROM "tblSite"
   WHERE ("tblSite"."Load_Status" IS NULL OR "tblSite"."Load_Status" = 'new'::text);
