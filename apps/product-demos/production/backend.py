"""Run the pinned product source using session-only configuration."""

import json
import os
import sys
from pathlib import Path

settings = json.loads(Path("/session/backend-env.json").read_text())
os.environ.clear()
os.environ.update(settings)
os.chdir("/app")
sys.path.insert(0, "/app")
if sys.argv[1] == "migrate":
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", "/app/guardian/db/migrations")
    cfg.set_main_option("sqlalchemy.url", settings["GUARDIAN_DATABASE_URL"])
    command.upgrade(cfg, "head")
else:
    import uvicorn

    uvicorn.run("guardian.guardian_api:app", host="0.0.0.0", port=8888, workers=1)
