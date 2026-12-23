import psycopg2

# === Configure your DB connection here ===
conn = psycopg2.connect(
    dbname="mmap",
    user="xxxx",
    password="xxxx",
    host="<get from mmap staff>",
    port="<get from mmap staff",
    sslmode='require'
)

cur = conn.cursor()

main_table = "tblArtifact_Master"
main_alias = "am"
shared_key = "MMAP_Artifact_ID"
joined_tables = ['BC Artifact Inventory', 'tblAllBangles', 'tblBeads', 'tblBells', 'tblBuddhas',
    'tblCrucibles', 'tblCylinders', 'tblDiscs', 'tblElem', 'tblFigurines',
    'tblGlassAnalyses', 'tblIronArt', 'tblMetAnalysis_all', 'tblMetElem',
    'tblMetElemHardness', 'tblMetHardness', 'tblMetalAdze', 'tblMetalAmorph',
    'tblMetalBlades', 'tblMetalMisc', 'tblMetalPoints', 'tblMetalWire_Rod',
    'tblMetal_Flat', 'tblMiscArt', 'tblMiscClay', 'tblMiscStone', 'tblPMs',
    'tblPellets', 'tblPestles', 'tblPipes', 'tblPotLocationsSmall', 'tblPotsNew',
    'tblPrehistoric_Metal', 'tblPrills', 'tblSherds', 'tblSlagPrehist',
    'tblSpindleWhorls', 'tblSpoons', 'tblStoneAdzesNew', 'tblStone_Cores',
    'tblStone_Flakes', 'tblWorkedBone', 'tblmetallography']

cur.execute("""
    SELECT column_name
    FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'tblArtifact_Master'
    ORDER BY ordinal_position;
""")
columns = [c[0] for c in cur.fetchall()]


def solr_name(column):
    # the pipeline turns column names into Solr field names this way, so names
    # differing only in case (Entered_By / Entered_by) would collide there
    return column.lower().replace(' ', '_').replace('?', '')


# when the main table and a subtable share a column, the main table wins
main_names = {solr_name(c) for c in columns}

# not loaded for now, see pipeline/artifact_subtables.sh
skip_tables = {'tblPrehistoric_Metal', 'tblPrills'}

for idx, table in enumerate(joined_tables, start=1):
    if table in skip_tables:
        continue
    alias = f"j{idx}"
    join_clause = f'JOIN "{table}" {alias} ON {alias}."{shared_key}" = {main_alias}."{shared_key}"'


    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
          AND column_name != %s
        ORDER BY ordinal_position;
    """, (table, shared_key))

    select_columns = []
    for row in cur.fetchall():
        col = row[0]
        if solr_name(col) not in main_names:
            select_columns.append(f'{alias}."{col}"')
        else:
            print(f'duplicate column {col} in {table}')
    # join with am.* first, so a table with no columns of its own gets no stray comma
    sql = ",\n  ".join([f'SELECT {main_alias}.*'] + select_columns)
    sql += f"\nFROM \"{main_table}\" {main_alias}\n" + "\n" + join_clause + ";"
    with open(f'{table}.sql','w') as table_sql:
        print(sql, file=table_sql)
        table_sql.close()

cur.close()
conn.close()
