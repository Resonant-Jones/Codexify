#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

case $# in
  0)
    if [ "${UNLOCALIZED_RESOURCES_FOLDER_PATH:-}" != ScoutSafariExtension.appex ] ||
       [ -z "${TARGET_BUILD_DIR:-}" ]; then
      printf '%s\n' 'error: Run from the ScoutSafariExtension target or pass a new output directory.' >&2
      exit 1
    fi
    destination="$TARGET_BUILD_DIR/$UNLOCALIZED_RESOURCES_FOLDER_PATH"
    mode=xcode
    ;;
  1)
    destination=$1
    mode=standalone
    ;;
  *)
    printf '%s\n' 'Usage: stage-safari-extension.sh [new-output-directory]' >&2
    exit 1
    ;;
esac

/usr/bin/python3 -I -B - "$script_dir/../../.." "$destination" "$mode" <<'PY'
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import shutil
import sys


def fail(message):
    raise SystemExit(f"error: {message}")


class PopupAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.stylesheets = []
        self.other_assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and "src" in attrs:
            self.scripts.append(attrs["src"])
        elif tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(attrs.get("href"))
        elif tag == "link" and attrs.get("rel") in {"icon", "modulepreload"}:
            self.other_assets.append(attrs.get("href"))


repo_root = Path(sys.argv[1]).resolve()
source = repo_root / "frontend/dist/safari-extension"
output = Path(sys.argv[2])
manifest_path = source / "manifest.json"
manifest_template = repo_root / "frontend/chrome-extension/manifest.safari.json"
directories = ("assets", "icons")

if not manifest_path.is_file():
    fail("Run pnpm --dir frontend build:safari-extension before building Scout.")
if manifest_path.read_bytes() != manifest_template.read_bytes():
    fail("The Safari manifest is stale. Run pnpm --dir frontend build:safari-extension.")

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
popup = manifest["action"]["default_popup"]
if popup != "sidepanel.html":
    fail("The Safari popup path differs from the Scout build phase output path.")

files = ("manifest.json", popup)
if {item.name for item in source.iterdir()} != {*files, *directories}:
    fail("The Safari build must contain the manifest, popup, assets, and icons.")
for item in source.rglob("*"):
    if item.is_symlink() or not (item.is_dir() or item.is_file()):
        fail(f"Unsupported resource in the Safari build: {item.relative_to(source)}")
if not all((source / name).is_dir() for name in directories):
    fail("The Safari assets and icons must be directories.")

assets = PopupAssets()
assets.feed((source / popup).read_text(encoding="utf-8"))
if not assets.scripts or not assets.stylesheets:
    fail("The generated popup must reference its script and stylesheet.")
for reference in (
    *manifest["icons"].values(),
    *manifest["action"]["default_icon"].values(),
    *assets.scripts,
    *assets.stylesheets,
    *assets.other_assets,
):
    if not reference:
        fail("The Safari build contains an empty asset reference.")
    relative = PurePosixPath(reference)
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or any(character in reference for character in ("\\", ":", "?", "#"))
        or not relative.parts
        or relative.parts[0] not in directories
        or not (source / relative).is_file()
    ):
        fail(f"Invalid or missing Safari asset: {reference}")

if output.is_symlink() or (sys.argv[3] == "standalone" and output.exists()):
    fail("The staging destination must be a new directory or the Xcode extension bundle.")
if any((output / name).is_symlink() for name in (*files, *directories)):
    fail("The Safari resource destination contains a symbolic link.")

output.mkdir(parents=True, exist_ok=True)
for name in files:
    shutil.copyfile(source / name, output / name)
# These two directories are owned by the web build. Refresh them so old hashes
# cannot survive an incremental Xcode build.
for name in directories:
    target = output / name
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source / name, target)
print(f"Staged Safari extension resources in {output}")
PY
