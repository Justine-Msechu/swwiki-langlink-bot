#!/bin/bash
# Runs the bot on Toolforge. Called by toolforge/jobs.yaml.
# Any arguments are passed to langlink_bot.py, e.g. --limit 200 --apply
set -euo pipefail
BOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$BOT_DIR"   # reports and zilizorukwa.tsv are written here

export PYWIKIBOT_DIR="$BOT_DIR"   # where user-config.py lives
export PYTHONUNBUFFERED=1         # show progress in the log straight away
source "$BOT_DIR/pyvenv/bin/activate"

echo "=== $(date -u '+%Y-%m-%d %H:%M UTC') langlink_bot.py $* ==="
python3 langlink_bot.py "$@"

# Keep 60 days of reports
find "$BOT_DIR" -maxdepth 1 -name 'ripoti_*.csv' -mtime +60 -delete
