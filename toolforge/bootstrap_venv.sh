#!/bin/bash
# Builds the Python environment (pyvenv/) on Toolforge.
# Run it as a job, so it is built with the same Python the bot uses:
#   toolforge jobs run bootstrap-venv --image python3.11 --wait \
#       --command "./langlink/toolforge/bootstrap_venv.sh"
set -euo pipefail
BOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$BOT_DIR"

rm -rf pyvenv
python3 -m venv pyvenv
source pyvenv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python3 -c "import pywikibot; print('pywikibot', pywikibot.__version__)"
