#!/bin/bash
# Builds the Python environment (venv/) in ~/langlinkbot on Toolforge.
# Run it as a job, so it is built with the same Python the bot uses:
#   toolforge jobs run bootstrap-venv --image python3.11 --wait \
#       --command "./langlinkbot/toolforge/bootstrap_venv.sh"
set -euo pipefail
BOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$BOT_DIR"

rm -rf venv
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r requirements.txt
venv/bin/python3 -c "import pywikibot; print('pywikibot', pywikibot.__version__)"
