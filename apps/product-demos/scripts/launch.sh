#!/bin/sh
set -eu
cd "$(CDPATH='' cd "$(dirname "$0")/.." && pwd -P)"
if [ ! -x node_modules/.bin/remotion ]; then
  printf '%s\n' 'Install dependencies in apps/product-demos with npm ci first.' >&2
  exit 1
fi
exec npm run dev
