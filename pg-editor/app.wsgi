"""Apache mod_wsgi entry point. See README.md."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# the session cookie is only sent over HTTPS
os.environ.setdefault("PGEDITOR_HTTPS", "1")

servers = os.environ.get("PGEDITOR_SERVERS", os.path.join(HERE, "instance", "servers.json"))
if not os.path.exists(servers):
    raise RuntimeError(f"missing {servers}: copy servers.example.json there and edit it")

from app import app as application  # noqa: E402,F401
