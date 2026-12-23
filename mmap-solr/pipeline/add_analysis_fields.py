"""
Add analysis fields to the records about to be loaded into mmap-artifacts.

    python3 add_analysis_fields.py [--analysis] TARGET.csv [SOURCE.csv ...]

TARGET is rewritten in place. SOURCE files are analysis tables that have already
been through this script; they are applied in order, later ones winning. A value
already in TARGET always wins over a SOURCE value.

--analysis says TARGET is itself an analysis table. Solr keeps one record per
id, so several rows for an artifact are reduced to one, joining the differing
values; and fields that mean something else in the object tables are renamed.

All files are the tab-separated, unquoted files that are POSTed to Solr.
"""
import os
import sys

# object tables: whether metal is present; analysis tables: how corroded it is
RENAME = {'corrosion_s': 'analysis_corrosion_s'}


def read(path):
    with open(path, encoding='utf-8', newline='') as f:
        lines = [line.split('\t') for line in f.read().split('\n') if line]
    if not lines:
        sys.exit(f'{path}: empty, not even a header row')
    header = lines[0]
    return header, [dict(zip(header, line)) for line in lines[1:]]


def write(path, header, rows):
    with open(path + '.tmp', 'w', encoding='utf-8', newline='') as f:
        for line in [header] + [[row.get(c, '') for c in header] for row in rows]:
            f.write('\t'.join(line) + '\n')
    os.replace(path + '.tmp', path)


def join(values):
    """Distinct non-blank values, ignoring case, in the order first seen."""
    seen = {}
    for value in values:
        if value.strip():
            seen.setdefault(value.strip().casefold(), value.strip())
    return '; '.join(seen.values())


def pot_locations(header, rows):
    """
    tblPotLocationsSmall has one row per characteristic (slip, soot, ...), with
    a true/false column for each place on the pot. Turn that round: one field per
    place, listing the characteristics seen there. The potloc_ prefix keeps
    these apart from pot columns with the same names, such as neck.
    """
    start = header.index('characteristic_s')
    places = [c for c in header[start:] if c not in ('characteristic_s', 'none_obs_s')]
    fields = ['potloc_observed_s'] + ['potloc_' + c for c in places]
    for row in rows:
        here = [c for c in places if row[c] == 't']
        name = row['characteristic_s']
        row['potloc_observed_s'] = name if here else ''
        for c in places:
            row['potloc_' + c] = name if c in here else ''
    return header[:start] + fields, rows


def one_per_id(header, rows):
    groups = {}
    for row in rows:
        groups.setdefault(row['id'], []).append(row)
    return [{c: join(r.get(c, '') for r in group) for c in header}
            for group in groups.values()]


def rename(header, rows):
    return ([RENAME.get(c, c) for c in header],
            [{RENAME.get(c, c): v for c, v in row.items()} for row in rows])


def main():
    args = sys.argv[1:]
    is_analysis = args[:1] == ['--analysis']
    if is_analysis:
        args = args[1:]
    target, sources = args[0], args[1:]

    header, rows = read(target)
    if 'characteristic_s' in header and 'none_obs_s' in header:
        header, rows = pot_locations(header, rows)
    if is_analysis:
        header, rows = rename(header, rows)
        rows = one_per_id(header, rows)

    analysis = {}  # id -> {field: value}, later sources winning
    for source in sources:
        for row in read(source)[1]:
            analysis.setdefault(row['id'], {}).update(
                {c: v for c, v in row.items() if v.strip()})

    added = []
    for row in rows:
        for column, value in analysis.get(row['id'], {}).items():
            if not row.get(column, '').strip():
                row[column] = value
                if column not in header and column not in added:
                    added.append(column)

    write(target, header + added, rows)


if __name__ == '__main__':
    main()
