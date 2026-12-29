DERIVATIVES="$1"
# extract the sites table from the psql db and prep it for solr
if [ ! "${CONNECT_STRING}" ]; then
  echo set env var CONNECT_STRING please!
  exit 1
fi

# header for the site-photos intermediate csv (was mmap-site-photos.header.csv)
SITE_PHOTOS_HEADER="THUMBNAIL_ss\tDATE_s\tSITE_s\tTYPE_s\tFILENAME_s"

# footer=off: otherwise psql's "(N rows)" line gets loaded as if it were a site.
# The final newline is kept as a newline, so the last field gains no trailing space.
psql -P footer=off -R"@@" -A -d "$CONNECT_STRING" -f pipeline/extract_sites_view.sql | \
  perl -pe 'chomp if eof; s/[\r\n\t]/ /g;s/\|/\t/g;s/\@\@/\n/g; $_ .= "\n" if eof' > mmap-dbsites.csv
perl -i -pe 'if (/Site_Name/) {s/\t/_s\t/g;s/$/_s/;s/Record_No_s/id/;tr/A-Z/a-z/;s/ /_/g;s/\?//g;}' mmap-dbsites.csv
grep site_name mmap-dbsites.csv | perl -pe 's/ +/_/g' > mmap-dbsites.header.csv

# make a list of the site images and prep it for solr
# The skips and renames below are workarounds for folder names. validate_database.py
# (WORKAROUNDS) reports the folders that need them; drop each once none does.
find "${DERIVATIVES}" -type f | grep -v DS_Store | grep -v extra_maps > sites0.tmp
DERIVATIVES="${DERIVATIVES}" perl -ne '
next if /Old-/i;
chomp ;
s#^.*?/derivatives/##;
$path = $_;
# Old folder names, renamed in Box 2026-12-29; kept in case we need them again
# s/Articts/Artifacts/;
s/General [Vv]/General_v/;
s/Action-process/Action_process/i;
s#missing_site_name/#missing_site_name #;
s#/#\t#g;
# only do this once per line to insert a tab between data and site name
s/ /\t/;
s/\t\d+\. /\t/;
# the types with spaces in their names need underscores
s#Studio artifact shot#Studio_artifact_shot#i;
s#Studio bag shot#Studio_bag_shot#i;
# old names, renamed in Box 2026-12-29
# s#(Artifacts\t)?Studio Artifacts shot#Studio_artifact_shot#i;
# s#(Artifacts\t)?Studio Individual +Shot Art#Studio_artifact_shot#i;
# s#(Artifacts\t)?Studio Bag Shot Artifact#Studio_bag_shot#i;
# s#(Artifacts\t)?Studio Bag Shot Art#Studio_bag_shot#i;
# s#(Artifacts\t)?Studio Bag shot#Studio_bag_shot#i;
s#(Artifacts\t)?In situ Artifacts?#Artifacts_on_site#i;
s#Artifacts +on site#Artifacts_on_site#i;
s#Artifacts in situ#Artifacts_on_site#i;
# some sites have the same bag shots in two folders: list each only once
@f = split /\t/;
next if $f[2] eq "Studio_bag_shot" and $seen{join "\t", $f[1], $f[-1], -s "$ENV{DERIVATIVES}/$path"}++;
# skip directories whose resolved names contain blanks
print "$path\t$_\n";' \
sites0.tmp > sites1.tmp
perl -ne '@x=split/\t/;print if (@x[3] =~ / /)' sites1.tmp | cut -f1 | perl -pe 's#(.*)\/.*#\1#' | uniq

perl -ne '@x=split/\t/;next if @x[3] =~ /( |JPG)/; print if /\.(jpg|jpeg|tif|gif|png|webp)/i' sites1.tmp > sites2.tmp
printf '%b\n' "${SITE_PHOTOS_HEADER}" > mmap-site-photos.csv
cat sites2.tmp >> mmap-site-photos.csv
printf '%b\n' "${SITE_PHOTOS_HEADER}" | perl -pe 's/\t/\n/g;s/\r//g;' > mmap-site-photos.fields.txt
python3 pipeline/validate_solr_csv.py mmap-site-photos.csv sites3.tmp

# merge them
python pipeline/merge_sites_and_photos.py mmap-dbsites.csv mmap-site-photos.csv mmap-sites.csv
head -1 mmap-sites.csv | perl -pe 's/\t/\n/g;s/\r//g;' > mmap-sites.fields.txt

# load the whole shebang into solr core mmap-sites
# (core creation, if ever needed by hand: ops/makesolrcores.sh mmap-sites)
./pipeline/load_sites_into_solr.sh mmap-sites mmap-sites

rm *.tmp
