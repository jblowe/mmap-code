# config.py - user-editable configuration for the Flask Postgres Table Editor

# Branding
APP_LOGO = 'mmap-logo-small.svg'   # placed in static/img/
APP_TITLE = 'Middle Mekong Archaeology Project'
BANNER_BG = '#f9d88d'                # navbar background
BANNER_FG = '#002868'                # navbar text
BANNER_ACCENT = '#60a5fa'            # active link underline/accent

# The databases offered at sign-in are listed in instance/servers.json; see
# servers.example.json. Crosswalk files and column choices are kept in instance/.
DEFAULT_SCHEMA = 'public'            # schema to query (normally 'public')

# Pagination
PAGE_SIZE = 25

# Safety: allow DELETE operations?
ALLOW_DELETES = True
