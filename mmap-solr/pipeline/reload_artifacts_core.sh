#!/bin/bash -x
date

if [[ ! ${CONNECT_STRING} ]]; then
  echo set env var CONNECT_STRING!
  exit 1
fi
##############################################################################
# make sure we have a directory to put the intermediate data in
##############################################################################
mkdir -p solr_data

TENANT=$1
CORE="public"
# CONNECT_STRING is like "postgresql://<host>/<database>
# and must be available as an environment variable.
# e.g. export CONNECT_STRING="postgresql://localhost:5432/mmap"
CONNECT_STRING=${CONNECT_STRING}
##############################################################################
# clear out the existing data
##############################################################################
curl -S -s "http://localhost:8983/solr/${TENANT}-${CORE}/update" --data '<delete><query>*:*</query></delete>' -H 'Content-type:text/xml; charset=utf-8'
curl -S -s "http://localhost:8983/solr/${TENANT}-${CORE}/update" --data '<commit/>' -H 'Content-type:text/xml; charset=utf-8'

##############################################################################
# extract metadata
##############################################################################
source pipeline/artifact_subtables.sh

# artifacts with no record in any listed subtable are loaded from the main table
# alone. record_status_s is 'incomplete' for those and 'ok' for all others. The
# query is built here so that it always agrees with the table list.
MAIN_ONLY="tblArtifact_Master_only"
{
  echo "SELECT am.*, 'incomplete' AS \"Record_Status\""
  echo 'FROM "tblArtifact_Master" am'
  echo 'WHERE TRUE'
  for t in "${tables[@]}"; do
    echo "  AND NOT EXISTS (SELECT 1 FROM \"$t\" s WHERE s.\"MMAP_Artifact_ID\" = am.\"MMAP_Artifact_ID\")"
  done
  echo ';'
} > solr_data/${MAIN_ONLY}.sql

# files of the analysis tables done so far, whose fields are added to later ones
analysis_files=()

for table in "${tables[@]}" "${MAIN_ONLY}"
do
  echo "table: solr_data/${table}"
  query=sql-generator/solr_sql/${table}.sql
  if [[ ${table} == "${MAIN_ONLY}" ]]; then query=solr_data/${table}.sql; fi
  time psql -R"@@" -A -d "$CONNECT_STRING" -f ${query} | \
    perl -pe 's/[\r\n\t]/ /g;s/\|/\t/g;s/\@\@/\n/g' > solr_data/${table}.csv
  perl -i -pe 's/ 00:00:00//g;s#Q:.##g;' solr_data/${table}.csv
  ##############################################################################
  #  compute a boolean: hascoords = yes/no
  ##############################################################################
  # check that all rows have the same number of fields as the header
  ##############################################################################
  export NUMCOLS=$(grep Record_No solr_data/${table}.csv | perl -pe 's/\t/\n/g' | wc -l)
  export NUMCOLS=$(($NUMCOLS+0))
  echo "numcols $NUMCOLS"
  awk -F'\t' -v NUMCOLS=$NUMCOLS 'NF == NUMCOLS' solr_data/${table}.csv | \
    perl -pe 's/\\/\//g;s/\t"/\t/g;s/"\t/\t/g;' > solr_data/4solr.${table}.csv &
  awk -F'\t' -v NUMCOLS=$NUMCOLS 'NF != NUMCOLS' solr_data/${table}.csv | \
    perl -pe 's/\\/\//g' > solr_data/errors.${table}.csv &
  wait
  # recover the solr header and put it back at the top of the file
  grep Record_No solr_data/4solr.${table}.csv > solr_data/${table}.header4Solr.csv
  perl -i -pe 's/\t/_s\t/g;s/$/_s/;s/Record_No_s/id/;tr/A-Z/a-z/;s/ /_/g;s/\?//g;' solr_data/${table}.header4Solr.csv
  ##############################################################################
  # generate solr schema <copyField> elements, just in case.
  # also generate parameters for POST to solr (to split _ss fields properly)
  ##############################################################################
  ./pipeline/generate_solr_schema_fragment.sh solr_data/${table}
  grep -v "Record_No" solr_data/4solr.${table}.csv > d8.csv
  cat solr_data/${table}.header4Solr.csv d8.csv | perl -pe 's/␥/|/g' > d9.csv
  #python other/possibly-superseded/capitalize.py d9.csv d10.csv 2 title
  mv d9.csv d10.csv
  ##############################################################################
  # compute _i values for _dt values (to support BL date range searching)
  ##############################################################################
  #time python3 computeTimeIntegers.py d9.csv solr_data/4solr.${TENANT}.${CORE}.csv
  # clean up some outstanding sins perpetuated by earlier scripts
  #perl -i -pe 's/\r//g;s/\\/\//g;s/\t"/\t/g;s/"\t/\t/g;s/\"\"/"/g' solr_data/4solr.${TENANT}.${CORE}.csv
  ##############################################################################
  # ok, now let's load this into solr...
  # clear out the existing data
  ##############################################################################
  mv d10.csv solr_data/4solr.${table}.csv
  # every other record has a subtable record
  if [[ ${table} != "${MAIN_ONLY}" ]]; then
    perl -i -pe 's/$/$. == 1 ? "\trecord_status_s" : "\tok"/e' solr_data/4solr.${table}.csv
  fi
  ##############################################################################
  # add the fields from the analysis tables
  ##############################################################################
  if [[ " ${analysis_tables[*]} " == *" ${table} "* ]]; then
    python3 pipeline/add_analysis_fields.py --analysis solr_data/4solr.${table}.csv "${analysis_files[@]}"
    analysis_files+=(solr_data/4solr.${table}.csv)
  elif [[ ${table} != "${MAIN_ONLY}" ]]; then
    python3 pipeline/add_analysis_fields.py solr_data/4solr.${table}.csv "${analysis_files[@]}"
  fi
  ##############################################################################
  # this POSTs the csv to the Solr / update endpoint
  # note, among other things, the overriding of the encapsulator with \
  ##############################################################################
  ss_string=`cat solr_data/${table}.uploadparms.txt`
  time curl -X POST -S -s "http://localhost:8983/solr/${TENANT}-${CORE}/update/csv?commit=true&header=true&separator=%09&${ss_string}f.blob_ss.split=true&f.blob_ss.separator=,&encapsulator=\\" -T solr_data/4solr.${table}.csv -H 'Content-type:text/plain; charset=utf-8' &
  time python3 pipeline/validate_solr_csv.py solr_data/4solr.${table}.csv solr_data/temp.${table}.csv > solr_data/4solr.fields.${table}.counts.csv &
  # wait for POSTs to Solr to finish
  wait
done
##############################################################################
# wrap things up: make a gzipped version of what was loaded
##############################################################################
# get rid of intermediate files
rm -f solr_data/temp*.csv solr_data/temp.sql t?.*.csv d?.csv header4Solr.csv
date
