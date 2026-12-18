#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
# Keep test bots, browser state and the room log out of the normal workspace.
export SOLVEIT_BOT_DIR=mochi-rooms-trial SOLVEIT_BOT_DATA="$HOME/mochi-rooms-trial-data"
export SOLVEIT_BOT_DB="$SOLVEIT_BOT_DATA/mochi.db" SOLVEIT_SEED_BOTS=1 PORT=8000
if [[ -f ../fastcdp/fastcdp/__init__.py ]]; then
    export PYTHONPATH="$(cd ../fastcdp && pwd)${PYTHONPATH:+:$PYTHONPATH}"
fi
exec python -m uvicorn solveit_bot.app:app --host 127.0.0.1 --port "$PORT" --timeout-graceful-shutdown 3
