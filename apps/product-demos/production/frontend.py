"""Record ownership before replacing this session process with ordinary Vite."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

session = Path(sys.argv[1]).resolve()
m = json.loads((session / "session.json").read_text())
assert m["sessionPath"] == str(session) and m["frontendPlanned"]
source = Path(m["source"])
command = str(source / "frontend/src/node_modules/vite/bin/vite.js")
record = {
    "owner": m["owner"],
    "source": str(source),
    "pid": os.getpid(),
    "started": subprocess.check_output(
        ["ps", "-p", str(os.getpid()), "-o", "lstart="], text=True
    ).strip(),
    "command": command,
}
pid_file = session / "runtime/frontend.json"
assert not pid_file.exists()
temp = pid_file.with_suffix(".tmp")
temp.write_text(json.dumps(record))
temp.chmod(0o600)
temp.replace(pid_file)
settings = json.loads((session / "runtime/backend-env.json").read_text())
env = {
    "PATH": os.environ["PATH"],
    "NODE_ENV": "development",
    "VITE_PROXY_TARGET": "http://127.0.0.1:" + str(m["ports"]["backend"]),
    "VITE_GUARDIAN_AUTH_MODE": "local",
    "VITE_GUARDIAN_API_BASE": "",
    "VITE_GUARDIAN_DEV_API_KEY": settings["GUARDIAN_API_KEY"],
    "XDG_CACHE_HOME": str(session / "runtime/frontend-cache"),
}
node = shutil.which("node")
os.chdir(source / "frontend/src")
os.execve(
    node,
    [
        node,
        command,
        "--host",
        "127.0.0.1",
        "--port",
        str(m["ports"]["frontend"]),
        "--strictPort",
    ],
    env,
)
