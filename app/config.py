"""Settings, read once from environment variables. See docs/DEVELOPMENT.md for the full list."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = PROJECT_ROOT / "static"

# Database file (tests use ":memory:").
DB_PATH = os.environ.get("SPLITSMART_DB", str(PROJECT_ROOT / "splitsmart.db"))
# Skip Alembic at startup (the tests build their schema with create_all).
SKIP_MIGRATIONS = bool(os.environ.get("SPLITSMART_SKIP_MIGRATIONS"))
# Send the session cookie with the Secure flag (set this behind HTTPS).
SECURE_COOKIES = os.environ.get("SPLITSMART_SECURE_COOKIES") == "1"
# Login/register attempts allowed per window, per client address: "attempts/seconds".
AUTH_RATE = os.environ.get("SPLITSMART_AUTH_RATE", "10/300")
# Level of the request log ("splitsmart" logger).
LOG_LEVEL = os.environ.get("SPLITSMART_LOG_LEVEL", "INFO").upper()
# Cheaper scrypt parameters, for tests only (parameters are stored with each hash).
FAST_HASH = bool(os.environ.get("SPLITSMART_FAST_HASH"))
